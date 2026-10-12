"""Phase A -> Classifier -> C -> Router -> D orchestrator: judge one UID end-to-end.

v5 P6.6 pipeline:
  Phase A: ROI Detector (1 MLLM call) -> list of ROIs
  Phase A.5: M/P/F Classifier (per-ROI MLLM call, concurrent) -> label + optional sub-ROI split
  Phase B: cv2 Measurer for each (sub-)ROI + full-image baseline
  Phase C: Per-(sub-)ROI Judge with dimension-aware hypothesis
  Phase C.5: Router -> map (M/P/F, Judge verdict) to routed outcome
  Phase D: Aggregate -> DP scores -> final verdict + severity

Safety fallback:
  If Classifier labels ALL ROIs as F, revert to original P6.5 flow
  (no gate: run Judge over Detector ROIs directly). Marked
  `_mpf_fallback_all_f=True` on the record for audit.

Agent (this file) does NOT look at images -- all vision goes through MLLM
calls. cv2 is used only for measurement.
"""
from __future__ import annotations

import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional

from src.tools.mllm_roi_detect import detect_rois
from src.tools.mllm_crop_judge import (
    judge_crop,
    judge_full_image_minimal_edit,
    DP_MINI_SOP,
)
from src.tools.cv2_crop import crop_by_bbox_1000
from src.tools.cv2_measure import compute_baseline_stats, measure_pair
from src.tools.stylize_detect import is_stylized, stylized_by_op
from src.tools.mpf_classifier import classify_roi, expand_subrois, classify_rois_batch
from src.tools.mpf_router import route_verdict, all_f_fallback
from src.tools.authorization_arbiter import apply_arbiter
from src.tools.spatial_geometry_verifier import run_spatial_verification, SPATIAL_DPS
from src.tools.llm_client import config as _cfg
from src.tools.task_context_registry import DEFAULT_TASK
from src.orchestrator.aggregator import aggregate
# v7: Window 4 integration - new tool imports
from src.tools.task_classifier import classify_task_type
from src.tools.batch_alignment import run_alignment_tools
from src.tools.batch_visualization import run_visualization_tools
from src.tools.batch_signals import run_signal_tools
from src.tools.batch_rois import run_roi_tools
from src.tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise
from src.orchestrator.aggregator_hep import aggregate_hep


CLASSIFIER_WORKERS = 3   # matches Detector N=3 pattern
# v5 P6.28 (2026-08-05): Judge concurrency. Judge was the only serial phase
# (Detector/Classifier/Arbiter were already pooled) and 61% of case latency.
# Kept at 3 to match the existing pool sizes rather than chasing throughput —
# the endpoint has shown 500s under load, and a larger pool is a tuning question
# that needs its own measurement, not a free win.
JUDGE_WORKERS = int(os.environ.get("JUDGE_WORKERS", "3"))
# v5 P6.28: batch the Classifier into one call (env override for A/B).
ENABLE_CLASSIFIER_BATCH = (
    os.environ.get("CLASSIFIER_BATCH", "1").lower() in ("1", "true", "yes")
)

_DIMENSION_HINTS = {
    # v5 P6.7: dimension hints are PRIORITY guidance, not exclusive filter.
    # Old wording ("OUT OF SCOPE") caused Judge to ignore obvious changes
    # in other dimensions (e.g. mouth [pose] sub-ROI ignoring smile
    # expression change because "not pose"). New wording: focus first on
    # the named dimension but still report any clear violations in other
    # dimensions.
    "style": ("PRIMARY focus: visual style / texture / rendering / palette. "
              "If clear violations exist in other dimensions (identity/pose/"
              "content), still note them but keep the style dimension as "
              "your main concern."),
    "identity": ("PRIMARY focus: recognizable identity, facial structure, "
                 "distinguishing marks. Style-only changes may be authorized "
                 "if instruction allows stylization. Still note other-"
                 "dimension violations if unmistakable."),
    "pose": ("PRIMARY focus: body/head posture, gaze direction, orientation. "
             "If facial expression or content clearly changed (e.g. mouth "
             "smile appearing), that is relevant to your judgment even in a "
             "pose ROI — do not artificially ignore it."),
    "content": ("PRIMARY focus: WHAT the object is (semantic category). "
                "Style/pose changes on the same object may be authorized. "
                "Still note if content itself changed."),
    "structure": ("PRIMARY focus: geometric / anatomical / physical structure. "
                  "Style/color changes may be authorized. Still note if "
                  "structural violations are clear."),
}


def _build_hypothesis(roi: Dict) -> str:
    """Attach dimension focus hint to hypothesis for sub-ROIs.

    Regular (non-sub) ROIs pass through unchanged.

    v5 P6.24 (方案B): if the merge kept alternate hypotheses from other Detector
    runs/engines for this cluster (_alt_hypotheses), append them so the Judge
    checks each — prevents first-wins from burying a precise insight one run had.
    """
    base = roi.get("hypothesis", "") or ""
    alts = roi.get("_alt_hypotheses") or []
    if alts:
        alt_block = "\n".join(f"  - {a}" for a in alts)
        base = (
            f"{base}\n\n[Other detector hypotheses for this same region — "
            f"verify EACH independently, any one being true means a change occurred]:\n"
            f"{alt_block}"
        )
    dim = roi.get("_mpf_dimension")
    if not dim:
        return base
    hint = _DIMENSION_HINTS.get(dim, "")
    if not hint:
        return base
    return f"{base}\n\n[Dimension focus: {dim}] {hint}"


def _judge_one_roi_with_routing(
    j: int,
    roi: Dict,
    src_path: str,
    tgt_path: str,
    baseline,
    instruction: str,
    judge_engine: str,
    interaction_logger,
    log,
    total: int,
    src_image_wh: Optional[tuple] = None,
    # v7: Window 4 integration - tool evidence parameters
    alignment_results: Optional[Dict] = None,
    visualization_results: Optional[Dict] = None,
    signal_results: Optional[Dict] = None,
    roi_results: Optional[Dict] = None,
    # v7: Window 5 integration - refined bbox
    refined_bbox: Optional[Dict] = None,
) -> Dict:
    """Run Phase B (crop + cv2) + Phase C (Judge) + Router for a single ROI.

    Combines the functionality of _judge_one_roi and _judge_and_route.
    Returns a per_roi_verdict rec with routing applied.

    v7: Now accepts optional tool evidence from Phase B enhanced tools and
    refined bbox from Window 5.
    """
    # Handle F-labeled ROIs (skip judge)
    if roi.get("_mpf_label") == "F":
        log(f"    [{j+1}/{total}] {roi.get('dp_category','?'):<22} mpf=F -> skipped")
        return {
            "roi_idx": j,
            "dp_category": roi.get("dp_category"),
            "bbox": roi.get("bbox"),
            "label": roi.get("label"),
            "hypothesis": roi.get("hypothesis"),
            "_mpf_label": "F",
            "_mpf_reason": roi.get("_mpf_reason"),
            "_mpf_dimension": roi.get("_mpf_dimension"),
            "_mpf_parent_label": roi.get("_mpf_parent_label"),
            "_routed_outcome": "skipped_F",
            "_routed_reason": "F: no judge needed",
            "verdict": None,
        }

    # Extract ROI info
    dp = roi["dp_category"]
    bbox = roi["bbox"]
    label = roi.get("label")
    hypothesis = _build_hypothesis(roi)

    rec = {
        "roi_idx": j,
        "dp_category": dp,
        "bbox": bbox,
        "label": label,
        "hypothesis": hypothesis,
        "_mpf_label": roi.get("_mpf_label"),
        "_mpf_reason": roi.get("_mpf_reason"),
        "_mpf_dimension": roi.get("_mpf_dimension"),
        "_mpf_parent_label": roi.get("_mpf_parent_label"),
    }

    # Skip if no mini-SOP available
    if dp != "no_change" and dp not in DP_MINI_SOP:
        log(f"    [{j+1}/{total}] {dp:<22} SKIP (no mini-SOP)")
        rec["skipped"] = "no_mini_sop"
        rec["_routed_outcome"] = "skipped_no_sop"
        rec["_routed_reason"] = "No mini-SOP available"
        return rec

    # Handle no_change
    if dp == "no_change":
        rec["verdict"] = {
            "verdict": "no_change",
            "certainty": "plausible",
            "visual_observation": "Detector 报告无变化",
            "reasoning": "Detector Phase A output"
        }
        routed = route_verdict(rec.get("_mpf_label"), rec["verdict"], dp_category=dp)
        rec["_routed_outcome"] = routed["_routed_outcome"]
        rec["_routed_reason"] = routed["_routed_reason"]
        if routed.get("verdict") is not None:
            rec["verdict"] = routed["verdict"]
        return rec

    # v7: Use refined bbox if available and confident
    src_bbox_to_use = bbox
    tgt_bbox_to_use = bbox

    if refined_bbox and refined_bbox.get('status') == 'success':
        confidence = refined_bbox.get('confidence', 0)
        if confidence > 0.7:
            src_bbox_to_use = refined_bbox.get('refined_src_bbox', bbox)
            tgt_bbox_to_use = refined_bbox.get('refined_tgt_bbox', bbox)
            rec["_used_refined_bbox"] = True
            rec["_refined_confidence"] = confidence
            rec["_refined_method"] = refined_bbox.get('method')
        else:
            rec["_used_refined_bbox"] = False
            rec["_refined_confidence"] = confidence

    # Crop images
    try:
        src_crop = crop_by_bbox_1000(src_path, src_bbox_to_use, pad_ratio=0.30)
        tgt_crop = crop_by_bbox_1000(tgt_path, tgt_bbox_to_use, pad_ratio=0.30)
    except Exception as e:
        rec["error"] = f"crop: {e}"
        rec["_routed_outcome"] = "error"
        rec["_routed_reason"] = f"Crop failed: {e}"
        log(f"    [{j+1}/{total}] crop failed: {e}")
        return rec

    # Measure pair with cv2
    try:
        stats = measure_pair(
            src_crop, tgt_crop,
            baseline=baseline if isinstance(baseline, dict) and "baseline_ssim" in baseline else None,
        )
    except Exception as e:
        stats = {"error": str(e)}
    rec["cv2_stats"] = stats

    # Run judge
    t_r = time.time()
    try:
        v = judge_crop(
            src_crop=src_crop, tgt_crop=tgt_crop,
            dp_category=dp, hypothesis=hypothesis, label=label,
            instruction=instruction, cv2_stats=stats,
            bbox_1000=bbox,
            src_image_wh=src_image_wh,
            # v7: Window 4 integration - pass tool evidence
            alignment_results=alignment_results,
            visualization_results=visualization_results,
            signal_results=signal_results,
            roi_results=roi_results,
            engine=judge_engine,
            interaction_logger=interaction_logger,
        )
        rec["verdict"] = v
        rec["elapsed_sec"] = round(time.time() - t_r, 2)
        log(f"    [{j+1}/{total}] {dp:<22} mpf={rec.get('_mpf_label','?')} "
            f"-> {v['verdict']:<14} ({v['certainty']}, {rec['elapsed_sec']}s)")
    except Exception as e:
        rec["error"] = f"judge: {type(e).__name__}: {e}"
        rec["elapsed_sec"] = round(time.time() - t_r, 2)
        rec["_routed_outcome"] = "error"
        rec["_routed_reason"] = f"Judge failed: {e}"
        log(f"    [{j+1}/{total}] {dp:<22} JUDGE FAILED: {e}")
        return rec

    # Apply DP-aware Router mapping
    routed = route_verdict(
        rec.get("_mpf_label"),
        rec.get("verdict"),
        dp_category=rec.get("dp_category"),
    )
    rec["_routed_outcome"] = routed["_routed_outcome"]
    rec["_routed_reason"] = routed["_routed_reason"]
    if routed.get("verdict") is not None:
        rec["verdict"] = routed["verdict"]

    return rec


def _judge_one_roi(
    roi: Dict,
    src_path: str,
    tgt_path: str,
    baseline,
    instruction: str,
    engine: Optional[str],
    interaction_logger,
    log,
    idx: int,
    total: int,
    src_image_wh: Optional[tuple] = None,
    # v7: Window 4 integration - tool evidence parameters
    alignment_results: Optional[Dict] = None,
    visualization_results: Optional[Dict] = None,
    signal_results: Optional[Dict] = None,
    roi_results: Optional[Dict] = None,
    # v7: Window 5 integration - refined bbox
    refined_bbox: Optional[Dict] = None,
) -> Dict:
    """Run Phase B (crop + cv2) + Phase C (Judge) for a single (sub-)ROI.

    Returns a per_roi_verdict rec (before Router mapping).

    v7: Now accepts optional tool evidence from Phase B enhanced tools and
    refined bbox from Window 5.
    """
    dp = roi["dp_category"]
    bbox = roi["bbox"]
    label = roi.get("label")
    hypothesis = _build_hypothesis(roi)

    rec = {
        "roi_idx": idx,
        "dp_category": dp,
        "bbox": bbox,
        "label": label,
        "hypothesis": hypothesis,
        "_mpf_label": roi.get("_mpf_label"),
        "_mpf_reason": roi.get("_mpf_reason"),
        "_mpf_dimension": roi.get("_mpf_dimension"),
        "_mpf_parent_label": roi.get("_mpf_parent_label"),
    }

    if dp != "no_change" and dp not in DP_MINI_SOP:
        log(f"    [{idx+1}/{total}] {dp:<22} SKIP (no mini-SOP)")
        rec["skipped"] = "no_mini_sop"
        return rec

    if dp == "no_change":
        rec["verdict"] = {"verdict": "no_change", "certainty": "plausible",
                          "visual_observation": "Detector 报告无变化",
                          "reasoning": "Detector Phase A output"}
        return rec

    # v7: Use refined bbox if available and confident
    src_bbox_to_use = bbox
    tgt_bbox_to_use = bbox

    if refined_bbox and refined_bbox.get('status') == 'success':
        confidence = refined_bbox.get('confidence', 0)
        if confidence > 0.7:  # High confidence threshold
            src_bbox_to_use = refined_bbox.get('refined_src_bbox', bbox)
            tgt_bbox_to_use = refined_bbox.get('refined_tgt_bbox', bbox)
            rec["_used_refined_bbox"] = True
            rec["_refined_confidence"] = confidence
            rec["_refined_method"] = refined_bbox.get('method')
        else:
            rec["_used_refined_bbox"] = False
            rec["_refined_confidence"] = confidence

    try:
        src_crop = crop_by_bbox_1000(src_path, src_bbox_to_use, pad_ratio=0.30)
        tgt_crop = crop_by_bbox_1000(tgt_path, tgt_bbox_to_use, pad_ratio=0.30)
        # v5 P6.26: resize对齐(align_crop_scale)已删 — A2抗噪证有害-4.3(缩tgt丢细节漏检FN)。
    except Exception as e:
        rec["error"] = f"crop: {e}"
        log(f"    [{idx+1}/{total}] crop failed: {e}")
        return rec

    try:
        stats = measure_pair(
            src_crop, tgt_crop,
            baseline=baseline if isinstance(baseline, dict) and "baseline_ssim" in baseline else None,
        )
    except Exception as e:
        stats = {"error": str(e)}
    rec["cv2_stats"] = stats

    t_r = time.time()
    try:
        # v5 P6.26: authorized_here 已删 — 与Router M-skip功能重叠, 授权判断归口授权仲裁器。
        v = judge_crop(
            src_crop=src_crop, tgt_crop=tgt_crop,
            dp_category=dp, hypothesis=hypothesis, label=label,
            instruction=instruction, cv2_stats=stats,
            bbox_1000=bbox,
            src_image_wh=src_image_wh,
            # v7: Window 4 integration - pass tool evidence
            alignment_results=alignment_results,
            visualization_results=visualization_results,
            signal_results=signal_results,
            roi_results=roi_results,
            engine=judge_engine, interaction_logger=interaction_logger,
        )
        rec["verdict"] = v
        rec["elapsed_sec"] = round(time.time() - t_r, 2)
        log(f"    [{idx+1}/{total}] {dp:<22} mpf={rec.get('_mpf_label','?')} "
            f"-> {v['verdict']:<14} ({v['certainty']}, {rec['elapsed_sec']}s)")
    except Exception as e:
        rec["error"] = f"judge: {type(e).__name__}: {e}"
        rec["elapsed_sec"] = round(time.time() - t_r, 2)
        log(f"    [{idx+1}/{total}] {dp:<22} JUDGE FAILED: {e}")
    return rec


def judge_one(
    uid: str,
    op: str,
    instruction: str,
    src_path: str,
    tgt_path: str,
    task_context: str = DEFAULT_TASK,
    detector_engine: Optional[str] = None,
    classifier_engine: Optional[str] = None,
    judge_engine: Optional[str] = None,
    arbiter_engine: Optional[str] = None,
    verifier_engine: Optional[str] = None,
    interaction_logger=None,
    verbose: bool = True,
    fixed_rois: Optional[list] = None,
    # v7: Window 4 integration parameters
    use_hep_aggregation: bool = True,
    use_enhanced_tools: bool = True,
    use_roi_refinement: bool = True,
) -> Dict:
    """Judge one UID end-to-end with M/P/F gating (v7 with enhanced tools).

    fixed_rois (v5 P6.25 A2抗噪): 若提供, 跳过 Detector 直接用这批 ROI 跑下游,
    消除 N=3 采样噪声, 用于干净隔离 Classifier/Judge 改动的效果。

    Args:
      uid, op, instruction: metadata
      src_path, tgt_path: image paths
      task_context: routes Classifier to strictness profile
        (default `precision_edit`; auto-extended via registry on unseen ID)
      detector_engine: Detector-only engine (required)
      classifier_engine: Classifier-only engine (required)
      judge_engine: Judge-only engine (required)
      arbiter_engine: Arbiter-only engine (required)
      verifier_engine: Spatial verifier engine (required)
      interaction_logger: optional MLLM call logger
      verbose: print progress (default True)
      use_hep_aggregation: if True, use H→E→P aggregation (v7); if False, use old min_score
      use_enhanced_tools: if True, run Phase B enhanced tools (alignment, viz, signals, ROI)
      use_roi_refinement: if True, use ROI pairwise refinement (Window 5)

    Returns record:
      {
        uid, op, instruction, src_path, tgt_path, task_context,
        stylize_hint, baseline,
        rois: [<Detector output>],
        classify_results: [<Classifier output aligned with rois>],
        expanded_rois: [<sub-ROI expansion>],
        _mpf_fallback_all_f: bool,
        per_roi_verdicts: [ ... with _routed_outcome / _routed_reason ],
        aggregated: { ... },
        tool_results: {  # v7 only if use_enhanced_tools=True
          task_type, alignment, visualization, signals, rois, roi_refined
        },
        elapsed: {phase_a, phase_classify, phase_b_plus_c, total}
      }
    """
    t_all = time.time()
    log = print if verbose else (lambda *a, **k: None)

    # 必须显式指定各阶段 engine，不使用默认值
    if detector_engine is None:
        raise ValueError("judge_one: 必须指定 detector_engine 参数")

    if classifier_engine is None:
        raise ValueError("judge_one: 必须指定 classifier_engine 参数")

    if judge_engine is None:
        raise ValueError("judge_one: 必须指定 judge_engine 参数")

    if arbiter_engine is None:
        raise ValueError("judge_one: 必须指定 arbiter_engine 参数")

    if verifier_engine is None:
        raise ValueError("judge_one: 必须指定 verifier_engine 参数")

    # --- Stylize hint on src ---
    try:
        stylize_hint = is_stylized(src_path)
    except Exception as e:
        log(f"  stylize_detect failed: {e}")
        stylize_hint = None
    op_stylized = stylized_by_op(op)
    if op_stylized and stylize_hint:
        stylize_hint["is_stylized"] = True
        stylize_hint["reason"] = (stylize_hint.get("reason") or "") + f"; op={op}"

    # --- Phase A: ROI Detect ---
    # v5 P6.25 (A2抗噪评测, 2026-08-03): 若传入 fixed_rois, 跳过 Detector 直接复用,
    # 消除 N=3 采样噪声(35% ROI单次不稳). 用于干净隔离下游改动(Classifier/Judge)效果。
    log(f"  Phase A: ROI Detect...")
    t0 = time.time()
    try:
        if fixed_rois is not None:
            import copy as _copy
            rois = _copy.deepcopy(fixed_rois)
            elapsed_a = time.time() - t0
            log(f"    -> {len(rois)} ROIs (FIXED, Detector skipped for A2 抗噪评测)")
        else:
            rois = detect_rois(
                src_path=src_path, tgt_path=tgt_path,
                instruction=instruction, op=op,
                stylize_hint=stylize_hint,
                engine=detector_engine, interaction_logger=interaction_logger,
            )
            elapsed_a = time.time() - t0
            log(f"    -> {len(rois)} ROIs in {elapsed_a:.1f}s (detector={detector_engine})")
    except Exception as e:
        return {
            "uid": uid, "op": op, "instruction": instruction,
            "src_path": src_path, "tgt_path": tgt_path,
            "task_context": task_context,
            "error": f"Phase A failed: {type(e).__name__}: {e}",
            "elapsed": {"total": round(time.time() - t_all, 2)},
        }

    # v5 P6.17 (2026-07-27): tier/relocation fully removed. Detector ROIs flow
    # straight to the Classifier and are cropped by their own bbox (as in P6.11).
    # roi_relocate.py stays on disk as an inert skeleton for a future redesign;
    # nothing in the live path imports it.

    # --- Phase A.5: M/P/F Classifier (concurrent per-ROI) ---
    log(f"  Phase A.5: MPF Classifier (task_context={task_context})...")
    t_cls = time.time()

    def _classify_one(roi):
        return classify_roi(
            src_path=src_path,
            bbox=roi["bbox"],
            label=roi.get("label", ""),
            dp_hint=roi.get("dp_category", "?"),
            instruction=instruction,
            task_context=task_context,
            engine=classifier_engine,
            interaction_logger=interaction_logger,
        )

    classify_results: List[Dict] = [None] * len(rois)
    if rois:
        # v5 P6.28 (2026-08-05): try ONE batched call first. Every per-ROI call
        # uploaded the same full src image, so a 19-ROI case sent that image 19
        # times. Batching sends it once. On any failure/misalignment we fall back
        # to the per-ROI path below rather than guess labels.
        batched = None
        if ENABLE_CLASSIFIER_BATCH and len(rois) > 1:
            batched = classify_rois_batch(
                src_path=src_path, rois=rois, instruction=instruction,
                task_context=task_context, engine=classifier_engine,
                interaction_logger=interaction_logger,
            )
            if batched is None:
                log(f"    batched classify failed -> falling back to per-ROI")

        if batched is not None:
            classify_results = batched
            log(f"    -> batched into 1 call (was {len(rois)})")
        else:
            with ThreadPoolExecutor(max_workers=CLASSIFIER_WORKERS) as ex:
                futs = {ex.submit(_classify_one, r): i for i, r in enumerate(rois)}
                for fu in futs:
                    i = futs[fu]
                    try:
                        classify_results[i] = fu.result()
                    except Exception as e:
                        classify_results[i] = {
                            "label": "P",
                            "reason": f"classifier failure: {type(e).__name__}: {e}",
                            "_classifier_error": True,
                        }
    elapsed_cls = time.time() - t_cls
    log(f"    -> classified {len(rois)} ROIs in {elapsed_cls:.1f}s")

    # --- Classifier error collection (v5 P6.16, 2026-07-27) ---
    #
    # A Classifier MLLM failure previously fell back to label="P" and flowed
    # into scoring as if it were a real preserve verdict — masking an outright
    # failure as a "looks normal" result. Per the "信息不完整绝不打分" rule, a
    # Classifier failure must fail the whole case, exactly like a Judge failure.
    # Collect them here (aligned with `rois`) and feed the error gate below.
    classifier_errors = []
    for roi, cres in zip(rois, classify_results):
        if isinstance(cres, dict) and cres.get("_classifier_error"):
            classifier_errors.append({
                "label": roi.get("label"),
                "dp_category": roi.get("dp_category"),
                "error": f"classifier: {cres.get('reason', 'unknown failure')}",
            })
    if classifier_errors:
        log(f"    ⚠️ {len(classifier_errors)} Classifier failure(s) — case will not be scored")

    # --- Expand sub-ROIs ---
    expanded_rois: List[Dict] = []
    for parent, cres in zip(rois, classify_results):
        expanded_rois.extend(expand_subrois(parent, cres))

    # Distribution log
    label_counts: Dict[str, int] = {}
    for r in expanded_rois:
        label_counts[r.get("_mpf_label", "?")] = label_counts.get(r.get("_mpf_label", "?"), 0) + 1
    log(f"    -> expanded to {len(expanded_rois)} (labels={label_counts})")

    # --- Safety fallback: all-F case -> revert to original pipeline ---
    fallback_all_f = all_f_fallback(expanded_rois)
    if fallback_all_f:
        log(f"    -> all-F fallback: reverting to original P6.5 flow")
        rois_to_judge = []
        for i, r in enumerate(rois):
            rr = dict(r)
            # Force P so Router treats them as preserve checks
            rr["_mpf_label"] = "P"
            rr["_mpf_reason"] = "all-F fallback: forced P"
            rois_to_judge.append(rr)
    else:
        rois_to_judge = expanded_rois

    # --- Phase B: Tool Evidence Generation (v7) ---
    log(f"  Phase B: Tool Evidence Generation...")
    t_bc = time.time()

    # Initialize tool results
    task_type = None
    alignment_results = {}
    visualization_results = {}
    signal_results = {}
    roi_results = {}

    if use_enhanced_tools:
        # B.0: Task type classification
        try:
            task_type = classify_task_type(src_path, tgt_path, instruction, op)
            if verbose:
                log(f"    Task type: {task_type}")
        except Exception as e:
            log(f"    Task type classification failed: {e}")
            task_type = 'auto'

        # B.1: Alignment tools
        try:
            alignment_results = run_alignment_tools(src_path, tgt_path, task_type)
            if alignment_results.get('best_method'):
                if verbose:
                    log(f"    Alignment: {alignment_results['best_method']} "
                        f"(conf={alignment_results[alignment_results['best_method']].get('confidence', 0):.2f})")
            else:
                if verbose:
                    log(f"    Alignment: failed")
        except Exception as e:
            log(f"    Alignment tools failed: {e}")
            alignment_results = {'best_method': None}

        # B.2-B.4: Visualization, signals, ROI tools (depend on alignment)
        if alignment_results.get('best_method'):
            best_method_name = alignment_results['best_method']
            best_result = alignment_results[best_method_name]
            aligned_src = best_result.get('aligned_src')
            aligned_tgt = best_result.get('aligned_tgt')

            if aligned_src is not None and aligned_tgt is not None:
                # B.2: Visualization tools
                try:
                    visualization_results = run_visualization_tools(aligned_src, aligned_tgt)
                    if verbose:
                        n_success = sum(1 for v in visualization_results.values()
                                      if v.get('status') == 'success')
                        log(f"    Visualization: {n_success}/{len(visualization_results)} tools succeeded")
                except Exception as e:
                    log(f"    Visualization tools failed: {e}")

                # B.3: Signal tools
                try:
                    signal_results = run_signal_tools(aligned_src, aligned_tgt)
                    if verbose:
                        n_success = sum(1 for v in signal_results.values()
                                      if v.get('status') == 'success')
                        log(f"    Signals: {n_success}/{len(signal_results)} tools succeeded")
                except Exception as e:
                    log(f"    Signal tools failed: {e}")
        else:
            if verbose:
                log(f"    Skipping viz/signals (alignment failed)")

        # B.4: ROI tools (independent of alignment)
        try:
            roi_results = run_roi_tools(src_path, tgt_path)
            if verbose:
                n_success = sum(1 for v in roi_results.values()
                              if v.get('status') == 'success')
                log(f"    ROI detection: {n_success}/{len(roi_results)} tools succeeded")
        except Exception as e:
            log(f"    ROI detection tools failed: {e}")

    # B.6: Baseline stats (always run)
    try:
        baseline = compute_baseline_stats(src_path, tgt_path)
    except Exception as e:
        baseline = {"error": str(e)}
        log(f"    baseline failed: {e}")

    # Load source image dimensions once so Judge can reason about
    # crop-vs-original scale (v5 P6.7: mitigate zoom-in hallucination).
    src_image_wh: Optional[tuple] = None
    try:
        from PIL import Image as _PILImage
        with _PILImage.open(src_path) as _im:
            src_image_wh = _im.size  # (W, H)
    except Exception as e:
        log(f"    src wh load failed: {e}")

    # --- Phase B.5: ROI pairwise refinement (Window 5, v7) ---
    # Must run after rois_to_judge is determined but before Phase C judging
    roi_refined = {}
    if use_enhanced_tools and use_roi_refinement and rois_to_judge:
        log(f"  Phase B.5: ROI Refinement...")
        try:
            roi_refined = refine_roi_pairwise(
                rois=rois_to_judge,
                src_img=src_path,
                tgt_img=tgt_path,
                global_alignment=alignment_results if alignment_results.get('best_method') else None,
            )
            if verbose:
                n_success = sum(1 for v in roi_refined.values()
                              if v.get('status') == 'success' and v.get('confidence', 0) > 0.7)
                log(f"    -> {n_success}/{len(roi_refined)} ROIs refined with high confidence")
        except Exception as e:
            log(f"    ROI refinement failed: {e}")

    # --- Phase C: Judge each (sub-)ROI (F skipped) ---
    #
    # v5 P6.28 (2026-08-05): Judge now runs CONCURRENTLY. It used to be a serial
    # for-loop while Detector / Classifier / Arbiter were all already pooled.
    # Measured on pico_b87b1de12d5a5459: 16 Judge calls summed to 232.7s while
    # the phase took 237.5s (concurrency ratio 0.98x = none), 61% of a 386s case.
    #
    # Per-ROI Judge calls are independent (own crop pair, own prompt, no
    # cross-ROI state) and route_verdict is a pure function of one record, so
    # this changes latency only. Results are written back BY INDEX, so
    # per_roi_verdicts keeps the same order as the serial version and downstream
    # aggregation is unchanged.
    per_roi_verdicts: List[Dict] = [None] * len(rois_to_judge)

    if rois_to_judge:
        with ThreadPoolExecutor(max_workers=JUDGE_WORKERS) as ex:
            futs = {
                ex.submit(
                    _judge_one_roi_with_routing,
                    j=j,
                    roi=roi,
                    src_path=src_path,
                    tgt_path=tgt_path,
                    baseline=baseline,
                    instruction=instruction,
                    judge_engine=judge_engine,
                    interaction_logger=interaction_logger,
                    log=log,
                    total=len(rois_to_judge),
                    src_image_wh=src_image_wh,
                    alignment_results=alignment_results if use_enhanced_tools else None,
                    visualization_results=visualization_results if use_enhanced_tools else None,
                    signal_results=signal_results if use_enhanced_tools else None,
                    roi_results=roi_results if use_enhanced_tools else None,
                    refined_bbox=roi_refined.get(f'roi_{j}') if use_roi_refinement else None,
                ): j
                for j, roi in enumerate(rois_to_judge)
            }
            for fu in futs:
                j = futs[fu]
                try:
                    per_roi_verdicts[j] = fu.result()
                except Exception as e:
                    # A Judge failure must fail the whole case, never be scored as
                    # a benign verdict (信息不完整绝不打分). `_judge_one_roi` already
                    # returns rec["error"] for its own failures; this catches
                    # anything escaping the thread so the error gate still sees it.
                    roi = rois_to_judge[j]
                    per_roi_verdicts[j] = {
                        "roi_idx": j,
                        "dp_category": roi.get("dp_category"),
                        "bbox": roi.get("bbox"),
                        "label": roi.get("label"),
                        "hypothesis": roi.get("hypothesis"),
                        "_mpf_label": roi.get("_mpf_label"),
                        "_mpf_reason": roi.get("_mpf_reason"),
                        "_mpf_dimension": roi.get("_mpf_dimension"),
                        "_mpf_parent_label": roi.get("_mpf_parent_label"),
                        "verdict": None,
                        "error": f"judge: {type(e).__name__}: {e}",
                    }
                    log(f"    [{j+1}/{len(rois_to_judge)}] judge FAILED: "
                        f"{type(e).__name__}: {e}")

    elapsed_bc = time.time() - t_bc
    log(f"  Phase B+C: {elapsed_bc:.1f}s total")

    # --- Phase C.5: Op-conditional overrides (2026-07-21 v5 P6.9) ---
    #
    # 架构变化 (对比 P6.8 教训):
    #   P6.8: Judge 自己在 CoT 里输出 change_type + verdict=authorized
    #         → Judge 用 CoT 空间为变化找理由，把 target-adjacent 变化都豁免
    #         → wrong18 从 72.2% 掉到 55.6%，7 个新 FP
    #   P6.9: Judge 只做视觉感知 (violation / no_change / unverifiable，不允许 authorized)
    #         → change_type 由独立的 text-only Classifier 补齐
    #         → Phase C.5 基于 change_type 决定 override
    #
    # change_type 语义 (由独立 Classifier 判断):
    #   - target_side_effect     : 目标动作的物理遮挡/暴露 (仅几何变化,不含属性改变)
    #   - authorized_change      : 指令明确授权
    #   - local_regen_noise      : diffusion 微差
    #   - new_object_added       : 加了 src 没有的物件 (真违规)
    #   - object_modified        : src 物件被主动改动 (真违规)
    #   - object_removed         : src 物件消失 (真违规)
    #   - global_tone_drift      : 整个 ROI 系统性色调/光照偏移 (真违规)
    #
    # Override 规则:
    #   Fix A (identity_swap / age_gender, M + DP4/DP6):
    #     - subject 就是要变，只要 change_type ∉ 真违规就 override
    #   Fix B (identity_swap / age_gender, P + DP4):
    #     - 只 override change_type ∈ {target_side_effect, local_regen_noise, authorized_change}
    #     - person label 保留 (scope violation)
    #   Fix C (stylize_preserve_id, M + DP8_stylize):
    #     - subject stylization 授权

    _PERSON_LABEL_RE = re.compile(
        r'\bperson\b|\bpeople\b|\bface\b|\bhuman\b|\bfigure\b'
        r'|\baudienc\b|\bbystander\b', re.I,
    )
    # Stricter filter for local-edit ops (clothing/accessory/body):
    # block subject-adjacent body features (eyes, hair, skin…) in addition to face/person.
    # For deep-transform ops (identity_swap/age_gender) these features are M, so
    # we keep the looser PERSON_LABEL_RE there.
    _SUBJECT_BODY_RE = re.compile(
        r'\bperson\b|\bpeople\b|\bface\b|\bhuman\b|\bfigure\b'
        r'|\baudienc\b|\bbystander\b'
        r'|\beye\b|\beyes\b|\bpupil\b|\biris\b|\beyebrow\b|\beyelash\b'
        r'|\bhair\b|\bskin\b|\bcomplexion\b|\bforehead\b|\bear\b|\blip\b'
        r'|\bnose\b|\bteeth\b|\bexpression\b|\bidentity\b', re.I,
    )
    # v5 P6.9-loose (2026-07-21): Fix A vs Fix B use different real-violation sets.
    # Fix A (M subject) — strict: 4 types are real violations.
    # Fix B (P env)     — loosened: only new_object_added and global_tone_drift.
    # Rationale: identity_swap/age_gender are DEEP transforms; diffusion
    # inevitably redraws background objects (water splash, cookie tray,
    # anvil, forge) — that is object_modified per Classifier, but the user
    # accepts these as env spillover. Only genuinely new objects (unauthorized
    # additions) and systematic tone drift stay as real violations.
    _REAL_VIOLATION_A = {
        "new_object_added", "object_modified", "object_removed",
        "global_tone_drift",
    }
    _REAL_VIOLATION_B = {"new_object_added", "global_tone_drift"}

    # Lazy import Classifier (avoid loading if op not in scope)
    _classify_fn = None

    def _get_classifier():
        nonlocal _classify_fn
        if _classify_fn is None:
            from ..tools.change_type_classifier import classify_change_type as _f
            _classify_fn = _f
        return _classify_fn

    def _fill_change_type_if_needed(rec):
        """Look up or compute change_type for this ROI's verdict.
        Only called on ROIs that are Fix A/B/C candidates. Text-only LLM.
        Modifies rec['verdict']['change_type'] in place and returns it.
        """
        v = rec.get("verdict") or {}
        ct = v.get("change_type")
        if ct:
            return ct
        try:
            classify_fn = _get_classifier()
            result = classify_fn(
                instruction=instruction,
                op=op,
                mpf_label=rec.get("_mpf_label") or "?",
                dp_category=rec.get("dp_category") or "?",
                roi_label=rec.get("label") or "",
                judge_observation=v.get("visual_observation") or "",
                judge_reasoning=v.get("reasoning") or "",
            )
            ct = result.get("change_type", "none")
            # write back to Judge's verdict so downstream sees it
            v["change_type"] = ct
            v["_change_type_reason"] = result.get("reasoning", "")
            rec["verdict"] = v
        except Exception as e:
            log(f"    change_type classify failed: {e}")
            ct = "none"
        return ct

    # Fix A + B: deep-transform ops vs local-edit ops
    # v5 P6.11 (2026-07-22): narrow extension — only accessory_edit added to local-edit.
    # clothing_edit / body_edit / other_human / pose_action were tried but caused FP
    # (offline rescore: train96 FP 14→21). These ops' P+DP4 violations are real, not spillover.
    # accessory_edit is safe to extend: small accessory replacement has documented
    # background-object color spillover (decorative panel, text label) that Classifier
    # classifies as object_modified/local_regen_noise.
    _OP_DEEP_TRANSFORM = {"identity_swap", "age_gender"}
    _OP_LOCAL_EDIT = {"accessory_edit"}
    _OP_ABSTRACT_TRANSFORM = _OP_DEEP_TRANSFORM | _OP_LOCAL_EDIT
    if op in _OP_ABSTRACT_TRANSFORM:
        label_block_re = _SUBJECT_BODY_RE if op in _OP_LOCAL_EDIT else _PERSON_LABEL_RE
        n_a = n_b = n_a_skip = n_b_skip = 0
        for r in per_roi_verdicts:
            v = r.get("verdict") or {}
            if not isinstance(v, dict) or v.get("verdict") != "violation":
                continue
            dp = r.get("dp_category", "")
            mpf = r.get("_mpf_label", "?")
            label = r.get("label", "") or ""

            # Only call classifier for candidate override ROIs to control cost
            is_a_candidate = mpf == "M" and dp in {"DP4_preserve", "DP6_spatial"}
            # Fix B (P6.11): cover P+DP4 + P+DP6_spatial (DP6: zoom side effect for deep transforms)
            is_b_candidate = mpf == "P" and dp in {"DP4_preserve", "DP6_spatial"} and \
                             not label_block_re.search(label)
            if not (is_a_candidate or is_b_candidate):
                continue

            ct = _fill_change_type_if_needed(r)

            # Fix A: subject M-labeled DP4/DP6 (strict — 4 real violation types)
            if is_a_candidate:
                if ct in _REAL_VIOLATION_A:
                    n_a_skip += 1
                    continue
                new_v = dict(v, verdict="authorized",
                             reasoning=f"[op_override:{op}:A:ct={ct}] Subject "
                                       f"change authorized. {v.get('reasoning','')}")
                r["verdict"] = new_v
                r["_routed_outcome"] = "pass"
                r["_op_override"] = f"{op}:A:subject_M:{dp}:ct={ct}"
                n_a += 1

            # Fix B: env/background P-labeled DP4 (loosened — only new_object_added
            # and global_tone_drift stay as real violations; object_modified /
            # object_removed on env are treated as diffusion spillover for
            # identity_swap / age_gender deep transforms)
            elif is_b_candidate:
                if ct in _REAL_VIOLATION_B:
                    n_b_skip += 1
                    continue
                new_v = dict(v, verdict="authorized",
                             reasoning=f"[op_override:{op}:B:ct={ct}] Env spillover "
                                       f"acceptable. {v.get('reasoning','')}")
                r["verdict"] = new_v
                r["_routed_outcome"] = "pass"
                r["_op_override"] = f"{op}:B:env_P:DP4:ct={ct}"
                n_b += 1

        if n_a or n_b or n_a_skip or n_b_skip:
            log(f"  Phase C.5 [{op}]: A={n_a}/skip={n_a_skip} subject_M, "
                f"B={n_b}/skip={n_b_skip} env_P overrides")

    # Fix C: stylize_preserve_id — M-labeled DP8_stylize violations
    # Fix C-ext (P6.11): also override P+DP3_scope stylize spillover on secondary
    # persons — when full-image stylization bleeds onto a secondary person, that
    # is expected diffusion behaviour, not a real scope violation.
    _OP_STYLIZE_ID = {"stylize_preserve_id"}
    if op in _OP_STYLIZE_ID:
        n_c = n_c_ext = 0
        for r in per_roi_verdicts:
            v = r.get("verdict") or {}
            if not isinstance(v, dict) or v.get("verdict") != "violation":
                continue
            dp = r.get("dp_category", "")
            mpf = r.get("_mpf_label", "?")
            label = r.get("label", "") or ""
            if dp == "DP8_stylize" and mpf == "M":
                new_v = dict(v, verdict="authorized",
                             reasoning=f"[op_override:{op}:C] Stylization of "
                                       f"subject is authorized. {v.get('reasoning','')}")
                r["verdict"] = new_v
                r["_routed_outcome"] = "pass"
                r["_op_override"] = f"{op}:C:subject_M:DP8"
                n_c += 1
            elif dp in {"DP3_scope", "DP8_stylize"} and mpf == "P" and \
                    not _PERSON_LABEL_RE.search(label):
                # Stylize spillover onto secondary non-person region is expected
                ct = _fill_change_type_if_needed(r)
                if ct not in _REAL_VIOLATION_B:
                    new_v = dict(v, verdict="authorized",
                                 reasoning=f"[op_override:{op}:C-ext:ct={ct}] Stylize "
                                           f"spillover on secondary region acceptable. "
                                           f"{v.get('reasoning','')}")
                    r["verdict"] = new_v
                    r["_routed_outcome"] = "pass"
                    r["_op_override"] = f"{op}:C-ext:P:{dp}:ct={ct}"
                    n_c_ext += 1
        if n_c or n_c_ext:
            log(f"  Phase C.5 [{op}]: C={n_c} DP8_stylize subject_M, "
                f"C-ext={n_c_ext} P+scope/stylize spillover overrides")

    # --- Phase C.6: Authorization Arbiter (post-hoc licensing, v5 P6.22) ---
    # 事后追认: 对 driving-violation ROI 判 authorize/deny(因果必然性 + 空间约束),
    # authorize 的翻 violation->authorized(aggregator 扣0)。当前 evidence 引擎为 gpt-6-astra。
    # API 失败 → 记为 stage failure, 由下方 error gate 拦截(信息不完整不打分)。
    arbiter_error = None
    if getattr(_cfg, "ENABLE_ARBITER", False):
        try:
            n_flip = apply_arbiter(
                per_roi_verdicts, src_path=src_path, tgt_path=tgt_path,
                instruction=instruction,
                engine=arbiter_engine,   # v5: honor全局引擎覆盖(全盘加速实验)
                interaction_logger=interaction_logger, log=log,
            )
        except Exception as e:
            arbiter_error = f"arbiter: {type(e).__name__}: {e}"
            log(f"  ⚠️ Phase C.6 Arbiter FAILED: {arbiter_error}")

    # --- Phase C.7: Spatial Geometry Verifier (v6, 2026-08-18) ---
    # 对 DP2/DP6/DP10 的 violation 做像素级二次验证:
    # 生成 Canny 彩色叠图、Canny+src半透明背景、像素差异热图,
    # 连同 src+tgt 原图共 5 张发给强模型, 要求用固定背景结构线确认偏移是否真实存在.
    # 失败时静默保留原 verdict, 不触发 error gate.
    if getattr(_cfg, "ENABLE_SPATIAL_VERIFIER", False):
        run_spatial_verification(
            per_roi_verdicts=per_roi_verdicts,
            src_path=src_path,
            tgt_path=tgt_path,
            instruction=instruction,
            engine=verifier_engine,  # 使用 verifier_engine 进行空间验证
            interaction_logger=interaction_logger,
            log=log,
        )

    # --- Phase C.8: Full-image minimal-edit check (v7) ---------------------
    # Unlike the per-ROI DPs, DP15 measures the spatial extent of the entire
    # edit.  Run exactly once for every candidate, after all ROI-level checks,
    # and append a synthetic full-image record so the normal aggregator can
    # include its score in min-of-DP.
    dp15_error = None
    dp15_record = {
        "roi_idx": len(per_roi_verdicts),
        "dp_category": "DP15_minimal_edit",
        "bbox": None,
        "label": "full image",
        "hypothesis": "Measure whether edits remain minimal outside the instructed target.",
        "_mpf_label": None,
        "_mpf_reason": "full-image check",
        "_mpf_dimension": "global",
        "_routed_outcome": "caveat",
        "_routed_reason": "DP15 full-image check pending",
    }
    t_dp15 = time.time()
    log("  Phase C.8: DP15 full-image minimal-edit check...")
    try:
        dp15_verdict = judge_full_image_minimal_edit(
            src_path=src_path,
            tgt_path=tgt_path,
            instruction=instruction,
            engine=judge_engine,
            interaction_logger=interaction_logger,
        )
        dp15_record["verdict"] = dp15_verdict
        routed = route_verdict(
            None, dp15_verdict, dp_category="DP15_minimal_edit"
        )
        dp15_record["_routed_outcome"] = routed["_routed_outcome"]
        dp15_record["_routed_reason"] = routed["_routed_reason"]
        log(
            f"    DP15 -> {dp15_verdict.get('verdict', '?')} "
            f"(score={dp15_verdict.get('minimal_edit_score', '?')}, "
            f"{round(time.time() - t_dp15, 2)}s)"
        )
    except Exception as e:
        dp15_error = f"dp15: {type(e).__name__}: {e}"
        dp15_record["error"] = dp15_error
        dp15_record["verdict"] = None
        log(f"    DP15 FAILED: {dp15_error}")
    dp15_record["elapsed_sec"] = round(time.time() - t_dp15, 2)
    per_roi_verdicts.append(dp15_record)

    # --- Error gate: 任一 ROI 判分失败则整个 case 不打分 ---
    # 原则：信息不完整时绝不打分。不允许静默跳过出错的 ROI、用残缺信息聚合
    # 出一个"看似正常"的结论（曾导致 7 个 DP4 全崩仍误判 pass）。
    # Judge-stage failures (per-ROI) + Classifier-stage failures (from Phase A.5).
    # Both mean information is incomplete → do not score (v5 P6.16).
    err_summary = [
        {"label": r.get("label"), "dp_category": r.get("dp_category"),
         "error": r.get("error")}
        for r in per_roi_verdicts if r.get("error")
    ]
    err_summary.extend(classifier_errors)
    if arbiter_error:
        err_summary.append({"label": "authorization_arbiter",
                            "dp_category": "phase_c6", "error": arbiter_error})
    if err_summary:
        log(f"  ⚠️ CASE NOT SCORED: {len(err_summary)} stage failure(s):")
        for e in err_summary:
            log(f"      [{e['dp_category']}] {e['label']}: {e['error']}")
        aggregated = {
            "verdict": "errored",
            "severity": "unscored",
            "min_score": None,
            "min_score_dp": None,
            "notes": f"{len(err_summary)} stage failure(s) (judge/classifier); case not scored",
            "errored_rois": err_summary,
        }
    else:
        # --- Phase D: Aggregate (only ROIs with a routable verdict) ---
        _skip_outcomes = {"skipped_F", "skipped_mismatch"}
        verdicts_for_agg = [
            r for r in per_roi_verdicts
            if r.get("_routed_outcome") not in _skip_outcomes and r.get("verdict")
        ]

        # v7: Use HEP aggregation or fallback to old min_score
        if use_hep_aggregation:
            aggregated = aggregate_hep(verdicts_for_agg)
        else:
            aggregated = aggregate(verdicts_for_agg)

    elapsed_total = time.time() - t_all
    log(f"  Phase D: {aggregated['verdict']} {aggregated.get('severity')} "
        f"(min={aggregated.get('min_score')} driver={aggregated.get('min_score_dp')})")
    log(f"  TOTAL: {elapsed_total:.1f}s")

    result = {
        "uid": uid, "op": op, "instruction": instruction,
        "src_path": src_path, "tgt_path": tgt_path,
        "task_context": task_context,
        "stylize_hint": stylize_hint,
        "baseline": baseline if isinstance(baseline, dict) else None,
        "rois": rois,
        "classify_results": classify_results,
        "expanded_rois": expanded_rois,
        "_mpf_fallback_all_f": fallback_all_f,
        "_mpf_label_counts": label_counts,
        "per_roi_verdicts": per_roi_verdicts,
        "aggregated": aggregated,
        "elapsed": {
            "phase_a": round(elapsed_a, 2),
            "phase_classify": round(elapsed_cls, 2),
            "phase_b_plus_c": round(elapsed_bc, 2),
            "phase_dp15": round(dp15_record["elapsed_sec"], 2),
            "total": round(elapsed_total, 2),
        },
    }

    # v7: Add tool_results if enhanced tools were used
    if use_enhanced_tools:
        result["tool_results"] = {
            "task_type": task_type,
            "alignment": alignment_results,
            "visualization": visualization_results,
            "signals": signal_results,
            "rois": roi_results,
            "roi_refined": roi_refined if use_roi_refinement else {},
        }

    return result
