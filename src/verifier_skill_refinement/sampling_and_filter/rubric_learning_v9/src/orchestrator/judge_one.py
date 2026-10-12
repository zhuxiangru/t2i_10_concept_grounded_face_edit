"""Judge one UID end-to-end orchestrator with v9 Q/H/E/P atomic check architecture.

v9 pipeline (Q/H/E/P atomic check architecture):
  Phase 0: Determine Atomic Checks (LLM) -> atomic_checks
  Phase A: ROI Detector (MLLM) -> rois (evidence)
  Phase B: M/K/F Classifier (MLLM) -> labels (evidence)
  Phase C: Tool Evidence Generation -> tool_results (evidence)
  Phase D: Judge Atomic Checks (MLLM batch) -> quality_scores (0-10)
  Phase E: Q/H/E/P Aggregation -> Q (qualified), H (qualified), E (score), P (score)

Safety fallback:
  If Classifier labels ALL ROIs as F, revert to original P6.5 flow
  (no gate: run Judge over Detector ROIs directly). Marked
  `_mkf_fallback_all_f=True` on the record for audit.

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
from src.tools.cv2_crop import crop_by_bbox_1000
from src.tools.cv2_measure import compute_baseline_stats, measure_pair
from src.tools.stylize_detect import is_stylized, stylized_by_op
from src.tools.mkf_classifier import classify_rois_batch
from src.tools.llm_client import config as _cfg
from src.tools.task_context_registry import DEFAULT_TASK
# Window 4 integration - tool imports
from src.tools.task_classifier import classify_task_type
from src.tools.batch_alignment import run_alignment_tools
from src.tools.batch_signals import run_signal_tools
from src.tools.batch_rois import run_roi_tools
from src.tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise
# v8: Atomic check architecture
from src.atomic_checks.manager import determine_atomic_checks, judge_atomic_checks_batch
from src.orchestrator.hep_aggregator import aggregate_hep, format_hep_summary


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
    dim = roi.get("_mkf_dimension")
    if not dim:
        return base
    hint = _DIMENSION_HINTS.get(dim, "")
    if not hint:
        return base
    return f"{base}\n\n[Dimension focus: {dim}] {hint}"


def _strip_visualization_images(visualization_results: Dict) -> Dict:
    """Drop image arrays from visualization results, keeping status/summary.

    The judge needs the pictures; the saved record does not. Storing them would
    bloat every result file (7 arrays x 1024x1024x3 per case) with data that can
    be regenerated on demand from src_path/tgt_path.

    Returns a new dict; the input is left untouched.
    """
    stripped = {}
    for tool_name, result in (visualization_results or {}).items():
        if not isinstance(result, dict):
            continue
        entry = {
            'status': result.get('status'),
            'summary': result.get('summary'),
        }
        if result.get('status') != 'success':
            entry['reason'] = result.get('reason', 'unknown')
        stripped[tool_name] = entry
    return stripped


def _strip_alignment_images(alignment_results: Dict) -> Dict:
    """Drop aligned image arrays from alignment results, keeping metadata.

    Same rationale as _strip_visualization_images: 'aligned_src'/'aligned_tgt'
    are numpy arrays that would bloat the saved record. The remaining fields
    (status, confidence, registration, reason) are what downstream consumers
    actually read.

    Returns a new dict; the input is left untouched.
    """
    stripped = {}
    for method_name, result in (alignment_results or {}).items():
        if method_name == 'best_method':
            stripped[method_name] = result
            continue
        if not isinstance(result, dict):
            stripped[method_name] = result
            continue

        entry = {
            k: v for k, v in result.items()
            if k not in ('aligned_src', 'aligned_tgt')
        }
        stripped[method_name] = entry
    return stripped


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
    # Window 4 integration parameters
    use_enhanced_tools: bool = True,
    use_roi_refinement: bool = True,
    # v9 Q/H/E/P thresholds
    Q_threshold: float = 6.0,
    H_threshold: float = 7.0,
) -> Dict:
    """Judge one UID end-to-end with v9 Q/H/E/P atomic check architecture.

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
      use_enhanced_tools: if True, run Phase C enhanced tools (alignment, viz, signals, ROI)
      use_roi_refinement: if True, use ROI pairwise refinement (Window 5)
      Q_threshold: Quality baseline threshold for ALL atomic checks (default 6.0)
      H_threshold: Hard gate threshold for [H] atomic checks (default 7.0)

    Returns record:
      {
        uid, op, instruction, src_path, tgt_path, task_context,
        stylize_hint, baseline,
        rois: [<Detector output>],
        classify_results: [<Classifier output aligned with rois>],
        atomic_checks: [<Phase 0 atomic check items>],
        atomic_check_results: [<Phase D scored atomic checks>],
        aggregated: {verdict, severity, Q, H, E, P, _aggregation_mode},
        tool_results: {  # if use_enhanced_tools=True
          task_type, alignment, visualization, signals, rois, roi_refined
        },
        elapsed: {phase_0, phase_a, phase_b, phase_c_plus_d, total}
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

    # --- Phase 0: Determine Atomic Checks ---
    log(f"  Phase 0: Determine Atomic Checks...")
    t_phase0 = time.time()
    try:
        atomic_checks = determine_atomic_checks(
            instruction=instruction,
            src_path=src_path,
            engine=classifier_engine,
            interaction_logger=interaction_logger,
        )
        elapsed_phase0 = time.time() - t_phase0
        log(f"    -> {len(atomic_checks)} atomic checks in {elapsed_phase0:.1f}s")
        if verbose:
            for i, check in enumerate(atomic_checks):
                log(f"       [{i+1}] {check['check_id']}: {check['description']} "
                    f"(mode={check['requirement_mode']})")
    except Exception as e:
        log(f"    Phase 0 failed: {e}")
        return {
            "uid": uid, "op": op, "instruction": instruction,
            "src_path": src_path, "tgt_path": tgt_path,
            "task_context": task_context,
            "error": f"Phase 0 (determine atomic checks) failed: {type(e).__name__}: {e}",
            "elapsed": {"total": round(time.time() - t_all, 2)},
        }

    # --- Phase B: M/K/F Classifier (concurrent per-ROI) ---
    log(f"  Phase B: MKF Classifier (task_context={task_context})...")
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

    # --- Phase C: Tool Evidence Generation ---
    log(f"  Phase C: Tool Evidence Generation...")
    t_bc = time.time()

    # Initialize tool results
    task_type = None
    alignment_results = {}
    visualization_results = {}
    signal_results = {}
    roi_results = {}

    if use_enhanced_tools:
        # C.0: Task type classification
        try:
            task_type = classify_task_type(src_path, tgt_path, instruction, op)
            if verbose:
                log(f"    Task type: {task_type}")
        except Exception as e:
            log(f"    Task type classification failed: {e}")
            task_type = 'auto'

        # C.1: Alignment tools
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

        # B.2-B.4: Visualization, signals, ROI tools
        # If alignment succeeded, use aligned images; otherwise use original images
        aligned_src = None
        aligned_tgt = None

        if alignment_results.get('best_method'):
            best_method_name = alignment_results['best_method']
            best_result = alignment_results[best_method_name]
            aligned_src = best_result.get('aligned_src')
            aligned_tgt = best_result.get('aligned_tgt')

        # If no alignment, load original images as BGR numpy arrays
        if aligned_src is None or aligned_tgt is None:
            try:
                import cv2
                aligned_src = cv2.imread(src_path)
                aligned_tgt = cv2.imread(tgt_path)
                if verbose:
                    log(f"    Using original images (no alignment needed)")
            except Exception as e:
                log(f"    Failed to load original images: {e}")

        # Run visualization and signal tools if we have images
        if aligned_src is not None and aligned_tgt is not None:
            # C.2: Visualization tools WITH images.
            # The judge (Phase D) needs the pictures to reason about structure
            # and colour; only the on-disk record gets stripped down later via
            # _strip_visualization_images().
            try:
                from src.tools.batch_visualization import run_visualization_tools_full
                visualization_results = run_visualization_tools_full(aligned_src, aligned_tgt)
                if verbose:
                    n_success = sum(1 for v in visualization_results.values()
                                  if v.get('status') == 'success')
                    log(f"    Visualization: {n_success}/{len(visualization_results)} tools succeeded")
            except Exception as e:
                log(f"    Visualization tools failed: {e}")

            # C.3: Signal tools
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
                log(f"    Skipping viz/signals (could not load images)")

        # C.4: ROI tools (independent of alignment)
        try:
            roi_results = run_roi_tools(src_path, tgt_path)
            if verbose:
                n_success = sum(1 for v in roi_results.values()
                              if v.get('status') == 'success')
                log(f"    ROI detection: {n_success}/{len(roi_results)} tools succeeded")
        except Exception as e:
            log(f"    ROI detection tools failed: {e}")

    # C.5: Baseline stats (always run)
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

    # --- Phase C.6: ROI pairwise refinement (Window 5) ---
    roi_refined = {}
    if use_enhanced_tools and use_roi_refinement and rois:
        log(f"  Phase C.6: ROI Refinement...")
        try:
            roi_refined = refine_roi_pairwise(
                rois=rois,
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

    # --- Phase D: Judge Atomic Checks ---
    log(f"  Phase D: Judge Atomic Checks...")
    t_judge = time.time()

    # Collect all tool results into one dict
    all_tool_results = {}
    if use_enhanced_tools:
        all_tool_results.update({
            "task_type": task_type,
            "alignment": alignment_results,
            "visualization": visualization_results,
            "signals": signal_results,
            "roi_tools": roi_results,
            "roi_refined": roi_refined,
        })
    all_tool_results["baseline"] = baseline

    try:
        atomic_check_results = judge_atomic_checks_batch(
            atomic_checks=atomic_checks,
            src_path=src_path,
            tgt_path=tgt_path,
            instruction=instruction,
            rois=rois,  # Pass original ROIs as evidence
            tool_results=all_tool_results,
            engine=judge_engine,
            interaction_logger=interaction_logger,
        )
        elapsed_judge = time.time() - t_judge
        log(f"    -> judged {len(atomic_check_results)} atomic checks in {elapsed_judge:.1f}s")

        if verbose:
            for check in atomic_check_results:
                status_icon = "✓" if check.get("status") == "pass" else "✗"
                log(f"       {status_icon} {check['check_id']}: {check['quality_score']}/10")
    except Exception as e:
        log(f"    Atomic check judging failed: {e}")
        return {
            "uid": uid, "op": op, "instruction": instruction,
            "src_path": src_path, "tgt_path": tgt_path,
            "task_context": task_context,
            "error": f"Phase D (judge atomic checks) failed: {type(e).__name__}: {e}",
            "elapsed": {"total": round(time.time() - t_all, 2)},
        }

    elapsed_cd = time.time() - t_bc
    log(f"  Phase C+D: {elapsed_cd:.1f}s total")

    # --- Phase E: Aggregate Q/H/E/P from atomic checks ---
    log(f"  Phase E: Aggregate Q/H/E/P from atomic checks...")
    qhep = aggregate_hep(atomic_check_results, Q_threshold=Q_threshold, H_threshold=H_threshold)

    if verbose:
        log(format_hep_summary(qhep))

    aggregated = {
        "verdict": "pass" if qhep["Q"]["qualified"] and qhep["H"]["qualified"] else "fail",
        "severity": "none" if qhep["Q"]["qualified"] and qhep["H"]["qualified"] else "major",
        "Q": qhep["Q"],
        "H": qhep["H"],
        "E": qhep["E"],
        "P": qhep["P"],
        "_aggregation_mode": "v9_qhep_atomic_checks",
    }

    elapsed_total = time.time() - t_all
    log(f"  Phase E: {aggregated['verdict']} {aggregated.get('severity')}")
    log(f"  TOTAL: {elapsed_total:.1f}s")

    result = {
        "uid": uid, "op": op, "instruction": instruction,
        "src_path": src_path, "tgt_path": tgt_path,
        "task_context": task_context,
        "stylize_hint": stylize_hint,
        "baseline": baseline if isinstance(baseline, dict) else None,
        "rois": rois,
        "classify_results": classify_results,
        "atomic_checks": atomic_checks,
        "atomic_check_results": atomic_check_results,
        "aggregated": aggregated,
        "elapsed": {
            "phase_0": round(elapsed_phase0, 2),
            "phase_a": round(elapsed_a, 2),
            "phase_b": round(elapsed_cls, 2),
            "phase_c_plus_d": round(elapsed_cd, 2),
            "total": round(elapsed_total, 2),
        },
    }

    if use_enhanced_tools:
        # Strip image arrays before returning: the caller may serialize this
        # result to JSONL, and the pictures can be regenerated from the paths.
        result["tool_results"] = {
            "task_type": task_type,
            "alignment": _strip_alignment_images(alignment_results),
            "visualization": _strip_visualization_images(visualization_results),
            "signals": signal_results,
            "rois": roi_results,
            "roi_refined": roi_refined if use_roi_refinement else {},
        }

    return result
