"""Q-H-E-P Layered Selection for Training Data

Implements the four-layer lexicographic selection method:
  Q (Quality baseline) > H (Hard gate) > E (Edit quality) > P (Preserve quality)

Based on QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md
"""
from __future__ import annotations

from typing import Dict, List, Optional


def compute_epsilon_E(
    E_scores: List[float],
    alpha: float = 1.0,
    min_epsilon: float = 0.02,
    max_epsilon: float = 0.1,
) -> float:
    """Compute dynamic tolerance for E layer using IQR-based robust statistics.

    Formula: ε_E = α · IQR, where IQR = Q3 - Q1 (Interquartile Range)
    Clamped to [min_epsilon, max_epsilon] for safety.

    Theoretical Justification:
    - IQR (Interquartile Range) is a classical robust measure of statistical dispersion
      that is insensitive to outliers, unlike range (max - min).
    - Tukey's Fence (Tukey, 1977): Uses 1.5×IQR as the standard threshold for
      outlier detection in exploratory data analysis.
    - In normal distribution: IQR ≈ 1.35σ, providing a stable dispersion estimate.
    - For ε-near-optimal selection (E ≥ E_max - ε), using IQR ensures tolerance
      adapts to the "typical" score spread rather than extreme outliers.

    Parameter Selection:
    - α = 1.0 (default): Conservative choice, tolerance equals IQR itself.
      Suitable for datasets with moderate dispersion.
    - α = 1.5: Corresponds to Tukey's classical fence standard.
      More permissive, allows broader near-optimal set.

    Args:
        E_scores: List of E scores from candidates (0.0-1.0 scale)
        alpha: IQR multiplier (default 1.0). Use 1.5 for Tukey's fence standard.
        min_epsilon: Minimum tolerance (default 0.02 = 2%), safety lower bound
        max_epsilon: Maximum tolerance (default 0.1 = 10%), safety upper bound

    Returns:
        Computed epsilon value

    Examples:
        >>> compute_epsilon_E([0.70, 0.75, 0.80, 0.90])
        # IQR = Q3(0.85) - Q1(0.725) ≈ 0.125
        # ε = 1.0 × 0.125 = 0.125 → clamped to 0.1 (max_epsilon)

        >>> compute_epsilon_E([0.85, 0.86, 0.87, 0.88, 0.89, 0.90])
        # IQR = Q3(0.8925) - Q1(0.86) ≈ 0.0325
        # ε = 1.0 × 0.0325 = 0.0325

        >>> compute_epsilon_E([0.50, 0.85, 0.86, 0.87, 0.88, 0.90])
        # IQR ignores the outlier 0.50, giving stable tolerance
        # IQR ≈ 0.04, ε = 0.04 (robust against outliers)

    References:
        Tukey, J. W. (1977). Exploratory Data Analysis. Addison-Wesley.
    """
    if not E_scores or len(E_scores) == 1:
        return min_epsilon

    # Compute IQR (Interquartile Range) = Q3 - Q1
    # Uses linear interpolation between closest ranks (NumPy default method)
    import numpy as np
    Q1 = np.percentile(E_scores, 25)
    Q3 = np.percentile(E_scores, 75)
    IQR = Q3 - Q1

    # ε = α × IQR
    epsilon = alpha * IQR

    # ============================================================================
    # 历史方法（已废弃，仅作记录）:
    # 旧的range-based计算方法（2026-09-15之前使用）:
    #   E_range = max(E_scores) - min(E_scores)
    #   epsilon = 0.1 * E_range  # α=0.1 固定，无理论依据
    #
    # 问题：
    # - 缺乏理论依据（"10%"是任意选择）
    # - 对离群值极其敏感（一个异常低分会使range剧增）
    # - 不一致的行为（相同的α在不同分布下效果差异巨大）
    #
    # 替换原因：
    # - IQR是经典稳健统计量（Tukey, 1977）
    # - 对离群值稳健（breakdown point: 25%）
    # - α=1.0或1.5有明确的统计学意义（Tukey's Fence）
    # ============================================================================

    # Clamp to [min_epsilon, max_epsilon] for safety
    return max(min_epsilon, min(epsilon, max_epsilon))


def select_for_training_data_v2(
    candidates: List[Dict],
    prompt: str = "",
    Q_threshold: float = 6.0,
    H_threshold: float = 7.0,
    alpha_E: float = 1.0,
    alpha_P: float = 1.0,
    return_all_tied: bool = False,
    verbose: bool = False,
) -> Optional[Dict] | List[Dict]:
    """Four-layer Lexicographic selection with IQR-based dynamic tolerance.

    Priority: Q > H > E > P

    Layer 0: Quality Baseline (Q) - ALL atomic checks must score >= Q_threshold
    Layer 1: Hard Gate (H) - ALL hard_gate checks must qualify
    Layer 2: Edit Quality (E) - Select ε-near-optimal set: E >= E_max - ε_E
                                where ε_E = α_E × IQR_E (robust tolerance)
    Layer 3: Preserve Quality (P) - Select ε-near-optimal set: P >= P_max - ε_P
                                    where ε_P = α_P × IQR_P

    IQR-based Tolerance (ε_E and ε_P):
    - Uses Interquartile Range (IQR = Q3 - Q1) instead of range (max - min)
    - IQR is robust against outliers, providing stable tolerance estimation
    - Based on Tukey's Fence standard (α = 1.5 for classical outlier detection)
    - Default α = 1.0 is conservative; α = 1.5 allows broader near-optimal sets

    Args:
        candidates: List of judged candidate records with 'aggregated' field
        prompt: Original instruction (for logging)
        Q_threshold: Baseline quality threshold for ALL checks (default 6.0)
        H_threshold: Hard gate threshold for [H] checks (default 7.0)
        alpha_E: E tolerance coefficient for IQR (default 1.0, use 1.5 for Tukey's fence)
        alpha_P: P tolerance coefficient for IQR (default 1.0, use 1.5 for Tukey's fence)
        return_all_tied: If True, return all P-near-optimal candidates
        verbose: If True, print selection process details

    Returns:
        - If return_all_tied=False: Single winner candidate (or None if no usable)
        - If return_all_tied=True: List of tied candidates (or empty list)

    Example:
        >>> candidates = [judge_one(img, prompt) for img in images]
        >>> winner = select_for_training_data_v2(candidates, prompt)
        >>> if winner is None:
        ...     print("No usable candidates - skip this training sample")
        ... else:
        ...     use_for_training(winner)
    """
    if not candidates:
        if verbose:
            print("No candidates provided")
        return [] if return_all_tied else None

    # === Layer 0: Quality Baseline (Q) ===
    C_Q = []
    for c in candidates:
        # Check if Q layer is present (v9+) or fallback to checking manually
        if "Q" in c.get("aggregated", {}):
            if c["aggregated"]["Q"]["qualified"]:
                C_Q.append(c)
        else:
            # Fallback: manually check all atomic checks >= Q_threshold
            all_checks_pass = all(
                check.get("quality_score", 0) >= Q_threshold
                for check in c.get("atomic_check_results", [])
            )
            if all_checks_pass:
                C_Q.append(c)

    if verbose:
        print(f"[Q Layer] {len(candidates)} → {len(C_Q)} candidates")
        if len(C_Q) < len(candidates):
            failed = [c.get("candidate_id", "?") for c in candidates if c not in C_Q]
            print(f"  Rejected: {failed} (baseline quality < {Q_threshold})")

    if not C_Q:
        if verbose:
            print("✗ No candidates pass Q layer")
        return [] if return_all_tied else None

    # === Layer 1: Hard Gate (H) ===
    C_H = [c for c in C_Q if c.get("aggregated", {}).get("H", {}).get("qualified")]

    if verbose:
        print(f"[H Layer] {len(C_Q)} → {len(C_H)} candidates")
        if len(C_H) < len(C_Q):
            failed = [c.get("candidate_id", "?") for c in C_Q if c not in C_H]
            print(f"  Rejected: {failed} (hard gate failures)")

    if not C_H:
        if verbose:
            print("✗ No candidates pass H layer")
        return [] if return_all_tied else None

    # === Layer 2: Edit Quality (E) - ε-near-optimal set ===
    #
    # E层筛选 - 基于IQR的ε计算
    #
    # 理论依据:
    # - IQR (Interquartile Range) = Q3 - Q1，是稳健的统计分散度量
    # - Tukey's Fence: 使用1.5×IQR作为离群值检测标准 (Tukey, 1977)
    # - 在正态分布中，IQR ≈ 1.35σ
    # - 相比range (max-min)，IQR对离群值稳健
    #
    # 参数选择:
    # - α_E = 1.0 (default): 保守选择，容差等于IQR本身
    # - α_E = 1.5: 对应经典的Tukey's fence标准
    #
    E_scores = [c.get("aggregated", {}).get("E", {}).get("score") for c in C_H]

    # Handle None scores (no E checks)
    E_scores_valid = [s for s in E_scores if s is not None]
    if not E_scores_valid:
        if verbose:
            print("[E Layer] No E scores available, using all H-qualified candidates")
        C_E = C_H
    else:
        E_max = max(E_scores_valid)
        epsilon_E = compute_epsilon_E(E_scores_valid, alpha=alpha_E)
        threshold_E = E_max - epsilon_E

        C_E = [
            c for c in C_H
            if c.get("aggregated", {}).get("E", {}).get("score") is not None
            and c.get("aggregated", {}).get("E", {}).get("score") >= threshold_E
        ]

        if verbose:
            print(f"[E Layer] {len(C_H)} → {len(C_E)} candidates")
            print(f"  E_max={E_max:.3f}, ε_E={epsilon_E:.3f}, threshold={threshold_E:.3f}")

    if not C_E:
        if verbose:
            print("✗ No candidates in E near-optimal set")
        return [] if return_all_tied else None

    # === Layer 3: Preserve Quality (P) - ε-near-optimal set ===
    #
    # P层筛选 - 基于IQR的ε计算 (同E层理论依据)
    #
    # 使用IQR而非固定ε=0.02，确保P层容差也具有统计稳健性
    # - α_P = 1.0 (default): 保守选择
    # - α_P = 1.5: Tukey's fence标准，更宽松
    #
    P_scores = [c.get("aggregated", {}).get("P", {}).get("score") for c in C_E]
    P_scores_valid = [s for s in P_scores if s is not None]

    if not P_scores_valid:
        # No P scores, return first candidate or all candidates
        if verbose:
            print("[P Layer] No P scores available")
        return C_E if return_all_tied else C_E[0]

    P_max = max(P_scores_valid)

    if return_all_tied:
        # Return all P-ε-near-optimal candidates using IQR-based tolerance
        epsilon_P = compute_epsilon_E(P_scores_valid, alpha=alpha_P)
        threshold_P = P_max - epsilon_P

        winners = [
            c for c in C_E
            if c.get("aggregated", {}).get("P", {}).get("score") is not None
            and c.get("aggregated", {}).get("P", {}).get("score") >= threshold_P
        ]

        if verbose:
            print(f"[P Layer] {len(winners)} tied winners (P >= {threshold_P:.3f})")
            print(f"  P_max={P_max:.3f}, ε_P={epsilon_P:.3f}")
            for w in winners:
                print(f"  {w.get('candidate_id', '?')}: P={w['aggregated']['P']['score']:.3f}")

        return winners
    else:
        # Return single P-maximal candidate
        winner = max(
            C_E,
            key=lambda c: c.get("aggregated", {}).get("P", {}).get("score") or 0
        )

        if verbose:
            print(f"[P Layer] Winner: {winner.get('candidate_id', '?')} (P={P_max:.3f})")
            print(f"  Q✓ H✓ E={winner['aggregated']['E']['score']:.3f} P={P_max:.3f}")

        return winner


# ============================================================================
# Smoke tests
# ============================================================================

if __name__ == "__main__":
    # Mock candidate structure
    def make_candidate(cid, atomic_scores, H_qual, E_score, P_score):
        return {
            "candidate_id": cid,
            "atomic_check_results": [
                {"check_id": f"check_{i}", "quality_score": s}
                for i, s in enumerate(atomic_scores)
            ],
            "aggregated": {
                "Q": {
                    "qualified": all(s >= 6.0 for s in atomic_scores),
                    "failed_checks": [],
                    "threshold": 6.0,
                },
                "H": {"qualified": H_qual},
                "E": {"score": E_score},
                "P": {"score": P_score},
            },
        }

    # Test case 1: Normal selection
    candidates1 = [
        make_candidate("gen1", [3, 8, 9], True, 0.85, 0.60),  # Q fails (3 < 6)
        make_candidate("gen2", [7, 8, 9], True, 0.88, 0.85),  # Winner
        make_candidate("gen3", [7, 8, 9], True, 0.86, 0.80),
        make_candidate("gen4", [7, 8, 9], True, 0.90, 0.75),
    ]
    winner1 = select_for_training_data_v2(candidates1, verbose=True)
    assert winner1["candidate_id"] == "gen2", f"Expected gen2, got {winner1['candidate_id']}"
    print("✓ Test 1 passed: Normal Q-H-E-P selection\n")

    # Test case 2: Q layer rejects catastrophic failure
    candidates2 = [
        make_candidate("gen1", [3, 8, 9], True, 0.85, 0.65),  # Q fails
        make_candidate("gen2", [3, 7, 9], False, 0.75, 0.70), # Q fails
        make_candidate("gen3", [7, 8, 9], True, 0.80, 0.85),  # Winner
    ]
    winner2 = select_for_training_data_v2(candidates2, verbose=True)
    assert winner2["candidate_id"] == "gen3"
    print("✓ Test 2 passed: Q layer rejects catastrophic failures\n")

    # Test case 3: All candidates fail Q layer
    candidates3 = [
        make_candidate("gen1", [3, 5, 9], True, 0.85, 0.65),
        make_candidate("gen2", [4, 5, 9], True, 0.75, 0.70),
    ]
    winner3 = select_for_training_data_v2(candidates3, verbose=True)
    assert winner3 is None, "Should return None when all fail Q"
    print("✓ Test 3 passed: Returns None when all candidates fail Q\n")

    # Test case 4: All candidates fail H layer
    candidates4 = [
        make_candidate("gen1", [7, 8, 9], False, 0.85, 0.65),
        make_candidate("gen2", [7, 8, 9], False, 0.75, 0.70),
    ]
    winner4 = select_for_training_data_v2(candidates4, verbose=True)
    assert winner4 is None, "Should return None when all fail H"
    print("✓ Test 4 passed: Returns None when all candidates fail H\n")

    # Test case 5: Dynamic epsilon_E with IQR
    candidates5 = [
        make_candidate("gen1", [7, 8, 9], True, 0.50, 0.85),
        make_candidate("gen2", [7, 8, 9], True, 0.90, 0.80),  # E_max
        make_candidate("gen3", [7, 8, 9], True, 0.88, 0.95),  # Within ε_E, wins on P
    ]
    winner5 = select_for_training_data_v2(candidates5, alpha_E=1.0, verbose=True)
    # IQR_E = Q3(0.89) - Q1(0.69) ≈ 0.20, ε_E = 1.0 * 0.20 = 0.20 → clamped to 0.1
    # threshold_E = 0.90 - 0.1 = 0.80
    # All three candidates pass E layer (0.88, 0.90, 0.50 < 0.80 fails)
    # Actually: gen1 (0.50) fails E threshold, gen2 and gen3 pass
    # gen3 wins on P (0.95 > 0.80)
    assert winner5["candidate_id"] == "gen3"
    print("✓ Test 5 passed: IQR-based ε_E allows P optimization\n")

    print("✅ All selector tests passed!")
