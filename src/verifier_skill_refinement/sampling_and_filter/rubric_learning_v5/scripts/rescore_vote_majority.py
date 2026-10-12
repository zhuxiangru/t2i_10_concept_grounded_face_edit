"""Offline re-aggregate a vote-N Detector jsonl with a majority (>=k/N) filter.

Reads the P6.5 vote-N3 output (v5_wrong18.jsonl) which has _vote_support on each
ROI and matching per_roi_verdicts. Filters per_roi_verdicts to keep only ROIs
whose vote_support has >= min_support runs (or that were Loop-2 appended).
Re-runs the aggregator on the surviving verdicts, then reports metrics.

Usage:
    python3 -m rubric_learning_v5.scripts.rescore_vote_majority [min_support]
    # default min_support=2 (majority of 3)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

V5_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(V5_ROOT.parent))

from rubric_learning_v5.orchestrator.aggregator import aggregate  # noqa: E402


ARCHIVE = V5_ROOT.parent / "rubric_learning_archive"
INPUT = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"
GT_TIER = ARCHIVE / "rounds/round3/quality_tier_wrong18.json"
ANN_UPDATED = ARCHIVE / "rounds/round2/annotations_updated.json"

TIER_ORDER = ["clean_pass", "border_pass", "moderate_fail", "severe_fail"]


def _tier_from_agg(agg):
    if not agg:
        return None
    v = agg.get("verdict")
    s = agg.get("severity")
    if v == "pass":
        return "clean_pass" if s == "clean" else "border_pass"
    if v == "fail":
        return "severe_fail" if s == "severe" else "moderate_fail"
    return None


def rescore_row(row, min_support: int):
    """Filter per_roi_verdicts by vote_support >= min_support (Loop-2 always kept)."""
    rois = row.get("rois", [])
    prs = row.get("per_roi_verdicts", [])
    # rois and per_roi_verdicts are aligned by index (per judge_uid.py).
    kept = []
    for i, pr in enumerate(prs):
        roi = rois[i] if i < len(rois) else {}
        support = roi.get("_vote_support") or []
        is_loop2 = bool(roi.get("_loop2_appended"))
        if is_loop2 or len(support) >= min_support:
            kept.append(pr)
    new_agg = aggregate(kept)
    return kept, new_agg


def main():
    min_support = int(sys.argv[1]) if len(sys.argv) > 1 else 2

    gt_tier = {r["uid"]: r["tier"] for r in json.load(GT_TIER.open())}
    gt_binary = {}
    if ANN_UPDATED.exists():
        for r in json.load(ANN_UPDATED.open()):
            if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict"):
                gt_binary[r["uid"]] = str(r["manual_verdict"]).lower()

    if not INPUT.exists():
        print(f"missing {INPUT}")
        return

    bin_ok = tier_ok = neigh_ok = 0
    n = 0
    per_case = []
    for line in INPUT.open():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        uid = row["uid"]
        gt_t = gt_tier.get(uid)
        if not gt_t:
            continue
        n += 1
        gt_b = gt_binary.get(uid) or ("pass" if gt_t in ("clean_pass", "border_pass") else "fail")

        old_agg = row.get("aggregated", {})
        old_tier = _tier_from_agg(old_agg)
        kept, new_agg = rescore_row(row, min_support)
        new_tier = _tier_from_agg(new_agg)
        new_bin = new_agg.get("verdict")

        n_kept = len(kept)
        n_total = len(row.get("per_roi_verdicts", []))

        b = (new_bin == gt_b)
        t = (new_tier == gt_t)
        gap = None
        if new_tier and gt_t:
            gap = abs(TIER_ORDER.index(new_tier) - TIER_ORDER.index(gt_t))
        ne = gap is not None and gap <= 1

        if b: bin_ok += 1
        if t: tier_ok += 1
        if ne: neigh_ok += 1

        per_case.append({
            "uid": uid, "gt_bin": gt_b, "gt_tier": gt_t,
            "old_tier": old_tier, "new_tier": new_tier, "new_bin": new_bin,
            "kept": n_kept, "total": n_total,
            "b": b, "t": t, "ne": ne,
        })

    def pct(a, b):
        return f"{a}/{b} = {a/b*100:.1f}%" if b else "-"

    print(f"=== Rescore with min_support >= {min_support} (Loop-2 always kept) ===")
    print(f"binary        : {pct(bin_ok, n)}")
    print(f"tier exact    : {pct(tier_ok, n)}")
    print(f"neigh-tolerant: {pct(neigh_ok, n)}")
    print()
    hdr = f"{'uid':<22} {'gt_tier':<14} {'old→new':<32} {'kept/total':<12} b t n"
    print(hdr)
    for c in per_case:
        transition = f"{c['old_tier'] or '-':<14} → {c['new_tier'] or '-':<14}"
        marks = f"{'✓' if c['b'] else '✗'} {'✓' if c['t'] else '✗'} {'✓' if c['ne'] else '✗'}"
        print(f"{c['uid']:<22} {c['gt_tier']:<14} {transition:<32} {c['kept']}/{c['total']:<8}   {marks}")


if __name__ == "__main__":
    main()
