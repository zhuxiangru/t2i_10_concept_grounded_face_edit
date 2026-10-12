"""Phase 5: Per-ROI Judge with Routing

Judges each ROI in parallel and applies DP-aware routing.
"""

from typing import Dict, List, Optional
import time
from concurrent.futures import ThreadPoolExecutor


def run_phase_5_judge(
    rois_to_judge: List[Dict],
    src_path: str,
    tgt_path: str,
    baseline: Dict,
    instruction: str,
    judge_engine: str,
    interaction_logger,
    log,
    src_image_wh: Optional[tuple] = None,
    # Enhanced tool evidence
    alignment_results: Optional[Dict] = None,
    visualization_results: Optional[Dict] = None,
    signal_results: Optional[Dict] = None,
    roi_results: Optional[Dict] = None,
    # ROI refinement results
    roi_refined: Optional[Dict] = None,
) -> tuple[List[Dict], float]:
    """Run Phase 5: Per-ROI Judge (parallel) with Router mapping.

    Args:
        rois_to_judge: ROIs to judge (M/P only, F already filtered)
        src_path: Source image path
        tgt_path: Target image path
        baseline: Baseline measurements
        instruction: Edit instruction
        judge_engine: Engine to use for judging
        interaction_logger: Logger for MLLM interactions
        log: Logging function
        src_image_wh: Source image width/height
        alignment_results: Alignment tool results
        visualization_results: Visualization tool results
        signal_results: Signal detection results
        roi_results: ROI detection results
        roi_refined: ROI refinement results

    Returns:
        tuple of (per_roi_verdicts, elapsed_time)
    """
    from src.config import JUDGE_WORKERS
    from src.orchestrator.roi_judge_worker import judge_one_roi_with_routing

    if not rois_to_judge:
        return [], 0.0

    t0 = time.time()
    per_roi_verdicts: List[Dict] = [None] * len(rois_to_judge)

    with ThreadPoolExecutor(max_workers=JUDGE_WORKERS) as ex:
        futs = {
            ex.submit(
                judge_one_roi_with_routing,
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
                alignment_results=alignment_results,
                visualization_results=visualization_results,
                signal_results=signal_results,
                roi_results=roi_results,
                refined_bbox=roi_refined.get(f'roi_{j}') if roi_refined else None,
            ): j
            for j, roi in enumerate(rois_to_judge)
        }

        for fu in futs:
            j = futs[fu]
            try:
                per_roi_verdicts[j] = fu.result()
            except Exception as e:
                # Judge failure -> create error record
                roi = rois_to_judge[j]
                per_roi_verdicts[j] = {
                    "roi_idx": j,
                    "dp_category": roi.get("dp_category"),
                    "bbox": roi.get("bbox"),
                    "label": roi.get("label"),
                    "hypothesis": roi.get("hypothesis"),
                    "_mpf_label": roi.get("_mpf_label"),
                    "error": f"thread: {type(e).__name__}: {e}",
                    "_routed_outcome": "error",
                    "_routed_reason": f"Judge thread failed: {e}",
                }
                log(f"    [{j+1}/{len(rois_to_judge)}] {roi.get('dp_category','?'):<22} "
                    f"THREAD FAILED: {e}")

    elapsed_c = time.time() - t0
    log(f"  Phase B+C: {elapsed_c:.1f}s total")

    return per_roi_verdicts, elapsed_c
