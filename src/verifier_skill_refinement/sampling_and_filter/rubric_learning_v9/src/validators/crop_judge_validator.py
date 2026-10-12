"""Validator for Phase C (Per-ROI Judge) MLLM output.

Expected schema (v5 P6.8+):
  {
    "verdict": "violation" | "authorized" | "no_change" | "unverifiable",
    "certainty": "certain" | "plausible" | "speculative",
    "change_type": "new_object_added" | "object_modified" | "object_removed"
                 | "global_tone_drift" | "local_regen_noise" | "target_side_effect"
                 | "authorized_change" | "none",   # v5 P6.8 new field, optional for backward compat
    "visual_observation": "<what MLLM saw in src vs tgt crop>",
    "reasoning": "<short reasoning tying observation to verdict>",
    "severity_hint": "clean" | "borderline" | "moderate" | "severe"
    "heatmap_concentration": "subject_only" | "background_spread" | "mixed",
    "fixed_structures_stable": true | false,
    "minimal_edit_score": 1..10,  # DP15 optional exact score
  }

verdict semantics:
  - violation: change is real AND not authorized by instruction → hurts DP score
  - authorized: change is real AND is what the instruction asked for → OK
  - no_change: MLLM confirms no meaningful visual difference
  - unverifiable: MLLM cannot decide

change_type semantics (used by Phase C.5 op-conditional overrides):
  - new_object_added / object_modified / object_removed / global_tone_drift
    → real violations, NOT eligible for env-spillover override
  - target_side_effect / authorized_change → legitimate authorized changes
  - local_regen_noise / none → no_change

certainty semantics:
  - certain: strong visual signal, confident
  - plausible: some signal but ambiguous
  - speculative: weak signal, likely noise
"""
from __future__ import annotations
from typing import Any, Tuple

VALID_VERDICTS = {"violation", "authorized", "no_change", "unverifiable"}
VALID_CERTAINTY = {"certain", "plausible", "speculative"}
VALID_SEVERITY = {"clean", "borderline", "moderate", "severe"}
VALID_CHANGE_TYPES = {
    "new_object_added", "object_modified", "object_removed",
    "global_tone_drift", "local_regen_noise", "target_side_effect",
    "authorized_change", "none",
}
VALID_HEATMAP_CONCENTRATION = {"subject_only", "background_spread", "mixed"}


REQUIRED_FIELDS = ("verdict", "certainty", "visual_observation", "reasoning")

REQUIRED_HINT = (
    " | 必填字段(必须同时全部出现): "
    + ", ".join(REQUIRED_FIELDS)
    + "。修正时保留已正确的字段，不要为了补一个而删掉另一个。"
)


def validate_crop_judge(json_obj: Any, **kwargs) -> Tuple[bool, Any, str]:
    """Validate Judge output. Returns (success, result, error_msg).

    v5 P6.8: change_type is optional (backward-compat), but if present must
    be one of VALID_CHANGE_TYPES.

    v6 (2026-08-25): 报告**全部**问题，不再首错即返。旧版每次只点名一个缺失
    字段，重试 hint 也就只提那一个，模型于是"补上被点名的、丢掉另一个"，在
    visual_observation / reasoning 之间无限乒乓直到重试打满（实测日志里连续
    4 轮完美交替）。一次报全 + hint 复述必填表，才能一轮收敛。
    """
    if not isinstance(json_obj, dict):
        return False, None, f"output must be JSON object, got {type(json_obj).__name__}"

    problems = []

    missing = [f for f in REQUIRED_FIELDS if f not in json_obj]
    if missing:
        problems.append("missing field(s): " + ", ".join(f"'{f}'" for f in missing))

    if "verdict" in json_obj and json_obj["verdict"] not in VALID_VERDICTS:
        problems.append(f"verdict '{json_obj['verdict']}' invalid; must be one of {sorted(VALID_VERDICTS)}")

    if "certainty" in json_obj and json_obj["certainty"] not in VALID_CERTAINTY:
        problems.append(f"certainty '{json_obj['certainty']}' invalid; must be one of {sorted(VALID_CERTAINTY)}")

    vo = json_obj.get("visual_observation")
    if "visual_observation" in json_obj and (not isinstance(vo, str) or not vo.strip()):
        problems.append("visual_observation must be non-empty string (describe what you see)")

    rs = json_obj.get("reasoning")
    if "reasoning" in json_obj and (not isinstance(rs, str) or not rs.strip()):
        problems.append("reasoning must be non-empty string")

    # severity_hint is optional but must be valid if present
    sh = json_obj.get("severity_hint")
    if sh is not None and sh not in VALID_SEVERITY:
        problems.append(f"severity_hint '{sh}' invalid; must be one of {sorted(VALID_SEVERITY)} or omit")

    # change_type is optional (backward-compat) but must be valid if present
    ct = json_obj.get("change_type")
    if ct is not None and ct not in VALID_CHANGE_TYPES:
        problems.append(f"change_type '{ct}' invalid; must be one of {sorted(VALID_CHANGE_TYPES)} or omit")

    # DP15 fields are optional for all other DPs.  Validate them whenever a
    # model provides them so malformed analysis cannot silently affect ranking.
    hc = json_obj.get("heatmap_concentration")
    if hc is not None and hc not in VALID_HEATMAP_CONCENTRATION:
        problems.append(
            f"heatmap_concentration '{hc}' invalid; must be one of "
            f"{sorted(VALID_HEATMAP_CONCENTRATION)} or omit"
        )

    fss = json_obj.get("fixed_structures_stable")
    if fss is not None and not isinstance(fss, bool):
        problems.append("fixed_structures_stable must be boolean when present")

    mes = json_obj.get("minimal_edit_score")
    if mes is not None and (
        isinstance(mes, bool) or not isinstance(mes, int) or not 1 <= mes <= 10
    ):
        problems.append("minimal_edit_score must be an integer in [1, 10] when present")

    if problems:
        return False, None, "; ".join(problems) + REQUIRED_HINT

    return True, json_obj, ""


def validate_dp15_judge(json_obj: Any, **kwargs) -> Tuple[bool, Any, str]:
    """Validate DP15 output, where `minimal_edit_score` is REQUIRED.

    DP15 is the only dimension whose score ranks candidates against each other:
    the other DPs gate a candidate as correct/incorrect, then DP15 picks the
    least-intrusive edit among the correct ones.  That ranking needs a real
    1-10 value.

    The generic validator treats the score as optional, and the aggregator's
    fallback (`_dp15_score`) can only produce {10, 9, 8, 6, 4} — with both
    `clean`/`borderline` and `subject_only`/`mixed` collapsing onto 8.  A group
    of correct candidates would then land on ~2 distinct values, the tie-break
    chain would fall through to `candidate_id`, and selection would silently
    degenerate into "always pick gen1".  So a missing score must trigger a
    parse retry here rather than a quiet fallback downstream.
    """
    ok, result, error = validate_crop_judge(json_obj, **kwargs)
    if not ok:
        return ok, result, error

    if "minimal_edit_score" not in json_obj:
        return False, None, (
            "missing field(s): 'minimal_edit_score' — DP15 requires an integer "
            "1-10 scoring how much the target image intervened on the source "
            "(10 = zero change outside the instruction's scope, 1 = effectively "
            "a different image). This score ranks candidate images against each "
            "other, so it must be present and must use the full range; do not "
            "answer with only 10 or 8." + REQUIRED_HINT
        )

    return True, json_obj, ""


REQUIRED_HINT = (
    " | 必填字段(必须同时全部出现): "
    + ", ".join(REQUIRED_FIELDS)
    + "。修正时保留已正确的字段，不要为了补一个而删掉另一个。"
)


if __name__ == "__main__":
    ok, res, err = validate_crop_judge({
        "verdict": "violation",
        "certainty": "certain",
        "visual_observation": "眼睛颜色由棕色变深灰",
        "reasoning": "非指令范围的属性发生明显变化",
        "severity_hint": "moderate",
    })
    assert ok, err

    ok, res, err = validate_crop_judge({
        "verdict": "bogus",
        "certainty": "certain",
        "visual_observation": "x", "reasoning": "y",
    })
    assert not ok, "bad verdict should fail"

    ok, res, err = validate_crop_judge({
        "verdict": "no_change",
        "certainty": "plausible",
        "visual_observation": "两图无明显差别",
        "reasoning": "SSIM 高且视觉一致",
    })
    assert ok, err
    print("crop_judge_validator smoke OK")
