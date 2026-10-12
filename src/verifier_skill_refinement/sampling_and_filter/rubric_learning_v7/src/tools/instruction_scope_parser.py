"""Loop 2: Instruction scope parser (text-only LLM call).

Determines whether an image-edit instruction is targeting a SPECIFIC instance
among multiple same-type instances in the scene. If so, other instances' same
attribute should be preserved (DP3_scope check).

Example trigger:
  "Change the gloves of the player on the right" →
    is_instance_scoped=True, target_type="player", attribute="gloves color"
    → append DP3_scope ROI: check whether left/other player's gloves also changed

Non-trigger:
  "Add sunglasses to the person" (only one person in typical scene) →
    is_instance_scoped=False (or confidence=low)
"""
from __future__ import annotations
import json
from typing import Optional

from .llm_client.llm_client import call_llm_refine

_PROMPT_TEMPLATE = """You are analyzing an image-edit instruction to determine if it targets a SPECIFIC instance from among MULTIPLE same-type objects/people in the scene.

Instruction: {instruction}

Answer the following in JSON:

{{
  "is_instance_scoped": true/false,
  "confidence": "high/medium/low",
  "target_type": "<type of object/person being edited, e.g. 'football player', 'woman', 'glove'>",
  "instance_specifier": "<what makes this instance specific, e.g. 'on the right', 'wearing yellow', 'numbered 96', or null if not scoped>",
  "modified_attribute": "<what attribute is being changed, e.g. 'gloves color', 'hair style', 'position'>",
  "sibling_constraint": "<brief description of what other same-type instances should preserve, or null if not scoped>"
}}

Rules:
- is_instance_scoped=true when instruction uses phrases like:
  "the X on the left/right", "the X wearing Y", "the X numbered N",
  "the leftmost/rightmost X", "the X in the corner", "one of the X",
  Chinese equivalents: "左边的X", "右边的X", "这个X", "编号X的", "穿Y的X"
- is_instance_scoped=false when only ONE instance exists (no specifier needed),
  or the edit applies to ALL instances of that type
- confidence=low if unclear from text alone whether multiple instances exist

Output ONLY the JSON object, no other text.
"""


def _validate_parse(json_obj, **kwargs):
    required = {"is_instance_scoped", "confidence", "target_type", "modified_attribute"}
    missing = required - set(json_obj.keys())
    if missing:
        return False, None, f"Missing fields: {missing}"
    if json_obj["is_instance_scoped"] not in (True, False):
        return False, None, "is_instance_scoped must be bool"
    if json_obj["confidence"] not in ("high", "medium", "low"):
        return False, None, "confidence must be high/medium/low"
    return True, json_obj, None


def parse_instance_scope(instruction: str, engine: Optional[str] = None) -> dict:
    """Parse instruction for instance-scoped edit pattern.

    Returns dict with is_instance_scoped, confidence, target_type,
    instance_specifier, modified_attribute, sibling_constraint.
    Returns safe default on failure.
    """
    prompt = _PROMPT_TEMPLATE.format(instruction=instruction)
    kwargs = {}
    if engine:
        kwargs["engine"] = engine
    try:
        result = call_llm_refine(
            prompt=prompt,
            post_verification_func=_validate_parse,
            max_web_retries=5,
            max_parse_retries=3,
            **kwargs,
        )
        return result
    except Exception:
        return {
            "is_instance_scoped": False,
            "confidence": "low",
            "target_type": None,
            "instance_specifier": None,
            "modified_attribute": None,
            "sibling_constraint": None,
        }
