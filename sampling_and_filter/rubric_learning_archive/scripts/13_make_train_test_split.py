#!/usr/bin/env python3
"""Stratified train/test split of round2 by op.

- round1 (120 sample) always test-only (was overfitted in stages 3-6; used as
  honest baseline in stage 7).
- round2 (240 sample) split per-op: k train, (20-k) test.
- Output manifest at data_split_v1.json: {uid: {"split": "train"|"test", "round": "round1"|"round2", "op": ...}}
- Seed fixed for reproducibility.

Usage:
    python3 13_make_train_test_split.py \
        --round1 rounds/round1/annotations.json \
        --round2 rounds/round2/annotations.json \
        --per-op-train 8 \
        --seed 42 \
        --out data_split_v1.json
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--round1", type=Path, required=True)
    p.add_argument("--round2", type=Path, required=True)
    p.add_argument("--per-op-train", type=int, default=8)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)

    rng = random.Random(args.seed)
    manifest = {}

    # round1: all test
    r1 = json.loads(args.round1.read_text())
    for a in r1:
        manifest[a["uid"]] = {"split": "test", "round": "round1", "op": a["op"]}

    # round2: stratified by op
    r2 = json.loads(args.round2.read_text())
    by_op = defaultdict(list)
    for a in r2:
        by_op[a["op"]].append(a["uid"])

    train_ct = test_ct = 0
    for op, uids in sorted(by_op.items()):
        rng.shuffle(uids)  # in-place, seeded
        k = min(args.per_op_train, len(uids))
        train_uids = set(uids[:k])
        test_uids = set(uids[k:])
        for u in train_uids:
            manifest[u] = {"split": "train", "round": "round2", "op": op}
            train_ct += 1
        for u in test_uids:
            manifest[u] = {"split": "test", "round": "round2", "op": op}
            test_ct += 1
        print(f"  {op}: {k} train / {len(uids)-k} test")

    # Summary
    n_r1 = sum(1 for v in manifest.values() if v["round"] == "round1")
    print(f"\nround1 → test: {n_r1}")
    print(f"round2 → train: {train_ct}, test: {test_ct}")
    print(f"Total manifest entries: {len(manifest)}")

    args.out.write_text(json.dumps({
        "seed": args.seed,
        "per_op_train": args.per_op_train,
        "manifest": manifest,
    }, ensure_ascii=False, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
