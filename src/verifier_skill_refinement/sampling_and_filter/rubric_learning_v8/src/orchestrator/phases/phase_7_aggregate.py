"""Phase 7: Aggregation

Aggregates per-ROI verdicts into final case verdict using H→E→P logic.
"""

from typing import Dict, List, Optional
import time


def run_phase_7_aggregate(
    per_roi_verdicts: List[Dict],
    src_path: str,
    tgt_path: str,
    instruction: str,
    arbiter_engine: str,
    verifier_engine: str,
    interaction_logger,
    log,
    use_hep_aggregation: bool = True,
    dp15_record: Optional[Dict] = None,
) -> tuple[Dict, float]:
    """Run Phase 7: Aggregation.

    Args:
        per_roi_verdicts: Per-ROI verdicts from Phase C
        src_path: Source image path
        tgt_path: Target image path
        instruction: Edit instruction
        arbiter_engine: Engine to use for arbiter
        verifier_engine: Engine to use for spatial verifier
        interaction_logger: Logger for MLLM interactions
        log: Logging function
        use_hep_aggregation: Use H→E→P aggregation (v7) vs old min_score
        dp15_record: Optional DP15 full-image check result

    Returns:
        tuple of (aggregated_result, elapsed_time)
    """
    import src.config as _cfg
    from src.tools.aggregator_hep import aggregate_hep
    from src.tools.aggregator_legacy import aggregate_legacy
    from src.tools.spatial_verifier import run_spatial_verification

    t0 = time.time()

    # Run spatial verification if enabled (modifies per_roi_verdicts in place)
    if getattr(_cfg, "ENABLE_SPATIAL_VERIFIER", False):
        run_spatial_verification(
            per_roi_verdicts=per_roi_verdicts,
            src_path=src_path,
            tgt_path=tgt_path,
            instruction=instruction,
            engine=verifier_engine,
            interaction_logger=interaction_logger,
            log=log,
        )

    # Choose aggregation method
    if use_hep_aggregation:
        aggregated = aggregate_hep(
            per_roi_verdicts=per_roi_verdicts,
            dp15_record=dp15_record,
            arbiter_engine=arbiter_engine,
            interaction_logger=interaction_logger,
            log=log,
        )
    else:
        aggregated = aggregate_legacy(
            per_roi_verdicts=per_roi_verdicts,
            dp15_record=dp15_record,
            log=log,
        )

    elapsed_d = time.time() - t0

    # Log final result
    verdict = aggregated.get("verdict", "?")
    driver = aggregated.get("driver_dimension", "?")
    min_score = aggregated.get("min_score")

    log(f"  Phase D: {verdict} (min={min_score} driver={driver})")

    return aggregated, elapsed_d
