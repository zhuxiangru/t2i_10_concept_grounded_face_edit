"""Deterministic set selection: min max-gap, fewer deficient questions, E band, then P."""
import numpy as np

SELECTION_VERSION = "max_gap_single_defect_e_band_p_v2"


def compute_epsilon_E(E_scores: list[float]) -> float:
    """E is in 0..1; clamp the IQR to [0.02, 0.1]."""
    q1, q3 = np.percentile(E_scores, [25, 75])
    return max(0.02, min(float(q3 - q1), 0.1))


def preferred_indices(ratings: dict[int, tuple]) -> list[int]:
    """Input index -> (max_gap, deficient_question_count, E_mean, P_mean)."""
    if not ratings:
        return []
    if any(len(r) != 4 or any(not (j >= 2 and v is None) and
                            (not isinstance(v, (int, float, np.number)) or not np.isfinite(v))
                        for j, v in enumerate(r))
           for r in ratings.values()):
        raise ValueError("expected finite (max_gap, deficient_count, E, P) ratings")
    minimum_gap = min(r[0] for r in ratings.values())
    candidates = {i: r for i, r in ratings.items() if r[0] == minimum_gap}
    minimum_defects = min(r[1] for r in candidates.values())
    candidates = {i: r for i, r in candidates.items() if r[1] == minimum_defects}
    # Compare a dimension only when all remaining candidates have it.
    # Normal candidates share one question set; mixed historical coverage also
    # must not gain an advantage from a fabricated high or low score.
    if all(r[2] is not None for r in candidates.values()):
        e_scores = [r[2] for r in candidates.values()]
        threshold = max(e_scores) - compute_epsilon_E(e_scores)
        candidates = {i: r for i, r in candidates.items() if r[2] >= threshold - 1e-12}
    if all(r[3] is not None for r in candidates.values()):
        peak = max(r[3] for r in candidates.values())
        candidates = {i: r for i, r in candidates.items() if r[3] == peak}
    return sorted(candidates)
