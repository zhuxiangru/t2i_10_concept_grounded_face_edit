"""Judge One Orchestrator - Refactored Version

Main orchestrator that coordinates all phases of judging a single UID.
Each phase is extracted into a separate module for better maintainability.

Phases:
  1. ROI Detection
  2. M/P/F Classification
  3. Tool Evidence Generation
  4. ROI Refinement
  5. Per-ROI Judge (parallel)
  6. Full-image Minimal-edit Check
  7. Aggregation
"""

from typing import Dict, List, Optional
import time

from src.tools.stylize_detector import is_stylized
from src.tools.measurer import measure_pair_baseline

# Import phase functions
from src.orchestrator.phases.phase_1_detect import run_phase_1_detect
from src.orchestrator.phases.phase_2_classify import run_phase_2_classify
from src.orchestrator.phases.phase_3_tools import run_phase_3_tools
from src.orchestrator.phases.phase_4_refine import run_phase_4_refine
from src.orchestrator.phases.phase_5_judge import run_phase_5_judge
from src.orchestrator.phases.phase_6_minimal_edit import run_phase_6_minimal_edit
from src.orchestrator.phases.phase_7_aggregate import run_phase_7_aggregate

# Default task context
DEFAULT_TASK = "precision_edit"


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
      use_enhanced_tools: if True, run Phase 3 enhanced tools (alignment, viz, signals, ROI)
      use_roi_refinement: if True, use ROI pairwise refinement (Phase 4)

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
        elapsed: {phase_1, phase_2, phase_3, phase_4, phase_5, phase_6, phase_7, total}
      }
    """
    t_all = time.time()
    log = print if verbose else (lambda *a, **k: None)

    # Validate all engine parameters are provided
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

    # Detect stylization hints
    try:
        stylize_hint = is_stylized(src_path)
    except Exception:
        stylize_hint = {"is_stylized": False, "reason": "stylize check failed"}

    # Force stylize for face_edit/avatar ops
    if op in ("face_edit", "avatar"):
        stylize_hint["is_stylized"] = True
        stylize_hint["reason"] = (stylize_hint.get("reason") or "") + f"; op={op}"

    # Measure baseline (full images)
    try:
        from PIL import Image
        src_img = Image.open(src_path)
        src_image_wh = (src_img.width, src_img.height)
    except Exception:
        src_image_wh = None

    try:
        baseline = measure_pair_baseline(src_path, tgt_path)
    except Exception as e:
        log(f"  Baseline failed: {e}")
        baseline = {}

    # --- Phase 1: ROI Detection ---
    rois, elapsed_1 = run_phase_1_detect(
        src_path=src_path,
        tgt_path=tgt_path,
        instruction=instruction,
        op=op,
        stylize_hint=stylize_hint,
        detector_engine=detector_engine,
        interaction_logger=interaction_logger,
        log=log,
        fixed_rois=fixed_rois,
    )

    # --- Phase 2: M/P/F Classification ---
    classify_results, expanded_rois, elapsed_2 = run_phase_2_classify(
        rois=rois,
        src_path=src_path,
        instruction=instruction,
        task_context=task_context,
        classifier_engine=classifier_engine,
        interaction_logger=interaction_logger,
        log=log,
    )

    # Check if all ROIs are F (fallback)
    _mpf_fallback_all_f = all(r.get("_mpf_label") == "F" for r in expanded_rois) if expanded_rois else False

    # Filter out F-labeled ROIs for judging
    rois_to_judge = [r for r in expanded_rois if r.get("_mpf_label") != "F"]

    # --- Phase 3: Tool Evidence Generation ---
    task_type, alignment_results, visualization_results, signal_results, roi_results, elapsed_3 = run_phase_3_tools(
        src_path=src_path,
        tgt_path=tgt_path,
        instruction=instruction,
        op=op,
        log=log,
        use_enhanced_tools=use_enhanced_tools,
    )

    # --- Phase 4: ROI Refinement ---
    roi_refined, elapsed_4 = run_phase_4_refine(
        rois_to_judge=rois_to_judge,
        src_path=src_path,
        tgt_path=tgt_path,
        log=log,
        use_roi_refinement=use_roi_refinement,
    )

    # --- Phase 5: Per-ROI Judge (parallel) ---
    per_roi_verdicts, elapsed_5 = run_phase_5_judge(
        rois_to_judge=rois_to_judge,
        src_path=src_path,
        tgt_path=tgt_path,
        baseline=baseline,
        instruction=instruction,
        judge_engine=judge_engine,
        interaction_logger=interaction_logger,
        log=log,
        src_image_wh=src_image_wh,
        alignment_results=alignment_results if use_enhanced_tools else None,
        visualization_results=visualization_results if use_enhanced_tools else None,
        signal_results=signal_results if use_enhanced_tools else None,
        roi_results=roi_results if use_enhanced_tools else None,
        roi_refined=roi_refined,
    )

    # --- Phase 6: Full-image Minimal-edit Check ---
    dp15_record, elapsed_6 = run_phase_6_minimal_edit(
        per_roi_verdicts=per_roi_verdicts,
        src_path=src_path,
        tgt_path=tgt_path,
        instruction=instruction,
        judge_engine=judge_engine,
        interaction_logger=interaction_logger,
        log=log,
    )

    # --- Phase 7: Aggregation ---
    aggregated, elapsed_7 = run_phase_7_aggregate(
        per_roi_verdicts=per_roi_verdicts,
        src_path=src_path,
        tgt_path=tgt_path,
        instruction=instruction,
        arbiter_engine=arbiter_engine,
        verifier_engine=verifier_engine,
        interaction_logger=interaction_logger,
        log=log,
        use_hep_aggregation=use_hep_aggregation,
        dp15_record=dp15_record,
    )

    # Build final result
    elapsed_total = time.time() - t_all
    log(f"  TOTAL: {elapsed_total:.1f}s")

    final_verdict = aggregated.get("verdict", "?")
    min_score = aggregated.get("min_score")
    driver = aggregated.get("driver_dimension", "?")
    log(f"  ✅ {final_verdict} (E={min_score:.2f if min_score is not None else 0:.2f}, P=0.00)")

    result = {
        "uid": uid,
        "op": op,
        "instruction": instruction,
        "src_path": src_path,
        "tgt_path": tgt_path,
        "task_context": task_context,
        "stylize_hint": stylize_hint,
        "baseline": baseline,
        "rois": rois,
        "classify_results": classify_results,
        "expanded_rois": expanded_rois,
        "_mpf_fallback_all_f": _mpf_fallback_all_f,
        "per_roi_verdicts": per_roi_verdicts,
        "aggregated": aggregated,
        "elapsed": {
            "phase_1_detect": elapsed_1,
            "phase_2_classify": elapsed_2,
            "phase_3_tools": elapsed_3,
            "phase_4_refine": elapsed_4,
            "phase_5_judge": elapsed_5,
            "phase_6_minimal_edit": elapsed_6,
            "phase_7_aggregate": elapsed_7,
            "total": elapsed_total,
        },
    }

    # Add tool results if enhanced tools were used
    if use_enhanced_tools:
        result["tool_results"] = {
            "task_type": task_type,
            "alignment": alignment_results,
            "visualization": visualization_results,
            "signals": signal_results,
            "rois": roi_results,
            "roi_refined": roi_refined if use_roi_refinement else None,
        }

    return result
