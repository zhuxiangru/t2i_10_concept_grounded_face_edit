"""Generate target images via GPT-Image edit API.

Workflow:
  Read input jsonl with (uid, src_path, instruction)
  For each record:
    Open src_path, base64-encode
    Call POST /v1/images/edits with model=gpt-image-2, prompt=instruction
    Save returned image bytes to outputs/<uid>.png
    Append to manifest.jsonl

Resume:
  Re-running skips uids whose <uid>.png already exists.

Concurrency:
  ThreadPoolExecutor; conservative 3-5 by default to avoid rate limits.

Backend:
  vectorengine.ai (OpenAI-compatible). Override via --base_url.
"""

import argparse
import base64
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

# Optional: read defaults from config.py if present (DEFAULT_BASE_URL, MODEL,
# API_KEY). CLI args / env vars override.
try:
    from . import config as _cfg  # type: ignore
except ImportError:
    try:
        import config as _cfg  # type: ignore
    except ImportError:
        _cfg = None


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

DEFAULT_BASE_URL = getattr(_cfg, "BASE_URL", "https://www.nbwcode.top/v1") if _cfg else "https://www.nbwcode.top/v1"
DEFAULT_MODEL = getattr(_cfg, "MODEL", "gpt-image-2") if _cfg else "gpt-image-2"
DEFAULT_API_KEY = getattr(_cfg, "API_KEY", None) if _cfg else None
DEFAULT_TIMEOUT = 180  # seconds (image gen can be slow)
DEFAULT_CONCURRENCY = 3

RETRY_STATUSES = {408, 425, 500, 502, 503, 504}
RATE_LIMIT_STATUSES = {429}

_lock = threading.Lock()


def append_jsonl(path, obj):
    """Thread-safe append."""
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def load_records(input_path):
    """Yield (uid, src_path, instruction). Required fields: uid, src_path,
    instruction. Optional: source_subset, _operation_type, _category."""
    n = 0
    with open(input_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                log.warning(f"skipping malformed line {n+1}")
                continue
            if not all(k in rec for k in ("uid", "src_path", "instruction")):
                log.warning(f"skipping line {n+1}: missing required fields")
                continue
            n += 1
            yield rec
    log.info(f"loaded {n} records from {input_path}")


def find_done_uids(output_dir):
    """Set of uids already generated (have <uid>.png on disk)."""
    done = set()
    if not output_dir.exists():
        return done
    for p in output_dir.iterdir():
        if p.is_file() and p.suffix == ".png" and not p.name.startswith("."):
            done.add(p.stem)
    return done


def generate_one(rec, output_dir, base_url, api_key, model,
                 size, timeout, max_retries):
    """Generate one image. Returns dict with status info."""
    uid = rec["uid"]
    src_path = Path(rec["src_path"])
    instruction = rec["instruction"]

    if not src_path.exists():
        return {
            "uid": uid, "status": "error",
            "error": f"src not found: {src_path}",
        }

    # Encode src image as base64 (for OpenAI-compat /images/edits, multipart)
    with open(src_path, "rb") as f:
        src_bytes = f.read()

    # OpenAI /images/edits is multipart/form-data
    url = f"{base_url.rstrip('/')}/images/edits"
    headers = {"Authorization": f"Bearer {api_key}"}

    files = {
        "image": (src_path.name, src_bytes, "image/jpeg"),
    }
    data = {
        "model": model,
        "prompt": instruction,
        "n": "1",
        "size": size,
    }

    last_err = ""
    t0 = time.time()
    for attempt in range(max_retries + 1):
        try:
            resp = requests.post(url, headers=headers, files=files, data=data,
                                 timeout=timeout)

            if resp.status_code in RATE_LIMIT_STATUSES:
                last_err = f"HTTP 429"
                if attempt < max_retries:
                    sleep_s = 30 + 30 * attempt + random.random()
                    time.sleep(min(sleep_s, 120))
                    continue
                return {"uid": uid, "status": "rate_limit",
                        "error": last_err}

            if resp.status_code in RETRY_STATUSES:
                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if attempt < max_retries:
                    time.sleep(2 ** attempt + random.random())
                    continue
                return {"uid": uid, "status": "http_error",
                        "http_code": resp.status_code, "error": last_err}

            if resp.status_code != 200:
                # Permanent error (e.g. 400 content_policy_violation)
                return {"uid": uid, "status": "http_error",
                        "http_code": resp.status_code,
                        "error": f"HTTP {resp.status_code}: {resp.text[:500]}"}

            # OpenAI returns: {"data": [{"b64_json": "..." or "url": "..."}]}
            payload = resp.json()
            data_list = payload.get("data", [])
            if not data_list:
                return {"uid": uid, "status": "error",
                        "error": "empty data in response"}

            entry = data_list[0]
            if "b64_json" in entry:
                img_bytes = base64.b64decode(entry["b64_json"])
            elif "url" in entry:
                img_resp = requests.get(entry["url"], timeout=timeout)
                if img_resp.status_code != 200:
                    return {"uid": uid, "status": "error",
                            "error": f"failed to fetch url: HTTP {img_resp.status_code}"}
                img_bytes = img_resp.content
            else:
                return {"uid": uid, "status": "error",
                        "error": f"no b64_json or url in response: {entry}"}

            # Atomic write
            out_path = output_dir / f"{uid}.png"
            tmp = out_path.with_suffix(out_path.suffix + ".tmp")
            with open(tmp, "wb") as f:
                f.write(img_bytes)
            os.replace(tmp, out_path)

            elapsed = time.time() - t0
            return {
                "uid": uid, "status": "ok",
                "path": str(out_path), "bytes": len(img_bytes),
                "latency_s": round(elapsed, 2),
            }

        except (requests.Timeout, requests.RequestException) as e:
            last_err = f"{type(e).__name__}: {e}"
            if attempt < max_retries:
                time.sleep(2 ** attempt + random.random())
                continue
            return {"uid": uid, "status": "error", "error": last_err}

    return {"uid": uid, "status": "error", "error": last_err or "unknown"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True,
                    help="jsonl with records: uid, src_path, instruction")
    ap.add_argument("--output_dir", required=True,
                    help="dir to save <uid>.png files")
    ap.add_argument("--base_url", default=DEFAULT_BASE_URL,
                    help=f"OpenAI-compat API base URL (default: {DEFAULT_BASE_URL})")
    ap.add_argument("--api_key",
                    default=os.environ.get("OPENAI_API_KEY", DEFAULT_API_KEY),
                    help="API key (default: env OPENAI_API_KEY, or config.py)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--size", default="auto",
                    help="output image size: auto (matches src aspect, default), "
                         "1024x1024, 1024x1536, 1536x1024")
    ap.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--max_retries", type=int, default=3)
    ap.add_argument("--start_idx", type=int, default=0,
                    help="0-based inclusive start row index in the input jsonl")
    ap.add_argument("--end_idx", type=int, default=0,
                    help="exclusive end row index (0 = no limit)")
    args = ap.parse_args()

    if not args.api_key:
        log.error("API key not provided. Pass --api_key or set OPENAI_API_KEY")
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"
    errors_path = output_dir / "errors.jsonl"

    log.info("=" * 60)
    log.info(f"input:        {args.input}")
    log.info(f"output dir:   {output_dir}")
    log.info(f"base_url:     {args.base_url}")
    log.info(f"model:        {args.model}")
    log.info(f"size:         {args.size}")
    log.info(f"concurrency:  {args.concurrency}")
    log.info(f"start_idx:    {args.start_idx}")
    log.info(f"end_idx:      {args.end_idx} (0 = no limit)")
    log.info("=" * 60)

    done_uids = find_done_uids(output_dir)
    log.info(f"already on disk: {len(done_uids)} images")

    pending = []
    seen = set()
    for idx, rec in enumerate(load_records(args.input)):
        if idx < args.start_idx:
            continue
        if args.end_idx > 0 and idx >= args.end_idx:
            break
        uid = rec.get("uid")
        if not uid or uid in seen:
            continue
        seen.add(uid)
        if uid in done_uids:
            continue
        pending.append(rec)

    log.info(f"to generate: {len(pending)} (skipped {len(done_uids)} already done)")
    if not pending:
        log.info("nothing to do.")
        return 0

    counts = {"ok": 0, "error": 0, "http_error": 0, "rate_limit": 0}
    total_bytes = 0

    def _task(rec):
        return generate_one(rec, output_dir, args.base_url, args.api_key,
                            args.model, args.size, args.timeout,
                            args.max_retries)

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(_task, r) for r in pending]
        with tqdm(total=len(pending), desc="generate", unit="img",
                  dynamic_ncols=True, smoothing=0.05) as bar:
            for fut in as_completed(futures):
                result = fut.result()
                status = result.get("status", "error")
                counts[status] = counts.get(status, 0) + 1
                if status == "ok":
                    total_bytes += result.get("bytes", 0)
                append_jsonl(manifest_path, result)
                if status != "ok":
                    append_jsonl(errors_path, result)
                bar.update(1)
                bar.set_postfix(
                    ok=counts.get("ok", 0),
                    err=counts.get("error", 0)
                       + counts.get("http_error", 0)
                       + counts.get("rate_limit", 0),
                )

    log.info("=" * 60)
    log.info(f"DONE")
    log.info(f"  ok:           {counts.get('ok', 0):,}")
    log.info(f"  http_error:   {counts.get('http_error', 0):,}")
    log.info(f"  rate_limit:   {counts.get('rate_limit', 0):,}")
    log.info(f"  error:        {counts.get('error', 0):,}")
    log.info(f"  total bytes:  {total_bytes / 1e6:.1f} MB")
    log.info(f"  manifest:     {manifest_path}")
    if counts.get('error', 0) + counts.get('http_error', 0) + counts.get('rate_limit', 0) > 0:
        log.info(f"  errors:       {errors_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
