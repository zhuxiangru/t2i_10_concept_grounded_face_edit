"""M/P/F Classifier — per-ROI pre-Judge routing labeler.

Input:  src_image, ROI (bbox+label), instruction, task_context
Output: {label: "M"|"P"|"F", reason: str, suggested_subrois?: [...]}

Uses GPT-5.4 (MLLM, src image only — no tgt) via call_mllm_refine.
Concurrency: caller-side (use ThreadPoolExecutor with max_workers=3 for
per-case parallelism; matches Detector N=3 pattern).

Sub-ROI convention:
  suggested_subrois entries share the parent ROI's bbox but narrow their
  scope to a specific attribute dimension. Downstream Router expands each
  sub-ROI into its own Judge call with a dimension-specific hypothesis.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .llm_client.llm_client import call_mllm_refine
from .task_context_registry import get_task_rules, DEFAULT_TASK


_PROMPT_TEMPLATE = """You are labeling a ROI before per-region checks in an
image-edit evaluation pipeline.

Task context: {task_id}
Task strictness rules:
{strictness_block}

Given the source image, an ROI (bbox + label), and the edit instruction,
decide the ROI's label:

  M (must-change): the instruction (or the task context) explicitly or
     implicitly requires this region to change in the target image.

  P (must-preserve): this region should look the same in tgt as in src.
     Default when no authorization is present.

  F (free): both "changed" and "unchanged" are acceptable. Authorization
     may come from:
       - instruction explicit permission
       - instruction implicit permission plausibly inferable given the
         task context
       - task context default tolerance for this region type
     Use F conservatively; default to P if unsure.

If the ROI has multiple attribute dimensions that would receive DIFFERENT
labels (e.g. a face where style/texture is M but identity/structure is P),
output a `suggested_subrois` array. Each sub-ROI keeps the same bbox but
narrows to a specific attribute dimension.

**Sub-ROI format (MANDATORY):**
- `sublabel`: use exactly `"{{parent_label}} [{{dimension}}]"`
  (parent_label is this ROI's `label` field verbatim; dimension is the
  chosen keyword from the closed vocabulary below).
- `dimension`: choose ONE from this closed vocabulary:
    - "style"     — visual style / texture / rendering / palette
    - "identity"  — recognizable identity, facial structure, distinguishing marks
    - "pose"      — body/head posture, gaze direction, orientation
    - "content"   — what object it is (semantic category / thing-ness)
    - "structure" — geometric / anatomical / physical structure
- `label`: "M" | "P" | "F" for THAT dimension.

Examples (task_context = precision_edit, STRICT):

  instr: "Add sunglasses to the man"
    ROI "man's face" → M (target of accessory add)
    ROI "man's shirt" → P (not mentioned)

  instr: "Swap the knight with a clown"
    ROI "knight's helmet" → M (part of swapped subject)
    ROI "background lantern" → P (not part of swap)

  instr: "Convert to anime, preserving her identity"
    ROI "man's face" → suggested_subrois: [
      {{"sublabel": "man's face [style]",
        "dimension": "style", "label": "M"}},
      {{"sublabel": "man's face [identity]",
        "dimension": "identity", "label": "P"}}
    ]

  instr: "Change the man into a girl wearing a red dress"
    ROI "man's body" → M (whole subject transformation)
    ROI "background" → P

  ★ EDIT OBJECT vs PHYSICAL CARRIER (key counter-example):
  instr: "modify the text 'Taxes' to bold sans-serif font on the file tab,
          change the background to white"
    ROI "Taxes text content" → M
      (target: text content + authorized attribute 'bold sans-serif')
    ROI "Taxes text geometry / stroke width" → P
      (only typeface change is authorized; horizontal stretching /
       arbitrary weight is NOT in scope)
    ROI "file tab carrier surface (transparent plastic + white insert)" → P
      (physical carrier — text sits on it but the carrier itself is
       NOT in the edit scope. Even when instruction says "on the file tab",
       the tab is still P, not M. Common mistake: labeling the whole tab
       M causes downstream to skip the carrier-color drift signal.)
    ROI "image background field" → M
      (instruction explicit: change background to white; note this is the
       image backdrop, not the text carrier)
    ROI "robotic hand → human hand region" → M
      (instruction explicit: replace robotic hand with human hand)

  General principle — when instruction is "modify X on/in/at Y":
    - X (edit object) is M
    - Y (physical carrier) is P, unless instruction explicitly modifies Y
      itself
    - Carrier only provides X's position; its color/material/boundary
      is NOT in the edit scope

⚠ SPECIAL RULE FOR DP4_preserve ROIs — DO NOT SPLIT, label directly:
  If the ROI's dp_category_hint is DP4_preserve AND the label mentions any of:
    - font / geometry / stroke / width / typeface / proportion / letterform
    - carrier / surface / insert / backdrop / material / base
  Then label it P DIRECTLY without suggesting sub-ROI splits.
  Reason: these ROIs represent preservation checks for SPECIFIC unauthorized
  attributes. Splitting them causes downstream routing to skip the check.
  Example:
    ROI "Taxes text font geometry" (DP4_preserve) → P  (no sub-ROIs)
    ROI "file tab carrier surface" (DP4_preserve) → P  (no sub-ROIs)
  Do NOT label these M even if the instruction authorizes changing the text
  content or style, because width/proportion/carrier-color are not authorized.

Current ROI to label:
  bbox_1000: {bbox}
  label: {label}
  Detector's dp_category hint: {dp_hint}

Instruction: {instruction}

Output JSON only:
{{
  "label": "M" | "P" | "F",
  "reason": "one short sentence",
  "suggested_subrois": [ /* optional; omit if not needed */ ]
}}
"""

_ALLOWED_DIMENSIONS = ("style", "identity", "pose", "content", "structure")


def _validate_classify(json_obj=None, **_kwargs):
    obj = json_obj
    if not isinstance(obj, dict):
        return False, None, "not a dict"
    if obj.get("label") not in ("M", "P", "F"):
        return False, None, f"invalid label: {obj.get('label')!r}"
    if "reason" not in obj:
        return False, None, "missing reason"
    subs = obj.get("suggested_subrois")
    if subs is not None:
        if not isinstance(subs, list):
            return False, None, "suggested_subrois must be list"
        for i, s in enumerate(subs):
            if not isinstance(s, dict):
                return False, None, f"subroi[{i}] not dict"
            if s.get("label") not in ("M", "P", "F"):
                return False, None, f"subroi[{i}] invalid label"
            for k in ("sublabel", "dimension"):
                if not s.get(k):
                    return False, None, f"subroi[{i}] missing {k}"
            if s["dimension"] not in _ALLOWED_DIMENSIONS:
                return False, None, (
                    f"subroi[{i}] dimension {s['dimension']!r} not in "
                    f"{_ALLOWED_DIMENSIONS}"
                )
    return True, obj, None


def classify_roi(
    src_path: str,
    bbox: List[int],
    label: str,
    dp_hint: str,
    instruction: str,
    task_context: str = DEFAULT_TASK,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> Dict:
    """Classify a single ROI. Returns dict with label/reason/(suggested_subrois).

    Safe default: on any failure returns {"label": "P", "reason": "classifier failure"}
    so caller can proceed conservatively (P = go through preserve checks).
    """
    rules = get_task_rules(task_context)
    prompt = _PROMPT_TEMPLATE.format(
        task_id=task_context,
        strictness_block=rules["strictness_block"],
        bbox=bbox,
        label=label,
        dp_hint=dp_hint,
        instruction=instruction,
    )
    call_kwargs = {
        "prompt": prompt,
        "image_paths": [str(src_path)],   # src only
        "post_verification_func": _validate_classify,
        "kwargs": {},
        "max_parse_retries": 3,
        "max_web_retries": 5,
        "response_format": {"type": "json_object"},
        "interaction_logger": interaction_logger,
        "logger_stage": "v5_mpf_classify",
    }
    if engine:
        call_kwargs["engine"] = engine
    try:
        return call_mllm_refine(**call_kwargs)
    except Exception as e:
        return {
            "label": "P",
            "reason": f"classifier failure: {type(e).__name__}: {e}",
            "_classifier_error": True,
        }


def expand_subrois(parent_roi: Dict, classify_result: Dict) -> List[Dict]:
    """Given parent ROI dict and classifier output, produce list of ROIs
    (either [parent with label] or [multiple sub-ROIs sharing parent bbox]).

    Each returned ROI carries:
      - all original fields (bbox, dp_category, ...)
      - _mpf_label: "M"|"P"|"F"
      - _mpf_reason: str
      - _mpf_dimension: str (only for subrois)
      - label: updated to sublabel if subroi
    """
    subs = classify_result.get("suggested_subrois")
    parent_label = classify_result.get("label", "P")
    reason = classify_result.get("reason", "")

    if not subs:
        r = dict(parent_roi)
        r["_mpf_label"] = parent_label
        r["_mpf_reason"] = reason
        return [r]

    out = []
    for s in subs:
        r = dict(parent_roi)
        r["label"] = s["sublabel"]
        r["_mpf_label"] = s["label"]
        r["_mpf_reason"] = f"[sub] {reason}"
        r["_mpf_dimension"] = s["dimension"]
        r["_mpf_parent_label"] = parent_roi.get("label", "")
        out.append(r)
    return out
