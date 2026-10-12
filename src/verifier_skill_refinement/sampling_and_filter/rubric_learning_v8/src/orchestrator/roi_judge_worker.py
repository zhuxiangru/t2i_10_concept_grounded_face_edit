"""ROI Judge Worker

Contains the core function that judges a single ROI with routing.
This is called in parallel by Phase 5.
"""

from typing import Dict, Optional
import time

from src.tools.cv2_crop import crop_by_bbox_1000
from src.tools.cv2_measure import measure_pair
from src.tools.judge_crop import judge_crop
from src.tools.mpf_router import route_verdict
from src.config import DP_MINI_SOP


def _build_hypothesis(roi: Dict) -> str:
    """Build hypothesis string from ROI label and dp_category."""
    label = roi.get("label", "")
    dp = roi.get("dp_category", "")

    if label and dp:
        return f"{label} ({dp})"
    elif label:
        return label
    elif dp:
        return dp
    else:
        return "unknown region"


def judge_one_roi_with_routing(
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
    """Run Phase 5 (crop + cv2 + Judge) + Router for a single ROI.

    Combines the functionality of judge + routing.
    Returns a per_roi_verdict rec with routing applied.

    v7: Now accepts optional tool evidence from Phase 4 enhanced tools and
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
            "hypothesis": _build_hypothesis(roi),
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
