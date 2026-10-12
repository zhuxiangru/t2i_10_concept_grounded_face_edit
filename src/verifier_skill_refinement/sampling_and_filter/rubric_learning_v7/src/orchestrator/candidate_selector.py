"""Group-level selection for v7 multi-candidate evaluation.

The per-candidate rubric still produces a normal aggregate record.  This
module adds the missing group decision: candidates are first gated on
instruction execution and all non-DP15 quality dimensions, then ranked by
minimal-edit quality (DP15).  A group is always tied to one source image and
one instruction; cross-group comparisons are rejected.

The two stages are deliberately different in kind:

  * Gate (absolute).  Every non-DP15 dimension answers "is this edit correct?"
    A candidate that failed to execute the instruction, broke identity, or
    violated scope is not a cheaper version of a good edit -- it is unusable.
    Gated candidates are kept in the ranking output for auditability but can
    never be selected.
  * Rank (relative).  Among candidates that are all correct, DP15 asks "how
    little did this edit disturb the source?"  The winner is the most
    restrained, natural edit rather than the most visually striking one, which
    is the whole point of DP15: an exaggerated edit that survives the gate
    should still lose to a subtle one.
"""
from __future__ import annotations

from statistics import fmean
from typing import Dict, Iterable, List, Mapping, Optional

DP15 = "DP15_minimal_edit"

# A dimension at or above this score is considered non-blocking.  7 matches the
# aggregator's pass/borderline boundary (`derive_verdict`).
DEFAULT_GATE_SCORE = 7


def _score(value) -> Optional[float]:
    """Extract a numeric DP score from either v7's dict or a bare number."""
    if isinstance(value, Mapping):
        value = value.get("score")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _result_for(record: Mapping) -> Mapping:
    nested = record.get("result")
    return nested if isinstance(nested, Mapping) else record


def _candidate_id(record: Mapping) -> Optional[str]:
    cid = record.get("candidate_id")
    if cid is None and isinstance(record.get("result"), Mapping):
        cid = record["result"].get("candidate_id")
    return str(cid) if cid is not None else None


def _validate_result_identity(group: Mapping, record: Mapping) -> None:
    result = _result_for(record)

    expected_source = group.get("source_uid")
    actual_source = record.get("source_uid", result.get("source_uid"))
    if actual_source is not None and expected_source is not None and actual_source != expected_source:
        raise ValueError(
            f"candidate {_candidate_id(record)!r} has source_uid={actual_source!r}"
            f"; group {group.get('group_id')!r} uses {expected_source!r}"
        )

    expected_instruction = group.get("instruction")
    actual_instruction = record.get("instruction", result.get("instruction"))
    if actual_instruction is not None and expected_instruction is not None and actual_instruction != expected_instruction:
        raise ValueError(
            f"candidate {_candidate_id(record)!r} instruction does not match "
            f"group {group.get('group_id')!r}"
        )


def _normalise_scores(result: Mapping) -> Dict[str, float]:
    agg = result.get("aggregated") or {}
    raw = agg.get("dp_scores") or result.get("dp_scores") or {}
    scores: Dict[str, float] = {}
    if isinstance(raw, Mapping):
        for dp, value in raw.items():
            score = _score(value)
            if score is not None:
                scores[str(dp)] = score
    return scores


def rank_candidates(
    group: Mapping,
    scored_candidates: Iterable[Mapping],
    gate_score: int = DEFAULT_GATE_SCORE,
) -> List[Dict]:
    """Return candidate diagnostics in deterministic selection order.

    Qualified candidates sort by DP15 descending, then DP1, non-DP15 minimum,
    mean score, and candidate id.  Non-qualified candidates are retained after
    qualified ones for auditability but can never win selection.
    """
    group_candidates = group.get("candidates") or []
    group_ids = [str(c.get("candidate_id")) for c in group_candidates]
    if len(group_ids) != len(set(group_ids)):
        raise ValueError(f"group {group.get('group_id')!r} has duplicate candidate_id")
    if len(group_ids) < 2:
        raise ValueError(
            f"group {group.get('group_id')!r} must contain at least two candidates"
        )

    by_id: Dict[str, Mapping] = {}
    for record in scored_candidates:
        cid = _candidate_id(record)
        if cid is None:
            continue
        if cid in by_id:
            raise ValueError(f"duplicate scored result for candidate {cid!r}")
        _validate_result_identity(group, record)
        by_id[cid] = record

    diagnostics: List[Dict] = []
    for candidate in group_candidates:
        cid = str(candidate["candidate_id"])
        record = by_id.get(cid)
        result = _result_for(record) if record is not None else {}
        agg = result.get("aggregated") or {}
        scores = _normalise_scores(result)
        dp1 = scores.get("DP1_execution")
        dp15 = scores.get(DP15)
        non_dp15 = [v for dp, v in scores.items() if dp != DP15]
        non_dp15_min = min(non_dp15) if non_dp15 else None
        mean = fmean(scores.values()) if scores else None

        valid_result = bool(record is not None) and agg.get("verdict") not in ("errored", None)
        qualified = (
            valid_result
            and dp1 is not None
            and dp1 >= gate_score
            and bool(non_dp15)
            and non_dp15_min >= gate_score
            and dp15 is not None
        )

        diagnostics.append({
            "candidate_id": cid,
            "qualified": qualified,
            "dp15_score": dp15,
            "dp1_score": dp1,
            "non_dp15_min_score": non_dp15_min,
            "mean_score": mean,
            "aggregate_min_score": _score(agg.get("min_score")),
            "preference_rank": candidate.get("preference_rank"),
            "result_present": record is not None,
        })

    def sort_key(item: Mapping):
        return (
            0 if item["qualified"] else 1,
            -(item["dp15_score"] if item["dp15_score"] is not None else float("-inf")),
            -(item["dp1_score"] if item["dp1_score"] is not None else float("-inf")),
            -(item["non_dp15_min_score"] if item["non_dp15_min_score"] is not None else float("-inf")),
            -(item["mean_score"] if item["mean_score"] is not None else float("-inf")),
            item["candidate_id"],
        )

    return sorted(diagnostics, key=sort_key)


def select_best_candidate(
    group: Mapping,
    scored_candidates: Iterable[Mapping],
    gate_score: int = DEFAULT_GATE_SCORE,
) -> Dict:
    """Select one candidate inside a single source/instruction group.

    Returns ``selected_candidate_id=None`` when no candidate passes the gate;
    silently selecting an incorrect edit would make the group metric useless.
    """
    ranked = rank_candidates(group, scored_candidates, gate_score)
    qualified = [item for item in ranked if item["qualified"]]
    selected = qualified[0]["candidate_id"] if qualified else None

    return {
        "group_id": group.get("group_id"),
        "source_uid": group.get("source_uid"),
        "instruction": group.get("instruction"),
        "selected_candidate_id": selected,
        "selection_status": "selected" if selected is not None else "no_qualified_candidate",
        "qualified_candidate_ids": [item["candidate_id"] for item in qualified],
        "ranked_candidate_ids": [item["candidate_id"] for item in ranked],
        "ranked": ranked,
        "gate_score": gate_score,
    }


__all__ = ["rank_candidates", "select_best_candidate", "DEFAULT_GATE_SCORE"]


if __name__ == "__main__":
    group = {
        "group_id": "smoke",
        "source_uid": "s1",
        "instruction": "change hair color",
        "candidates": [
            {"candidate_id": "a", "tgt_path": "a.png"},
            {"candidate_id": "b", "tgt_path": "b.png"},
        ],
    }
    scores = [
        {"candidate_id": "a", "source_uid": "s1", "instruction": "change hair color",
         "result": {"aggregated": {"verdict": "pass", "min_score": 8, "dp_scores": {
             "DP1_execution": {"score": 10}, DP15: {"score": 8},
             "DP4_preserve": {"score": 9}}}}},
        {"candidate_id": "b", "source_uid": "s1", "instruction": "change hair color",
         "result": {"aggregated": {"verdict": "pass", "min_score": 9, "dp_scores": {
             "DP1_execution": {"score": 10}, DP15: {"score": 10},
             "DP4_preserve": {"score": 9}}}}},
    ]
    result = select_best_candidate(group, scores)
    assert result["selected_candidate_id"] == "b", result
    print("candidate_selector smoke OK")