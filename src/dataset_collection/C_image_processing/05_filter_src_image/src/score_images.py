# encoding=utf-8
"""给图片算 LAION-Aesthetic V2 美学分 —— **这一步不做任何筛选**。

输入是 01 步 measure_resolution.py 的产物（已带 real_image_ref_info.size）。
输入多少条，输出就多少条，分数原样记下，阈值判断在后续步骤（06/07）按需进行。
这么拆是为了：以后改阈值只要重跑后续步骤，不用把 4.6 万张图重新过一遍 CLIP。

一张图被多条记录引用是常态（79,124 条只对应 46,396 张图），同一张图只过一次
CLIP，分数复用给引用它的所有记录 —— 省掉约 40% 的推理量，输出条数不受影响。

美学模型
--------
LAION-Aesthetic Predictor V2 = CLIP ViT-L/14 图像 embedding (768维)
                             → MLP 回归头 → 1-10 分
这是 ImgEdit / LAION-Aesthetics 用的同一个模型，分数可比。

输出到 --output_file：原记录 + real_image_ref_info.aesthetic_clipscore。
断点续传：检查输出文件中已有完整字段的 uid，跳过它们，只处理剩余的。

    conda activate imgqual
    python3 -m src.score_images \\
        --input_file       outputs/01_resolution_measuring/.../hc_labeled.jsonl \\
        --input_image_dir  .../pico_download/outputs/source_images \\
        --image_key        real_image_ref \\
        --output_file      outputs/02_aesthetic_scoring/pico-banana-400k/pico/sft/hc_labeled.jsonl
"""

import argparse
import json
import logging
import os
import time
from pathlib import Path
import os
import time

from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from tqdm import tqdm
import torch
Image.MAX_IMAGE_PIXELS = None

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parent.parent.parent.parent

MODELS_DIR = Path(os.environ.get("HF_MODELS_DIR", ROOT / "data/huggingface_models"))
CLIP_LOCAL = MODELS_DIR / "clip-vit-large-patch14"
AESTHETIC_HEAD = (MODELS_DIR / "laion-aesthetic-predictor-v2"
                  / "sac+logos+ava1-l14-linearMSE.pth")


# ---------------------------------------------------------------------------
# JSONL 工具函数（与 measure_resolution.py 共享同一套约定）
# ---------------------------------------------------------------------------

def load_jsonl_records(filepath):
    """加载 JSONL 文件为列表；若文件不存在则返回空列表"""
    p = Path(filepath)
    if not p.exists():
        return []
    records = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def load_jsonl_file_uid2info_map(filepath, key_field="uid"):
    """读取 JSONL 文件，返回 {key: record} 字典"""
    existing_records = load_jsonl_records(filepath)
    existing_values = {}
    for item in existing_records:
        if key_field in item:
            existing_values[item[key_field]] = item
    return existing_values


def write_new_jsonl_file(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()


def append_new_jsonl_file(path, records):
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()
        

def has_complete_field(r):
    """检查记录是否有完整的 aesthetic_clipscore 字段"""
    if "real_image_ref_info" not in r:
        return False
    ref_info = r["real_image_ref_info"]
    if not isinstance(ref_info, dict):
        return False
    return "aesthetic_clipscore" in ref_info


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）
    """
    has_complete = []
    to_process = []

    for r in input_records:
        uid = r.get(uid_key)
        if not uid:
            to_process.append(r)
            continue

        existing = completed_uid2info_dict.get(uid)
        if existing and has_complete_field(existing):
            # 已有且完整，用输出文件中的版本
            has_complete.append(existing)
        else:
            # 需要处理（输出中不存在，或存在但字段不完整）
            to_process.append(r)

    return has_complete, to_process

# ---------------------------------------------------------------------------
# 筛选工具函数（复用 measure_resolution 的逻辑）
# ---------------------------------------------------------------------------

def filter_human_and_non_human(records):
    """一遍过，把记录分成人像和非人像两组 —— 非人像不打分，不需要进 batch"""
    human_records = []
    non_human_records = []
    for r in records:
        if bool(r["label"]["is_human_centric"]):
            human_records.append(r)
        else:
            non_human_records.append(r)
    return human_records, non_human_records

# ===========================================================================
# 业务逻辑：
# ===========================================================================

def build_scorer(device, weights_path):
    """返回 score_batch(list[PIL.Image]) -> list[float]。"""
    import torch
    import torch.nn as nn
    from transformers import CLIPModel, CLIPProcessor

    class MLP(nn.Module):
        """improved-aesthetic-predictor 的回归头，结构必须和权重对齐。"""
        def __init__(self, input_size=768):
            super().__init__()
            self.layers = nn.Sequential(
                nn.Linear(input_size, 1024), nn.Dropout(0.2),
                nn.Linear(1024, 128), nn.Dropout(0.2),
                nn.Linear(128, 64), nn.Dropout(0.1),
                nn.Linear(64, 16),
                nn.Linear(16, 1),
            )

        def forward(self, x):
            return self.layers(x)

    log.info(f"加载 CLIP ViT-L/14 ← {CLIP_LOCAL}")
    clip = CLIPModel.from_pretrained(str(CLIP_LOCAL)).to(device).eval()
    proc = CLIPProcessor.from_pretrained(str(CLIP_LOCAL))

    mlp = MLP(768)
    mlp.load_state_dict(torch.load(weights_path, map_location="cpu"))
    mlp.to(device).eval()
    log.info(f"美学模型就绪 (device={device})")

    @torch.no_grad()
    def score_batch(images):
        inputs = proc(images=images, return_tensors="pt")
        feats = clip.get_image_features(pixel_values=inputs["pixel_values"].to(device))
        if not isinstance(feats, torch.Tensor):
            feats = feats.pooler_output
        feats = feats / feats.norm(dim=-1, keepdim=True)
        return [float(s) for s in mlp(feats.float()).squeeze(-1).cpu().reshape(-1)]

    return score_batch

# ---------------------------------------------------------------------------
# 3. 主流程：
# ---------------------------------------------------------------------------

def batched(it, n):
    """把可迭代对象按 n 个一组切分"""
    buf = []
    for x in it:
        buf.append(x)
        if len(buf) == n:
            yield buf
            buf = []
    if buf:
        yield buf
        
def process_batch_aesthetic(chunk, images_dir, image_key, score_batch_fn, imagepath2score, pool, batch_size):
    """给一批人像记录打 CLIP 美学分，原地填充 aesthetic_clipscore。

    参数：chunk 为记录列表；images_dir 和 image_key 定位图片；
    score_batch_fn 为批量评分函数；imagepath2score 为同图分数缓存；
    pool 并发解码图片；batch_size 限制每次送入评分模型的图片数。
    返回：同一个 chunk；图片读取或评分失败时抛异常。

    新增字段：r["real_image_ref_info"]["aesthetic_clipscore"] = 四位小数分数。
    先去重并只给缓存中没有的图片评分，再把分数填到每条记录；写盘由 main 负责。
    """
    # 1. 提取未打分的图片去重列表
    need = [ref for ref in dict.fromkeys(r[image_key] for r in chunk) if ref not in imagepath2score]
    
    # 2. 批量推理
    def read_one(ref):
        return Image.open(images_dir / ref).convert("RGB")

    for i in range(0, len(need), batch_size):
        sub = need[i:i + batch_size]
        scores = score_batch_fn(list(pool.map(read_one, sub)))
        for ref, score in zip(sub, scores):
            imagepath2score[ref] = score

    # 3. 字段填充并返回
    for r in chunk:
        # 新增字段：r["real_image_ref_info"]["aesthetic_clipscore"]
        r.setdefault("real_image_ref_info", {})["aesthetic_clipscore"] = round(imagepath2score[r[image_key]], 4)
        
    return chunk



def main():
    ap = argparse.ArgumentParser(description="算 LAION-Aesthetic V2 美学分，全量记录，不筛选")
    ap.add_argument("--input_file", required=True,
                    help="measure_resolution 的产物")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录，文件名为 <ImageID>.jpg")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名")
    ap.add_argument("--uid_key", default="uid", help="断点续传用的唯一键")
    ap.add_argument("--batch_size", type=int, default=16, help="一次送进 CLIP 的图片数")
    ap.add_argument("--device", default="auto", help="auto / cpu / cuda")
    ap.add_argument("--num_workers", type=int, default=0,
                    help="图片解码线程数。0=自动：CPU 上给 2，GPU 上给 8。"
                         "CPU 上解码和 torch 推理抢核，调大反而更慢（踩过）；"
                         "GPU 上反过来，2 个解码线程喂不饱卡")
    ap.add_argument("--weights", default=str(AESTHETIC_HEAD),
                    help="美学回归头 .pth 路径")
    args = ap.parse_args()

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)

    # 1. 读取输入
    log.info("读取输入文件...")
    input_records = load_jsonl_records(args.input_file)
    log.info("读入 %d 条记录", len(input_records))

    # 2. 读取输出文件已有的记录（如果存在）
    log.info("读取输出文件已有记录...")
    existing_uids = load_jsonl_file_uid2info_map(args.output_file, args.uid_key)
    existing_records = list(existing_uids.values())
    log.info("输出文件已有 %d 条记录", len(existing_records))

    # 3. 拆分交集（已有且完整）和差集（待处理）
    has_complete_results, to_process_records = split_has_complete_and_todo(
        input_records, existing_uids, args.uid_key)
    log.info("需要处理 %d 条记录", len(to_process_records))

    # 4. 先写交集 —— 一次性写入，保护已有数据
    if has_complete_results:
        log.info("写入交集（已有且完整的记录）...")
        write_new_jsonl_file(out_path_tmp, has_complete_results)
        log.info("已写入交集 %d 条", len(has_complete_results))

    # 5. 先分离人像和非人像 —— 非人像不打分，不需要进 batch
    human_records, non_human_records = filter_human_and_non_human(to_process_records)
    log.info("需要处理 %d 条记录（人像 %d 条，非人像 %d 条）", len(to_process_records), len(human_records), len(non_human_records))
    
    # 6. 非人像直接写出（不打分）
    if non_human_records:
        append_new_jsonl_file(out_path_tmp, non_human_records)

    # 7. 人像批量打分后写出
    # 设备与模型初始化
    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    args.device = device
    if device == "cpu":
        torch.set_num_threads(os.cpu_count() or 4)
        
    score_batch_fn = build_scorer(device, args.weights)

    t0 = time.time()
    images_dir = Path(args.input_image_dir)
    num_workers = args.num_workers or (8 if "cuda" in str(args.device) else 2)
    imagepath2score = {}  # 图片名 -> 美学分，同一张图只过一次 CLIP
    n_human_processed = 0
    log.info("开始处理 %d 条记录...", len(human_records))
    # 批处理循环：只在主流程里管理线程池和追加写文件
    with open(out_path_tmp, "a", encoding="utf-8") as fout, \
            ThreadPoolExecutor(max_workers=num_workers) as pool:
        # 块开大一点（batch 的 8 倍），去重后才凑得满一个 CLIP batch
        for chunk in tqdm(list(batched(human_records, args.batch_size * 8)), desc="打美学分", unit="batch"):
            # 1. 纯内存打分与字段填充 输入 chunk，返回填充好的 processed_chunk
            processed_chunk = process_batch_aesthetic(
                chunk, images_dir, args.image_key, score_batch_fn, imagepath2score, pool, args.batch_size
            )
            
            # 2. 逐批写盘
            for r in processed_chunk:
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")
            fout.flush()
            
            n_human_processed += len(processed_chunk)
            
    dt = time.time() - t0

    log.info("→ %s", out_path_tmp)
    log.info("人像处理完成：%d 条", n_human_processed)
    log.info("  过 CLIP 的唯一图片 %d 张，%.1f min (%.1f img/s)",
             len(imagepath2score), dt / 60, len(imagepath2score) / max(dt, 1))
    log.info("总计输出：%d 条（交集）+ %d 条（非人像）+ %d 条（人像）= %d 条",
             len(has_complete_results), len(non_human_records), n_human_processed,
             len(has_complete_results) + len(non_human_records) + n_human_processed)

    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)


if __name__ == "__main__":
    main()
