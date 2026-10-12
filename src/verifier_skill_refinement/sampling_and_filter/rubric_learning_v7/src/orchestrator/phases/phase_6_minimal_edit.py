"""Phase 6: Full-image Minimal-edit Check (DP15)

Checks if the edit is truly minimal using full-image comparison.
"""

from typing import Dict, List, Optional
import time


def run_phase_6_minimal_edit(
    per_roi_verdicts: List[Dict],
    src_path: str,
    tgt_path: str,
    instruction: str,
    judge_engine: str,
    interaction_logger,
    log,
) -> tuple[Optional[Dict], float]:
    """Run Phase 6: DP15 Full-image Minimal-edit Check.

    Args:
        per_roi_verdicts: Per-ROI verdicts from Phase C
        src_path: Source image path
        tgt_path: Target image path
        instruction: Edit instruction
        judge_engine: Engine to use for judging
        interaction_logger: Logger for MLLM interactions
        log: Logging function

    Returns:
        tuple of (dp15_record, elapsed_time)
        dp15_record is None if check is disabled or fails
    """
    import src.config as _cfg
    from src.tools.judge_full_image import judge_full_image_minimal_edit
    from src.tools.router import route_verdict

    if not getattr(_cfg, "ENABLE_FULL_IMAGE_MINIMAL_EDIT", False):
        return None, 0.0

    log(f"  Phase C.8: DP15 full-image minimal-edit check...")
    t0 = time.time()

    dp15_record = {"dp_category": "DP15_minimal_edit"}

    try:
        dp15_verdict = judge_full_image_minimal_edit(
            src_path=src_path,
            tgt_path=tgt_path,
            instruction=instruction,
            engine=judge_engine,
            interaction_logger=interaction_logger,
        )
        dp15_record["verdict"] = dp15_verdict

        # Apply routing
        routed = route_verdict(
            None, dp15_verdict, dp_category="DP15_minimal_edit"
        )
        dp15_record["_routed_outcome"] = routed["_routed_outcome"]
        dp15_record["_routed_reason"] = routed["_routed_reason"]

        elapsed_c8 = time.time() - t0
        log(
            f"    DP15 -> {dp15_verdict.get('verdict', '?')} "
            f"(score={dp15_verdict.get('minimal_edit_score', '?')}, {elapsed_c8:.2f}s)"
        )

    except Exception as e:
        elapsed_c8 = time.time() - t0
        log(f"    DP15 check failed: {e}")
        dp15_record["error"] = str(e)
        dp15_record["_routed_outcome"] = "error"
        dp15_record["_routed_reason"] = f"DP15 check failed: {e}"

    return dp15_record, elapsed_c8
