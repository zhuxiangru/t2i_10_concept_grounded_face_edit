"""Independent rating aggregators for data selection and RL reward."""

from typing import Dict, List, Optional


class DataSelectionDNEPRatingAggregator:
    """Compute the data-selection rating ``(D, N, E, P)``.

    D is the largest per-question gap to the applicable Q/C/E/P threshold;
    N is the number of distinct questions with a positive gap.  D is the
    hard quality filter and N is the limited single-question noise tolerance.
    Only after those two filters do dataset_selector.py use the E IQR band and P.
    """

    def __init__(self, Q_threshold: float = 5.0, C_threshold: float = 6.0,
                 E_threshold: float = 6.0, P_threshold: float = 6.0) -> None:
        self.Q_threshold = Q_threshold
        self.C_threshold = C_threshold
        self.E_threshold = E_threshold
        self.P_threshold = P_threshold

    def rating(self, rows: List[Dict]) -> tuple[float, int, Optional[float], Optional[float]]:
        if not rows:
            raise ValueError("cannot rate empty atomic answers")
        per_question_gaps = []
        for row in rows:
            usage = row["cep_usage"]
            applicable_thresholds = [self.Q_threshold]
            applicable_thresholds.extend(threshold for dimension, threshold in (
                ("correctness", self.C_threshold),
                ("edit_visual_quality", self.E_threshold),
                ("preserve_quality", self.P_threshold),
            ) if usage.get(dimension) is True)
            applicable_threshold = max(applicable_thresholds)
            quality_score = float(row["quality_score"])
            question_gap = max(0.0, applicable_threshold - quality_score)
            per_question_gaps.append(question_gap)

        maximum_threshold_gap = max(per_question_gaps, default=0.0)
        deficient_question_count = sum(gap > 0.0 for gap in per_question_gaps)
        edit_visual_quality_mean = self._mean(rows, "edit_visual_quality")
        preserve_quality_mean = self._mean(rows, "preserve_quality")

        # This tuple is deliberately ordered as (D, N, E, P).  D and N are
        # the quality filtering stages; dataset_selector.py applies E's IQR band
        # and then P only after those stages have reduced the candidate set.
        return (maximum_threshold_gap, deficient_question_count,
                edit_visual_quality_mean, preserve_quality_mean)

    @staticmethod
    def _mean(rows: List[Dict], dimension: str) -> Optional[float]:
        values = [row["quality_score"] for row in rows
                  if row["cep_usage"][dimension]]
        return sum(values) / len(values) / 10.0 if values else None


class RewardQuestionGapRatingAggregator:
    """Return (maximum gap, deficient question count, total gap).

    The result contains no Q/C/E/P aggregates. Every question uses the same
    reward target ``Q_threshold``; CEP tags and dimension thresholds are not
    read by this aggregator. The three gaps are a pairwise reward ordering
    signal, independent of data-selection qualification.
    """

    def __init__(self, Q_threshold: float = 8.0, C_threshold: float = 8.0,
                 E_threshold: float = 8.0, P_threshold: float = 8.0) -> None:
        # Keep the old keyword parameters for caller compatibility, but reward
        # deliberately has one common target and does not inspect Q/C/E/P tags.
        self.Q_threshold = Q_threshold

    def rating(self, rows: List[Dict]) -> tuple[float, int, float]:
        if not rows:
            raise ValueError("cannot rate empty atomic answers")
        per_question_gaps = []
        for row in rows:
            quality_score = float(row["quality_score"])
            question_gap = max(0.0, self.Q_threshold - quality_score)
            per_question_gaps.append(question_gap)

        maximum_gap = max(per_question_gaps, default=0.0)
        deficient_question_count = sum(gap > 0.0 for gap in per_question_gaps)
        total_gap = sum(per_question_gaps)

        # This is the complete reward comparison key.  It is unrelated to the
        # data-selection (D, N, E, P) tuple and intentionally has no E/P means.
        return maximum_gap, deficient_question_count, total_gap
