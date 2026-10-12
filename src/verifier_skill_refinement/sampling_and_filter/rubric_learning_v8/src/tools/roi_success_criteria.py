"""Stage 0: ROI Success Criteria Extractor (text-only LLM, pre-Judge).

For DP1_execution ROIs only. Given instruction + ROI label, extracts:
  - which specific clause of the instruction this ROI corresponds to
  - what concrete visual outcome should be visible in tgt if executed correctly

The result is injected into Judge's DP1 prompt so Judge asks
"is the specific described outcome visible?" rather than "did something change?"

Why: Judge tends to over-authorize DP1 ROIs by seeing any change in the right
direction as "authorized". By providing concrete success_criteria, Judge is
anchored to the specific requirement and less prone to hallucination.

Usage:
    from rubric_learning_v6.tools.roi_success_criteria import extract_success_criteria
    sc = extract_success_criteria(
        instruction="Replace robotic hand, change background to white, modify Taxes text to bold sans-serif",
        roi_label="Taxes text on file tab",
        op="body_edit",
    )
    # sc["clause"] -> "modify the text 'Taxes' to bold sans-serif font"
    # sc["success_criteria"] -> "Taxes字体明显比src更粗且无衬线，笔画厚度可见差异"
"""
from __future__ import annotations

import json
from typing import Optional

from .llm_client.llm_client import call_llm_refine

_PROMPT = """You are extracting the specific success criterion for one visual ROI in an image edit.

Context:
- Edit instruction: {instruction}
- Op type: {op}
- ROI label: {roi_label}

Task: Identify which specific clause/requirement of the instruction applies to this ROI,
and describe what concrete visual outcome should be CLEARLY VISIBLE in the edited image
if that clause is properly executed.

Rules:
- Be specific and visual: describe what to LOOK FOR, not what was supposed to happen
- For attribute changes: name the specific attribute and its required value
  (e.g. "the font must appear noticeably thicker/bolder with no serifs" not just "font changed")
- For object replacements: name the key visual features of the target object
  (e.g. "full medieval armor including helmet and chainmail" not just "armor added")
- For color/style: name the specific color or style feature to verify
  (e.g. "background must be plain white with no other colors or patterns")
- If this ROI's clause is ambiguous or subjective (e.g. "make it more expressive"),
  set success_criteria to "any clear change in the direction described by the instruction clause"

Output JSON only:
{{
  "clause": "<the specific instruction clause for this ROI, quoted or paraphrased>",
  "success_criteria": "<concrete visual check: what must be clearly visible in tgt crop>"
}}
"""

_FALLBACK = {"clause": "", "success_criteria": ""}


def _validate(json_obj=None, **_kw):
    if not isinstance(json_obj, dict):
        return False, None, "not a dict"
    if not json_obj.get("clause") or not json_obj.get("success_criteria"):
        return False, None, "missing clause or success_criteria"
    return True, json_obj, None


def extract_success_criteria(
    instruction: str,
    roi_label: str,
    op: str,
    engine: Optional[str] = None,
) -> dict:
    """Extract success criteria for one DP1_execution ROI.

    Returns {"clause": str, "success_criteria": str}.
    On failure returns empty strings (caller handles gracefully).
    """
    prompt = _PROMPT.format(
        instruction=(instruction or "")[:500],
        op=op or "",
        roi_label=(roi_label or "")[:100],
    )
    kw = dict(
        prompt=prompt,
        post_verification_func=_validate,
        max_web_retries=3,
        max_parse_retries=2,
        logger_stage="v5_dp1_success_criteria",
    )
    if engine:
        kw["engine"] = engine
    try:
        return call_llm_refine(**kw)
    except Exception:
        return dict(_FALLBACK)
