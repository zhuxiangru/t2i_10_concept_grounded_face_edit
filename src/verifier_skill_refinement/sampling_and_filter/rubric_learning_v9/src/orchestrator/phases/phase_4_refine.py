"""Phase 4: ROI Pairwise Refinement

Refines ROI bounding boxes using pairwise matching between src and tgt images.
"""

from typing import Dict, List
import time


def run_phase_4_refine(
    rois_to_judge: List[Dict],
    src_path: str,
    tgt_path: str,
    log,
    use_roi_refinement: bool = True,
) -> tuple[Dict[str, Dict], float]:
    """Run Phase 4: ROI Pairwise Refinement.

    Args:
        rois_to_judge: ROIs that will be judged (M/P only, F filtered out)
        src_path: Source image path
        tgt_path: Target image path
        log: Logging function
        use_roi_refinement: Whether to run refinement

    Returns:
        tuple of (roi_refined_dict, elapsed_time)
        roi_refined_dict maps 'roi_{j}' to refinement result
    """
    if not use_roi_refinement or not rois_to_judge:
        return {}, 0.0

    from src.tools.roi_refinement import refine_roi_pairwise

    log(f"  Phase B.5: ROI Refinement...")
    t0 = time.time()

    roi_refined = {}
    high_confidence_count = 0

    for j, roi in enumerate(rois_to_judge):
        try:
            refined = refine_roi_pairwise(
                src_path=src_path,
                tgt_path=tgt_path,
                roi_bbox=roi["bbox"],
            )
            roi_refined[f'roi_{j}'] = refined

            # Count high-confidence refinements
            if refined.get('status') == 'success' and refined.get('confidence', 0) > 0.7:
                high_confidence_count += 1

        except Exception as e:
            log(f"    ROI {j} refinement failed: {e}")
            roi_refined[f'roi_{j}'] = {
                'status': 'failed',
                'error': str(e),
            }

    elapsed_refine = time.time() - t0
    log(f"    -> {high_confidence_count}/{len(rois_to_judge)} ROIs refined with high confidence")

    return roi_refined, elapsed_refine
