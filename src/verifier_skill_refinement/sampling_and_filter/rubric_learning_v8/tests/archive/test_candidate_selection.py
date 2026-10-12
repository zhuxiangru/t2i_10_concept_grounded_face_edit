"""Selection-layer tests: gating, DP15 ranking, group integrity, metrics."""
from __future__ import annotations

import json

import pytest

from rubric_learning_v7.orchestrator.candidate_selector import (
    DEFAULT_GATE_SCORE,
    rank_candidates,
    select_best_candidate,
)
from rubric_learning_v7.scripts.eval_candidate_selection import evaluate
from rubric_learning_v7.scripts.run_candidate_groups import _row_is_complete
from rubric_learning_v7.validators.candidate_group_validator import (
    validate_candidate_group,
    validate_manifests,
)
from rubric_learning_v7.validators.crop_judge_validator import validate_dp15_judge

DP15 = "DP15_minimal_edit"

INSTRUCTION = "give the man a subtle smile"


def _group(candidate_ids=("gen1", "gen2", "gen3"), **extra):
    group = {
        "group_id": "g1",
        "split": "test",
        "source_uid": "s1",
        "src_path": "/tmp/src.png",
        "instruction": INSTRUCTION,
        "candidates": [
            {"candidate_id": cid, "tgt_path": f"/tmp/{cid}.png"} for cid in candidate_ids
        ],
    }
    group.update(extra)
    return group


def _scored(candidate_id, dp15, dp1=10, others=None, verdict="pass"):
    scores = {"DP1_execution": {"score": dp1}, DP15: {"score": dp15}}
    for dp, value in (others or {"DP4_preserve": 9}).items():
        scores[dp] = {"score": value}
    non_dp15 = [v["score"] for dp, v in scores.items() if dp != DP15]
    return {
        "candidate_id": candidate_id,
        "source_uid": "s1",
        "instruction": INSTRUCTION,
        "result": {
            "aggregated": {
                "verdict": verdict,
                "min_score": min(v["score"] for v in scores.values()),
                "dp_scores": scores,
                "_non_dp15_min": min(non_dp15),
            }
        },
    }


# --- ranking / gating -------------------------------------------------------


def test_dp15_ranks_among_gate_survivors():
    """The least-intrusive correct edit wins, not the highest overall score."""
    group = _group()
    scored = [
        _scored("gen1", dp15=6, dp1=10, others={"DP4_preserve": 10}),
        _scored("gen2", dp15=10, dp1=8, others={"DP4_preserve": 8}),
        _scored("gen3", dp15=8, dp1=10, others={"DP4_preserve": 9}),
    ]
    result = select_best_candidate(group, scored)
    # gen1 has the best non-DP15 scores but over-intervened; gen2 wins on DP15.
    assert result["selected_candidate_id"] == "gen2"
    assert result["ranked_candidate_ids"] == ["gen2", "gen3", "gen1"]
    assert result["selection_status"] == "selected"


def test_gate_rejects_incorrect_edit_even_with_perfect_dp15():
    """An unexecuted instruction cannot win by being minimally intrusive.

    A blank copy of the source scores DP15=10 precisely because it changed
    nothing -- gating on DP1 first is what stops "do nothing" from winning.
    """
    group = _group(candidate_ids=("gen1", "gen2"))
    scored = [
        _scored("gen1", dp15=10, dp1=4),   # did not execute the instruction
        _scored("gen2", dp15=7, dp1=10),
    ]
    result = select_best_candidate(group, scored)
    assert result["selected_candidate_id"] == "gen2"
    assert result["qualified_candidate_ids"] == ["gen2"]
    ranked = {item["candidate_id"]: item for item in result["ranked"]}
    assert ranked["gen1"]["qualified"] is False
    # Retained for auditability, but sorted behind every qualified candidate.
    assert result["ranked_candidate_ids"][-1] == "gen1"


def test_non_dp15_dimension_below_gate_disqualifies():
    group = _group(candidate_ids=("gen1", "gen2"))
    scored = [
        _scored("gen1", dp15=10, dp1=10, others={"DP4_preserve": 3}),
        _scored("gen2", dp15=7, dp1=10, others={"DP4_preserve": 9}),
    ]
    result = select_best_candidate(group, scored)
    assert result["selected_candidate_id"] == "gen2"


def test_no_qualified_candidate_returns_none():
    """Never silently promote an incorrect edit to winner."""
    group = _group(candidate_ids=("gen1", "gen2"))
    scored = [_scored("gen1", dp15=10, dp1=2), _scored("gen2", dp15=9, dp1=3)]
    result = select_best_candidate(group, scored)
    assert result["selected_candidate_id"] is None
    assert result["selection_status"] == "no_qualified_candidate"
    assert result["qualified_candidate_ids"] == []


def test_missing_dp15_score_disqualifies():
    """No ranking key means the candidate is unrankable, not the best."""
    group = _group(candidate_ids=("gen1", "gen2"))
    incomplete = _scored("gen1", dp15=10)
    del incomplete["result"]["aggregated"]["dp_scores"][DP15]
    result = select_best_candidate(group, [incomplete, _scored("gen2", dp15=7)])
    assert result["selected_candidate_id"] == "gen2"


def test_tie_break_is_deterministic_and_not_order_dependent():
    """Equal DP15 must not resolve by whichever result arrived first."""
    group = _group()
    forward = [
        _scored("gen1", dp15=9, dp1=9),
        _scored("gen2", dp15=9, dp1=10),
        _scored("gen3", dp15=9, dp1=8),
    ]
    result_a = select_best_candidate(group, forward)
    result_b = select_best_candidate(group, list(reversed(forward)))
    assert result_a["ranked_candidate_ids"] == result_b["ranked_candidate_ids"]
    # DP15 ties fall through to DP1, so gen2 wins on merit, not arrival order.
    assert result_a["selected_candidate_id"] == "gen2"


def test_gate_score_is_configurable():
    group = _group(candidate_ids=("gen1", "gen2"))
    scored = [_scored("gen1", dp15=10, dp1=6), _scored("gen2", dp15=5, dp1=10)]
    assert select_best_candidate(group, scored)["selected_candidate_id"] == "gen2"
    lenient = select_best_candidate(group, scored, gate_score=6)
    assert lenient["selected_candidate_id"] == "gen1"


def test_cross_group_result_is_rejected():
    """A result from another source must never be ranked into this group."""
    group = _group(candidate_ids=("gen1", "gen2"))
    foreign = _scored("gen1", dp15=10)
    foreign["source_uid"] = "SOMEONE_ELSE"
    with pytest.raises(ValueError, match="source_uid"):
        rank_candidates(group, [foreign, _scored("gen2", dp15=7)])


def test_duplicate_scored_result_is_rejected():
    group = _group(candidate_ids=("gen1", "gen2"))
    with pytest.raises(ValueError, match="duplicate"):
        rank_candidates(group, [_scored("gen1", dp15=9), _scored("gen1", dp15=4)])


def test_single_candidate_group_is_rejected():
    with pytest.raises(ValueError, match="at least two"):
        rank_candidates(_group(candidate_ids=("gen1",)), [_scored("gen1", dp15=9)])


# --- validators -------------------------------------------------------------


def test_dp15_validator_requires_minimal_edit_score():
    """The field the SOP previously never asked for is now mandatory."""
    base = {
        "verdict": "violation",
        "certainty": "certain",
        "visual_observation": "background sharpened globally",
        "reasoning": "edit exceeded scope",
        "heatmap_concentration": "background_spread",
        "fixed_structures_stable": False,
    }
    ok, _, error = validate_dp15_judge(dict(base))
    assert not ok
    assert "minimal_edit_score" in error

    ok, result, error = validate_dp15_judge(dict(base, minimal_edit_score=4))
    assert ok, error
    assert result["minimal_edit_score"] == 4


def test_group_validator_rejects_duplicate_candidate_ids():
    group = _group(candidate_ids=("gen1", "gen1"))
    errors = validate_candidate_group(group)
    assert any("unique" in e for e in errors)


def test_source_uid_leakage_across_splits_is_rejected():
    train = [_group()]
    test = [dict(_group(), group_id="g2", split="test")]
    train[0]["split"] = "train"
    errors = validate_manifests(train, test)
    assert any("leaks across train/test" in e for e in errors)


# --- runner resume ----------------------------------------------------------


def test_row_without_dp15_is_not_treated_as_complete():
    """Resume must retry rows missing the ranking key, not skip them."""
    complete = {
        "group_id": "g1", "candidate_id": "gen1",
        "result": {"aggregated": {"verdict": "pass", "dp_scores": {
            "DP1_execution": {"score": 9}, DP15: {"score": 8}}}},
    }
    assert _row_is_complete(complete)

    no_dp15 = json.loads(json.dumps(complete))
    del no_dp15["result"]["aggregated"]["dp_scores"][DP15]
    assert not _row_is_complete(no_dp15)

    errored = json.loads(json.dumps(complete))
    errored["result"]["aggregated"]["verdict"] = "errored"
    assert not _row_is_complete(errored)

    assert not _row_is_complete({"group_id": "g1", "candidate_id": "gen1",
                                 "error": "Phase A failed"})


# --- evaluation metrics -----------------------------------------------------


def test_eval_top1_and_pairwise_accuracy():
    groups = [_group()]
    decision = select_best_candidate(
        groups[0],
        [_scored("gen1", dp15=6), _scored("gen2", dp15=10), _scored("gen3", dp15=8)],
    )
    # Human agrees gen2 is best, and orders gen3 above gen1 -- a perfect match.
    labels = {"g1": {"gen2": 1, "gen3": 2, "gen1": 3}}
    report = evaluate(groups, {"g1": decision}, labels, DEFAULT_GATE_SCORE)
    assert report["top1_accuracy"] == 1.0
    assert report["pairwise_accuracy"] == 1.0

    # Human ranks gen3 best instead: top-1 misses, but the DP15 order still
    # agrees on 2 of 3 pairs.  This is the case top-1 alone reports as a flat
    # zero even though the ranking is mostly right.
    shifted = {"g1": {"gen3": 1, "gen2": 2, "gen1": 3}}
    report = evaluate(groups, {"g1": decision}, shifted, DEFAULT_GATE_SCORE)
    assert report["top1_accuracy"] == 0.0
    assert report["pairwise_accuracy"] == pytest.approx(2 / 3)

    # A full reversal, by contrast, scores zero on both.
    flipped = {"g1": {"gen1": 1, "gen3": 2, "gen2": 3}}
    report = evaluate(groups, {"g1": decision}, flipped, DEFAULT_GATE_SCORE)
    assert report["top1_accuracy"] == 0.0
    assert report["pairwise_accuracy"] == 0.0


def test_eval_rejects_group_with_missing_scored_candidate():
    """A partially scored group must not quietly shrink the denominator."""
    groups = [_group()]
    decision = select_best_candidate(
        groups[0],
        [_scored("gen1", dp15=6), _scored("gen2", dp15=10), _scored("gen3", dp15=8)],
    )
    decision["ranked"] = [r for r in decision["ranked"] if r["candidate_id"] != "gen3"]
    with pytest.raises(ValueError, match="no scored result"):
        evaluate(groups, {"g1": decision}, {}, DEFAULT_GATE_SCORE)


def test_eval_rejects_unknown_group_in_selection():
    with pytest.raises(ValueError, match="unknown group"):
        evaluate([_group()], {"ghost": {"group_id": "ghost"}}, {}, DEFAULT_GATE_SCORE)


def test_eval_without_labels_reports_coverage_only():
    groups = [_group()]
    decision = select_best_candidate(
        groups[0],
        [_scored("gen1", dp15=6), _scored("gen2", dp15=10), _scored("gen3", dp15=8)],
    )
    report = evaluate(groups, {"g1": decision}, {}, DEFAULT_GATE_SCORE)
    assert report["top1_accuracy"] is None
    assert report["pairwise_accuracy"] is None
    assert report["selected"] == 1