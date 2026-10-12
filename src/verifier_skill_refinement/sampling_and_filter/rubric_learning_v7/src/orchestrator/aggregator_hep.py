"""Phase D: H→E→P Aggregation Logic (v7)

New aggregation logic that replaces the old min_score approach.

H (Hard Gate): One-strike-out checks - any violation = fail
E (Edit Quality): Average score of modify-type checks
P (Preserve Quality): Average score of keep-type checks

Priority: H > Unknown > E > P
"""
from __future__ import annotations
from typing import Dict, List, Optional, Any


def aggregate_hep(
    per_roi_verdicts: List[Dict[str, Any]],
    edit_threshold: float = 7.0,
    preserve_threshold: float = 7.0,
) -> Dict[str, Any]:
    """
    Aggregate per-ROI verdicts using H→E→P logic.

    Args:
        per_roi_verdicts: List of verdict dicts from Phase C, each containing:
            - dp_category: str
            - hypothesis: str
            - verdict: 'violation' | 'authorized' | 'unknown'
            - score: float | None
            - requirement_mode: 'modify' | 'keep' | 'flexible'
            - hep_usage: dict with 'hard_gate', 'edit_quality', 'preserve_quality'
            - reason: str (optional)
        edit_threshold: Minimum average score for E (default 7.0)
        preserve_threshold: Minimum average score for P (default 7.0)

    Returns:
        Dict containing:
            - verdict: 'pass' | 'fail' | 'unknown'
            - reason: str (why this verdict)
            - E: float | None (edit quality score)
            - E_detail: dict | None
            - P: float | None (preserve quality score)
            - P_detail: dict | None
            - Additional fields depending on the failure reason
    """
    # Handle empty input
    if not per_roi_verdicts:
        return {
            'verdict': 'fail',
            'reason': 'no_checks',
            'E': None,
            'E_detail': None,
            'P': None,
            'P_detail': None,
        }

    # ========================================
    # Step 1: Check Hard Gate (highest priority)
    # ========================================
    hard_gate_items = [
        v for v in per_roi_verdicts
        if v.get('hep_usage', {}).get('hard_gate', False)
    ]

    hard_gate_violations = [
        v for v in hard_gate_items
        if v.get('verdict') == 'violation'
    ]

    if hard_gate_violations:
        return {
            'verdict': 'fail',
            'reason': 'hard_gate',
            'failed_checks': [v['dp_category'] for v in hard_gate_violations],
            'failed_hypotheses': [v.get('hypothesis', 'N/A') for v in hard_gate_violations],
            'E': None,
            'E_detail': None,
            'P': None,
            'P_detail': None,
        }

    # ========================================
    # Step 2: Calculate E (Edit Quality)
    # ========================================
    modify_items = [
        v for v in per_roi_verdicts
        if v.get('requirement_mode') == 'modify'
        and v.get('verdict') != 'unknown'
        and v.get('score') is not None
    ]

    if modify_items:
        E = sum(v['score'] for v in modify_items) / len(modify_items)
        E_detail = {
            'items': [
                {
                    'dp_category': v['dp_category'],
                    'hypothesis': v.get('hypothesis', 'N/A'),
                    'score': v['score'],
                }
                for v in modify_items
            ],
            'count': len(modify_items),
            'mean': E,
            'min': min(v['score'] for v in modify_items),
        }
    else:
        E = None
        E_detail = None

    # ========================================
    # Step 3: Calculate P (Preserve Quality)
    # ========================================
    keep_items = [
        v for v in per_roi_verdicts
        if v.get('requirement_mode') == 'keep'
        and v.get('verdict') != 'unknown'
        and v.get('score') is not None
    ]

    if keep_items:
        P = sum(v['score'] for v in keep_items) / len(keep_items)
        P_detail = {
            'items': [
                {
                    'dp_category': v['dp_category'],
                    'hypothesis': v.get('hypothesis', 'N/A'),
                    'score': v['score'],
                }
                for v in keep_items
            ],
            'count': len(keep_items),
            'mean': P,
            'min': min(v['score'] for v in keep_items),
        }
    else:
        P = None
        P_detail = None

    # ========================================
    # Step 4: Check for Unknown (second priority)
    # ========================================
    unknown_items = [
        v for v in per_roi_verdicts
        if v.get('verdict') == 'unknown'
    ]

    if unknown_items:
        return {
            'verdict': 'unknown',
            'reason': 'insufficient_evidence',
            'E': E,
            'E_detail': E_detail,
            'P': P,
            'P_detail': P_detail,
            'unknown_checks': [
                {
                    'dp_category': v['dp_category'],
                    'hypothesis': v.get('hypothesis', 'N/A'),
                    'reason': v.get('reason', 'unknown'),
                }
                for v in unknown_items
            ],
        }

    # ========================================
    # Step 5: Check E threshold
    # ========================================
    if E is not None and E < edit_threshold:
        return {
            'verdict': 'fail',
            'reason': 'edit_quality_low',
            'E': E,
            'E_detail': E_detail,
            'P': P,
            'P_detail': P_detail,
            'threshold': edit_threshold,
        }

    # ========================================
    # Step 6: Check P threshold
    # ========================================
    if P is not None and P < preserve_threshold:
        return {
            'verdict': 'fail',
            'reason': 'preserve_quality_low',
            'E': E,
            'E_detail': E_detail,
            'P': P,
            'P_detail': P_detail,
            'threshold': preserve_threshold,
        }

    # ========================================
    # Step 7: All checks passed
    # ========================================
    return {
        'verdict': 'pass',
        'E': E,
        'E_detail': E_detail,
        'P': P,
        'P_detail': P_detail,
    }
