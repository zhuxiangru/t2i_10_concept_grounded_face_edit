"""Offline rescore wrong18 P6.6 output with DP-aware Router.

Zero Judge cost. Reads v5_wrong18.jsonl, restores raw Judge verdicts from
`_judge_verdict_raw` (undoing the old M+no_change synthetic violation),
re-routes each ROI through the DP-aware Router, and re-aggregates.

Output: v5_wrong18_dpaware.jsonl (side-by-side with original).

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.rescore_wrong18_dp_aware
"""
from __future__ import annotations

import json
from pathlib import Path

from rubric_learning_v6.tools.mpf_router import (
    route_verdict, all_f_fallback, DP_EXECUTION, DP_PRESERVE, DP_SANITY,
)
from rubric_learning_v6.orchestrator.aggregator import aggregate

V5_ROOT = Path(__file__).parent.parent
SRC = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"
OUT = V5_ROOT / "rounds/round3/v5_wrong18_dpaware.jsonl"


def _restore_raw(rec):
    """If a rec was synthetically flipped M+no_change -> violation, put
    the raw Judge verdict back in `verdict` so re-routing sees ground truth.
    """
    raw = rec.get("_judge_verdict_raw")
    if raw and isinstance(raw, dict):
        rec["verdict"] = raw
        rec.pop("_judge_verdict_raw", None)
    return rec


def rescore_one(row):
    per_roi = row.get("per_roi_verdicts", [])

    # Restore raw + re-route
    for rec in per_roi:
        _restore_raw(rec)
        routed = route_verdict(
            rec.get("_mpf_label"),
            rec.get("verdict"),
            dp_category=rec.get("dp_category"),
        )
        rec["_routed_outcome"] = routed["_routed_outcome"]
        rec["_routed_reason"] = routed["_routed_reason"]
        if routed.get("verdict") is not None:
            rec["verdict"] = routed["verdict"]

    # Aggregate: drop F + skipped_mismatch
    _skip = {"skipped_F", "skipped_mismatch"}
    verdicts_for_agg = [
        r for r in per_roi
        if r.get("_routed_outcome") not in _skip and r.get("verdict")
    ]
    row["_dpaware_previous_aggregated"] = row.get("aggregated")
    row["aggregated"] = aggregate(verdicts_for_agg)
    row["per_roi_verdicts"] = per_roi
    return row


def main():
    if not SRC.exists():
        raise SystemExit(f"missing {SRC}")

    rows = [json.loads(l) for l in SRC.open() if l.strip()]
    print(f"rescoring {len(rows)} cases", flush=True)

    n_flip_prev = 0
    for row in rows:
        rescore_one(row)
        prev = row.get("_dpaware_previous_aggregated", {}) or {}
        new = row.get("aggregated", {}) or {}
        if prev.get("verdict") != new.get("verdict"):
            n_flip_prev += 1
            print(
                f"  {row['uid'][:22]:<22} "
                f"prev={prev.get('verdict','?')}/{prev.get('severity','?')} "
                f"-> new={new.get('verdict','?')}/{new.get('severity','?')} "
                f"(driver_prev={prev.get('min_score_dp','?')} "
                f"-> driver_new={new.get('min_score_dp','?')})"
            )

    OUT.write_text("")
    with OUT.open("a") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"flipped {n_flip_prev}/{len(rows)} cases", flush=True)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
