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

    if problems:
        return False, None, "; ".join(problems) + REQUIRED_HINT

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
