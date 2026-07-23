#!/usr/bin/env python3
"""Agent confidence tier breakdown for v4.10+ verdicts.

Split agent predictions into confidence tiers (agent verdict × severity), then
compute precision (agreement with GT) per tier. High-precision tiers can be
trusted without human audit, saving review effort.

Usage
-----
python3 scripts/19_agent_confidence_breakdown.py \\
    --preds rounds/round2/judge_agentloop_v4_10_test264.jsonl \\
    --gt    rounds/round2/annotations_updated.json \\
    [--exclude-unverifiable] [--exclude-delete] \\
    [--audits rounds/round2/user_decisions/*.json]

Output: printed table + optional --json output for programmatic use.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from collections import Counter, defaultdict


def bin_verdict(v: str) -> str:
    if v in ("pass", "border-pass"): return "pass"
    if v in ("fail", "border-fail"): return "fail"
    return v  # gt raw pass/fail same


TIERS = [
    ("strong_pass", lambda v, s, m: v == "pass" and s == "clean"),
    ("borderline_pass", lambda v, s, m: v == "pass" and s == "borderline"),
    ("border_pass", lambda v, s, m: v == "border-pass"),
    ("border_fail", lambda v, s, m: v == "border-fail"),
    ("moderate_fail", lambda v, s, m: v == "fail" and s == "moderate"),
    ("severe_fail", lambda v, s, m: v == "fail" and s == "severe"),
]


def get_tier(v: str, s: str, m):
    for name, cond in TIERS:
        if cond(v, s, m):
            return name
    return "other"  # unusual combos (e.g., fail+clean, pass+moderate)


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--preds", type=Path, required=True, help="agent predictions JSONL")
    p.add_argument("--gt", type=Path, required=True, help="annotations JSON")
    p.add_argument("--exclude-unverifiable", action="store_true",
                   help="skip UIDs in UNVERIFIABLE_SAMPLES.md")
    p.add_argument("--exclude-delete", action="store_true",
                   help="skip UIDs in DELETED_SAMPLES.md / audit delete")
    p.add_argument("--audits", nargs="*", type=Path, default=[],
                   help="user_decisions JSONs for exclusion lookup")
    p.add_argument("--json", type=Path, help="write structured output to JSON")
    args = p.parse_args(argv)

    preds = {}
    with args.preds.open() as f:
        for line in f:
            r = json.loads(line)
            preds[r["uid"]] = r

    gt_data = json.load(args.gt.open())
    gts = {r["uid"]: r.get("manual_verdict") for r in gt_data if r.get("manual_verdict")}

    unver, delete = set(), set()
    for a in args.audits:
        for d in json.load(a.open()):
            if d.get("verdict") == "unverifiable":
                unver.add(d["uid"])
            elif d.get("verdict") == "delete":
                delete.add(d["uid"])

    exclude = set()
    if args.exclude_unverifiable: exclude |= unver
    if args.exclude_delete: exclude |= delete
    print(f"# excluded UIDs: {len(exclude)} (unver={len(unver)}, del={len(delete)}, applied={sorted(exclude)[:5]}...)")

    tier_stats = defaultdict(lambda: {"n": 0, "correct": 0,
                                       "fp_pass": 0, "fp_fail": 0,
                                       "gt_pass": 0, "gt_fail": 0})
    total_n = 0
    total_correct = 0

    for uid, r in preds.items():
        if uid in exclude: continue
        gt = gts.get(uid)
        if not gt or gt == "skip": continue

        v = r["verdict_by_min_target"]
        s = r["severity"]
        m = r["min_score"]
        tier = get_tier(v, s, m)

        pred_bin = bin_verdict(v)
        gt_bin = bin_verdict(gt)
        correct = pred_bin == gt_bin

        st = tier_stats[tier]
        st["n"] += 1
        if correct:
            st["correct"] += 1
        else:
            if pred_bin == "pass" and gt_bin == "fail":
                st["fp_pass"] += 1  # agent 判 pass 错 = 过宽
            elif pred_bin == "fail" and gt_bin == "pass":
                st["fp_fail"] += 1  # agent 判 fail 错 = 过严

        if gt_bin == "pass": st["gt_pass"] += 1
        else: st["gt_fail"] += 1

        total_n += 1
        if correct: total_correct += 1

    print(f"\n=== Agent confidence tier breakdown ===")
    print(f"Total: {total_n} samples, {total_correct}/{total_n} = {total_correct/total_n*100:.1f}% overall agreement\n")

    tier_order = ["strong_pass", "borderline_pass", "border_pass",
                  "border_fail", "moderate_fail", "severe_fail", "other"]

    print(f"{'Tier':<20} {'N':>5} {'Cov%':>6} {'Precision':>10} {'过宽':>5} {'过严':>5} {'建议':<25}")
    print("-" * 90)
    for tier in tier_order:
        s = tier_stats[tier]
        if s["n"] == 0: continue
        prec = s["correct"] / s["n"] * 100
        cov = s["n"] / total_n * 100
        if prec >= 95: rec = "免人工, 直接采信 ⭐"
        elif prec >= 85: rec = "抽样审 (10%)"
        elif prec >= 70: rec = "建议 audit 全部"
        else: rec = "**必须 audit** + v4.11"
        print(f"{tier:<20} {s['n']:>5} {cov:>5.1f}% {prec:>9.1f}% {s['fp_pass']:>5} {s['fp_fail']:>5}  {rec}")

    print(f"\n=== Recall (给定 GT 类别, agent 分层分布) ===")
    for gt_bin in ["pass", "fail"]:
        print(f"\nGT = {gt_bin}:")
        for tier in tier_order:
            s = tier_stats[tier]
            if s["n"] == 0: continue
            gt_count = s[f"gt_{gt_bin}"]
            if gt_count == 0: continue
            # among GT=pass in this tier, how many were correctly classified as pass?
            pred_bin = "pass" if tier.endswith("_pass") else "fail"
            aligned = gt_count if pred_bin == gt_bin else 0  # simplified
            print(f"  {tier:<20} n={s['n']:>3}, contains {gt_count} GT={gt_bin} ({'aligned' if pred_bin == gt_bin else 'misaligned'})")

    # Per-op breakdown for the highest-precision tier
    print(f"\n=== By op × tier (precision matrix) ===")
    by_op_tier = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # op -> tier -> [correct, n]
    for uid, r in preds.items():
        if uid in exclude: continue
        gt = gts.get(uid)
        if not gt or gt == "skip": continue
        tier = get_tier(r["verdict_by_min_target"], r["severity"], r["min_score"])
        correct = bin_verdict(r["verdict_by_min_target"]) == bin_verdict(gt)
        by_op_tier[r["op"]][tier][0] += (1 if correct else 0)
        by_op_tier[r["op"]][tier][1] += 1

    header = f"{'op':<22} " + " ".join(f"{t[:10]:>12}" for t in tier_order)
    print(header)
    for op in sorted(by_op_tier):
        cells = []
        for t in tier_order:
            c, n = by_op_tier[op].get(t, [0, 0])
            cells.append(f"{c}/{n}" if n else "  -")
        print(f"{op:<22} " + " ".join(f"{c:>12}" for c in cells))

    if args.json:
        result = {
            "total": total_n,
            "correct": total_correct,
            "agreement": total_correct / total_n if total_n else 0,
            "tiers": {t: dict(s) for t, s in tier_stats.items()},
        }
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main(sys.argv[1:])
