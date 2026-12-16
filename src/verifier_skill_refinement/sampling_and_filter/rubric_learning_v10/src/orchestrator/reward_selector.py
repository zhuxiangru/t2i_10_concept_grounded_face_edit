"""Rank-based scalar rewards for RL image-editing candidate groups.

This module is intentionally separate from dataset_selector.py and
preference.py. Data selection uses operational gates and its own E/P ordering;
RL compares every successfully scored candidate by a fixed target-gap tuple.
"""
from collections.abc import Mapping
import math
from numbers import Real
from typing import Any


def select_candidates_rl_reward(
    candidate_results: Mapping[int, Mapping[str, Any] | None],
    *,
    Q_threshold: float = 8.0,
    C_threshold: float = 8.0,
    E_threshold: float = 8.0,
    P_threshold: float = 8.0,
) -> list[float]:
    """Order a candidate group and assign normalized ordinal rewards.

    For each atomic question, Q_threshold is always applicable; the C/E/P
    threshold for each flagged dimension is also applicable. Its gap is the
    positive difference between the highest applicable threshold and its
    ``quality_score``. A question tagged with multiple dimensions is counted
    once. Sort scored candidates by the
    lexicographic key ``(maximum gap, number of questions with a gap, sum of
    gaps)``; lower is better. No Q/C/E/P qualification gate is applied here:
    a group whose scores are all low can still provide relative learning signal.

    The sorted positions are mapped linearly to [0, 1]: best is 1, worst is 0,
    and tied candidates receive the reward at their average occupied rank. If
    every candidate has the same key, all receive 0.5; ordinary GRPO group
    centering then yields no relative advantage. Evaluation failures or
    incomplete candidates receive 0 and are placed after scored candidates.

    Args:
        candidate_results: Candidate index to a single-candidate result. Each
            result must contain per-question atomic answers in ``results``.
        Q_threshold, C_threshold, E_threshold, P_threshold: Per-question
            thresholds on the 0..10 score scale. Each defaults to 8.

    Returns:
        A list with one scalar reward per candidate, aligned with the insertion
        order of ``candidate_results``. Ties receive equal rewards. GRPO can
        handle groups with identical rewards without a separate update flag.
    """
    thresholds = (Q_threshold, C_threshold, E_threshold, P_threshold)
    if any(
        not isinstance(value, Real) or isinstance(value, bool)
        or not math.isfinite(float(value)) or not 0.0 <= float(value) <= 10.0
        for value in thresholds
    ):
        raise ValueError("Q/C/E/P thresholds must be finite numbers in [0, 10]")

    comparison_keys: dict[int, tuple[float, int, float]] = {}
    excluded: dict[int, str] = {}
    dimension_thresholds = (
        ("correctness", float(C_threshold)),
        ("edit_visual_quality", float(E_threshold)),
        ("preserve_quality", float(P_threshold)),
    )

    for index, candidate in candidate_results.items():
        if candidate is None:
            excluded[index] = "missing_candidate_result"
            continue
        if not isinstance(candidate, Mapping):
            raise TypeError(f"candidate {index} result must be a mapping or None")
        if candidate.get("error"):
            excluded[index] = "candidate_error"
            continue
        rows = candidate.get("results")
        if not isinstance(rows, list) or not rows:
            excluded[index] = "missing_question_results"
            continue

        gaps = []
        for row_number, row in enumerate(rows):
            if not isinstance(row, Mapping):
                raise TypeError(f"candidate {index} results[{row_number}] must be a mapping")
            usage = row.get("cep_usage")
            if not isinstance(usage, Mapping):
                raise ValueError(
                    f"candidate {index} results[{row_number}] has no valid cep_usage"
                )
            applicable_thresholds = [float(Q_threshold)]
            applicable_thresholds.extend(
                threshold for dimension, threshold in dimension_thresholds
                if usage.get(dimension) is True
            )

            score = row.get("quality_score")
            if (not isinstance(score, Real) or isinstance(score, bool)
                    or not math.isfinite(float(score))
                    or not 0.0 <= float(score) <= 10.0):
                raise ValueError(
                    f"candidate {index} results[{row_number}].quality_score must be in [0, 10]"
                )
            gaps.append(max(0.0, max(applicable_thresholds) - float(score)))

        comparison_keys[index] = (
            max(gaps, default=0.0),
            sum(gap > 0.0 for gap in gaps),
            sum(gaps),
        )

    scored = sorted(comparison_keys, key=lambda index: (comparison_keys[index], index))
    failed = sorted(excluded)
    ordered_indices = scored + failed

    # Keep scored ties intact. All unevaluable candidates form the last tie
    # group and receive the minimum reward.
    tie_groups: list[list[int]] = []
    previous_key = None
    for index in scored:
        key = comparison_keys[index]
        if previous_key is None or key != previous_key:
            tie_groups.append([index])
            previous_key = key
        else:
            tie_groups[-1].append(index)
    if failed:
        tie_groups.append(failed)

    rewards: dict[int, float] = {}
    total = len(ordered_indices)
    position = 0
    for group in tie_groups:
        group_size = len(group)
        if group == failed and failed:
            reward = 0.0
        elif total <= 1:
            reward = 0.5
        else:
            average_position = position + (group_size - 1) / 2.0
            reward = 1.0 - average_position / (total - 1)
        for index in group:
            rewards[index] = reward
        position += group_size

    return [rewards[index] for index in candidate_results]
