"""Atomic Check Manager - Phase 0 and Phase C for v8 Architecture

This module implements:
1. Phase 0: determine_atomic_checks() - Generate atomic check items from instruction
2. Phase C: judge_atomic_checks_batch() - Score all atomic checks

Key concepts:
- Atomic check = scoring unit (e.g., "Is skin tone preserved?")
- ROI = evidence (not a scoring unit)
- Tool results = evidence (not a scoring unit)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from src.tools.llm_client.llm_client import call_mllm_refine


_DETERMINE_CHECKS_PROMPT = """You are analyzing an image edit instruction to determine atomic check items.

**Instruction**: {instruction}

**Task**: List ALL atomic check items needed to verify this edit.

An atomic check item answers ONE specific question, such as:
- "Did the target person achieve a slight smile?"
- "Is the skin tone preserved?"
- "Is the background unchanged?"

**Check Dimension Framework** (ensure coverage of relevant aspects):

1. Instruction Execution - Did the required modifications happen?
2. Person Attributes - Skin tone, facial features, expression, body structure
3. Other Entities - Clothing, accessories, objects, background elements
4. Spatial & Composition - Position, scale, occlusion, perspective
5. Image Quality & Blending - Fusion, clarity, lighting, artifacts
6. Output Specifications - File readability, dimensions, aspect ratio (if relevant)

**Coverage Strategy**:
- MUST include: Instruction execution checks (at least 1)
- MUST include: Preservation checks for non-target areas (at least 1)
- RECOMMENDED: Image quality checks for blending/fusion (at least 1)
- Select 3-10 atomic checks based on instruction complexity
- Only cover dimensions relevant to this specific instruction

For EACH check item, specify:
1. check_id: unique identifier (format: ac_<short_name>, e.g., "ac_smile_execution")
2. description: the question being checked (clear, specific)
3. requirement_mode: "modify" (M), "keep" (K), or "flexible" (F)
   - modify: this must change in the target
   - keep: this must stay the same in the target
   - flexible: either changed or unchanged is acceptable
4. hep_usage: which dimensions this check contributes to
   - hard_gate (bool): must pass for sample to qualify (H dimension)
   - edit_quality (bool): contributes to edit quality score (E dimension)
   - preserve_quality (bool): contributes to preservation score (P dimension)

**Guidelines**:
- Decompose the instruction into independent atomic checks
- For "modify" items: check execution success → set edit_quality=true
- For "keep" items: check preservation → set preserve_quality=true
- Set hard_gate=true for core requirements and critical preservation
- Balance thoroughness vs. redundancy (3-10 checks total)

Output JSON only:
{{
  "atomic_checks": [
    {{
      "check_id": "ac_smile_execution",
      "description": "目标人物是否实现轻微微笑",
      "requirement_mode": "modify",
      "hep_usage": {{
        "hard_gate": true,
        "edit_quality": true,
        "preserve_quality": false
      }}
    }},
    {{
      "check_id": "ac_skin_tone_preserve",
      "description": "肤色是否保持不变",
      "requirement_mode": "keep",
      "hep_usage": {{
        "hard_gate": true,
        "edit_quality": false,
        "preserve_quality": true
      }}
    }},
    {{
      "check_id": "ac_blending_quality",
      "description": "编辑区域是否融合自然无接缝",
      "requirement_mode": "flexible",
      "hep_usage": {{
        "hard_gate": false,
        "edit_quality": true,
        "preserve_quality": false
      }}
    }}
  ]
}}
"""


def _validate_atomic_checks(json_obj=None, **_kwargs):
    """Validate atomic checks structure"""
    obj = json_obj
    if not isinstance(obj, dict):
        return False, None, "not a dict"

    checks = obj.get("atomic_checks")
    if not isinstance(checks, list):
        return False, None, "atomic_checks must be a list"

    if len(checks) == 0:
        return False, None, "atomic_checks cannot be empty"

    for i, check in enumerate(checks):
        if not isinstance(check, dict):
            return False, None, f"check[{i}] not a dict"

        required_fields = ["check_id", "description", "requirement_mode", "hep_usage"]
        for field in required_fields:
            if field not in check:
                return False, None, f"check[{i}] missing '{field}'"

        if check["requirement_mode"] not in ("modify", "keep", "flexible"):
            return False, None, f"check[{i}] invalid requirement_mode: {check['requirement_mode']}"

        hep = check["hep_usage"]
        if not isinstance(hep, dict):
            return False, None, f"check[{i}] hep_usage must be a dict"

        for hep_field in ["hard_gate", "edit_quality", "preserve_quality"]:
            if hep_field not in hep:
                return False, None, f"check[{i}] hep_usage missing '{hep_field}'"
            if not isinstance(hep[hep_field], bool):
                return False, None, f"check[{i}] hep_usage.{hep_field} must be boolean"

    return True, obj, None


def determine_atomic_checks(
    instruction: str,
    src_path: str,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> List[Dict]:
    """Phase 0: Determine atomic check items from instruction and source image.

    Args:
        instruction: Edit instruction
        src_path: Path to source image
        engine: Optional LLM engine override
        interaction_logger: Optional logger for tracking LLM calls

    Returns:
        List of atomic check item dicts, each with:
        - check_id: unique identifier
        - description: human-readable check question
        - requirement_mode: "modify" | "keep" | "flexible"
        - hep_usage: dict with hard_gate/edit_quality/preserve_quality bools

    Example:
        >>> checks = determine_atomic_checks("让目标人物轻微微笑", "src.jpg")
        >>> checks[0]
        {
            "check_id": "ac_smile_execution",
            "description": "目标人物是否实现轻微微笑",
            "requirement_mode": "modify",
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False}
        }
    """
    prompt = _DETERMINE_CHECKS_PROMPT.format(instruction=instruction)

    call_kwargs = {
        "prompt": prompt,
        "image_paths": [str(src_path)],
        "post_verification_func": _validate_atomic_checks,
        "kwargs": {},
        "max_parse_retries": 3,
        "max_web_retries": 5,
        "response_format": {"type": "json_object"},
        "interaction_logger": interaction_logger,
        "logger_stage": "v8_determine_atomic_checks",
    }
    if engine:
        call_kwargs["engine"] = engine

    try:
        result = call_mllm_refine(**call_kwargs)
        return result.get("atomic_checks", [])
    except Exception as e:
        # Fallback: return minimal check set
        return [
            {
                "check_id": "ac_fallback_general",
                "description": f"General edit check for: {instruction[:50]}",
                "requirement_mode": "modify",
                "hep_usage": {
                    "hard_gate": True,
                    "edit_quality": True,
                    "preserve_quality": False,
                },
                "_error": str(e),
            }
        ]


_JUDGE_CHECKS_PROMPT = """You are scoring atomic check items for an image edit.

**Instruction**: {instruction}

**Atomic Check Items** ({n} total):
{check_list}

**Available Evidence**:
- Source image: [attached]
- Target image: [attached]
- Detected ROIs: {n_rois} regions
- Tool results: {tool_summary}

**Task**: Score EACH atomic check item from 0 to 10.

Scoring guide:
- 10: Perfect execution/preservation
- 9: Excellent, minor imperfections
- 8: Good, noticeable but acceptable issues
- 7: Acceptable threshold (minimum for hard_gate)
- 6: Below acceptable, clear issues
- 0-5: Poor to failed

For each check, provide:
1. quality_score: 0-10 integer
2. status: "pass" (≥7), "fail" (<7), "unknown", or "error"
3. confidence: "certain" or "plausible"
4. visual_observation: what you observe in the images
5. reasoning: why you gave this score

Output JSON only with EXACTLY {n} entries in the SAME ORDER:
{{
  "results": [
    {{
      "check_id": "{first_check_id}",
      "quality_score": 9,
      "status": "pass",
      "confidence": "certain",
      "visual_observation": "目标人物嘴角上扬，呈现轻微微笑",
      "reasoning": "微笑自然、程度适中，符合指令要求"
    }},
    ...
  ]
}}
"""


def _validate_judge_results(json_obj=None, **kwargs):
    """Validate judge results structure"""
    n = kwargs.get("n_expected")
    obj = json_obj

    if not isinstance(obj, dict):
        return False, None, "not a dict"

    results = obj.get("results")
    if not isinstance(results, list):
        return False, None, "results must be a list"

    if n is not None and len(results) != n:
        return False, None, f"expected {n} results, got {len(results)}"

    for i, result in enumerate(results):
        if not isinstance(result, dict):
            return False, None, f"results[{i}] not a dict"

        required = ["check_id", "quality_score", "status", "confidence"]
        for field in required:
            if field not in result:
                return False, None, f"results[{i}] missing '{field}'"

        score = result["quality_score"]
        if not isinstance(score, (int, float)) or not (0 <= score <= 10):
            return False, None, f"results[{i}] quality_score must be 0-10, got {score}"

        if result["status"] not in ("pass", "fail", "unknown", "error"):
            return False, None, f"results[{i}] invalid status: {result['status']}"

        if result["confidence"] not in ("certain", "plausible"):
            return False, None, f"results[{i}] invalid confidence: {result['confidence']}"

    return True, obj, None


def judge_atomic_checks_batch(
    atomic_checks: List[Dict],
    src_path: str,
    tgt_path: str,
    instruction: str,
    rois: List[Dict],
    tool_results: Dict,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> List[Dict]:
    """Phase C: Score all atomic checks in one batch call.

    Args:
        atomic_checks: List from determine_atomic_checks() (Phase 0)
        src_path: Source image path
        tgt_path: Target image path
        instruction: Edit instruction
        rois: ROIs from Phase A (evidence)
        tool_results: Tool outputs from Phase B (evidence)
        engine: Optional LLM engine override
        interaction_logger: Optional logger

    Returns:
        List of atomic check results, each combining the input check definition
        with the scoring result:
        - check_id, description, requirement_mode, hep_usage (from input)
        - quality_score, status, confidence (from scoring)
        - evidence: relevant_rois, tool_results, visual_observation, reasoning
    """
    if not atomic_checks:
        return []

    # Format check list for prompt
    check_lines = []
    for i, check in enumerate(atomic_checks):
        check_lines.append(
            f"  [{i}] {check['check_id']}\n"
            f"      Question: {check['description']}\n"
            f"      Mode: {check['requirement_mode']}"
        )
    check_list_str = "\n".join(check_lines)

    # Summarize tool results
    tool_summary = ", ".join(tool_results.keys()) if tool_results else "none"

    prompt = _JUDGE_CHECKS_PROMPT.format(
        instruction=instruction,
        n=len(atomic_checks),
        check_list=check_list_str,
        n_rois=len(rois),
        tool_summary=tool_summary,
        first_check_id=atomic_checks[0]["check_id"],
    )

    call_kwargs = {
        "prompt": prompt,
        "image_paths": [str(src_path), str(tgt_path)],
        "post_verification_func": _validate_judge_results,
        "kwargs": {"n_expected": len(atomic_checks)},
        "max_parse_retries": 3,
        "max_web_retries": 5,
        "response_format": {"type": "json_object"},
        "interaction_logger": interaction_logger,
        "logger_stage": "v8_judge_atomic_checks",
    }
    if engine:
        call_kwargs["engine"] = engine

    try:
        result = call_mllm_refine(**call_kwargs)
        judge_results = result.get("results", [])
    except Exception as e:
        # Fallback: return error results
        judge_results = [
            {
                "check_id": check["check_id"],
                "quality_score": 0,
                "status": "error",
                "confidence": "plausible",
                "visual_observation": "",
                "reasoning": f"Judge error: {e}",
            }
            for check in atomic_checks
        ]

    # Merge check definitions with judge results
    merged = []
    for check, judge_res in zip(atomic_checks, judge_results):
        merged_item = {
            # From Phase 0
            "check_id": check["check_id"],
            "description": check["description"],
            "requirement_mode": check["requirement_mode"],
            "hep_usage": check["hep_usage"],

            # From Phase C
            "quality_score": judge_res.get("quality_score", 0),
            "status": judge_res.get("status", "error"),
            "confidence": judge_res.get("confidence", "plausible"),

            # Evidence
            "evidence": {
                "relevant_rois": _find_relevant_rois(check, rois),
                "tool_results": tool_results,  # Include all for now
                "visual_observation": judge_res.get("visual_observation", ""),
                "reasoning": judge_res.get("reasoning", ""),
            },
        }
        merged.append(merged_item)

    return merged


def _find_relevant_rois(check: Dict, rois: List[Dict]) -> List[Dict]:
    """Find ROIs relevant to this atomic check (simple keyword matching).

    This is a simplified version. A more sophisticated implementation could:
    - Use semantic similarity between check description and ROI labels
    - Let the LLM explicitly tag which ROIs are relevant during judging
    - Pre-map check types to ROI categories
    """
    description = check.get("description", "").lower()
    keywords = _extract_keywords(description)

    relevant = []
    for roi in rois:
        roi_label = roi.get("label", "").lower()
        if any(kw in roi_label or kw in description for kw in keywords):
            relevant.append({
                "bbox": roi.get("bbox"),
                "label": roi.get("label"),
                "dp_category": roi.get("dp_category"),
            })

    return relevant


def _extract_keywords(text: str) -> List[str]:
    """Extract check-relevant keywords from description.

    Very simple implementation - just looks for common entity words.
    """
    # Common check targets
    targets = [
        "smile", "微笑", "face", "脸", "eye", "眼", "mouth", "嘴",
        "skin", "肤", "hair", "发", "background", "背景",
        "color", "颜色", "light", "光", "position", "位置",
    ]

    return [t for t in targets if t in text.lower()]
