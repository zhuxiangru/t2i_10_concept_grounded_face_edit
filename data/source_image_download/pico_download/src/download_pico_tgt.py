# encoding=utf-8
"""Download tgt (edited) images for human-centric pico/* records from Apple CDN.

Input
-----
hc_labeled.jsonl  (04_llm_filter output)  —— 只处理 is_human_centric=true 且
source_subset 属于 pico/* 的记录。

tgt 路径取自:
  pico/sft + pico/preference  →  tgt_image_ref[0]   e.g. "images/positive-edit/1.png"
  pico/multi-turn             →  final_image_ref     e.g. "images/multi-turn/102_attemptA_turn3.png"

Output
------
outputs/target_images/generator/nano-banana/round0/png/<subset_dir>/<filename>
                                ^^^^^^^^^^^ ^^^^^^
                                生成模型      轮次
outputs/manifests/tgt_manifest.jsonl     one row per download attempt
outputs/manifests/tgt_errors.jsonl       failed rows (subset of manifest)

目录结构沿用项目既有约定 (见 verifier_skill_refinement/sampling_and_filter/outputs/
和 02_target_generation/04_generate_targets/)：把「谁生成的」写进路径。这批 tgt 是
Apple 用 nano-banana (= Gemini-2.5-Flash-Image) 编辑出来的，所以落在 nano-banana/
下；将来用别的模型补充输出，平级新建 <model>/ 即可，互不覆盖。

源图在同项目的 outputs/source_images/（由 download_via_openimages.py 下载）。

Design
------
- Fully resumable: skip images whose file already exists on disk.
- Concurrent (default 12 threads).
- Retries with exponential backoff for transient errors.
- Atomic rename per file (.tmp -> final).
- Smoke mode: --max_images N  to test a small batch first.

CDN base URL
------------
https://ml-site.cdn-apple.com/datasets/pico-banana-300k/nb/

Usage
-----
    cd data/source_image_download/pico_download

    # Smoke test: 500 images
    python3 -m src.download_pico_tgt --max_images 500 --concurrency 8

    # Full pico/sft only (~35,872 images, ~53 GB)
    python3 -m src.download_pico_tgt --subsets pico/sft

    # All human-centric pico tgt (~58,315 images, ~85 GB)
    python3 -m src.download_pico_tgt
"""

import argparse
import json
import logging
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from tqdm import tqdm

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

CDN_BASE = "https://ml-site.cdn-apple.com/datasets/pico-banana-300k/nb"
DEFAULT_TIMEOUT = 60   # seconds; CDN 单张最大 1.6MB，60s 绰绰有余
RETRY_STATUSES = {408, 425, 500, 502, 503, 504}
MAX_RETRIES = 4
USER_AGENT = "ogef-data-collector/0.1 (research)"

ALL_PICO_SUBSETS = {"pico/sft", "pico/preference", "pico/multi-turn"}

_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Record loading
# ---------------------------------------------------------------------------

def get_tgt_ref(rec):
    """Return the relative CDN path for the tgt image, or None."""
    subset = rec.get("source_subset", "")
    if subset in ("pico/sft", "pico/preference"):
        t = rec.get("tgt_image_ref") or []
        return t[0] if t else None
    elif subset == "pico/multi-turn":
        return rec.get("final_image_ref") or None
    return None


def load_records(hc_labeled_path, subsets, max_images):
    """Read hc_labeled.jsonl, return list of (uid, subset, tgt_rel_path)."""
    records = []
    seen_paths = set()

    with open(hc_labeled_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)

            if not (rec.get("label") or {}).get("is_human_centric"):
                continue
            subset = rec.get("source_subset", "")
            if subset not in subsets:
                continue

            tgt_rel = get_tgt_ref(rec)
            if not tgt_rel:
                continue

            # 去重（同一张图可能被多条记录引用，如 pico/preference 复用 sft 的图）
            if tgt_rel in seen_paths:
                continue
            seen_paths.add(tgt_rel)

            records.append({
                "uid": rec["uid"],
                "source_subset": subset,
                "tgt_rel": tgt_rel,
                "url": f"{CDN_BASE}/{tgt_rel}",
            })

    if max_images and max_images > 0:
        random.seed(42)
        random.shuffle(records)
        records = records[:max_images]

    return records


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download_one(rec, output_dir, timeout):
    """Download one image. Return manifest row dict."""
    url = rec["url"]
    tgt_rel = rec["tgt_rel"]
    uid = rec["uid"]

    # 落在 <output_dir>/generator/nano-banana/round0/png/ 下，「谁生成的」写进路径。
    # CDN 相对路径自带 "images/" 前缀，剥掉它避免多一层冗余目录。
    rel = tgt_rel[len("images/"):] if tgt_rel.startswith("images/") else tgt_rel
    dest = output_dir / "generator/nano-banana/round0/png" / rel
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        return {"uid": uid, "tgt_rel": tgt_rel, "url": url,
                "status": "skip", "bytes": dest.stat().st_size, "error": ""}

    tmp = dest.with_suffix(dest.suffix + ".tmp")
    last_error = ""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, timeout=timeout,
                                headers={"User-Agent": USER_AGENT}, stream=True)
            if resp.status_code == 200:
                with open(tmp, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                tmp.rename(dest)
                return {"uid": uid, "tgt_rel": tgt_rel, "url": url,
                        "status": "ok", "bytes": dest.stat().st_size, "error": ""}
            elif resp.status_code in RETRY_STATUSES:
                last_error = f"http_{resp.status_code}"
                time.sleep(2 ** attempt + random.random())
            else:
                last_error = f"http_{resp.status_code}"
                break  # 4xx 重试无意义
        except requests.RequestException as e:
            last_error = str(e)[:120]
            time.sleep(2 ** attempt + random.random())
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    return {"uid": uid, "tgt_rel": tgt_rel, "url": url,
            "status": "error", "bytes": 0, "error": last_error}


def _write_jsonl(path, row):
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_download(records, output_dir, concurrency, timeout,
                 manifest_path=None, errors_path=None):
    manifest_path = Path(manifest_path) if manifest_path else output_dir / "manifest.jsonl"
    errors_path = Path(errors_path) if errors_path else output_dir / "errors.jsonl"
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    # 恢复：跳过已成功的
    done_rels = set()
    if manifest_path.exists():
        for line in open(manifest_path, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                if r.get("status") in ("ok", "skip"):
                    done_rels.add(r["tgt_rel"])
    todo = [r for r in records if r["tgt_rel"] not in done_rels]
    log.info(f"Total: {len(records)}  Already done: {len(done_rels)}  To download: {len(todo)}")

    if not todo:
        log.info("Nothing to do.")
        return

    ok = err = skip = 0
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        futs = {ex.submit(download_one, r, output_dir, timeout): r for r in todo}
        with tqdm(total=len(todo), unit="img", dynamic_ncols=True) as bar:
            for fut in as_completed(futs):
                row = fut.result()
                _write_jsonl(manifest_path, row)
                if row["status"] == "error":
                    err += 1
                    _write_jsonl(errors_path, row)
                elif row["status"] == "skip":
                    skip += 1
                else:
                    ok += 1
                bar.set_postfix(ok=ok, err=err, skip=skip)
                bar.update(1)

    elapsed = time.time() - t0
    total_mb = sum(
        json.loads(l).get("bytes", 0)
        for l in open(manifest_path) if l.strip()
        if json.loads(l).get("status") == "ok"
    ) / 1024 / 1024
    log.info(f"Done. ok={ok} skip={skip} err={err}  "
             f"wall={elapsed/60:.1f}min  downloaded={total_mb:.0f}MB")
    if err:
        log.warning(f"{err} errors written to {errors_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    here = Path(__file__).parent.parent
    default_hc = (here.parent.parent.parent
                  / "src/dataset_collection/00_unified_data_processing"
                  / "04_llm_filter/outputs/hc_labeled.jsonl")
    default_out = here / "outputs/target_images"

    ap = argparse.ArgumentParser(
        description="Download pico tgt images (human-centric only) from Apple CDN"
    )
    ap.add_argument("--hc_labeled", default=str(default_hc),
                    help="Path to 04_llm_filter/outputs/hc_labeled.jsonl")
    ap.add_argument("--output_dir", default=str(default_out),
                    help="Directory for images/ manifest.jsonl errors.jsonl")
    ap.add_argument("--manifest", default=str(here / "outputs/manifests/tgt_manifest.jsonl"),
                    help="manifest jsonl（默认与 src 侧统一放 outputs/manifests/）")
    ap.add_argument("--errors", default=str(here / "outputs/manifests/tgt_errors.jsonl"),
                    help="errors jsonl")
    ap.add_argument("--subsets", nargs="+",
                    default=["pico/sft", "pico/preference", "pico/multi-turn"],
                    help="Which pico subsets to download (default: all three)")
    ap.add_argument("--max_images", type=int, default=0,
                    help="Download at most N images (0 = no limit). Shuffled with seed=42.")
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    return ap.parse_args()


def main():
    args = parse_args()
    subsets = set(args.subsets)
    invalid = subsets - ALL_PICO_SUBSETS
    if invalid:
        raise ValueError(f"Unknown subsets: {invalid}. Choose from {ALL_PICO_SUBSETS}")

    log.info(f"hc_labeled : {args.hc_labeled}")
    log.info(f"output_dir : {args.output_dir}")
    log.info(f"subsets    : {sorted(subsets)}")
    log.info(f"max_images : {args.max_images or 'unlimited'}")
    log.info(f"concurrency: {args.concurrency}")

    records = load_records(args.hc_labeled, subsets, args.max_images)
    log.info(f"Loaded {len(records)} unique tgt images to download")

    run_download(records, Path(args.output_dir), args.concurrency, args.timeout,
                 manifest_path=args.manifest, errors_path=args.errors)


if __name__ == "__main__":
    main()
