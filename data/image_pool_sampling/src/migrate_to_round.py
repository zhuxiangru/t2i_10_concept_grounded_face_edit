"""Migrate flat tgt_v1/ + tgt_v2/ + errors.jsonl* into round-aware structure.

Source layout (current):
  outputs/<op>/
    tgt_v1/<uid>.png                  # 1024x1024 (early attempt)
    tgt_v2/<uid>.png                  # size=auto
    tgt_v2/errors.jsonl               # current run's errors
    tgt_v2/errors.jsonl.attempt0..N   # rotated by watchdog
    tgt_v2/manifest.jsonl             # cumulative manifest

Target layout:
  outputs/<op>/
    attempts/
      generator/
        gpt-image-2/
          round0/
            png/<uid>.png             # v2 priority, v1 fallback
            errors.jsonl              # all attempt errors merged
            manifest.jsonl

The idea: round0 = "generator first pass, before any judger". All v1/v2
content is round0. Future re-generation triggered by judger fail → round1.

Usage:
  python3 -m src.migrate_to_round --root outputs --dry_run
  python3 -m src.migrate_to_round --root outputs            # apply
"""

import argparse
import json
import logging
import os
import shutil
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def merge_one_op(op_dir, dry_run):
    op = op_dir.name
    v1_dir = op_dir / "tgt_v1"
    v2_dir = op_dir / "tgt_v2"
    target = op_dir / "attempts" / "generator" / "gpt-image-2" / "round0"
    target_png = target / "png"

    v1_uids = set(p.stem for p in v1_dir.glob("*.png")) if v1_dir.exists() else set()
    v2_uids = set(p.stem for p in v2_dir.glob("*.png")) if v2_dir.exists() else set()
    only_v1 = v1_uids - v2_uids

    if not dry_run:
        target_png.mkdir(parents=True, exist_ok=True)

    # 1. move v2 png to target_png/
    n_v2 = 0
    if v2_dir.exists():
        for p in v2_dir.glob("*.png"):
            dst = target_png / p.name
            if not dry_run:
                shutil.move(str(p), str(dst))
            n_v2 += 1

    # 2. fill in only_v1 png (copy, do not move – v1 is archive)
    n_v1 = 0
    for uid in only_v1:
        src = v1_dir / (uid + ".png")
        dst = target_png / (uid + ".png")
        if not dry_run:
            shutil.copy(str(src), str(dst))
        n_v1 += 1

    # 3. merge errors.jsonl* into round0/errors.jsonl
    n_err = 0
    if v2_dir.exists():
        err_paths = []
        if (v2_dir / "errors.jsonl").exists():
            err_paths.append(v2_dir / "errors.jsonl")
        err_paths.extend(sorted(v2_dir.glob("errors.jsonl.attempt*")))
        if err_paths:
            if not dry_run:
                with open(target / "errors.jsonl", "w", encoding="utf-8") as fout:
                    for p in err_paths:
                        with open(p, encoding="utf-8") as fin:
                            for ln in fin:
                                fout.write(ln)
                                n_err += 1
            else:
                for p in err_paths:
                    with open(p, encoding="utf-8") as fin:
                        for _ in fin:
                            n_err += 1

    # 4. copy manifest.jsonl
    n_man = 0
    if v2_dir.exists() and (v2_dir / "manifest.jsonl").exists():
        if not dry_run:
            shutil.copy(str(v2_dir / "manifest.jsonl"), str(target / "manifest.jsonl"))
        with open(v2_dir / "manifest.jsonl", encoding="utf-8") as f:
            n_man = sum(1 for _ in f)

    log.info("[%s] v2_moved=%d v1_filled=%d errors=%d manifest=%d -> %s",
             op, n_v2, n_v1, n_err, n_man, target)

    return {"op": op, "v2_moved": n_v2, "v1_filled": n_v1,
            "errors": n_err, "manifest": n_man}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="outputs")
    ap.add_argument("--dry_run", action="store_true",
                    help="show what would happen without moving anything")
    args = ap.parse_args()

    root = Path(args.root)
    op_dirs = sorted([d for d in root.iterdir() if d.is_dir()])

    log.info("=" * 60)
    log.info("dry_run: %s", args.dry_run)
    log.info("ops:     %d", len(op_dirs))
    log.info("=" * 60)

    stats = []
    for d in op_dirs:
        if not (d / "all.jsonl").exists():
            continue
        s = merge_one_op(d, args.dry_run)
        stats.append(s)

    log.info("=" * 60)
    log.info("DONE")
    total_v2 = sum(s["v2_moved"] for s in stats)
    total_v1 = sum(s["v1_filled"] for s in stats)
    log.info("  v2_moved (preferred):   %d", total_v2)
    log.info("  v1_filled (fallback):   %d", total_v1)
    log.info("  total round0/png:       %d", total_v2 + total_v1)


if __name__ == "__main__":
    main()
