"""M/P/F Classifier — per-ROI pre-Judge routing labeler.

Input:  src_image, ROI (bbox+label), instruction, task_context
Output: {label: "M"|"P"|"F", reason: str, suggested_subrois?: [...]}

Uses the configured legacy-DP evidence engine (currently gpt-6-astra; MLLM,
src image only — no tgt) via call_mllm_refine.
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

★ TARGET-OCCUPANCY RULE (关键, 常被漏判):
When the instruction ADDS / PLACES / OVERLAYS / INSERTS a new object X
(e.g. "add wings", "overlay a hologram", "insert a sign", "put a hat"),
the space that X necessarily occupies in the target will COVER whatever was
there before. A region that is covered/occluded by the authorized new object
is an AUTHORIZED SIDE EFFECT, so label it **F**, NOT P.
  - This applies ONLY to the area the new object physically must occupy.
  - Unrelated background elsewhere (not under X) stays P.
Example:
  instr: "add large butterfly wings to the person's back"
    ROI "sunflower field directly behind the person (where wings go)" → F
      (the wings must cover this area; the field being occluded is authorized)
    ROI "sky in the far corner (nowhere near the wings)" → P (untouched)
  instr: "overlay a holographic display in front of the man's face"
    ROI "man's shirt/torso under the hologram" → F (hologram must cover it)

Examples (task_context = precision_edit, STRICT):

  instr: "Add sunglasses to the man"
    ROI "man's face" → M (target of accessory add)
    ROI "man's shirt" → P (not mentioned)

  instr: "Swap the knight with a clown"
    ROI "knight's helmet" → M (part of swapped subject)
    ROI "background lantern" → P (not part of swap)

  instr: "Convert to anime, preserving her identity"
    ROI "man's face" → P (identity explicitly preserved; style change alone
      does not make the face must-change — label by the dominant constraint,
      here identity preservation)

  ★ STYLE-VS-IDENTITY RULE (整体风格化时最常漏判):
  When the instruction applies a WHOLE-IMAGE style transform (convert to
  comic/anime/LEGO/vintage/relief, "stylize", "transform all figures into X"),
  the STYLE/rendering is M (authorized to change), BUT the CONTENT & IDENTITY
  of local detail regions still default to P — EVEN IF the instruction does not
  explicitly say "preserve identity". Detail regions that carry content/identity:
  eyes, face structure, hairstyle, accessories/jewelry, worn objects (pen,
  badge), text. These may be re-rendered in the new style, but their
  presence, shape, count, position, and identity must be preserved.
    instr: "Transform all figures into LEGO minifigures"
      ROI "foreground hair and bindi" → P (style becomes LEGO, but the hair
        shape / the bindi's presence & position must be preserved — dropping or
        distorting them is a violation, not authorized)
      ROI "bangles / wrist accessories" → P (may be LEGO-rendered, but must
        still be there and recognizable)
    → Label such content/identity-bearing detail regions P, NOT M, so their
      preservation is actually checked.

  instr: "Change the man into a girl wearing a red dress"
    ROI "man's body" → M (whole subject transformation)
    ROI "background" → P

  ★ KEY DISTINCTION — relocate/move vs replace/transform:
  When instruction RELOCATES or MOVES a subject (without replacing it), the
  subject's APPEARANCE attributes are P (must preserve). Only POSITION is M.

  instr: "Relocate the knight to the top of the stone tower"
    ROI "knight body and armor details" (DP4_preserve) → P
      (instruction only moves the knight's position; appearance—armor color,
       texture, surface details, rust, chest plate shape—is NOT authorized
       to change. 'relocate' ≠ 'replace'. Any ROI about appearance attributes
       of a relocated subject is P, not M)
    ROI "knight position / location on staircase" (DP2_position) → M
      (position change is explicitly authorized)

  Contrast with replacement:
  instr: "Swap the knight with a clown"
    ROI "knight body and armor" → M (whole subject is being REPLACED,
      so all appearance attributes are authorized to change)

  General rule: REPLACE/SWAP/TRANSFORM/CONVERT → subject ROIs = M
                RELOCATE/MOVE/PLACE/PUT/REPOSITION → subject POSITION = M
                                                      subject APPEARANCE = P

Current ROI to label:
  bbox_1000: {bbox}
  label: {label}
  Detector's dp_category hint: {dp_hint}

Instruction: {instruction}

Output JSON only:
{{
  "label": "M" | "P" | "F",
  "reason": "one short sentence"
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


# v5 P6.6b (2026-07-19): 关掉 sub-ROI 扩张
# train96 P6.6 结果显示 sub-ROI 扩张是 FN 主犯 (73/96 case 扩张 467 sub-ROI,
# 放大 Judge 假阳率). 关闭后 Classifier 只输出 parent label, 不产生新 ROI.
# 保留 True 分支供未来 A/B 对比.
ENABLE_SUBROI_EXPANSION = False


# ---------------------------------------------------------------- batched

# v5 P6.28 (2026-08-05): batch all ROIs of a case into ONE call.
#
# Why this is nearly free: classify_roi sends `image_paths=[src_path]` — the
# SAME full source image every time. Only the bbox/label/dp_hint text differs.
# A 19-ROI case therefore uploaded one identical image 19 times. Batching sends
# it once with a list of ROIs and gets a list of labels back. The model sees the
# same pixels and the same rules, so this is a transport change, not a rubric
# change. (Contrast with the Judge, which sends a DIFFERENT zoomed crop pair per
# ROI — that is the mechanism under test and must NOT be batched.)
#
# Failure policy: if the batch call fails or returns a misaligned list, fall back
# to per-ROI calls rather than guessing labels — a wrong label silently routes an
# ROI to the wrong check.
_BATCH_PROMPT_TEMPLATE = """You are labeling ROIs before per-region checks in an
image-edit evaluation pipeline.

Task context: {task_id}
Task strictness rules:
{strictness_block}

Given the source image, a LIST of ROIs (each with bbox + label), and the edit
instruction, decide EACH ROI's label independently:

  M (must-change): the instruction (or the task context) explicitly or
     implicitly requires this region to change in the target image.

  P (must-preserve): this region should look the same in tgt as in src.
     Default when no authorization is present.

  F (free): the region is irrelevant to this instruction — neither required to
     change nor meaningfully checkable for preservation.

{shared_rules}

Instruction: {instruction}

ROIs to label ({n} total):
{roi_block}

Judge each ROI on its own merits — do NOT let one ROI's label influence another.

Output JSON only, with EXACTLY {n} entries in `labels`, in the SAME ORDER as the
ROIs listed above:
{{
  "labels": [
    {{"roi_index": 0, "label": "M" | "P" | "F", "reason": "one short sentence"}},
    ...
  ]
}}"""


def _extract_shared_rules():
    """Pull the shared guidance (examples + relocate-vs-replace rules) out of the
    single-ROI template so the batch prompt stays in lockstep with it. Slicing the
    original template avoids maintaining two divergent copies of the rules."""
    t = _PROMPT_TEMPLATE
    start = t.find("  F (free)")
    end = t.find("Current ROI to label:")
    if start == -1 or end == -1 or end <= start:
        return ""
    body = t[start:end]
    # Drop the F definition itself (the batch prompt states it already).
    nl = body.find("\n\n")
    return body[nl + 2:].strip() if nl != -1 else body.strip()


def _validate_classify_batch(json_obj=None, **kwargs):
    n = kwargs.get("n_expected")
    obj = json_obj
    if not isinstance(obj, dict):
        return False, None, "not a dict"
    labels = obj.get("labels")
    if not isinstance(labels, list):
        return False, None, "missing `labels` list"
    if n is not None and len(labels) != n:
        return False, None, f"expected {n} label entries, got {len(labels)}"
    for i, e in enumerate(labels):
        if not isinstance(e, dict):
            return False, None, f"labels[{i}] not a dict"
        if e.get("label") not in ("M", "P", "F"):
            return False, None, f"labels[{i}] invalid label: {e.get('label')!r}"
        if not e.get("reason"):
            return False, None, f"labels[{i}] missing reason"
    return True, obj, None


def classify_rois_batch(
    src_path: str,
    rois: List[Dict],
    instruction: str,
    task_context: str = DEFAULT_TASK,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> Optional[List[Dict]]:
    """Classify ALL ROIs of a case in one call.

    Returns a list aligned with `rois` ({label, reason} each), or None if the
    batch attempt failed — the caller must then fall back to per-ROI calls.
    Never invents labels.
    """
    if not rois:
        return []
    rules = get_task_rules(task_context)
    roi_lines = []
    for i, r in enumerate(rois):
        roi_lines.append(
            f"  [{i}] bbox_1000: {r.get('bbox')}\n"
            f"      label: {r.get('label', '')}\n"
            f"      Detector's dp_category hint: {r.get('dp_category', '?')}"
        )
    prompt = _BATCH_PROMPT_TEMPLATE.format(
        task_id=task_context,
        strictness_block=rules["strictness_block"],
        shared_rules=_extract_shared_rules(),
        instruction=instruction,
        n=len(rois),
        roi_block="\n".join(roi_lines),
    )
    call_kwargs = {
        "prompt": prompt,
        "image_paths": [str(src_path)],   # src only — one upload for all ROIs
        "post_verification_func": _validate_classify_batch,
        "kwargs": {"n_expected": len(rois)},
        "max_parse_retries": 3,
        "max_web_retries": 5,
        "response_format": {"type": "json_object"},
        "interaction_logger": interaction_logger,
        "logger_stage": "v5_mpf_classify_batch",
    }
    if engine:
        call_kwargs["engine"] = engine
    try:
        out = call_mllm_refine(**call_kwargs)
    except Exception:
        return None   # caller falls back to per-ROI
    labels = out.get("labels") or []
    if len(labels) != len(rois):
        return None
    return [{"label": e["label"], "reason": e.get("reason", ""),
             "_batched": True} for e in labels]


def expand_subrois(parent_roi: Dict, classify_result: Dict) -> List[Dict]:
    """Given parent ROI dict and classifier output, produce list of ROIs.

    Two modes:
      - ENABLE_SUBROI_EXPANSION=True: expand each `suggested_subrois` entry
        into its own ROI (same bbox, different dimension).
      - ENABLE_SUBROI_EXPANSION=False (default): return only [parent with label];
        ignore `suggested_subrois` even if Classifier suggests them.

    Each returned ROI carries:
      - all original fields (bbox, dp_category, ...)
      - _mpf_label: "M"|"P"|"F"
      - _mpf_reason: str
      - _mpf_dimension: str (only when subrois expanded)
      - label: updated to sublabel if subroi expanded
    """
    parent_label = classify_result.get("label", "P")
    reason = classify_result.get("reason", "")
    subs = classify_result.get("suggested_subrois")

    if not ENABLE_SUBROI_EXPANSION or not subs:
        r = dict(parent_roi)
        r["_mpf_label"] = parent_label
        r["_mpf_reason"] = reason
        if subs and not ENABLE_SUBROI_EXPANSION:
            # audit trail: keep record that Classifier tried to split
            r["_mpf_ignored_subrois"] = subs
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
