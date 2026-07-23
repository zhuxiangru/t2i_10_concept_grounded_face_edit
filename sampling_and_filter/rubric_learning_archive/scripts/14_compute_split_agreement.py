#!/usr/bin/env python3
"""Split-aware agreement across round1 + round2.

Reads:
- --split path to data_split_v1.json (from 13_make_train_test_split.py)
- --round1-judge / --round1-ann pair (round1 blinded baseline results)
- --round2-judge / --round2-ann pair (round2 blinded results)

For each UID in the split manifest, joins judge verdict + human verdict, then
reports agreement / confusion matrix / per-op breakdown split three ways:
- round1 (all test)
- round2 train
- round2 test

Compared to 10_compute_agreement.py, this script:
- accepts two rounds of data at once
- uses the split manifest as the source of truth for train/test bucketing
- prints three side-by-side agreement summaries

Output artifacts (all optional):
- --divergences-out: single JSONL with a `split` field per row for downstream
  routing to different HTML review pages

Usage:
    python3 14_compute_split_agreement.py \\
        --split data_split_v1.json \\
        --round1-judge rounds/round1/judge_agentloop_v3_baseline.jsonl \\
        --round1-ann rounds/round1/annotations.json \\
        --round2-judge rounds/round2/judge_agentloop_v3.jsonl \\
        --round2-ann rounds/round2/annotations.json \\
        --divergences-out rounds/split_v1_divergences.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def load_judge(path: Path) -> dict:
    out = {}
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            out[r["uid"]] = r
    return out


def load_annotations(path: Path) -> dict:
    with path.open() as f:
        anns = json.load(f)
    return {a["uid"]: a for a in anns}


def is_border(r: dict) -> bool:
    m = r.get("min_modify_score")
    p = r.get("min_preserve_score")
    if m is None or p is None:
        return False
    return 5 <= min(m, p) <= 6


def report_bucket(name: str, entries: list) -> dict:
    """Print one summary block for entries [(uid, op, human, judge_r, border)].
    Returns summary dict for later aggregation."""
    tp = tn = fp = fn = 0
    per_op_matched = defaultdict(int)
    per_op_total = defaultdict(int)
    border_matched = border_diverged = 0
    divergences = []

    for uid, op, human, r, border in entries:
        my = r.get("verdict_by_min_target")
        per_op_total[op] += 1
        if my == human:
            per_op_matched[op] += 1
            if border:
                border_matched += 1
            if my == "pass":
                tp += 1
            else:
                tn += 1
        else:
            if border:
                border_diverged += 1
            if my == "pass" and human == "fail":
                fp += 1
                dtype = "false-pass"
            elif my == "fail" and human == "pass":
                fn += 1
                dtype = "false-fail"
            else:
                dtype = "other"
            divergences.append({
                "uid": uid, "op": op, "human_verdict": human, "judge_verdict": my,
                "min_modify_score": r.get("min_modify_score"),
                "min_preserve_score": r.get("min_preserve_score"),
                "divergence_type": dtype, "is_border": border,
            })

    n = sum(per_op_total.values())
    matched = tp + tn
    agr = 100 * matched / n if n else 0.0

    print(f"\n## {name}\n")
    print(f"- Total: {n}, Matched: {matched} = **{agr:.1f}%**")
    print(f"- Confusion: TP={tp}, FP={fp}, FN={fn}, TN={tn}")
    n_border = border_matched + border_diverged
    print(f"- Border (min in [5,6]): {n_border} total, "
          f"{border_matched} matched, {border_diverged} diverged")
    print(f"- False-pass:false-fail = {fp}:{fn}")
    print()
    print("| op | matched/total | rate |")
    print("|---|---:|---:|")
    for op in sorted(per_op_total):
        m, t = per_op_matched[op], per_op_total[op]
        print(f"| {op} | {m}/{t} | {100*m/t:.1f}% |")

    return {"name": name, "n": n, "matched": matched, "agreement": agr,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "per_op": {op: (per_op_matched[op], per_op_total[op]) for op in per_op_total},
            "divergences": divergences}


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--split", type=Path, required=True)
    p.add_argument("--round1-judge", type=Path, required=True)
    p.add_argument("--round1-ann", type=Path, required=True)
    p.add_argument("--round2-judge", type=Path, required=True)
    p.add_argument("--round2-ann", type=Path, required=True)
    p.add_argument("--divergences-out", type=Path, default=None)
    args = p.parse_args(argv)

    manifest = json.loads(args.split.read_text())["manifest"]

    r1_judge = load_judge(args.round1_judge)
    r1_ann = load_annotations(args.round1_ann)
    r2_judge = load_judge(args.round2_judge)
    r2_ann = load_annotations(args.round2_ann)

    # Bucketize
    buckets = {"round1_test": [], "round2_train": [], "round2_test": []}
    n_skip = 0
    n_missing = 0
    for uid, m in manifest.items():
        if m["round"] == "round1":
            r = r1_judge.get(uid)
            a = r1_ann.get(uid)
            bkey = "round1_test"
        else:
            r = r2_judge.get(uid)
            a = r2_ann.get(uid)
            bkey = "round2_" + m["split"]
        if a is None:
            n_missing += 1; continue
        human = a.get("manual_verdict")
        if human not in ("pass", "fail"):
            n_skip += 1; continue
        if r is None:
            n_missing += 1; continue
        buckets[bkey].append((uid, m["op"], human, r, is_border(r)))

    print("# Split Agreement Report\n")
    print(f"- Split file: `{args.split}` (seed=42, per-op train=8/20)")
    print(f"- Skipped (human != pass/fail): {n_skip}")
    print(f"- Missing (no judge/ann record): {n_missing}")

    summaries = []
    for bkey in ("round1_test", "round2_train", "round2_test"):
        summaries.append(report_bucket(bkey, buckets[bkey]))

    # Combined test bucket (round1_test + round2_test)
    combined_test = buckets["round1_test"] + buckets["round2_test"]
    summaries.append(report_bucket("combined_test (round1 + round2 test)", combined_test))

    print("\n## Cross-bucket summary\n")
    print("| bucket | n | agreement | FP | FN | FP:FN |")
    print("|---|---:|---:|---:|---:|---:|")
    for s in summaries:
        ratio = f"{s['fp']}:{s['fn']}"
        print(f"| {s['name']} | {s['n']} | {s['agreement']:.1f}% | {s['fp']} | {s['fn']} | {ratio} |")

    if args.divergences_out:
        args.divergences_out.parent.mkdir(parents=True, exist_ok=True)
        with args.divergences_out.open("w") as f:
            for bkey in ("round1_test", "round2_train", "round2_test"):
                for d in [s for s in summaries if s["name"] == bkey][0]["divergences"]:
                    d["split_bucket"] = bkey
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
        print(f"\nWrote divergences to `{args.divergences_out}`")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
