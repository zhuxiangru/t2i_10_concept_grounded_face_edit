"""Phase 2: M/P/F Classifier

Classifies each ROI as Mandatory (M), Preserve (P), or Fallback (F).
Expands M/P ROIs into sub-ROIs if needed.
"""

from typing import Dict, List, Optional
import time
from concurrent.futures import ThreadPoolExecutor


def run_phase_2_classify(
    rois: List[Dict],
    src_path: str,
    instruction: str,
    task_context: str,
    classifier_engine: str,
    interaction_logger,
    log,
) -> tuple[List[Dict], List[Dict], float]:
    """Run Phase 2: M/P/F Classification and Sub-ROI Expansion.

    Args:
        rois: ROIs from Phase A
        src_path: Source image path
        instruction: Edit instruction
        task_context: Task context for classifier
        classifier_engine: Engine to use for classification
        interaction_logger: Logger for MLLM interactions
        log: Logging function

    Returns:
        tuple of (classify_results, expanded_rois, elapsed_time)
    """
    from src.tools.mpf_classifier import classify_roi, expand_subrois, classify_rois_batch
    from src.config import ENABLE_CLASSIFIER_BATCH, CLASSIFIER_WORKERS

    log(f"  Phase A.5: MPF Classifier (task_context={task_context})...")
    t0 = time.time()

    if not rois:
        log(f"    -> 0 ROIs, skipping classifier")
        return [], [], 0.0

    def _classify_one(r):
        return classify_roi(
            src_path=src_path,
            bbox=r["bbox"],
            label=r.get("label", ""),
            dp_hint=r.get("dp_category", "?"),
            instruction=instruction,
            task_context=task_context,
            engine=classifier_engine,
            interaction_logger=interaction_logger,
        )

    # Try batched classification first (more efficient)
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
        # Fallback to per-ROI classification
        with ThreadPoolExecutor(max_workers=CLASSIFIER_WORKERS) as ex:
            futs = {ex.submit(_classify_one, r): i for i, r in enumerate(rois)}
            classify_results = [None] * len(rois)
            for fu in futs:
                i = futs[fu]
                try:
                    classify_results[i] = fu.result()
                except Exception as e:
                    log(f"    ROI {i} classify failed: {e}")
                    classify_results[i] = {
                        "label": "F",
                        "reason": f"Classifier error: {e}",
                        "dimension": None,
                    }

    elapsed_classify = time.time() - t0
    log(f"    -> classified {len(rois)} ROIs in {elapsed_classify:.1f}s")

    # Merge classification results back into ROIs
    for i, (roi, cls) in enumerate(zip(rois, classify_results)):
        roi["_mpf_label"] = cls.get("label", "F")
        roi["_mpf_reason"] = cls.get("reason", "")
        roi["_mpf_dimension"] = cls.get("dimension")

    # Expand M/P ROIs into sub-ROIs
    expanded_rois = expand_subrois(rois)

    # Count labels
    label_counts = {}
    for r in expanded_rois:
        lbl = r.get("_mpf_label", "?")
        label_counts[lbl] = label_counts.get(lbl, 0) + 1

    log(f"    -> expanded to {len(expanded_rois)} (labels={label_counts})")

    return classify_results, expanded_rois, elapsed_classify
