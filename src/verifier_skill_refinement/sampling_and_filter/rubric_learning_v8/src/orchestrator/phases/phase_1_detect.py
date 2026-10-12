"""Phase 1: ROI Detection

Detects regions of interest (ROIs) in the image pair using the detector engine.
"""

from typing import Dict, List, Optional
import time


def run_phase_1_detect(
    src_path: str,
    tgt_path: str,
    instruction: str,
    op: str,
    stylize_hint: Dict,
    detector_engine: str,
    interaction_logger,
    log,
    fixed_rois: Optional[List] = None,
) -> tuple[List[Dict], float]:
    """Run Phase 1: ROI Detection.

    Args:
        src_path: Source image path
        tgt_path: Target image path
        instruction: Edit instruction
        op: Operation type
        stylize_hint: Stylization hints
        detector_engine: Engine to use for detection
        interaction_logger: Logger for MLLM interactions
        log: Logging function
        fixed_rois: Optional pre-defined ROIs (for testing)

    Returns:
        tuple of (rois, elapsed_time)
    """
    from src.tools.roi_detector import detect_rois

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
        elapsed_a = time.time() - t0
        log(f"    Phase A failed: {type(e).__name__}: {e}")
        raise RuntimeError(f"Phase A failed: {type(e).__name__}: {e}") from e

    return rois, elapsed_a
