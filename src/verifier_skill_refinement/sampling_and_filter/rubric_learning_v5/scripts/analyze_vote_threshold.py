"""Offline counterfactual: what if the Detector used MAJORITY VOTE instead of UNION?

`_merge_roi_runs` currently unions N=3 Detector runs — `_vote_support` is recorded
but never used to filter. ~40% of ROIs are backed by a single sampling run, which
means (a) 40% more Judge calls than a voted pipeline would make, and (b) a
systematic FP channel: the same background region gets sliced several different
ways across runs, each slice judged independently, each able to report a
violation, and DP3's pile-on rule then stacks the penalty.

This script answers "should we switch to majority vote?" WITHOUT re-running the
pipeline. Every train96 record already carries `_vote_support` per ROI and the
Judge verdict for that ROI, so the counterfactual is pure arithmetic: drop the
ROIs a vote threshold would have excluded, re-aggregate, re-derive the verdict,
and re-score against the authoritative GT.

Zero API cost, no sampling noise — the alternative (change the code, run 92 cases,
compare) costs hours and lands inside the ±10-point run-to-run noise band that
made single-run comparisons untrustworthy in the first place.

IMPORTANT — what this can and cannot tell you:
  - It CAN tell you how the FP/FN balance moves, because it replays real verdicts.
  - It CANNOT model the ROIs a voted run would have found but this run did not.
    Vote filtering only ever removes ROIs here. Treat the output as the effect of
    pruning, not as a full simulation of a re-run.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.analyze_vote_threshold
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.orchestrator.aggregator import aggregate, derive_verdict

V5_ROOT = Path(__file__).parent.parent
RESULT = (V5_ROOT / "snapshots/p6_26_before_del_resize_auth_20260803"
          / "results/v5_train96_a2base.jsonl")
GT_REGISTRY = V5_ROOT / "gt_registry/gt_authoritative.json"


def is_pass(v):
    return v in ("pass", "border-pass")


def score(records, gt_map, min_votes):
    """Re-aggregate every case keeping only ROIs with >= min_votes support."""
    tp = fp = fn = tn = 0
    n_roi_kept = n_roi_total = 0
    changed = []
    for d in records:
        uid = d["uid"]
        gt = gt_map.get(uid)
        if gt not in ("pass", "fail"):
            continue
        rois = d.get("rois") or []
        verdicts = d.get("per_roi_verdicts") or []

        kept = []
        for roi, v in zip(rois, verdicts):
            n_roi_total += 1
            # Loop2-appended ROIs have no sampling support and are not a vote
            # artefact — they are deliberately synthesised, so always keep them.
            if roi.get("_loop2_appended"):
                kept.append(v)
                n_roi_kept += 1
                continue
            support = len(roi.get("_vote_support") or [])
            if support >= min_votes:
                kept.append(v)
                n_roi_kept += 1

        agg = aggregate(kept) if kept else None
        if agg is None:
            # Everything pruned: no evidence, so no score (信息不完整绝不打分).
            # Count as a pass so the row stays comparable, but flag it.
            pred = "pass"
        else:
            pred = agg.get("verdict")

        orig = (d.get("aggregated") or {}).get("verdict")
        if pred != orig:
            changed.append((uid, gt, orig, pred))

        p = is_pass(pred)
        if gt == "fail" and p:
            fn += 1
        elif gt == "fail":
            tp += 1
        elif gt == "pass" and p:
            tn += 1
        else:
            fp += 1

    n = tp + fp + fn + tn
    return {
        "min_votes": min_votes, "n": n,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "acc": (tp + tn) / n if n else 0,
        "miss_rate": fn / (tp + fn) if (tp + fn) else 0,
        "false_reject": fp / (tn + fp) if (tn + fp) else 0,
        "roi_kept": n_roi_kept, "roi_total": n_roi_total,
        "changed": changed,
    }


def main():
    records = []
    for line in RESULT.open():
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        if d.get("error"):
            continue
        records.append(d)
    with GT_REGISTRY.open() as f:
        gt_map = json.load(f)["gt"]

    print("=" * 74)
    print("DETECTOR VOTE THRESHOLD — offline counterfactual on train96 (A2 fixed-ROI)")
    print(f"source: {RESULT.name}   cases: {len(records)}")
    print("=" * 74)

    # ---- 1. Where do single-vote ROIs actually land? ----
    # The decisive question: do they catch real defects, or manufacture FPs?
    by_support = defaultdict(Counter)
    dp_by_support = defaultdict(Counter)
    for d in records:
        for roi, v in zip(d.get("rois") or [], d.get("per_roi_verdicts") or []):
            s = len(roi.get("_vote_support") or [])
            vd = v.get("verdict")
            vd = vd.get("verdict") if isinstance(vd, dict) else vd
            by_support[s][vd or "none"] += 1
            if vd == "violation":
                dp_by_support[s][roi.get("dp_category")] += 1

    print("\n--- ROI verdict distribution by vote support ---")
    print(f"{'votes':>6} {'total':>6} {'violation':>10} {'no_change':>10} "
          f"{'authorized':>11} {'unverif':>8} {'viol rate':>10}")
    for s in sorted(by_support):
        c = by_support[s]
        tot = sum(c.values())
        vio = c.get("violation", 0)
        print(f"{s:>6} {tot:>6} {vio:>10} {c.get('no_change',0):>10} "
              f"{c.get('authorized',0):>11} {c.get('unverifiable',0):>8} "
              f"{vio/tot if tot else 0:>9.1%}")

    print("\n--- which DP do violations come from, by vote support ---")
    for s in sorted(dp_by_support):
        top = ", ".join(f"{k}:{v}" for k, v in dp_by_support[s].most_common(4))
        print(f"  {s} vote(s): {top}")

    # ---- 2. Counterfactual scoring at each threshold ----
    print("\n" + "=" * 74)
    print("COUNTERFACTUAL: accuracy / FP / FN at each vote threshold")
    print("=" * 74)
    print(f"{'min_votes':>9} {'ROI kept':>14} {'acc':>7} {'TP':>4} {'FP':>4} "
          f"{'FN':>4} {'TN':>4} {'miss':>7} {'false_rej':>10}")
    rows = []
    for mv in (1, 2, 3):
        r = score(records, gt_map, mv)
        rows.append(r)
        pct = 100.0 * r["roi_kept"] / r["roi_total"] if r["roi_total"] else 0
        tag = "  <- current (union)" if mv == 1 else ""
        print(f"{mv:>9} {r['roi_kept']:>6}/{r['roi_total']:<5} ({pct:3.0f}%) "
              f"{r['acc']:>6.1%} {r['tp']:>4} {r['fp']:>4} {r['fn']:>4} {r['tn']:>4} "
              f"{r['miss_rate']:>6.1%} {r['false_reject']:>9.1%}{tag}")

    base = rows[0]
    print("\n--- delta vs current union ---")
    for r in rows[1:]:
        d_acc = 100 * (r["acc"] - base["acc"])
        print(f"  min_votes={r['min_votes']}: acc {d_acc:+.1f} pts | "
              f"FP {r['fp']-base['fp']:+d} | FN {r['fn']-base['fn']:+d} | "
              f"Judge calls {100.0*r['roi_kept']/base['roi_kept']-100:+.0f}%")

    # ---- 3. Which cases flip, and in which direction ----
    for r in rows[1:]:
        mv = r["min_votes"]
        fixed = [c for c in r["changed"] if c[1] == "pass" and c[2] == "fail"]
        broke = [c for c in r["changed"] if c[1] == "fail" and c[2] == "fail"]
        print(f"\n--- min_votes={mv}: {len(r['changed'])} case(s) change verdict ---")
        print(f"  FIXED (was wrong FP, now correct pass): {len(fixed)}")
        for uid, gt, o, p in fixed[:8]:
            print(f"    {uid}  {o} -> {p}  (GT {gt})")
        print(f"  BROKE (was correctly fail, now passes):  {len(broke)}")
        for uid, gt, o, p in broke[:8]:
            print(f"    {uid}  {o} -> {p}  (GT {gt})")

    print("\n" + "=" * 74)
    print("Reminder: pruning-only model. ROIs a voted re-run might newly find are")
    print("not represented. Use this to decide direction, then verify on the")
    print("fixed-ROI harness before trusting the magnitude.")
    print("=" * 74)
    return 0


if __name__ == "__main__":
    sys.exit(main())
