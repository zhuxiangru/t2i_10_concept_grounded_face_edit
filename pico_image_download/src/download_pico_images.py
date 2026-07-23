# encoding=utf-8
"""Download src images for pico/* records from Flickr URLs.

Input
-----
A jsonl that contains records with at least:
    uid                 (str)
    source_subset       ("pico/sft" | "pico/preference" | "pico/multi-turn")
    src_image_ref       (str, Flickr URL)
Common inputs:
    filter_user_text_experiments/data/hc_keep.jsonl
    filter_user_text_experiments/data/hc_mini_labeled.jsonl  (only is_human_centric=true)
or any sampled file derived from them.

Output
------
images/<uid>.<ext>          downloaded src image
manifest.jsonl              one row per downloaded image (uid, path, url, status, bytes, http_code)
errors.jsonl                rows that failed after retry (uid, url, status, last_error)

Design
------
- Fully resumable: skip uids whose image already exists on disk.
- Concurrent (default 16 threads).
- Retries with exponential backoff for transient errors (timeout / 5xx).
- Stops only on Ctrl+C; partial progress is always durable on disk.
- Streaming write, atomic rename per file (.tmp -> final).

Usage
-----
    python -m src.download_pico_images \
        --input  ../filter_user_text_experiments/data/hc_keep.jsonl \
        --output_dir outputs/run01 \
        --concurrency 16 \
        --max_records 0   (0 = no limit)

    # Or sample only LLM-passed pico records:
    python -m src.download_pico_images \
        --input  ../filter_user_text_experiments/data/hc_mini_labeled.jsonl \
        --output_dir outputs/llm_pico \
        --filter_llm_hc true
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
from urllib.parse import urlparse

import requests
from tqdm import tqdm


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

PICO_SUBSETS = {"pico/sft", "pico/preference", "pico/multi-turn"}
DEFAULT_TIMEOUT = 30  # seconds
RETRY_STATUSES = {408, 425, 500, 502, 503, 504}
RATE_LIMIT_STATUSES = {429}    # treated separately: long backoff
USER_AGENT = "ogef-data-collector/0.1 (research; contact via repo)"

_lock = threading.Lock()


def ext_from_url(url):
    p = urlparse(url).path.lower()
    for e in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        if p.endswith(e):
            return e if e != ".jpeg" else ".jpg"
    return ".jpg"


def is_pico(rec):
    return rec.get("source_subset", "") in PICO_SUBSETS


def is_llm_hc(rec):
    h = rec.get("hc_llm") or {}
    return bool(h.get("is_human_centric")) and "_error" not in h


def is_rule_keep(rec):
    return "hc_pre_category" in rec


def load_records(input_path, filter_llm_hc, filter_rule_keep, max_records,
                 unified_path=None):
    """Iterate over records, applying optional filters.

    filter_llm_hc      keep only LLM-passed (hc_llm.is_human_centric=True)
    filter_rule_keep   keep only rule-keep (has hc_pre_category)
    Both off  -> emit every record that has src_image_ref + is pico
    Both on   -> union of LLM-pass OR rule-keep

    If a record's src_image_ref is missing (common in hc_mini_labeled.jsonl,
    which strips it during LLM labeling) and `unified_path` is given, we
    reattach src_image_ref by looking the uid up in the unified file.
    """
    # Pass 1: read input, collect eligible records (may have empty url).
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

    # Pass 2: backfill src_image_ref from unified for records missing it.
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

    # Final yield: emit only records with a valid http URL.
    n_out = 0
    n_no_url = 0
    for r in eligible:
        url = r.get("src_image_ref") or ""
        if not url.startswith("http"):
            n_no_url += 1
            continue
        n_out += 1
        yield r
    log.info(f"loaded {n_out} eligible records from {n_in} input lines "
             f"({input_path})  [skipped {n_no_url} with no resolvable URL]")


def load_done_uids(images_dir):
    """Set of uids already on disk. Recognised by filename stem."""
    done = set()
    if not images_dir.exists():
        return done
    for p in images_dir.iterdir():
        if p.is_file() and not p.name.startswith(".") and not p.name.endswith(".tmp"):
            done.add(p.stem)
    return done


PERMANENT_HTTP_CODES = (404, 410)


def load_dead_uids(errors_path):
    """Set of uids whose URL is permanently dead (HTTP 404 / 410).

    These are Flickr photos the owner deleted; retrying wastes a request.
    Read from errors.jsonl so we skip them on subsequent runs.
    """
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
                uid = r.get("uid")
                if uid:
                    dead.add(uid)
    return dead


def download_one(url, dst_path, timeout, max_retries):
    """Download url -> dst_path with retries. Returns (status, http_code, bytes, err).

    Backoff strategy:
      * RETRY_STATUSES (408/5xx) and network errors: 2**attempt + jitter
      * RATE_LIMIT_STATUSES (429): respect Retry-After header if present,
        else 30s + 30*attempt (caps at ~2 min). 429 burns one retry slot
        like any other.
    """
    last_err = ""
    for attempt in range(max_retries + 1):
        try:
            with requests.get(
                url,
                stream=True,
                timeout=timeout,
                headers={"User-Agent": USER_AGENT},
                allow_redirects=True,
            ) as r:
                if r.status_code in RATE_LIMIT_STATUSES:
                    last_err = f"HTTP {r.status_code}"
                    if attempt < max_retries:
                        # Respect Retry-After if Flickr sets it; else slow backoff.
                        ra = r.headers.get("Retry-After")
                        try:
                            sleep_s = max(int(ra), 30) if ra else 30 + 30 * attempt
                        except ValueError:
                            sleep_s = 30 + 30 * attempt
                        sleep_s = min(sleep_s, 120) + random.random()
                        time.sleep(sleep_s)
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
                os.replace(tmp, dst_path)
                return ("ok", r.status_code, bytes_written, "")
        except (requests.Timeout, requests.RequestException, OSError) as e:
            last_err = f"{type(e).__name__}: {e}"
            if attempt < max_retries:
                sleep_s = (2 ** attempt) + random.random()
                time.sleep(sleep_s)
                continue
            return ("error", -1, 0, last_err)
    return ("error", -1, 0, last_err or "unknown")


def append_jsonl(path, obj):
    """Append a single JSON line to path under a global lock."""
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True,
                    help="jsonl with pico records (uid + src_image_ref)")
    ap.add_argument("--output_dir", default="outputs/run01",
                    help="dir for images/, manifest.jsonl, errors.jsonl")
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--max_retries", type=int, default=3)
    ap.add_argument("--max_records", type=int, default=0,
                    help="stop after N records (0 = no limit)")
    ap.add_argument("--filter_llm_hc", action="store_true",
                    help="only LLM-passed records (hc_llm.is_human_centric=true)")
    ap.add_argument("--filter_rule_keep", action="store_true",
                    help="only rule-keep records (has hc_pre_category)")
    ap.add_argument("--unified", default="",
                    help="unified_instructions.jsonl path; used to backfill "
                         "src_image_ref when input records (e.g., from "
                         "hc_mini_labeled.jsonl) lack it.")
    ap.add_argument("--retry_dead", action="store_true",
                    help="re-attempt URLs that returned permanent 404/410 in "
                         "prior runs (default: skip them via errors.jsonl).")
    args = ap.parse_args()

    out_root = Path(args.output_dir)
    images_dir = out_root / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_root / "manifest.jsonl"
    errors_path = out_root / "errors.jsonl"

    # Resume support: read which uids are already on disk
    done_uids = load_done_uids(images_dir)
    log.info(f"already on disk: {len(done_uids)} images in {images_dir}")

    # Persistent dead-link blacklist: HTTP 404/410 from prior runs.
    # Skipped unless --retry_dead is set.
    dead_uids = set() if args.retry_dead else load_dead_uids(errors_path)
    if dead_uids:
        log.info(f"dead links to skip (404/410 from prior runs): {len(dead_uids)}")

    skip_uids = done_uids | dead_uids

    # Load eligible records (will deduplicate by uid)
    pending = []
    seen_uids = set()
    for rec in load_records(
        args.input, args.filter_llm_hc, args.filter_rule_keep, args.max_records,
        unified_path=(args.unified or None),
    ):
        uid = rec.get("uid")
        if not uid or uid in seen_uids:
            continue
        seen_uids.add(uid)
        if uid in skip_uids:
            continue
        pending.append(rec)

    log.info(f"to download: {len(pending)} "
             f"(skip on-disk={len(done_uids)}, skip dead-link={len(dead_uids)})")
    if not pending:
        log.info("nothing to do.")
        return

    counts = {"ok": 0, "error": 0, "http_error": 0, "empty_body": 0}

    def _task(rec):
        uid = rec["uid"]
        url = rec["src_image_ref"]
        dst = images_dir / f"{uid}{ext_from_url(url)}"
        status, http_code, n_bytes, err = download_one(
            url, dst, args.timeout, args.max_retries,
        )
        return uid, url, str(dst), status, http_code, n_bytes, err

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(_task, r) for r in pending]
        with tqdm(
            total=len(pending), desc="download", unit="img",
            dynamic_ncols=True, smoothing=0.05,
        ) as bar:
            for fut in as_completed(futures):
                uid, url, path, status, http_code, n_bytes, err = fut.result()
                counts[status] = counts.get(status, 0) + 1
                row = {
                    "uid": uid, "url": url, "path": path,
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
                       + counts.get("empty_body", 0),
                )

    log.info("=" * 60)
    log.info(f"done. ok={counts.get('ok', 0)}  "
             f"http_error={counts.get('http_error', 0)}  "
             f"empty={counts.get('empty_body', 0)}  "
             f"error={counts.get('error', 0)}")
    log.info(f"images dir: {images_dir}")
    log.info(f"manifest:   {manifest_path}")
    log.info(f"errors:     {errors_path}")


if __name__ == "__main__":
    main()
