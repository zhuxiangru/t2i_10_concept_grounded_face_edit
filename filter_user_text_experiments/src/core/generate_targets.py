# encoding=utf-8
"""Batch-generate target images via GPT-Image edit API.

Inputs:
  - data/smoke_200.jsonl                — sampled records (uid, instruction)
  - data/images/manifest.tsv            — local src image paths (from
                                          download_src_images.py)
Outputs:
  - data/images_gen/<uid>/tgt.png       — generated target image
  - data/images_gen/manifest.tsv        — uid → tgt path / status

Concurrent (ThreadPoolExecutor). Skips already-generated UIDs (resume).
Records cost (one tgt = $0.04 for gpt-image-1 medium 1024x1024 by current OAI
pricing — check before scaling).

Usage:
    python -m src.core.generate_targets \
        --sample data/smoke_200.jsonl \
        --src_manifest data/images/manifest.tsv \
        --out_dir data/images_gen \
        --model gpt-image-1 \
        --size 1024x1024 \
        --quality medium \
        --concurrency 4 \
        --limit 0
"""

import argparse
import csv
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from src.client.image_edit_client import edit_image


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

_write_lock = threading.Lock()


def load_src_manifest(path):
    out = {}
    if not Path(path).exists():
        return out
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            uid = row["uid"]
            src = row.get("src_path", "")
            status = row.get("src_status", "")
            if src and not status.startswith("FAIL"):
                out[uid] = src
    return out


def load_done_uids(out_manifest_path):
    """Resume: a uid is done if entry exists with status starting 'ok'."""
    done = set()
    if not Path(out_manifest_path).exists():
        return done
    with open(out_manifest_path, encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            if row.get("status", "").startswith("ok"):
                done.add(row["uid"])
    return done


def worker(rec, src_path, out_dir, model, size, quality):
    uid = rec["uid"]
    instruction = rec.get("instruction") or ""
    dest = Path(out_dir) / uid / "tgt.png"
    t0 = time.time()
    try:
        edit_image(
            src_image_path=src_path,
            instruction=instruction,
            dest_path=str(dest),
            model=model,
            size=size,
            quality=quality,
        )
        return {"uid": uid, "src_path": src_path, "tgt_path": str(dest),
                "status": "ok", "elapsed": time.time() - t0,
                "instruction": instruction[:200]}
    except Exception as e:
        return {"uid": uid, "src_path": src_path, "tgt_path": "",
                "status": f"FAIL:{type(e).__name__}:{e}",
                "elapsed": time.time() - t0,
                "instruction": instruction[:200]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample",        default="data/smoke_200.jsonl")
    ap.add_argument("--src_manifest",  default="data/images/manifest.tsv")
    ap.add_argument("--out_dir",       default="data/images_gen")
    ap.add_argument("--model",         default="gpt-image-1")
    ap.add_argument("--size",          default="1024x1024")
    ap.add_argument("--quality",       default="medium",
                    choices=["low", "medium", "high"])
    ap.add_argument("--concurrency",   type=int, default=4)
    ap.add_argument("--limit",         type=int, default=0)
    args = ap.parse_args()

    Path(args.out_dir).mkdir(parents=True, exist_ok=True)
    out_manifest = Path(args.out_dir) / "manifest.tsv"

    src_map = load_src_manifest(args.src_manifest)
    log.info(f"src_manifest entries: {len(src_map)}")

    done = load_done_uids(out_manifest)
    log.info(f"already done (resume): {len(done)}")

    todo = []
    skipped_no_src = 0
    with open(args.sample, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            uid = rec["uid"]
            if uid in done:
                continue
            src_path = src_map.get(uid)
            if not src_path:
                skipped_no_src += 1
                continue
            todo.append((rec, src_path))
            if args.limit and len(todo) >= args.limit:
                break

    log.info(f"to generate: {len(todo)}  (skipped no_src: {skipped_no_src})")
    if not todo:
        log.info("nothing to do.")
        return

    # write manifest header if new
    new_manifest = not out_manifest.exists()
    fm = open(out_manifest, "a", encoding="utf-8")
    if new_manifest:
        fm.write("uid\tsrc_path\ttgt_path\tstatus\telapsed\tinstruction\n")

    ok = err = 0
    t_start = time.time()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {
            pool.submit(worker, rec, src, args.out_dir,
                        args.model, args.size, args.quality): rec
            for rec, src in todo
        }
        for fut in as_completed(futures):
            try:
                r = fut.result()
            except Exception as e:
                log.error(f"worker raised: {e}")
                err += 1
                continue
            with _write_lock:
                fm.write(
                    f"{r['uid']}\t{r['src_path']}\t{r['tgt_path']}\t"
                    f"{r['status']}\t{r['elapsed']:.1f}\t"
                    f"{r['instruction'].replace(chr(10),' ').replace(chr(9),' ')}\n"
                )
                fm.flush()
            if r["status"].startswith("ok"):
                ok += 1
            else:
                err += 1
                log.warning(f"FAIL {r['uid']}: {r['status']}")
            done_n = ok + err
            if done_n % 5 == 0 or done_n == len(todo):
                el = time.time() - t_start
                rate = ok / el if el > 0 else 0
                log.info(f"progress: ok={ok} err={err} / {len(todo)}, "
                         f"{rate:.2f} /s, {el:.0f}s")

    fm.close()
    el = time.time() - t_start
    log.info(f"\ndone. ok={ok} err={err} elapsed={el:.0f}s")
    log.info(f"manifest: {out_manifest}")


if __name__ == "__main__":
    main()
