# encoding=utf-8
"""Download source images (and optionally original-target images) for a
sampled JSONL file.

Input: data/smoke_200.jsonl (or any JSONL with `uid`, `src_image_ref`,
       `tgt_image_ref`, `source_subset`)
Output: data/images/<uid>/src.<ext>  and optionally tgt.<ext>
        data/images/manifest.tsv     uid → local paths

Only handles records with absolute http(s) URLs.
Concurrent downloads via ThreadPoolExecutor. Skips already-downloaded files
(resumable). Logs failures to data/images/failures.tsv.

Usage:
    python -m src.io.download_src_images \
        --input data/smoke_200.jsonl \
        --out_dir data/images \
        --concurrency 8 \
        --want_tgt 0    # 1 to also download the original tgt image
"""

import argparse
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

_write_lock = threading.Lock()

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

PICO_CDN = "https://ml-site.cdn-apple.com/datasets/pico-banana-300k/nb"


def _ext_from_url(url):
    path = url.split("?")[0].split("#")[0]
    last = path.rsplit(".", 1)[-1].lower()
    if last in ("jpg", "jpeg", "png", "webp", "gif", "bmp"):
        return last
    return "jpg"


def _resolve_tgt_url(rec):
    """Returns absolute URL for tgt_image if reachable, else None."""
    tgt = rec.get("tgt_image_ref")
    if not tgt:
        return None
    if tgt.startswith("http"):
        return tgt
    sub = rec.get("source_subset", "")
    if sub.startswith("pico/") and tgt.startswith("images/"):
        return f"{PICO_CDN}/{tgt}"
    return None


def download_one(url, dest, headers, timeout=30):
    if dest.exists() and dest.stat().st_size > 0:
        return True, "skip_existing"
    try:
        r = requests.get(url, headers=headers, timeout=timeout, stream=True)
        if r.status_code != 200:
            return False, f"http_{r.status_code}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        if dest.stat().st_size == 0:
            dest.unlink()
            return False, "empty_response"
        return True, "ok"
    except Exception as e:
        return False, f"{type(e).__name__}:{e}"


def worker(rec, out_dir, want_tgt):
    headers = {"User-Agent": USER_AGENT}
    rows = []
    uid = rec["uid"]
    dest_dir = Path(out_dir) / uid

    # src
    src_url = rec.get("src_image_ref")
    src_path = None
    src_status = "no_url"
    if src_url and src_url.startswith("http"):
        ext = _ext_from_url(src_url)
        src_path = dest_dir / f"src.{ext}"
        ok, msg = download_one(src_url, src_path, headers)
        src_status = msg if ok else f"FAIL:{msg}"
        if not ok:
            src_path = None

    # tgt
    tgt_path = None
    tgt_status = "skip"
    if want_tgt:
        tgt_url = _resolve_tgt_url(rec)
        if tgt_url:
            ext = _ext_from_url(tgt_url)
            tgt_path = dest_dir / f"tgt.{ext}"
            ok, msg = download_one(tgt_url, tgt_path, headers)
            tgt_status = msg if ok else f"FAIL:{msg}"
            if not ok:
                tgt_path = None
        else:
            tgt_status = "no_url"

    return {
        "uid": uid,
        "src_url": src_url,
        "src_path": str(src_path) if src_path else "",
        "src_status": src_status,
        "tgt_url": _resolve_tgt_url(rec),
        "tgt_path": str(tgt_path) if tgt_path else "",
        "tgt_status": tgt_status,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input",      default="data/smoke_200.jsonl")
    ap.add_argument("--out_dir",    default="data/images")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--want_tgt",   type=int, default=0,
                    help="1 to also download the original target image")
    args = ap.parse_args()

    Path(args.out_dir).mkdir(parents=True, exist_ok=True)

    recs = []
    with open(args.input, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            recs.append(json.loads(line))

    log.info(f"records to process: {len(recs)}")
    log.info(f"out_dir: {args.out_dir}")
    log.info(f"concurrency: {args.concurrency}, want_tgt: {args.want_tgt}")

    manifest_path = Path(args.out_dir) / "manifest.tsv"
    fail_path = Path(args.out_dir) / "failures.tsv"

    fm = open(manifest_path, "w", encoding="utf-8")
    ff = open(fail_path, "w", encoding="utf-8")
    fm.write("uid\tsrc_url\tsrc_path\tsrc_status\ttgt_url\ttgt_path\ttgt_status\n")
    ff.write("uid\twhich\turl\tstatus\n")

    t0 = time.time()
    ok = err = 0
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {
            pool.submit(worker, r, args.out_dir, args.want_tgt): r
            for r in recs
        }
        for fut in as_completed(futures):
            try:
                result = fut.result()
            except Exception as e:
                log.error(f"worker raised: {e}")
                err += 1
                continue
            with _write_lock:
                fm.write(
                    f"{result['uid']}\t{result['src_url'] or ''}\t"
                    f"{result['src_path']}\t{result['src_status']}\t"
                    f"{result['tgt_url'] or ''}\t{result['tgt_path']}\t"
                    f"{result['tgt_status']}\n"
                )
                fm.flush()
                if result["src_status"].startswith("FAIL"):
                    err += 1
                    ff.write(f"{result['uid']}\tsrc\t{result['src_url'] or ''}\t{result['src_status']}\n")
                else:
                    ok += 1
                if args.want_tgt and result["tgt_status"].startswith("FAIL"):
                    ff.write(f"{result['uid']}\ttgt\t{result['tgt_url'] or ''}\t{result['tgt_status']}\n")
                ff.flush()
            done = ok + err
            if done % 20 == 0 or done == len(recs):
                el = time.time() - t0
                log.info(f"progress: ok={ok} err={err} / {len(recs)}, {el:.0f}s")

    fm.close()
    ff.close()
    el = time.time() - t0
    log.info(f"\ndone. ok={ok} err={err} elapsed={el:.0f}s")
    log.info(f"manifest: {manifest_path}")
    log.info(f"failures: {fail_path}")


if __name__ == "__main__":
    main()
