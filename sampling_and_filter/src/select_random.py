"""Random sampling per operation_type.

Reads outputs/<op>/all.jsonl produced by build_merged_pool.py, shuffles each
op deterministically with --seed, then writes outputs/<op>/random_<start>_<end>.jsonl
containing records at positions [start, end) of the shuffle. Resulting file
size = min(end - start, op_pool_size).

Two batches with the same seed and disjoint [start, end) ranges contain
disjoint records, so b1 (0..10) + b2 (10..100) covers ranks 0..100 once.
"""

import argparse
import json
import logging
import os
import random
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def stream_jsonl(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="outputs",
                    help="dir containing <op>/all.jsonl produced by build_merged_pool")
    ap.add_argument("--per_op_start", type=int, required=True)
    ap.add_argument("--per_op_end", type=int, required=True,
                    help="exclusive; if larger than op pool size, will be clipped")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ops", default="",
                    help="optional comma-separated subset of ops to process (default: all)")
    args = ap.parse_args()

    if args.per_op_end <= args.per_op_start:
        ap.error("--per_op_end must be > --per_op_start")

    root = Path(args.root)
    if not root.exists():
        ap.error("root does not exist: " + str(root))

    if args.ops:
        op_dirs = [root / op for op in args.ops.split(",") if op]
    else:
        op_dirs = [d for d in root.iterdir() if d.is_dir()]
    op_dirs = [d for d in op_dirs if (d / "all.jsonl").exists()]
    if not op_dirs:
        ap.error("no <op>/all.jsonl files under " + str(root))

    out_name = "random_{}_{}.jsonl".format(args.per_op_start, args.per_op_end)
    log.info("=" * 60)
    log.info("root:         %s", root)
    log.info("per_op range: [%d, %d)", args.per_op_start, args.per_op_end)
    log.info("seed:         %d", args.seed)
    log.info("output file:  <op>/%s", out_name)
    log.info("ops:          %d", len(op_dirs))
    log.info("=" * 60)

    total_picked = 0
    op_dirs.sort(key=lambda d: d.name)
    for d in op_dirs:
        recs = list(stream_jsonl(d / "all.jsonl"))
        n_pool = len(recs)
        rng = random.Random(args.seed)
        rng.shuffle(recs)
        end = min(args.per_op_end, n_pool)
        start = min(args.per_op_start, n_pool)
        picked = recs[start:end]
        out_path = d / out_name
        with open(out_path, "w", encoding="utf-8") as fout:
            for r in picked:
                fout.write(json.dumps(r, ensure_ascii=False))
                fout.write("\n")
        log.info("  %-25s pool=%-7d picked=%-5d -> %s",
                 d.name, n_pool, len(picked), out_path)
        total_picked += len(picked)

    log.info("DONE: total picked across ops = %d", total_picked)


if __name__ == "__main__":
    main()
