"""Select candidates using the data-selection rating (D, N, E, P)."""
from .rubric_aggregator import DataSelectionDNEPRatingAggregator
import math
import numpy as np


def compute_epsilon_E(E_scores: list[float]) -> float:
    """Compute the bounded E IQR tolerance used after D and N filtering."""
    q1, q3 = np.percentile(E_scores, [25, 75])
    return max(0.02, min(float(q3 - q1), 0.10))


def preferred_indices(ratings: dict[int, tuple]) -> list[int]:
    """Apply the complete data-selection order: D, N, E IQR, then P.

    This belongs in dataset_selector because it is the final stage of the
    data-selection pipeline. RL has its own ordering in reward_selector.py.
    """
    if not ratings:
        return []
    for rating in ratings.values():
        if not isinstance(rating, tuple) or len(rating) != 4:
            raise ValueError("expected (D, N, E, P) ratings")
        if not isinstance(rating[1], int) or rating[1] < 0:
            raise ValueError("N must be a non-negative integer")
        for position in (0, 2, 3):
            value = rating[position]
            if value is not None and (not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError("rating values must be finite or None")

    minimum_D = min(rating[0] for rating in ratings.values())
    survivors = {index: rating for index, rating in ratings.items()
                 if rating[0] == minimum_D}
    minimum_N = min(rating[1] for rating in survivors.values())
    survivors = {index: rating for index, rating in survivors.items()
                 if rating[1] == minimum_N}

    if all(rating[2] is not None for rating in survivors.values()):
        maximum_E = max(rating[2] for rating in survivors.values())
        E_tolerance = compute_epsilon_E([rating[2] for rating in survivors.values()])
        survivors = {index: rating for index, rating in survivors.items()
                     if rating[2] >= maximum_E - E_tolerance - 1e-12}
    if all(rating[3] is not None for rating in survivors.values()):
        maximum_P = max(rating[3] for rating in survivors.values())
        survivors = {index: rating for index, rating in survivors.items()
                     if rating[3] == maximum_P}
    return sorted(survivors)


def select_candidates(candidate_results: dict[int, dict | None], *,
                      Q_threshold: float = 5.0, C_threshold: float = 6.0,
                      E_threshold: float = 6.0, P_threshold: float = 6.0
                      ) -> dict[str, list[int]]:
    """Return Top 1 and the Top 1 among quality-qualified candidates.

    D is the hard maximum-gap filter. Strict qualification is D=0; for
    best_qualified only, one C/E/P question may have a gap <=1 while every
    question remains above the Q floor. N counts distinct atomic questions.
    """
    aggregator = DataSelectionDNEPRatingAggregator(Q_threshold, C_threshold,
                                                    E_threshold, P_threshold)
    ratings, qualified = {}, {}
    for index, entry in candidate_results.items():
        if entry is None:
            continue
        if not isinstance(entry, dict):
            raise TypeError("select_candidates requires atomic candidate result dicts")
        if entry.get("error") or not entry.get("results"):
            continue
        rows = entry["results"]
        rating = aggregator.rating(rows)
        ratings[index] = rating
        entry["rating"] = rating
        gap, deficient_count, _e, _p = rating
        q_floor_met = all(float(row["quality_score"]) >= Q_threshold for row in rows)
        if gap == 0 or (gap <= 1.0 + 1e-12 and deficient_count == 1 and q_floor_met):
            qualified[index] = rating
    return {"best": preferred_indices(ratings),
            "best_qualified": preferred_indices(qualified)}
