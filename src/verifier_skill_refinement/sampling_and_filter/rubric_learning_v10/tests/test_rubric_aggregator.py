"""Q/H thresholds and normalized E/P means on validated question results."""
import pytest

from src.orchestrator.rubric_aggregator import RubricAggregator


@pytest.mark.parametrize('background_score,expected', [
    (7.5, {"Q": True, "H": True, "E": 0.9, "P": 0.775}),
    (3.0, {"Q": False, "H": True, "E": 0.9, "P": 0.55}),
])
def test_aggregation(background_score, expected):
    rows = [
        {"quality_score": score, "hep_usage": {
            "correctness_hard_gate": hard, "edit_visual_quality": edit, "preserve_quality": preserve,
        }}
        for score, hard, edit, preserve in [
            (9, True, True, False), (8, True, False, True), (background_score, False, False, True),
        ]
    ]
    aggregator = RubricAggregator()
    hep = aggregator.hep_aggregate(rows)
    assert hep == {
        "Q": {"qualified": expected["Q"], "threshold": 6.0},
        "H": {"qualified": expected["H"], "threshold": 7.0},
        "E": {"score": pytest.approx(expected["E"])},
        "P": {"score": pytest.approx(expected["P"])},
    }
    assert aggregator.score(hep) == pytest.approx(expected)


def test_empty_question_results_do_not_qualify():
    assert RubricAggregator().hep_aggregate([]) == {
        "Q": {"qualified": False, "threshold": 6.0},
        "H": {"qualified": False, "threshold": 7.0},
        "E": {"score": None},
        "P": {"score": None},
    }
