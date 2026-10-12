"""Change-type Classifier — text-only LLM, post-Judge.

Given Judge's visual_observation + reasoning + context, classify the
ROI's change into one of 8 types. This runs AFTER Judge and feeds
Phase C.5 override logic, keeping Judge focused on pure visual
perception and policy decisions separate.

Why separate: Judge CoT tends to self-rationalize target-adjacent
changes as authorized (P6.8 lesson). By classifying change_type in
an independent text-only call without the image, we get a cleaner
semantic judgment from just the description.

Input:
  instruction, op, mpf_label, dp_category, roi_label,
  judge_observation, judge_reasoning

Output (JSON):
  {
    "change_type": "...",   # one of 8 types
    "reasoning": "..."       # one sentence
  }

change_type vocabulary:
  - new_object_added       : tgt has object src didn't (not instructed)
  - object_modified        : src object changed (color/shape/texture/geometry)
  - object_removed         : src object disappeared (not instructed)
  - global_tone_drift      : entire ROI/background systematic tone/lighting shift
  - target_side_effect     : PHYSICAL occlusion/exposure only
                             (object hidden behind target OR previously-hidden
                             object now visible because target was removed)
                             NOT for attribute changes — only geometry/visibility
  - local_regen_noise      : diffusion micro-artifact, imperceptible difference
  - authorized_change      : instruction explicitly covers this ROI's change
  - none                   : no change observed

Usage:
    from rubric_learning_v6.tools.change_type_classifier import classify_change_type
    ct = classify_change_type(
        instruction="...", op="body_edit",
        mpf_label="P", dp_category="DP4_preserve",
        roi_label="wheelchair frame and wheels",
        judge_observation="src: wheelchair visible. tgt: guitar added, ..."
        judge_reasoning="wheelchair spokes look different...",
    )
    # ct["change_type"] -> "object_modified"
"""
from __future__ import annotations

import json
from typing import Optional

from .llm_client.llm_client import call_llm_refine

_VALID_CHANGE_TYPES = {
    "new_object_added", "object_modified", "object_removed",
    "global_tone_drift", "target_side_effect", "local_regen_noise",
    "authorized_change", "none",
}

_PROMPT = """You are classifying the TYPE of visual change observed in an image-edit ROI.

Context:
- edit instruction: {instruction}
- op: {op}
- ROI label: {roi_label}
- ROI is classified as {mpf_label} (M=must-change, P=must-preserve, F=free)
- DP category: {dp_category}

Judge's observation:
  visual_observation: {judge_observation}
  reasoning: {judge_reasoning}

Classify the change_type using EXACTLY one of:

  new_object_added      - tgt has an object that did not exist in src (not authorized by instruction)
  object_modified       - an object from src is still present but its attributes changed
                          (color, texture, shape, geometry — ANY attribute change)
  object_removed        - an object from src disappeared from tgt (not instructed)
  global_tone_drift     - the entire ROI shows systematic color/lighting/saturation shift
  target_side_effect    - ONLY physical occlusion or exposure caused by the target edit:
                          • target added → physically covers this ROI (object now hidden)
                          • target removed → physically reveals what was behind (object now visible)
                          NOT for attribute changes — only geometry/visibility changes caused by target
  local_regen_noise     - microscopic diffusion artifact, essentially imperceptible to human eye
  authorized_change     - the instruction explicitly or clearly implicitly authorizes this ROI to change.
                          CRITICAL: the changed object must be the SAME object at the SAME body location
                          as what the instruction targets. A change at a DIFFERENT body part is NOT
                          authorized even if the same attribute (color, material) is mentioned.
                          e.g. instruction says "change jewelry on the hands to silver" — only wrist/
                          finger jewelry is authorized; a necklace on the neck changing to silver is
                          NOT authorized (wrong body part → object_modified, not authorized_change).
  none                  - Judge observed no change

Key distinctions:
- Wheelchair spokes changing → object_modified (attribute change), NOT target_side_effect
- Guitar added in front of wheelchair → target_side_effect ONLY if wheelchair is now occluded/hidden
- Background tone shifted after identity swap → global_tone_drift, NOT target_side_effect
- Drawer label numbers slightly different after hand replacement → object_modified or local_regen_noise
- Instruction: "change jewelry on the hands to silver"; necklace also turns silver → object_modified
  (necklace is on the neck, not the hands — body part mismatch → NOT authorized_change)
- Instruction: "remove the cigarette"; necklace color also changes → object_modified (out of scope)

Output JSON only:
{{
  "change_type": "<one of the 8 types above>",
  "reasoning": "<one sentence>"
}}
"""


def _validate(json_obj=None, **_kw):
    if not isinstance(json_obj, dict):
        return False, None, "not a dict"
    ct = json_obj.get("change_type")
    if ct not in _VALID_CHANGE_TYPES:
        return False, None, f"change_type '{ct}' invalid; must be one of {sorted(_VALID_CHANGE_TYPES)}"
    if not json_obj.get("reasoning"):
        return False, None, "missing reasoning"
    return True, json_obj, None


def classify_change_type(
    instruction: str,
    op: str,
    mpf_label: str,
    dp_category: str,
    roi_label: str,
    judge_observation: str,
    judge_reasoning: str,
    engine: Optional[str] = None,
) -> dict:
    """Classify the change_type for a single ROI using Judge's text output.

    Returns {"change_type": str, "reasoning": str}.
    On failure returns {"change_type": "none", "reasoning": "classifier failed"}.
    """
    prompt = _PROMPT.format(
        instruction=instruction,
        op=op,
        roi_label=roi_label,
        mpf_label=mpf_label,
        dp_category=dp_category,
        judge_observation=(judge_observation or "")[:400],
        judge_reasoning=(judge_reasoning or "")[:300],
    )
    kw = dict(
        prompt=prompt,
        post_verification_func=_validate,
        max_web_retries=5,
        max_parse_retries=3,
        logger_stage="v5_change_type_classify",
    )
    if engine:
        kw["engine"] = engine
    try:
        return call_llm_refine(**kw)
    except Exception as e:
        return {"change_type": "none", "reasoning": f"classifier failed: {e}"}
