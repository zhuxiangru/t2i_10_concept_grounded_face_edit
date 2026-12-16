"""Select all complete candidates and qualified candidates with one shared ranking."""
from .preference import preferred_indices
from .rubric_aggregator import RubricAggregator


def select_candidates(candidate_results: dict[int, dict | None], *,
                      Q_threshold: float = 5.0, C_threshold: float = 6.0,
                      E_threshold: float = 6.0, P_threshold: float = 6.0
                      ) -> dict[str, list[int]]:
    """Rank candidates; tolerate one <=1-point defect as MLLM score-noise buffer.

    Ranking uses only rating() computed from each candidate's atomic answers:
    (maximum gap, deficient-question count, E mean, P mean). Saved score or rating
    fields are not selection inputs. Strict quality still means zero gap. Tolerance
    never waives the Q floor or changes the underlying per-question pass/fail scores.
    """
    aggregator = RubricAggregator(Q_threshold, C_threshold, E_threshold, P_threshold)
    ratings = {}
    qualified_ratings = {}
    for index, entry in candidate_results.items():
        if entry is None:
            continue
        if not isinstance(entry, dict):
            raise TypeError("select_candidates requires atomic candidate result dicts")
        if entry.get("error") or not entry.get("results"):
            continue
        answers = entry["results"]
        rating = aggregator.rating(answers)
        ratings[index] = rating
        gap, deficient_count, _e, _p = rating
        q_floor_met = all(row["quality_score"] >= Q_threshold for row in answers)
        # D=0 is strict qualification. The single-defect path is an operational
        # tolerance for noisy MLLM scores, not a change to the quality threshold.
        if gap == 0 or (gap <= 1.0 + 1e-12 and deficient_count == 1 and q_floor_met):
            qualified_ratings[index] = rating
    return {
        "best": preferred_indices(ratings),
        "best_qualified": preferred_indices(qualified_ratings),
    }
