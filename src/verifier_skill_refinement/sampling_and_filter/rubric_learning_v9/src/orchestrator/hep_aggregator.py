"""Q/H/E/P Aggregator for v9 Atomic Check Architecture

This module implements the Q/H/E/P aggregation based on atomic check results.

Based on QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md:
- EQ0 (Q): Quality Baseline - ALL checks must score >= Q_threshold (default 6.0)
- EQ1 (H): Hard Gate - all hard_gate checks must score >= H_threshold (default 7.0)
- EQ2 (E): Edit Quality - mean of edit_quality check scores
- EQ3 (P): Preserve Quality - mean of preserve_quality check scores

Key difference from v8:
- v8: H/E/P aggregation only
- v9: Adds Q layer as safety net to prevent catastrophic failures in ANY dimension
"""
from __future__ import annotations

from typing import Dict, List, Optional


def aggregate_hep(
    atomic_check_results: List[Dict],
    Q_threshold: float = 6.0,
    H_threshold: float = 7.0,
) -> Dict:
    """Aggregate Q/H/E/P from atomic check results.

    Args:
        atomic_check_results: List of atomic check dicts from judge_atomic_checks_batch()
            Each must have: check_id, quality_score, hep_usage, description
        Q_threshold: Baseline quality threshold for ALL checks (default 6.0)
        H_threshold: Minimum score for hard_gate checks to pass (default 7.0)

    Returns:
        {
            "Q": {
                "qualified": bool,             # True if ALL checks >= Q_threshold
                "failed_checks": List[Dict],   # Details of checks below baseline
                "threshold": float,
            },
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
        >>> qhep = aggregate_hep(results)
        >>> qhep["Q"]["qualified"]
        True
        >>> qhep["H"]["qualified"]
        True
        >>> qhep["E"]["score"]
        0.9
        >>> qhep["P"]["score"]
        0.8
    """
    if not atomic_check_results:
        return {
            "Q": {"qualified": False, "failed_checks": [], "threshold": Q_threshold},
            "H": {"qualified": False, "failed_checks": [], "passed_checks": []},
            "E": {"score": None, "evidence_check_ids": [], "evidence_scores": []},
            "P": {"score": None, "evidence_check_ids": [], "evidence_scores": []},
        }

    # === EQ0: Q (Quality Baseline) ===
    Q_qualified = True
    Q_failed_checks = []

    for check in atomic_check_results:
        score = check.get("quality_score", 0)
        check_id = check.get("check_id", "unknown")

        if score < Q_threshold:
            Q_qualified = False
            Q_failed_checks.append({
                "check_id": check_id,
                "description": check.get("description", ""),
                "quality_score": score,
                "threshold": Q_threshold,
                "hep_usage": check.get("hep_usage", {}),
            })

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
        "Q": {
            "qualified": Q_qualified,
            "failed_checks": Q_failed_checks,
            "threshold": Q_threshold,
        },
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


def format_hep_summary(qhep: Dict) -> str:
    """Format Q/H/E/P results as a human-readable summary.

    Args:
        qhep: Output from aggregate_hep()

    Returns:
        Formatted string summary

    Example:
        >>> summary = format_hep_summary(qhep)
        >>> print(summary)
        Q: ✓ BASELINE MET (8/8 checks >= 6.0)
        H: ✓ QUALIFIED (3/3 hard gates passed)
        E: 0.87 (based on 2 edit quality checks)
        P: 0.91 (based on 4 preservation checks)
    """
    lines = []

    # Q summary
    Q = qhep["Q"]
    n_total = len(Q.get("failed_checks", [])) + sum(
        1 for c in qhep.get("H", {}).get("passed_checks", [])
    ) + sum(
        1 for c in qhep.get("H", {}).get("failed_checks", [])
    )
    # Recalculate total from all checks
    if Q["qualified"]:
        lines.append(f"Q: ✓ BASELINE MET (all checks >= {Q['threshold']})")
    else:
        n_failed = len(Q["failed_checks"])
        lines.append(f"Q: ✗ BASELINE FAILED ({n_failed} checks < {Q['threshold']})")
        for fail in Q["failed_checks"][:3]:  # Show first 3 failures
            lines.append(
                f"   - {fail['check_id']}: {fail['quality_score']:.1f} < {fail['threshold']}"
            )
        if len(Q["failed_checks"]) > 3:
            lines.append(f"   ... and {len(Q['failed_checks']) - 3} more")

    # H summary
    H = qhep["H"]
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
    E = qhep["E"]
    if E["score"] is not None:
        n_checks = len(E["evidence_check_ids"])
        lines.append(f"E: {E['score']:.2f} (based on {n_checks} edit quality checks)")
    else:
        lines.append("E: N/A (no edit quality checks)")

    # P summary
    P = qhep["P"]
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
    # Test case 1: All pass (including Q layer)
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
    qhep1 = aggregate_hep(results1)
    assert qhep1["Q"]["qualified"] == True, "Test 1 Q should qualify"
    assert qhep1["H"]["qualified"] == True, "Test 1 H should qualify"
    assert abs(qhep1["E"]["score"] - 0.9) < 0.01, f"Test 1 E should be 0.9, got {qhep1['E']['score']}"
    assert abs(qhep1["P"]["score"] - 0.8) < 0.01, f"Test 1 P should be 0.8, got {qhep1['P']['score']}"
    print("✓ Test 1 passed: All checks pass (Q/H/E/P)")

    # Test case 2: Q layer fails (catastrophic failure)
    results2 = [
        {
            "check_id": "ac_background",
            "description": "Background preservation",
            "quality_score": 3,  # Below Q threshold (6.0)
            "hep_usage": {"hard_gate": False, "edit_quality": False, "preserve_quality": True},
        },
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "quality_score": 9,
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
    ]
    qhep2 = aggregate_hep(results2)
    assert qhep2["Q"]["qualified"] == False, "Test 2 Q should fail"
    assert len(qhep2["Q"]["failed_checks"]) == 1, "Test 2 should have 1 Q failure"
    assert qhep2["Q"]["failed_checks"][0]["check_id"] == "ac_background"
    print("✓ Test 2 passed: Q layer catches catastrophic failure")

    # Test case 3: Q passes but H fails
    results3 = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "quality_score": 6.5,  # Above Q (6.0) but below H (7.0)
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_skin",
            "description": "Skin tone preservation",
            "quality_score": 8,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
    ]
    qhep3 = aggregate_hep(results3)
    assert qhep3["Q"]["qualified"] == True, "Test 3 Q should pass"
    assert qhep3["H"]["qualified"] == False, "Test 3 H should fail"
    assert len(qhep3["H"]["failed_checks"]) == 1
    print("✓ Test 3 passed: Q passes, H fails (layered thresholds work)")

    # Test case 4: No checks
    qhep4 = aggregate_hep([])
    assert qhep4["Q"]["qualified"] == False
    assert qhep4["H"]["qualified"] == False
    assert qhep4["E"]["score"] is None
    assert qhep4["P"]["score"] is None
    print("✓ Test 4 passed: Empty input handled")

    # Test case 5: Mixed hep_usage (no hard gates)
    results5 = [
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
    qhep5 = aggregate_hep(results5)
    assert qhep5["Q"]["qualified"] == True, "Test 5 Q should pass"
    assert qhep5["H"]["qualified"] == True, "Test 5 H should qualify (no hard gates)"
    assert abs(qhep5["E"]["score"] - 0.9) < 0.01, f"Test 5 E should be 0.9, got {qhep5['E']['score']}"
    assert abs(qhep5["P"]["score"] - 0.9) < 0.01, f"Test 5 P should be 0.9, got {qhep5['P']['score']}"
    print("✓ Test 5 passed: Mixed hep_usage handled")

    # Test summary formatting
    print("\n" + "="*60)
    print("Summary format test:")
    print("="*60)
    print(format_hep_summary(qhep1))
    print("\n" + format_hep_summary(qhep2))
    print("\n" + format_hep_summary(qhep3))

    print("\n✅ All Q/H/E/P aggregator tests passed!")
