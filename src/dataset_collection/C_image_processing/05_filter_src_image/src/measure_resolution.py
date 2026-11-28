# encoding=utf-8
"""量图片尺寸，逐条记下来 —— **这一步不做任何筛选**。

输入是 B/05_post_processing 00 步的产物：--image_key 指定的字段（默认
real_image_ref）存的是图片文件名，配 --input_image_dir 拼出完整路径。

输入多少条，输出就多少条。阈值判断在后续步骤（06/07）按需进行。
这么拆是为了：以后改阈值只要重跑后续步骤，不用把 8 万张图重量一遍。

输出到 --output_file：原记录 + real_image_ref_info.size（width / height / short_side）。
一张图被多条记录引用是常态（79,124 条只对应 46,396 张图），同一张图只开一次。
断点续传：检查输出文件中已有完整字段的 uid，跳过它们，只处理剩余的。
图片读不出来（缺失或损坏）直接抛错中断，不静默跳过。

  python3 -m src.measure_resolution \\
      --input_file       .../00_resolve_local_path/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
      --input_image_dir  .../pico_download/outputs/source_images \\
      --image_key        real_image_ref \\
      --output_file      outputs/01_resolution_measuring/pico-banana-400k/pico/sft/hc_labeled.jsonl
"""
import argparse
import json
import logging
from pathlib import Path
import os
import time

from PIL import Image
from tqdm import tqdm

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

Image.MAX_IMAGE_PIXELS = None

# ---------------------------------------------------------------------------
# JSONL 工具函数（复用 05文件夹下的约定）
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
    """检查记录是否有完整的 size 字段"""
    # 新增字段：r["real_image_ref_info"]["size"]    
    if "real_image_ref_info" not in r:
        return False
    ref_info = r["real_image_ref_info"]
    if not isinstance(ref_info, dict):
        return False
    if "size" not in ref_info or not ref_info["size"]:
        return False
    size = ref_info["size"]
    return ("width" in size and "height" in size and "short_side" in size)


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
# 2. 主流程：
# ---------------------------------------------------------------------------

def process_record_resolution(r, images_dir, image_key, imagepath2size):
    """测量一条记录的原图尺寸，原地填充 real_image_ref_info.size。

    参数：r 为输入记录，images_dir 为图片目录，image_key 为图片文件名字段，
    imagepath2size 为本次运行内的图片尺寸缓存。
    返回：同一条 r；图片无法读取时抛异常。

    新增字段：r["real_image_ref_info"]["size"] =
      {"width": 像素宽, "height": 像素高, "short_side": 较短边像素数}
    同一图片只打开一次，后续记录从缓存取尺寸。
    """
    image_file = r[image_key]

    # 读取尺寸并缓存
    if image_file not in imagepath2size:
        with Image.open(images_dir / image_file) as im:
            imagepath2size[image_file] = im.size

    w, h = imagepath2size[image_file]

    # 新增字段的结构填充 
    # 新增字段：r["real_image_ref_info"]["size"]    
    if "real_image_ref_info" not in r:
        r["real_image_ref_info"] = {}

    r["real_image_ref_info"]["size"] = {
        "width": w,
        "height": h,
        "short_side": min(w, h),
    }

    return r
    
def split_human_and_non_human(records):
    """一遍过，把记录分成人像和非人像两组 —— 非人像不测量，不需要开图"""
    human_records = []
    non_human_records = []
    for r in records:
        if bool(r["label"]["is_human_centric"]):
            human_records.append(r)
        else:
            non_human_records.append(r)
    return human_records, non_human_records


def write_jsonl_file(path, records, mode="w"):
    """将记录列表写入 JSONL 文件（默认覆盖模式 "w"，可设为追加 "a"）"""
    with open(path, mode, encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()
            
def main():
    ap = argparse.ArgumentParser(description="量图片尺寸，全量记录，不筛选")
    ap.add_argument("--input_file", required=True,
                    help="resolve_local_path 的产物，带 real_image_ref")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录，文件名为 <ImageID>.jpg")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名")
    ap.add_argument("--uid_key", default="uid", help="断点续传用的唯一键")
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

    # 3. 分类处理：交集（已有且完整）vs 差集（需要处理）
    # has_complete_results： 交集， to_process_records： 差集
    has_complete_results, to_process_records = split_has_complete_and_todo(input_records, existing_uids, args.uid_key)
    log.info("需要处理 %d 条记录", len(to_process_records))

    # 4. 先写交集（已有且完整的）—— 一次性写入，保护已有数据
    if has_complete_results:
        log.info("写入交集（已有且完整的记录）...")
        write_new_jsonl_file(out_path_tmp, has_complete_results)
        log.info("已写入交集 %d 条", len(has_complete_results))
    
    # 5. 先分离人像和非人像 —— 非人像不测量，不需要开图
    human_records, non_human_records = split_human_and_non_human(to_process_records)
    log.info("  其中人像 %d 条，非人像 %d 条", len(human_records), len(non_human_records))

    # 6. 非人像直接写出（不测量）
    if non_human_records:
        append_new_jsonl_file(out_path_tmp, non_human_records)

    # 7. 人像测量分辨率后写出
    imagepath2size = {}  # 图片名 -> (w, h)，一张图只 open 一次
    images_dir = Path(args.input_image_dir)
    log.info("开始处理 %d 条记录...", len(human_records))
    with open(out_path_tmp, "a", encoding="utf-8") as fout:
        for r in tqdm(human_records, desc="测量分辨率", unit="rec"):
            r = process_record_resolution(r, images_dir, args.image_key, imagepath2size)
            fout.write(json.dumps(r, ensure_ascii=False) + "\n")
            fout.flush()

    log.info("→ %s", out_path_tmp)
    log.info("人像处理完成：%d 条", len(human_records))
    log.info("  涉及唯一图片 %d 张", len(imagepath2size))
    log.info("总计输出：%d 条（交集）+ %d 条（非人像）+ %d 条（人像）= %d 条",
             len(has_complete_results), len(non_human_records), len(human_records),
             len(has_complete_results) + len(non_human_records) + len(human_records))
    
    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)


if __name__ == "__main__":
    main()
