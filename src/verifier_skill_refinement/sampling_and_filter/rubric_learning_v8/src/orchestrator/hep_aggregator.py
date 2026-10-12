"""H/E/P Aggregator for v8 Atomic Check Architecture

This module implements the H/E/P aggregation based on atomic check results.

Based on RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md:
- EQ1 (H): Hard Gate - all hard_gate checks must score >= threshold
- EQ2 (E): Edit Quality - mean of edit_quality check scores
- EQ3 (P): Preserve Quality - mean of preserve_quality check scores

Key difference from v7:
- v7: aggregated per-ROI verdicts (min_score across DPs)
- v8: aggregates atomic check quality_scores (mean by hep_usage)
"""
from __future__ import annotations

from typing import Dict, List, Optional


def aggregate_hep(
    atomic_check_results: List[Dict],
    H_threshold: float = 7.0,
) -> Dict:
    """Aggregate H/E/P from atomic check results.

    Args:
        atomic_check_results: List of atomic check dicts from judge_atomic_checks_batch()
            Each must have: check_id, quality_score, hep_usage, description
        H_threshold: Minimum score for hard_gate checks to pass (default 7.0)

    Returns:
        {
            "H": {
                "qualified": bool,
                "failed_checks": List[Dict],  # Details of failed hard_gate checks
                "passed_checks": List[str],   # check_ids that passed
            },
            "E": {
                "score": float or None,        # 0.0-1.0, or None if no E checks
                "evidence_check_ids": List[str],
                "evidence_scores": List[float],
            },
            "P": {
                "score": float or None,        # 0.0-1.0, or None if no P checks
                "evidence_check_ids": List[str],
                "evidence_scores": List[float],
            },
        }

    Example:
        >>> results = [
        ...     {"check_id": "ac_smile", "quality_score": 9, "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False}},
        ...     {"check_id": "ac_skin", "quality_score": 8, "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True}},
        ... ]
        >>> hep = aggregate_hep(results)
        >>> hep["H"]["qualified"]
        True
        >>> hep["E"]["score"]
        0.9
        >>> hep["P"]["score"]
        0.8
    """
    if not atomic_check_results:
        return {
            "H": {"qualified": False, "failed_checks": [], "passed_checks": []},
            "E": {"score": None, "evidence_check_ids": [], "evidence_scores": []},
            "P": {"score": None, "evidence_check_ids": [], "evidence_scores": []},
        }

    # === EQ1: H (Hard Gate) ===
    H_qualified = True
    failed_checks = []
    passed_checks = []

    for check in atomic_check_results:
        hep_usage = check.get("hep_usage", {})
        if hep_usage.get("hard_gate"):
            score = check.get("quality_score", 0)
            check_id = check.get("check_id", "unknown")

            if score < H_threshold:
                H_qualified = False
                failed_checks.append({
                    "check_id": check_id,
                    "description": check.get("description", ""),
                    "quality_score": score,
                    "threshold": H_threshold,
                    "reasoning": check.get("evidence", {}).get("reasoning", ""),
                    "status": check.get("status", "fail"),
                })
            else:
                passed_checks.append(check_id)

    # === EQ2: E (Edit Quality) ===
    E_checks = [
        c for c in atomic_check_results
        if c.get("hep_usage", {}).get("edit_quality")
    ]
    E_scores = [c.get("quality_score", 0) for c in E_checks]
    E_check_ids = [c.get("check_id", "unknown") for c in E_checks]

    E_score = None
    if E_scores:
        # Convert 0-10 scores to 0-1 range
        E_score = sum(E_scores) / len(E_scores) / 10.0

    # === EQ3: P (Preserve Quality) ===
    P_checks = [
        c for c in atomic_check_results
        if c.get("hep_usage", {}).get("preserve_quality")
    ]
    P_scores = [c.get("quality_score", 0) for c in P_checks]
    P_check_ids = [c.get("check_id", "unknown") for c in P_checks]

    P_score = None
    if P_scores:
        # Convert 0-10 scores to 0-1 range
        P_score = sum(P_scores) / len(P_scores) / 10.0

    return {
        "H": {
            "qualified": H_qualified,
            "failed_checks": failed_checks,
            "passed_checks": passed_checks,
        },
        "E": {
            "score": E_score,
            "evidence_check_ids": E_check_ids,
            "evidence_scores": E_scores,
        },
        "P": {
            "score": P_score,
            "evidence_check_ids": P_check_ids,
            "evidence_scores": P_scores,
        },
    }


def format_hep_summary(hep: Dict) -> str:
    """Format H/E/P results as a human-readable summary.

    Args:
        hep: Output from aggregate_hep()

    Returns:
        Formatted string summary

    Example:
        >>> summary = format_hep_summary(hep)
        >>> print(summary)
        H: ✓ QUALIFIED (3/3 hard gates passed)
        E: 0.87 (based on 2 edit quality checks)
        P: 0.91 (based on 4 preservation checks)
    """
    lines = []

    # H summary
    H = hep["H"]
    if H["qualified"]:
        n_passed = len(H["passed_checks"])
        lines.append(f"H: ✓ QUALIFIED ({n_passed}/{n_passed} hard gates passed)")
    else:
        n_failed = len(H["failed_checks"])
        n_passed = len(H["passed_checks"])
        n_total = n_failed + n_passed
        lines.append(f"H: ✗ FAILED ({n_passed}/{n_total} hard gates passed)")
        for fail in H["failed_checks"]:
            lines.append(
                f"   - {fail['check_id']}: {fail['quality_score']:.1f} < {fail['threshold']} "
                f"({fail['description'][:50]}...)"
            )

    # E summary
    E = hep["E"]
    if E["score"] is not None:
        n_checks = len(E["evidence_check_ids"])
        lines.append(f"E: {E['score']:.2f} (based on {n_checks} edit quality checks)")
    else:
        lines.append("E: N/A (no edit quality checks)")

    # P summary
    P = hep["P"]
    if P["score"] is not None:
        n_checks = len(P["evidence_check_ids"])
        lines.append(f"P: {P['score']:.2f} (based on {n_checks} preservation checks)")
    else:
        lines.append("P: N/A (no preservation checks)")

    return "\n".join(lines)


# ============================================================================
# Smoke tests
# ============================================================================

if __name__ == "__main__":
    # Test case 1: All pass
    results1 = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "quality_score": 9,
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_skin",
            "description": "Skin tone preservation",
            "quality_score": 8,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
    ]
    hep1 = aggregate_hep(results1)
    assert hep1["H"]["qualified"] == True, "Test 1 H should qualify"
    assert abs(hep1["E"]["score"] - 0.9) < 0.01, f"Test 1 E should be 0.9, got {hep1['E']['score']}"
    assert abs(hep1["P"]["score"] - 0.8) < 0.01, f"Test 1 P should be 0.8, got {hep1['P']['score']}"
    print("✓ Test 1 passed: All checks pass")

    # Test case 2: One hard gate fails
    results2 = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "quality_score": 6,  # Below threshold
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_skin",
            "description": "Skin tone preservation",
            "quality_score": 8,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
    ]
    hep2 = aggregate_hep(results2)
    assert hep2["H"]["qualified"] == False, "Test 2 H should fail"
    assert len(hep2["H"]["failed_checks"]) == 1, "Test 2 should have 1 failed check"
    assert hep2["H"]["failed_checks"][0]["check_id"] == "ac_smile"
    print("✓ Test 2 passed: Hard gate failure detected")

    # Test case 3: No checks
    hep3 = aggregate_hep([])
    assert hep3["H"]["qualified"] == False
    assert hep3["E"]["score"] is None
    assert hep3["P"]["score"] is None
    print("✓ Test 3 passed: Empty input handled")

    # Test case 4: Mixed hep_usage
    results4 = [
        {
            "check_id": "ac_edit1",
            "quality_score": 10,
            "hep_usage": {"hard_gate": False, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_edit2",
            "quality_score": 8,
            "hep_usage": {"hard_gate": False, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_preserve1",
            "quality_score": 9,
            "hep_usage": {"hard_gate": False, "edit_quality": False, "preserve_quality": True},
        },
    ]
    hep4 = aggregate_hep(results4)
    assert hep4["H"]["qualified"] == True, "Test 4 H should qualify (no hard gates)"
    assert abs(hep4["E"]["score"] - 0.9) < 0.01, f"Test 4 E should be 0.9, got {hep4['E']['score']}"
    assert abs(hep4["P"]["score"] - 0.9) < 0.01, f"Test 4 P should be 0.9, got {hep4['P']['score']}"
    print("✓ Test 4 passed: Mixed hep_usage handled")

    # Test summary formatting
    print("\n" + "="*60)
    print("Summary format test:")
    print("="*60)
    print(format_hep_summary(hep1))
    print("\n" + format_hep_summary(hep2))

    print("\n✅ All hep_aggregator tests passed!")
