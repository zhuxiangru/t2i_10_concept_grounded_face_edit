"""Eval v5 wrong18 (DP-aware Router rescored) vs GT.

Compares:
  - previous P6.6 (agnostic router)  = v5_wrong18.jsonl.pre_p6_6.bak? no,
    that is pre-integration; use v5_wrong18.jsonl (produced by production
    before rescore) via the `_dpaware_previous_aggregated` field.
  - new DP-aware                     = v5_wrong18_dpaware.jsonl

Also prints per-case pico_8b68 flag so we can subtract it when judging.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.eval_wrong18_dpaware
"""
from __future__ import annotations

import json
from pathlib import Path


V5_ROOT = Path(__file__).parent.parent
ARCHIVE = V5_ROOT.parent / "rubric_learning_archive"
NEW = V5_ROOT / "rounds/round3/v5_wrong18_dpaware.jsonl"
GT_TIER = ARCHIVE / "rounds/round3/quality_tier_wrong18.json"
ANN_UPDATED = ARCHIVE / "rounds/round2/annotations_updated.json"

STUBBORN = {"pico_8b6801bdb99b96e6"}  # subtract per memory project_pico8b68_stubborn


def _load_gt_tier():
    return {row["uid"]: row["tier"] for row in json.load(GT_TIER.open())}


def _load_gt_binary():
    m = {}
    if not ANN_UPDATED.exists():
        return m
    for r in json.load(ANN_UPDATED.open()):
        if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict"):
            m[r["uid"]] = str(r["manual_verdict"]).lower()
    return m


def _load_jsonl(p):
    out = {}
    if not p.exists():
        return out
    for l in p.open():
        if l.strip():
            r = json.loads(l)
            out[r["uid"]] = r
    return out


def _binary(row, key="aggregated"):
    if not row:
        return None
    agg = row.get(key) or {}
    return agg.get("verdict")


def _tier(row, key="aggregated"):
    if not row:
        return None
    agg = row.get(key) or {}
    v = agg.get("verdict")
    s = agg.get("severity")
    if v == "pass":
        return "clean_pass" if s == "clean" else "border_pass"
    if v == "fail":
        return "severe_fail" if s == "severe" else "moderate_fail"
    return None


def main():
    gt_tier = _load_gt_tier()
    gt_bin = _load_gt_binary()
    rows = _load_jsonl(NEW)

    def _score(bin_key, tier_key, exclude=frozenset()):
        b_ok = 0
        t_ok = 0
        total = 0
        for uid, gt_t in gt_tier.items():
            if uid in exclude:
                continue
            total += 1
            row = rows.get(uid)
            gt_b = gt_bin.get(uid) or (
                "pass" if gt_t in ("clean_pass", "border_pass") else "fail"
            )
            pb = _binary(row, bin_key)
            pt = _tier(row, tier_key)
            if pb == gt_b:
                b_ok += 1
            if pt == gt_t:
                t_ok += 1
        return b_ok, t_ok, total

    print("== Comparison: previous P6.6 (agnostic) vs new DP-aware ==")

    prev_b, prev_t, n = _score("_dpaware_previous_aggregated",
                                "_dpaware_previous_aggregated")
    new_b, new_t, _ = _score("aggregated", "aggregated")
    print(f"{'run':<18} {'binary':<16} {'tier exact':<16}")
    print(f"{'P6.6 agnostic':<18} {prev_b}/{n} = {prev_b/n*100:5.1f}%   "
          f"{prev_t}/{n} = {prev_t/n*100:5.1f}%")
    print(f"{'P6.6 DP-aware':<18} {new_b}/{n} = {new_b/n*100:5.1f}%   "
          f"{new_t}/{n} = {new_t/n*100:5.1f}%")

    # subtract pico_8b68
    prev_b, prev_t, n_sub = _score("_dpaware_previous_aggregated",
                                    "_dpaware_previous_aggregated",
                                    exclude=STUBBORN)
    new_b, new_t, _ = _score("aggregated", "aggregated", exclude=STUBBORN)
    print(f"\n== 心里减掉 pico_8b68 (stubborn, memory project_pico8b68_stubborn) ==")
    print(f"{'run':<18} {'binary':<16} {'tier exact':<16}")
    print(f"{'P6.6 agnostic':<18} {prev_b}/{n_sub} = {prev_b/n_sub*100:5.1f}%   "
          f"{prev_t}/{n_sub} = {prev_t/n_sub*100:5.1f}%")
    print(f"{'P6.6 DP-aware':<18} {new_b}/{n_sub} = {new_b/n_sub*100:5.1f}%   "
          f"{new_t}/{n_sub} = {new_t/n_sub*100:5.1f}%")

    # per-case table
    print("\n== Per-case (P6.6 DP-aware) ==")
    print(f"{'uid':<22} {'gt_bin':<6} {'gt_tier':<14} "
          f"{'prev_bin':<8} {'prev_tier':<14} "
          f"{'new_bin':<8} {'new_tier':<14} "
          f"{'bin_ok':<6} {'stubborn':<8}")
    for uid, gt_t in gt_tier.items():
        row = rows.get(uid)
        gt_b = gt_bin.get(uid) or (
            "pass" if gt_t in ("clean_pass", "border_pass") else "fail"
        )
        prev_b = _binary(row, "_dpaware_previous_aggregated")
        prev_t = _tier(row, "_dpaware_previous_aggregated")
        new_b = _binary(row, "aggregated")
        new_t = _tier(row, "aggregated")
        bin_ok = "OK" if new_b == gt_b else "X"
        stub = "YES" if uid in STUBBORN else ""
        print(f"{uid:<22} {gt_b:<6} {str(gt_t):<14} "
              f"{str(prev_b):<8} {str(prev_t):<14} "
              f"{str(new_b):<8} {str(new_t):<14} "
              f"{bin_ok:<6} {stub:<8}")


if __name__ == "__main__":
    main()
