"""Aggregate validated atomic-question scores into the Q/H/E/P rubric."""
from typing import Dict, List, Optional


class RubricAggregator:
    """Compute the rubric layers and the score used for candidate selection."""

    def __init__(self, Q_threshold: float = 6.0, H_threshold: float = 7.0) -> None:
        self.Q_threshold = Q_threshold
        self.H_threshold = H_threshold

    def hep_aggregate(self, atomic_question_results: List[Dict]) -> Dict:
        """Return Q/H qualification and the normalized E/P averages."""
        if not atomic_question_results:
            return {
                "Q": {"qualified": False, "threshold": self.Q_threshold},
                "H": {"qualified": False, "threshold": self.H_threshold},
                "E": {"score": None},
                "P": {"score": None},
            }

        return {
            "Q": {
                "qualified": all(
                    question["quality_score"] >= self.Q_threshold
                    for question in atomic_question_results
                ),
                "threshold": self.Q_threshold,
            },
            "H": {
                "qualified": all(
                    question["quality_score"] >= self.H_threshold
                    for question in atomic_question_results
                    if question["hep_usage"]["correctness_hard_gate"]
                ),
                "threshold": self.H_threshold,
            },
            "E": {"score": self._aggregate_usage(atomic_question_results, "edit_visual_quality")},
            "P": {"score": self._aggregate_usage(atomic_question_results, "preserve_quality")},
        }

    @staticmethod
    def score(hep: Dict) -> Dict[str, bool | float | None]:
        """Return Q/H qualification and E/P scores for candidate selection."""
        return {
            "Q": hep["Q"]["qualified"],
            "H": hep["H"]["qualified"],
            "E": hep["E"]["score"],
            "P": hep["P"]["score"],
        }

    @staticmethod
    def _aggregate_usage(atomic_question_results: List[Dict], usage: str) -> Optional[float]:
        scores = [
            question["quality_score"]
            for question in atomic_question_results
            if question["hep_usage"][usage]
        ]
        return sum(scores) / len(scores) / 10.0 if scores else None
