"""Phase A: ROI Detector — MLLM finds regions that possibly changed.

Wraps call_mllm_refine from llm_client vendored module. Input: src + tgt +
instruction; output: list of ROIs with bbox_1000, hypothesis, dp_category.

The Detector SOP itself lives in `sop/roi_detector.md` and is loaded here as
the base prompt. This function only handles orchestration + validation.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Dict, Optional, Set

from .llm_client.llm_client import call_mllm_refine
from src.validators.roi_validator import validate_rois
from .instruction_scope_parser import parse_instance_scope

# v5 P6.5: N-sample union voting for Detector stability.
# Set to 1 to disable voting (single-call path).
DETECTOR_N_SAMPLES = 3

# ROI clustering IoU threshold for cross-run union merge.
# v5 P6.19 (2026-07-29): Historical grid search on train96 (N=92, Detector=gpt-5.4) over
# {0.3,0.4,0.5,0.6,0.7,0.9}. 0.3 vs 0.6 both hit 66.3% acc but opposite error
# structure: 0.6 higher recall (83% vs 72%) but more FP (22 vs 16); 0.3 higher
# precision (70% vs 67%) and lower FP. Chose 0.3 per FP-priority principle
# (low FP preferred, see memory feedback_fp_priority).
_MERGE_IOU_THRESHOLD = 0.3

# Common stopwords + connective / grammar words that aren't distinguishing
# attribute nouns. Kept small to avoid over-filtering.
_STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "onto", "over", "under",
    "this", "that", "these", "those", "its", "their", "his", "her",
    "who", "what", "when", "where", "which",
    "was", "were", "been", "being", "have", "has", "had",
    "are", "any", "not", "yes", "just", "only", "also", "than",
    "instance", "attribute", "target", "specifier", "type", "region",
    "null", "none", "unknown",
}

# Tokens that are common in modified_attribute strings but are *categories*
# rather than the discriminating noun (e.g. "color", "style", "shape").
# We keep the domain noun ("gloves", "hair", "hat") for matching.
_CATEGORY_TOKENS = {"color", "colour", "style", "shape", "size", "length", "position",
                    "location", "pose"}


def _attribute_keywords(text: Optional[str]) -> Set[str]:
    """Extract content-word keywords from a text (nouns/attributes).

    Lowercase, strip stopwords, require len>=3. Category tokens like "color"
    are *retained* so a pure category phrase (e.g. "position") still yields
    a keyword, but they are also kept alongside the specific noun.
    """
    if not text:
        return set()
    tokens = re.findall(r"[a-z]+", str(text).lower())
    kws = {t for t in tokens if len(t) >= 3 and t not in _STOPWORDS}
    return kws


def _dp3_label_covers(rois: List[Dict], attr_kws: Set[str]) -> bool:
    """Check whether any existing DP3_scope ROI's LABEL contains an attribute keyword.

    We match on label only (not hypothesis) because hypotheses often mention
    the modified attribute inside a negation clause ("verify … only glove
    color should change"), which is not real sibling-attribute coverage.
    """
    if not attr_kws:
        return False
    # Discriminating attribute nouns = kws minus generic category tokens.
    # If the only kw is a category ("position"), fall back to full kw set.
    discriminating = attr_kws - _CATEGORY_TOKENS
    match_set = discriminating if discriminating else attr_kws
    for r in rois:
        if r.get("dp_category") != "DP3_scope":
            continue
        label = (r.get("label") or "").lower()
        if any(kw in label for kw in match_set):
            return True
    return False

def _bbox_iou(a: List[int], b: List[int]) -> float:
    """IoU on [x_min, y_min, x_max, y_max] bboxes (any consistent unit)."""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _merge_roi_runs(runs: List[List[Dict]]) -> List[Dict]:
    """Union merge of N Detector runs.

    Two ROIs from different runs cluster if:
      - same dp_category (exact match), AND
      - bbox IoU > _MERGE_IOU_THRESHOLD (default 0.3)

    First-wins policy for label/hypothesis/bbox (the first run's version is
    canonical; subsequent versions kept as _alt_labels). `_vote_support` lists
    run indices that contributed to this cluster.
    """
    merged: List[Dict] = []
    for run_idx, rois in enumerate(runs):
        for roi in rois:
            matched: Optional[Dict] = None
            for m in merged:
                if m.get("dp_category") != roi.get("dp_category"):
                    continue
                if _bbox_iou(m["bbox"], roi["bbox"]) > _MERGE_IOU_THRESHOLD:
                    matched = m
                    break
            if matched is not None:
                if run_idx not in matched["_vote_support"]:
                    matched["_vote_support"].append(run_idx)
                alt_label = roi.get("label")
                if alt_label and alt_label != matched.get("label"):
                    matched.setdefault("_alt_labels", []).append(alt_label)
                # v5 P6.24 (方案B, 2026-08-01): 保留同簇其他 run 的 hypothesis,
                # 供 Judge 逐一核查。first-wins 只保 canonical, 会埋没某引擎/某次
                # 采样对这块的精准洞察(gie_ffee72 luna单独能修但并集漏)。
                alt_hyp = (roi.get("hypothesis") or "").strip()
                canon_hyp = (matched.get("hypothesis") or "").strip()
                if alt_hyp and alt_hyp != canon_hyp:
                    existing = matched.setdefault("_alt_hypotheses", [])
                    if alt_hyp not in existing:
                        existing.append(alt_hyp)
            else:
                new_roi = dict(roi)
                new_roi["_vote_support"] = [run_idx]
                merged.append(new_roi)
    return merged


SOP_PATH = Path(__file__).parent.parent / "sop" / "roi_detector.md"


def _load_sop() -> str:
    if not SOP_PATH.exists():
        raise FileNotFoundError(
            f"ROI Detector SOP not found at {SOP_PATH}. "
            f"Piece 3 should have written it."
        )
    return SOP_PATH.read_text()


def _run_one_detector(
    user_prompt: str,
    image_paths: List[str],
    max_parse_retries: int,
    max_web_retries: int,
    engine: Optional[str],
    interaction_logger,
    run_idx: int = 0,
) -> List[Dict]:
    """Single Detector MLLM call. Extracted so N samples can run in parallel.

    Returns the validated ROI list (may be empty on model refusal after retries).
    Raises on unrecoverable API failure.
    """
    call_kwargs = {
        "prompt": user_prompt,
        "image_paths": image_paths,
        "post_verification_func": validate_rois,
        "kwargs": {},
        "max_parse_retries": max_parse_retries,
        "max_web_retries": max_web_retries,
        # v5 P6.2: 不用 json_object mode, 允许 MLLM 先输出 CoT prose 再 ```json``` 包裹
        # llm_client._safe_json_loads 会自动提取 ```json``` 里的内容
        "interaction_logger": interaction_logger,
        "logger_stage": f"v5_roi_detect_r{run_idx}",
    }
    if engine:
        call_kwargs["engine"] = engine
    return call_mllm_refine(**call_kwargs)


def detect_rois(
    src_path: str | Path,
    tgt_path: str | Path,
    instruction: str,
    op: str,
    stylize_hint: Optional[Dict] = None,
    max_parse_retries: int = 5,
    max_web_retries: int = 10,
    engine: Optional[str] = None,
    interaction_logger=None,
    n_samples: Optional[int] = None,
) -> List[Dict]:
    """Detect ROIs between src and tgt with N-sample union voting.

    Args:
        src_path: original image path
        tgt_path: edited image path
        instruction: edit instruction (natural language)
        op: op label (e.g. 'accessory_edit', 'stylize_symbolic')
        stylize_hint: optional dict from stylize_detect.is_stylized(src_path);
                      if present and is_stylized=True, prompt will acknowledge
        max_parse_retries: format retry budget within one web attempt
        max_web_retries: total retry budget (network + format)
        engine: optional model override
        interaction_logger: optional logging hook
        n_samples: override for DETECTOR_N_SAMPLES; None = use module default.
                   Set to 1 to disable voting.

    Returns:
        List[{label, hypothesis, dp_category, bbox: [x_min,y_min,x_max,y_max],
              _vote_support: [run_idx,...], (optional _alt_labels, _loop2_appended)}]
        bbox is in [0, 1000] integer normalized coords.
    """
    sop = _load_sop()
    N = n_samples if n_samples is not None else DETECTOR_N_SAMPLES
    if N < 1:
        N = 1

    hint_block = ""
    if stylize_hint and stylize_hint.get("is_stylized"):
        hint_block = (
            f"\n\n[STYLIZE HINT] Source is stylized/illustration "
            f"(reason: {stylize_hint.get('reason', 'unknown')}). "
            f"Do not expect realistic face landmarks; use cartoon-friendly ROI naming.\n"
        )

    user_prompt = (
        f"{sop}"
        f"{hint_block}\n\n"
        f"---\n"
        f"**Task input**:\n"
        f"- op: {op}\n"
        f"- instruction: {instruction}\n\n"
        f"Compare the two images (image 1 = src, image 2 = tgt) and output a JSON object\n"
        f"following the schema in the SOP above.\n"
    )

    image_paths = [str(src_path), str(tgt_path)]
    run_kwargs = dict(
        user_prompt=user_prompt,
        image_paths=image_paths,
        max_parse_retries=max_parse_retries,
        max_web_retries=max_web_retries,
        engine=engine,
        interaction_logger=interaction_logger,
    )

    if N == 1:
        rois = _run_one_detector(run_idx=0, **run_kwargs)
        # Even single-run path gets vote_support metadata for schema uniformity.
        for r in rois:
            r["_vote_support"] = [0]
        # Also fire off scope parser in parallel with... nothing here; just call.
        scope = parse_instance_scope(instruction, engine=engine)
    else:
        # Parallel N Detector calls + Loop 2 scope parser (all independent).
        with ThreadPoolExecutor(max_workers=N + 1) as ex:
            detector_futures = [
                ex.submit(_run_one_detector, run_idx=i, **run_kwargs)
                for i in range(N)
            ]
            scope_future = ex.submit(parse_instance_scope, instruction, engine=engine)

            runs: List[List[Dict]] = []
            for i, f in enumerate(detector_futures):
                try:
                    runs.append(f.result())
                except Exception as e:
                    print(f"[detect_rois] Detector run {i} failed: "
                          f"{type(e).__name__}: {e}")
            try:
                scope = scope_future.result()
            except Exception as e:
                print(f"[detect_rois] scope parser failed: {type(e).__name__}: {e}")
                scope = {"is_instance_scoped": False, "confidence": "low"}

        if not runs:
            raise RuntimeError("All Detector runs failed")

        # v5 P6.19 (2026-07-28): Debug output for IoU threshold tuning.
        # Save raw runs (before merge) if DETECTOR_DEBUG_DUMP env var is set.
        import os
        if os.environ.get("DETECTOR_DEBUG_DUMP"):
            debug_path = Path(os.environ["DETECTOR_DEBUG_DUMP"])
            debug_path.parent.mkdir(parents=True, exist_ok=True)
            import json
            debug_path.write_text(json.dumps({
                "runs": runs,
                "instruction": instruction,
                "src_path": str(src_path),
                "tgt_path": str(tgt_path),
            }, ensure_ascii=False, indent=2))
            print(f"[detect_rois] Debug: saved raw runs → {debug_path}")

        rois = _merge_roi_runs(runs)

    # v5 P6.4b Loop 2: attribute-aware cross-instance scope gap-check.
    # If the instruction targets a specific instance among siblings and no
    # existing DP3_scope ROI's LABEL covers the modified attribute, append a
    # focused sibling-attribute ROI so Judge can verify.
    #
    # Previous P6.4 trigger was "no DP3_scope at all → append", which never
    # fired on wrong18 because Detector nearly always lists at least one
    # DP3_scope ROI (often about a different attribute than the one edited).
    # gie_747c is the canonical case: Detector listed a DP3 ROI for the
    # RIGHT player's *position* but missed the LEFT player's *gloves color*.
    #
    # `scope` was computed above (in parallel with Detector calls if N > 1).
    if scope.get("is_instance_scoped") and scope.get("confidence") in ("high", "medium"):
        attr = scope.get("modified_attribute") or ""
        target = scope.get("target_type") or "instance"
        specifier = scope.get("instance_specifier") or "specific instance"
        sibling_desc = scope.get("sibling_constraint") or ""

        attr_kws = _attribute_keywords(attr)
        if not _dp3_label_covers(rois, attr_kws):
            sibling_clause = (
                sibling_desc
                if sibling_desc
                else f"other {target}s should preserve their '{attr}'"
            )
            rois.append({
                "label": f"cross-instance {attr} check ({target} / {specifier})",
                "hypothesis": (
                    f"Instruction targets '{specifier}' for the attribute '{attr}'. "
                    f"Sibling constraint: {sibling_clause}. "
                    f"Check whether OTHER {target}s (not '{specifier}') also had their "
                    f"'{attr}' changed in tgt vs src. If no such non-target instance "
                    f"is visible in the frame, judge no_change."
                ),
                "dp_category": "DP3_scope",
                "bbox": [0, 0, 1000, 1000],
                "_loop2_appended": True,
                "_loop2_scope": {
                    "modified_attribute": attr,
                    "target_type": target,
                    "instance_specifier": specifier,
                    "confidence": scope.get("confidence"),
                    "attr_keywords": sorted(attr_kws),
                },
            })

    return rois


if __name__ == "__main__":
    # Piece 2 does not run this — Piece 3 will after SOP is written.
    # Just verify the module imports cleanly.
    print("mllm_roi_detect module imports OK")
    print(f"SOP path: {SOP_PATH}")
    print(f"SOP exists: {SOP_PATH.exists()} (expected False until Piece 3)")
