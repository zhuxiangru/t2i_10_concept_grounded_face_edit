"""Router: map (M/P/F label, Judge verdict, DP category) -> final per-ROI outcome.

Shared by orchestrator (production judge_one.py) and apply_mpf_to_train96.py
(regression tool). See rounds/round3/HANDOFF_P6_6_MPF.md +
memory `project_router_dp_aware_fix` for the design.

The Router is DP-aware. Three buckets:

  EXECUTION = {DP1_execution}
    - M+authorized -> pass
    - M+no_change  -> fail (该动没动)
    - M+violation  -> fail (方向错)
    - P            -> skipped_mismatch (P on execution DP is out of scope)

  PRESERVE  = {DP4_preserve, DP3_scope}
    - P+no_change  -> pass (successfully preserved)
    - P+authorized -> pass (Judge override: Classifier prior P + Judge post-hoc
                     authorized == 副产品豁免)
    - P+violation  -> fail (真违规)
    - M            -> skipped_mismatch (preserve DP out of scope for must-change ROI)

  SANITY   = {DP5, DP7, DP8, DP10, DP13, DP9, DP6, DP2}
    - violation             -> fail   (sanity guard tripped)
    - no_change / authorized -> pass  (no violation found = good signal)
    - regardless of M or P label (the sanity DP definition is anchored on
      "did we see a violation of this specific check?", not on whether the
      region was supposed to change)

  F                        -> skipped_F (never Judge)
  unknown DP or verdict    -> caveat  (surfaces for audit, no aggregator hit)

The `authorized` case for P in PRESERVE is the KEY override: Judge-level
post-hoc authorization overrides Classifier's prior P (副产品豁免).
"""
from __future__ import annotations

from typing import Dict, List, Optional


DP_EXECUTION = {"DP1_execution"}
DP_PRESERVE = {"DP4_preserve", "DP3_scope"}
DP_SANITY = {
    "DP5_body_skin",
    "DP7_world_knowledge",
    "DP8_stylize",
    "DP10_perspective",
    "DP13_aspect",
    "DP9_local_texture",
    "DP6_spatial",
    "DP2_position",
}
DP_MINIMAL_EDIT = {"DP15_minimal_edit"}


def _no_judge(judge_verdict):
    return {
        "_routed_outcome": "caveat",
        "_routed_reason": "no judge output",
        "verdict": judge_verdict,
    }


def _pass(reason: str, judge_verdict):
    return {
        "_routed_outcome": "pass",
        "_routed_reason": reason,
        "verdict": judge_verdict,
    }


def _fail(reason: str, judge_verdict):
    return {
        "_routed_outcome": "fail",
        "_routed_reason": reason,
        "verdict": judge_verdict,
    }


def _caveat(reason: str, judge_verdict):
    return {
        "_routed_outcome": "caveat",
        "_routed_reason": reason,
        "verdict": judge_verdict,
    }


def _skip_mismatch(reason: str):
    return {
        "_routed_outcome": "skipped_mismatch",
        "_routed_reason": reason,
        "verdict": None,
    }


def route_verdict(
    mpf_label: str,
    judge_verdict: Optional[Dict],
    dp_category: Optional[str] = None,
) -> Dict:
    """Table-locked routing rules. DP-aware.

    Args:
      mpf_label: "M" | "P" | "F" (Classifier label).
      judge_verdict: raw Judge output dict (with `verdict` field), or None.
      dp_category: e.g. "DP1_execution". If None, falls back to the
        DP-agnostic legacy table (kept for backward compatibility with
        callers that haven't been upgraded).

    Returns dict with fields to merge into per_roi_verdict:
      - _routed_outcome:  "pass" | "fail" | "caveat" | "skipped_F"
                        | "skipped_mismatch"
      - _routed_reason:   short natural-language reason
      - verdict:          Judge verdict passed through (None for skipped)
    """
    if mpf_label == "F":
        return {
            "_routed_outcome": "skipped_F",
            "_routed_reason": "F: no judge needed",
            "verdict": None,
        }

    if not judge_verdict or not isinstance(judge_verdict, dict):
        return _no_judge(judge_verdict)

    v = judge_verdict.get("verdict")

    # ---- EXECUTION bucket (DP1) --------------------------------------------
    if dp_category in DP_EXECUTION:
        if mpf_label == "P":
            return _skip_mismatch(
                f"P on {dp_category}: execution DP out of scope for preserve ROI"
            )
        # M path
        if v == "authorized":
            return _pass(f"{dp_category}:M+authorized", judge_verdict)
        if v == "no_change":
            return _fail(f"{dp_category}:M+no_change: 该动没动", judge_verdict)
        if v == "violation":
            return _fail(f"{dp_category}:M+violation: 方向错", judge_verdict)
        return _caveat(f"{dp_category}:M+{v}", judge_verdict)

    # ---- PRESERVE bucket (DP4/DP3) -----------------------------------------
    if dp_category in DP_PRESERVE:
        if mpf_label == "M":
            return _skip_mismatch(
                f"M on {dp_category}: preserve DP out of scope for must-change ROI"
            )
        # P path (or fallback-P after all-F fallback)
        if v == "no_change":
            return _pass(f"{dp_category}:P+no_change", judge_verdict)
        if v == "authorized":
            # KEY RULE: Judge posterior overrides Classifier prior P
            return _pass(
                f"{dp_category}:P+authorized: 副产品豁免 (Judge override)",
                judge_verdict,
            )
        if v == "violation":
            return _fail(f"{dp_category}:P+violation", judge_verdict)
        return _caveat(f"{dp_category}:P+{v}", judge_verdict)

    # ---- SANITY bucket -----------------------------------------------------
    if dp_category in DP_SANITY:
        if v == "violation":
            return _fail(
                f"{dp_category} sanity: violation",
                judge_verdict,
            )
        if v in ("no_change", "authorized"):
            return _pass(
                f"{dp_category} sanity: {v} = no violation found",
                judge_verdict,
            )
        return _caveat(f"{dp_category} sanity: {v}", judge_verdict)

    # DP15 is a full-image quality check and normally bypasses the M/P/F
    # router.  Keep a DP-aware rule for callers that route a synthetic record:
    # any confirmed out-of-scope edit is a fail, while clean/authorized output
    # is a pass regardless of the absent ROI label.
    if dp_category in DP_MINIMAL_EDIT:
        if v == "violation":
            return _fail(f"{dp_category}: minimal-edit violation", judge_verdict)
        if v in ("no_change", "authorized"):
            return _pass(f"{dp_category}: {v} = minimal edit", judge_verdict)
        return _caveat(f"{dp_category}: {v}", judge_verdict)

    # ---- Unknown DP: legacy DP-agnostic table (backward compat) ------------
    if mpf_label == "M":
        if v == "authorized":
            return _pass("M+authorized", judge_verdict)
        if v == "no_change":
            return _fail("M+no_change: 该动没动", judge_verdict)
        if v == "violation":
            return _fail("M+violation: 方向错", judge_verdict)
        return _caveat(f"M+{v}", judge_verdict)

    if mpf_label == "P":
        if v == "no_change":
            return _pass("P+no_change", judge_verdict)
        if v == "authorized":
            return _pass("P+authorized: 副产品豁免 (Judge override)", judge_verdict)
        if v == "violation":
            return _fail("P+violation", judge_verdict)
        return _caveat(f"P+{v}", judge_verdict)

    return _caveat(f"unknown label {mpf_label}", judge_verdict)


def all_f_fallback(expanded_rois: List[Dict]) -> bool:
    """True iff every expanded ROI is F (or the list is empty).

    Triggers safety fallback: revert to original pipeline without gate.
    """
    labels = {r.get("_mpf_label") for r in expanded_rois}
    return labels == {"F"} or len(labels) == 0


# ------------------------------- smoke tests ---------------------------------

if __name__ == "__main__":
    V = lambda vv: {"verdict": vv, "certainty": "plausible",
                    "visual_observation": "", "reasoning": ""}

    # DP1: M+no_change -> fail (correct)
    r = route_verdict("M", V("no_change"), dp_category="DP1_execution")
    assert r["_routed_outcome"] == "fail", r

    # DP4: M+no_change -> skipped_mismatch (M on preserve DP is out of scope)
    r = route_verdict("M", V("no_change"), dp_category="DP4_preserve")
    assert r["_routed_outcome"] == "skipped_mismatch", r

    # DP7 sanity: M+no_change -> pass (no violation found)
    r = route_verdict("M", V("no_change"), dp_category="DP7_world_knowledge")
    assert r["_routed_outcome"] == "pass", r

    # DP7 sanity: any-label + violation -> fail
    r = route_verdict("P", V("violation"), dp_category="DP7_world_knowledge")
    assert r["_routed_outcome"] == "fail", r

    # DP4: P+authorized -> pass (Judge override)
    r = route_verdict("P", V("authorized"), dp_category="DP4_preserve")
    assert r["_routed_outcome"] == "pass", r

    # F: always skipped
    r = route_verdict("F", V("no_change"), dp_category="DP4_preserve")
    assert r["_routed_outcome"] == "skipped_F", r

    # DP3: P on scope, no_change -> pass
    r = route_verdict("P", V("no_change"), dp_category="DP3_scope")
    assert r["_routed_outcome"] == "pass", r

    # Unknown DP: falls back to legacy table
    r = route_verdict("M", V("no_change"), dp_category=None)
    assert r["_routed_outcome"] == "fail", r
    r = route_verdict("P", V("no_change"), dp_category="DP_unknown")
    assert r["_routed_outcome"] == "pass", r

    print("mpf_router DP-aware smoke OK")
