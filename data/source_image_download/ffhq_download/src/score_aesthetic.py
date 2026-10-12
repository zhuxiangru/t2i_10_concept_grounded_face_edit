# encoding=utf-8
"""给一个图片目录算 LAION-Aesthetic V2 美学分。

和 C_image_processing/05_filter_src_image/src/score_images.py 用的是同一套模型和
同样的预处理（CLIP ViT-L/14 image embedding → L2 归一化 → MLP 回归头），分数可比。
差别只在输入：那边吃 jsonl 记录，这边直接扫目录。

**按 seed=42 打乱后顺序打分**，所以中途看已完成的部分就是一个无偏随机样本，
不用等全量跑完就能估分布；跑完就是全量。

    /environment/miniconda3/envs/imgqual/bin/python -m src.score_aesthetic \\
        --input_dir outputs/Part1 --out outputs/aesthetic_part1.jsonl
"""

import argparse
import json
import logging
import os
import random
import time
from pathlib import Path

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[4]
MODELS_DIR = Path(os.environ.get("HF_MODELS_DIR", ROOT / "data/huggingface_models"))
CLIP_LOCAL = MODELS_DIR / "clip-vit-large-patch14"
AESTHETIC_HEAD = (MODELS_DIR / "laion-aesthetic-predictor-v2"
                  / "sac+logos+ava1-l14-linearMSE.pth")

EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def build_scorer(device, weights_path):
    """返回 score_batch(list[PIL.Image]) -> list[float]。结构必须和权重对齐。"""
    import torch
    import torch.nn as nn
    from transformers import CLIPModel, CLIPProcessor

    class MLP(nn.Module):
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

    log.info("加载 CLIP ViT-L/14 ← %s", CLIP_LOCAL)
    clip = CLIPModel.from_pretrained(str(CLIP_LOCAL)).to(device).eval()
    proc = CLIPProcessor.from_pretrained(str(CLIP_LOCAL))

    mlp = MLP(768)
    mlp.load_state_dict(torch.load(weights_path, map_location="cpu"))
    mlp.to(device).eval()
    log.info("美学模型就绪 (device=%s)", device)

    @torch.no_grad()
    def score_batch(images):
        inputs = proc(images=images, return_tensors="pt")
        feats = clip.get_image_features(pixel_values=inputs["pixel_values"].to(device))
        if not isinstance(feats, torch.Tensor):     # transformers 5.x 返回 output 对象
            feats = feats.pooler_output
        feats = feats / feats.norm(dim=-1, keepdim=True)
        return [float(s) for s in mlp(feats.float()).squeeze(-1).cpu().reshape(-1)]

    return score_batch


def batched(it, n):
    buf = []
    for x in it:
        buf.append(x)
        if len(buf) == n:
            yield buf
            buf = []
    if buf:
        yield buf


def main():
    ap = argparse.ArgumentParser(description="目录级 LAION-Aesthetic V2 打分")
    ap.add_argument("--input_dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max_images", type=int, default=0, help="0=全部")
    ap.add_argument("--batch_size", type=int, default=16)
    ap.add_argument("--num_workers", type=int, default=0,
                    help="解码线程，0=自动（cpu 给 2，cuda 给 8）")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--weights", default=str(AESTHETIC_HEAD))
    args = ap.parse_args()

    in_dir = Path(args.input_dir)
    files = sorted(p for p in in_dir.rglob("*")
                   if p.is_file() and p.suffix.lower() in EXTS
                   and ".ipynb_checkpoints" not in p.parts)
    random.Random(42).shuffle(files)        # 打乱 → 前缀即随机样本
    if args.max_images:
        files = files[:args.max_images]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists():                   # 断点续传
        with open(out_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if r.get("ok"):
                        done.add(r["path"])
    todo = [p for p in files if str(p) not in done]
    log.info("扫到 %d 张，已打分 %d 张，待跑 %d 张", len(files), len(done), len(todo))
    if not todo:
        return

    import torch
    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    num_workers = args.num_workers or (8 if device == "cuda" else 2)
    if device == "cpu":
        torch.set_num_threads(os.cpu_count() or 4)
    score_batch = build_scorer(device, args.weights)

    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    from tqdm import tqdm

    def read_one(p):
        im = Image.open(p)
        w, h = im.size
        return im.convert("RGB"), w, h

    t0, n_ok = time.time(), 0
    with open(out_path, "a", encoding="utf-8") as fout, \
            ThreadPoolExecutor(max_workers=num_workers) as pool, \
            tqdm(total=len(todo), unit="img", dynamic_ncols=True) as bar:
        for chunk in batched(todo, args.batch_size):
            loaded, bad = [], []
            for p, res in zip(chunk, pool.map(
                    lambda q: _safe(read_one, q), chunk)):
                if isinstance(res, Exception):
                    bad.append((p, res))
                else:
                    loaded.append((p, res))
            for p, err in bad:
                fout.write(json.dumps({"path": str(p), "ok": False,
                                       "error": repr(err)}) + "\n")
            if loaded:
                scores = score_batch([r[0] for _, r in loaded])
                for (p, (_, w, h)), s in zip(loaded, scores):
                    fout.write(json.dumps({
                        "path": str(p), "image_id": p.stem, "ok": True,
                        "width": w, "height": h,
                        "short_side": min(w, h), "long_side": max(w, h),
                        "megapixels": round(w * h / 1e6, 4),
                        "aspect_ratio": round(max(w, h) / min(w, h), 4),
                        "bytes": p.stat().st_size,
                        "aesthetic": round(s, 4),
                    }, ensure_ascii=False) + "\n")
                    n_ok += 1
            fout.flush()
            bar.update(len(chunk))

    dt = time.time() - t0
    log.info("→ %s", out_path)
    log.info("成功 %d 张，失败 %d 张，%.1f min (%.2f img/s)",
             n_ok, len(todo) - n_ok, dt / 60, n_ok / max(dt, 1))


def _safe(fn, x):
    try:
        return fn(x)
    except Exception as e:      # 单张坏图不能中断整批
        return e


if __name__ == "__main__":
    main()
