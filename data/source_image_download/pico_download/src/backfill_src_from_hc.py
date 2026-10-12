# encoding=utf-8
"""Backfill pico src images for human-centric records in hc_labeled.jsonl.

Why this exists
---------------
`download_pico_images.py` 当初的输入是旧一轮筛选的产物
(filter_user_text_experiments/data/hc_keep.jsonl 等)，跟新流水线 04 产出的
hc_labeled.jsonl 记录集不完全重合。全量核对结果：新流水线需要 46,396 张唯一源图，
磁盘已有 37,963 张 (81.8%)，缺 8,433 张。本脚本只补这个缺口。

映射链路
--------
hc_labeled.src_image_ref (Flickr URL)
    ↓  Open Images CSV: OriginalURL → ImageID   (实测命中率 100%)
ImageID
    ↓  https://s3.amazonaws.com/open-images-dataset/train/<ImageID>.jpg
    ↓  落盘为 pico_<ImageID>.jpg
源图

⚠ 磁盘上既有的 66,486 张不是这个命名 —— 它们的文件名是 pico_<uid_hash>.jpg，
其中 uid_hash ≠ ImageID (见 outputs/manifests/src_manifest.jsonl，两个字段并存且不等)。
所以判断"某张图是否已下载"必须查 manifest 的 image_id 字段，不能靠拼文件名。
本脚本新下的图统一用 pico_<ImageID>.jpg，并把 image_id 写进 backfill_manifest.jsonl，
下游按 manifest 解析路径即可，两种命名可以共存。

注意：一张源图可被多条记录引用 (最多 8 次)，脚本按 ImageID 去重，磁盘上只存一份。

Usage
-----
    cd data/source_image_download/pico_download
    python3 -m src.backfill_src_from_hc --dry_run      # 先看缺多少
    python3 -m src.backfill_src_from_hc --concurrency 16
"""

import argparse
import csv
import json
import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from tqdm import tqdm

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

S3_BASE = "https://s3.amazonaws.com/open-images-dataset/train"
TIMEOUT = 30
MAX_RETRIES = 4
RETRY_STATUSES = {408, 425, 500, 502, 503, 504}
UA = "ogef-data-collector/0.1 (research)"

_lock = threading.Lock()


def load_needed_image_ids(hc_path, csv_path):
    """Return {ImageID: flickr_url} for all human-centric pico records."""
    urls = set()
    with open(hc_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            if not d.get("source_subset", "").startswith("pico/"):
                continue
            if not (d.get("label") or {}).get("is_human_centric"):
                continue
            u = d.get("src_image_ref", "")
            if u.startswith("http"):
                urls.add(u)
    log.info(f"human-centric pico 唯一 flickr url: {len(urls):,}")

    id2url = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            u = row["OriginalURL"]
            if u in urls:
                id2url[row["ImageID"]] = u
    log.info(f"OI CSV 映射成功: {len(id2url):,} / {len(urls):,} "
             f"({len(id2url)/max(len(urls),1)*100:.1f}%)")
    return id2url


def load_existing_image_ids(images_dir, manifests):
    """已下载的 ImageID 集合。

    磁盘文件名是 pico_<uid_hash>.jpg，uid_hash ≠ ImageID，所以只能靠 manifest
    的 image_id 字段判断。同时兼容本脚本新下的 pico_<ImageID>.jpg 命名。
    """
    have = set()
    for mp in manifests:
        p = Path(mp)
        if not p.exists():
            continue
        n = 0
        with open(p, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("status") not in ("ok", "skip"):
                    continue
                iid = r.get("image_id")
                if not iid:
                    continue
                # 确认文件确实还在磁盘上
                path = r.get("path", "")
                fp = Path(path) if Path(path).is_absolute() else p.parent.parent.parent / path
                if fp.exists():
                    have.add(iid)
                    n += 1
        log.info(f"  {p.name}: {n:,} 个已下载 image_id")
    return have


def download_one(image_id, images_dir, timeout):
    dest = images_dir / f"pico_{image_id}.jpg"
    if dest.exists():
        return {"image_id": image_id, "status": "skip",
                "bytes": dest.stat().st_size, "error": ""}

    url = f"{S3_BASE}/{image_id}.jpg"
    tmp = dest.with_suffix(".jpg.tmp")
    last = ""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = requests.get(url, timeout=timeout,
                             headers={"User-Agent": UA}, stream=True)
            if r.status_code == 200:
                with open(tmp, "wb") as fh:
                    for chunk in r.iter_content(65536):
                        if chunk:
                            fh.write(chunk)
                tmp.rename(dest)
                return {"image_id": image_id, "status": "ok",
                        "bytes": dest.stat().st_size, "error": "",
                        "url": url, "path": str(dest)}
            elif r.status_code in RETRY_STATUSES:
                last = f"http_{r.status_code}"
                time.sleep(2 ** attempt + random.random())
            else:
                last = f"http_{r.status_code}"
                break
        except requests.RequestException as e:
            last = str(e)[:120]
            time.sleep(2 ** attempt + random.random())
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
    return {"image_id": image_id, "status": "error", "bytes": 0,
            "error": last, "url": url}


def _append(path, row):
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    here = Path(__file__).parent.parent
    root = here.parent.parent.parent

    ap = argparse.ArgumentParser()
    ap.add_argument("--hc_labeled", default=str(
        root / "src/dataset_collection/00_unified_data_processing"
             / "04_llm_filter/outputs/hc_labeled.jsonl"))
    ap.add_argument("--oi_csv", default=str(
        here / "data/train-images-boxable-with-rotation.csv"))
    ap.add_argument("--images_dir", default=str(here / "outputs/source_images"))
    ap.add_argument("--manifest", default=str(here / "outputs/manifests/src_backfill_manifest.jsonl"))
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--timeout", type=int, default=TIMEOUT)
    ap.add_argument("--dry_run", action="store_true")
    args = ap.parse_args()

    images_dir = Path(args.images_dir)
    images_dir.mkdir(parents=True, exist_ok=True)

    id2url = load_needed_image_ids(args.hc_labeled, args.oi_csv)
    need = set(id2url)

    log.info("扫描已下载的 image_id (靠 manifest，因为文件名 ≠ ImageID)：")
    have = load_existing_image_ids(images_dir, [
        here / "outputs/manifests/src_manifest.jsonl",
        Path(args.manifest),
    ])
    missing = sorted(need - have)

    log.info(f"需要 {len(need):,} 张，已有 {len(need & have):,} "
             f"({len(need & have)/max(len(need),1)*100:.1f}%)，缺 {len(missing):,} 张")
    if args.dry_run:
        log.info("dry-run，不下载。")
        return
    if not missing:
        log.info("无缺口，无需下载。")
        return

    manifest = Path(args.manifest)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    ok = err = skip = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        futs = [ex.submit(download_one, i, images_dir, args.timeout) for i in missing]
        with tqdm(total=len(missing), unit="img", dynamic_ncols=True) as bar:
            for fut in as_completed(futs):
                row = fut.result()
                _append(manifest, row)
                if row["status"] == "ok":
                    ok += 1
                elif row["status"] == "skip":
                    skip += 1
                else:
                    err += 1
                bar.set_postfix(ok=ok, err=err, skip=skip)
                bar.update(1)

    log.info(f"Done. ok={ok} skip={skip} err={err} wall={(time.time()-t0)/60:.1f}min")
    if err:
        log.warning(f"{err} 张失败，详见 {manifest}")


if __name__ == "__main__":
    main()
