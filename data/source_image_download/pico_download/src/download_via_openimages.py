# encoding=utf-8
"""Download src images via Open Images S3 (bypasses Flickr rate limits).

Why this exists
---------------
Apple's pico-banana-400k officially recommends going through Open Images when
you hit Flickr rate limits. The original Flickr URLs (e.g.
`https://farmX.staticflickr.com/.../<flickrID>_o.jpg`) are also indexed by
Google's Open Images V4 dataset, which provides a stable AWS S3 mirror
(no rate limits, no DMCA takedowns, no 429s).

The trick: each Flickr URL maps to one Open Images `ImageID` via a simple
CSV lookup (`OriginalURL` column → `ImageID` column). Then the image lives at
   https://s3.amazonaws.com/open-images-dataset/train/<ImageID>.jpg

Usage
-----
    python -m src.download_via_openimages \\
        --input      .../04_filter_instruction_llm/outputs/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --csv        data/train-images-boxable-with-rotation.csv \\
        --output_dir outputs \\
        --images_dir outputs/source_images \\
        --manifest   outputs/manifests/src_manifest.jsonl \\
        --errors     outputs/manifests/src_errors.jsonl \\
        --filter_llm_hc \\
        --concurrency 16

一般直接用 wrapper：bash scripts/run_download_src.sh all

The CSV must be downloaded first (one-time, ~600 MB):
    cd pico_download
    mkdir -p data
    wget -O data/train-images-boxable-with-rotation.csv \\
        https://storage.googleapis.com/openimages/2018_04/train/train-images-boxable-with-rotation.csv
"""

import argparse
import csv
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

PICO_SUBSETS = {"pico/sft", "pico/preference", "pico/multi-turn"}
DEFAULT_TIMEOUT = 30
RETRY_STATUSES = {408, 425, 500, 502, 503, 504}
RATE_LIMIT_STATUSES = {429}
USER_AGENT = "ogef-data-collector/0.1 (research; via openimages-s3)"
OI_BASE = "https://s3.amazonaws.com/open-images-dataset/train/"

_lock = threading.Lock()


def is_pico(rec):
    return rec.get("source_subset", "") in PICO_SUBSETS


def is_llm_hc(rec):
    h = rec.get("label") or {}
    return bool(h.get("is_human_centric")) and "_error" not in h


def is_rule_keep(rec):
    return "hc_pre_category" in rec


def append_jsonl(path, obj):
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def load_url_to_id(csv_path):
    """Build {OriginalURL: ImageID} from Open Images metadata CSV.

    The CSV has 1.74M rows; full read takes ~30-60s but is one-time per run.
    """
    log.info(f"loading URL -> ImageID mapping from {csv_path} ...")
    url_to_id = {}
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            url = (row.get("OriginalURL") or "").strip()
            img_id = (row.get("ImageID") or "").strip()
            if url and img_id:
                url_to_id[url] = img_id
    log.info(f"  loaded {len(url_to_id):,} URL -> ImageID entries")
    return url_to_id


def load_records(input_path, filter_llm_hc, filter_rule_keep, max_records,
                 unified_path=None):
    """Same logic as the Flickr downloader: backfill src_image_ref from
    unified_instructions if the input file (e.g. hc_mini_labeled.jsonl) has
    stripped it."""
    eligible = []
    n_in = 0
    with open(input_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            n_in += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not is_pico(rec):
                continue
            keep = True
            if filter_llm_hc or filter_rule_keep:
                keep = False
                if filter_llm_hc and is_llm_hc(rec):
                    keep = True
                if filter_rule_keep and is_rule_keep(rec):
                    keep = True
            if not keep:
                continue
            eligible.append(rec)
            if max_records and len(eligible) >= max_records:
                break

    need_url = {r["uid"] for r in eligible
                if not (r.get("src_image_ref") or "").startswith("http")}
    if need_url:
        if not unified_path:
            log.warning(
                f"{len(need_url)} records have no src_image_ref and "
                f"--unified was not provided; they will be skipped"
            )
        else:
            log.info(f"backfilling src_image_ref for {len(need_url)} records "
                     f"from {unified_path} ...")
            url_by_uid = {}
            with open(unified_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        u = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    uid = u.get("uid")
                    if uid in need_url:
                        url_by_uid[uid] = u.get("src_image_ref")
                        if len(url_by_uid) == len(need_url):
                            break
            log.info(f"  backfilled: {len(url_by_uid)}/{len(need_url)}")
            for r in eligible:
                if not (r.get("src_image_ref") or "").startswith("http"):
                    r["src_image_ref"] = url_by_uid.get(r["uid"])

    out = []
    n_no_url = 0
    for r in eligible:
        url = r.get("src_image_ref") or ""
        if url.startswith("http"):
            out.append(r)
        else:
            n_no_url += 1
    log.info(f"loaded {len(out)} eligible records from {n_in} input lines "
             f"({input_path})  [skipped {n_no_url} with no resolvable URL]")
    return out


def load_done_image_ids(images_dir):
    """磁盘上已有的 ImageID 集合。

    文件名就是 <ImageID>.jpg —— 图片的自然主键是 ImageID 而非 uid，
    一张源图常被 8-9 条指令引用，按 uid 命名会存成 8-9 份。
    """
    done = set()
    if not images_dir.exists():
        return done
    for p in images_dir.iterdir():
        if p.is_file() and not p.name.startswith(".") and not p.name.endswith(".tmp"):
            done.add(p.stem)
    return done


PERMANENT_HTTP_CODES = (404, 410)


def load_dead_image_ids(errors_path):
    dead = set()
    if not errors_path.exists():
        return dead
    with open(errors_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("http_code") in PERMANENT_HTTP_CODES:
                image_id = r.get("image_id")
                if image_id:
                    dead.add(image_id)
    return dead


def download_one(url, dst_path, timeout, max_retries):
    """Same retry logic as the Flickr downloader, but talking to S3.

    S3 should rarely throw 429 — it's effectively unlimited for anonymous
    GETs on the open-images-dataset bucket — but we keep the long-backoff
    handling for safety.
    """
    last_err = ""
    for attempt in range(max_retries + 1):
        try:
            with requests.get(
                url, stream=True, timeout=timeout,
                headers={"User-Agent": USER_AGENT},
                allow_redirects=True,
            ) as r:
                if r.status_code in RATE_LIMIT_STATUSES:
                    last_err = f"HTTP {r.status_code}"
                    if attempt < max_retries:
                        ra = r.headers.get("Retry-After")
                        try:
                            sleep_s = max(int(ra), 30) if ra else 30 + 30 * attempt
                        except ValueError:
                            sleep_s = 30 + 30 * attempt
                        time.sleep(min(sleep_s, 120) + random.random())
                        continue
                    return ("http_error", r.status_code, 0, f"HTTP {r.status_code}")
                if r.status_code in RETRY_STATUSES:
                    last_err = f"HTTP {r.status_code}"
                    raise requests.RequestException(last_err)
                if r.status_code != 200:
                    return ("http_error", r.status_code, 0, f"HTTP {r.status_code}")
                tmp = dst_path.with_suffix(dst_path.suffix + ".tmp")
                bytes_written = 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=64 * 1024):
                        if chunk:
                            f.write(chunk)
                            bytes_written += len(chunk)
                if bytes_written == 0:
                    tmp.unlink(missing_ok=True)
                    return ("empty_body", r.status_code, 0, "empty body")
                # 短读检测：连接被提前关闭时 iter_content 会正常结束、不抛异常，
                # 残缺文件会被当成功落盘。大图（数 MB）在慢连接上尤其容易中招。
                expected = r.headers.get("Content-Length")
                if expected is not None:
                    try:
                        expected = int(expected)
                    except ValueError:
                        expected = None
                if expected is not None and bytes_written != expected:
                    tmp.unlink(missing_ok=True)
                    last_err = (f"short read: got {bytes_written} of "
                                f"{expected} bytes")
                    if attempt < max_retries:
                        time.sleep((2 ** attempt) + random.random())
                        continue
                    return ("truncated", r.status_code, bytes_written, last_err)
                os.replace(tmp, dst_path)
                return ("ok", r.status_code, bytes_written, "")
        except (requests.Timeout, requests.RequestException, OSError) as e:
            last_err = f"{type(e).__name__}: {e}"
            if attempt < max_retries:
                time.sleep((2 ** attempt) + random.random())
                continue
            return ("error", -1, 0, last_err)
    return ("error", -1, 0, last_err or "unknown")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True,
                    help="jsonl with pico records (uid + src_image_ref or backfillable)")
    ap.add_argument("--output_dir", required=True)
    ap.add_argument("--images_dir", default="",
                    help="图片目录，默认 <output_dir>/images")
    ap.add_argument("--manifest", default="",
                    help="manifest jsonl，默认 <output_dir>/manifest.jsonl")
    ap.add_argument("--errors", default="",
                    help="errors jsonl，默认 <output_dir>/errors.jsonl")
    ap.add_argument("--csv", required=True,
                    help="train-images-boxable-with-rotation.csv (Open Images metadata)")
    ap.add_argument("--unified", default="",
                    help="unified_instructions.jsonl, used to backfill src_image_ref")
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--max_retries", type=int, default=3)
    ap.add_argument("--max_records", type=int, default=0)
    ap.add_argument("--filter_llm_hc", action="store_true")
    ap.add_argument("--filter_rule_keep", action="store_true")
    ap.add_argument("--retry_dead", action="store_true",
                    help="re-attempt URLs that returned permanent 404/410")
    args = ap.parse_args()

    out_root = Path(args.output_dir)
    images_dir = Path(args.images_dir) if args.images_dir else out_root / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(args.manifest) if args.manifest else out_root / "manifest.jsonl"
    errors_path = Path(args.errors) if args.errors else out_root / "errors.jsonl"
    unmapped_path = errors_path.parent / "unmapped_urls.jsonl"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    errors_path.parent.mkdir(parents=True, exist_ok=True)

    # Load mapping (one-time per run, ~30-60s)
    url_to_id = load_url_to_id(args.csv)

    # Resume logic: 主键是 ImageID（文件名即 <ImageID>.jpg）
    done_ids = load_done_image_ids(images_dir)
    log.info(f"already on disk: {len(done_ids)} images in {images_dir}")
    dead_ids = set() if args.retry_dead else load_dead_image_ids(errors_path)
    if dead_ids:
        log.info(f"dead links to skip (404/410 from prior runs): {len(dead_ids)}")
    skip_ids = done_ids | dead_ids

    # Build records, dedupe by uid, attach Open Images URL
    records = load_records(
        args.input, args.filter_llm_hc, args.filter_rule_keep, args.max_records,
        unified_path=(args.unified or None),
    )

    pending = []
    n_unmapped = 0
    n_skipped = 0
    n_dup = 0
    seen_ids = set()
    for rec in records:
        uid = rec.get("uid")
        if not uid:
            continue
        flickr_url = rec.get("src_image_ref", "")
        image_id = url_to_id.get(flickr_url)
        if not image_id:
            n_unmapped += 1
            append_jsonl(unmapped_path, {
                "uid": uid, "flickr_url": flickr_url,
                "reason": "no Open Images mapping (URL not in CSV)",
            })
            continue
        # 一张源图常被多条指令引用，按 ImageID 去重，只下一次
        if image_id in seen_ids:
            n_dup += 1
            continue
        seen_ids.add(image_id)
        if image_id in skip_ids:
            n_skipped += 1
            continue
        oi_url = OI_BASE + image_id + ".jpg"
        rec["_oi_url"] = oi_url
        rec["_oi_image_id"] = image_id
        pending.append(rec)

    log.info(f"to download: {len(pending)} "
             f"(unique images={len(seen_ids)}, dup-refs collapsed={n_dup}, "
             f"already on disk={n_skipped}, dead-link={len(dead_ids)}, "
             f"unmapped={n_unmapped})")
    if n_unmapped:
        log.info(f"  unmapped URLs (not in Open Images metadata) -> {unmapped_path}")
    if not pending:
        log.info("nothing to do.")
        return

    counts = {"ok": 0, "error": 0, "http_error": 0, "empty_body": 0,
              "truncated": 0}

    def _task(rec):
        uid = rec["uid"]
        url = rec["_oi_url"]
        image_id = rec["_oi_image_id"]
        # 文件名用 ImageID —— 图片的自然主键，追溯直接对得上 manifest
        dst = images_dir / f"{image_id}.jpg"
        status, http_code, n_bytes, err = download_one(
            url, dst, args.timeout, args.max_retries,
        )
        return uid, url, str(dst), image_id, status, http_code, n_bytes, err

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(_task, r) for r in pending]
        with tqdm(total=len(pending), desc="oi-download", unit="img",
                  dynamic_ncols=True, smoothing=0.05) as bar:
            for fut in as_completed(futures):
                uid, url, path, oi_id, status, http_code, n_bytes, err = fut.result()
                counts[status] = counts.get(status, 0) + 1
                row = {
                    "uid": uid, "url": url, "image_id": oi_id, "path": path,
                    "status": status, "http_code": http_code,
                    "bytes": n_bytes, "error": err,
                }
                append_jsonl(manifest_path, row)
                if status != "ok":
                    append_jsonl(errors_path, row)
                bar.update(1)
                bar.set_postfix(
                    ok=counts.get("ok", 0),
                    err=counts.get("error", 0) + counts.get("http_error", 0)
                       + counts.get("empty_body", 0) + counts.get("truncated", 0),
                )

    log.info("=" * 60)
    log.info(f"done. ok={counts.get('ok', 0)}  "
             f"http_error={counts.get('http_error', 0)}  "
             f"empty={counts.get('empty_body', 0)}  "
             f"truncated={counts.get('truncated', 0)}  "
             f"error={counts.get('error', 0)}")
    log.info(f"images dir: {images_dir}")
    log.info(f"manifest:   {manifest_path}")
    log.info(f"errors:     {errors_path}")
    if (out_root / "unmapped_urls.jsonl").exists():
        log.info(f"unmapped:   {unmapped_path}")


if __name__ == "__main__":
    main()
