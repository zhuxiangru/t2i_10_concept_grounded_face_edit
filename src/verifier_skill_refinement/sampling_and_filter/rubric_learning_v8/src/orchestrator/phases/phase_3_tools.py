"""Phase 3: Tool Evidence Generation

Runs enhanced CV tools to generate evidence for judging:
- Task type detection
- Alignment verification
- Visualization analysis
- Signal detection
- ROI detection
"""

from typing import Dict, Optional
import time


def run_phase_3_tools(
    src_path: str,
    tgt_path: str,
    instruction: str,
    op: str,
    log,
    use_enhanced_tools: bool = True,
) -> tuple[Optional[str], Optional[Dict], Optional[Dict], Optional[Dict], Optional[Dict], float]:
    """Run Phase 3: Tool Evidence Generation.

    Args:
        src_path: Source image path
        tgt_path: Target image path
        instruction: Edit instruction
        op: Operation type
        log: Logging function
        use_enhanced_tools: Whether to run enhanced tools

    Returns:
        tuple of (task_type, alignment_results, visualization_results,
                  signal_results, roi_results, elapsed_time)
    """
    if not use_enhanced_tools:
        return None, None, None, None, None, 0.0

    from src.tools.enhanced_cv_tools import (
        detect_task_type,
        verify_alignment,
        analyze_visualization,
        detect_signals,
        detect_rois_cv,
    )

    log(f"  Phase B: Tool Evidence Generation...")
    t0 = time.time()

    # Detect task type (zoom vs non-zoom)
    task_type = detect_task_type(src_path, tgt_path)
    log(f"    Task type: {task_type}")

    # Run alignment verification
    alignment_results = None
    try:
        alignment_results = verify_alignment(src_path, tgt_path)
        log(f"    Alignment: {alignment_results.get('status', 'unknown')}")
    except Exception as e:
        log(f"    Alignment failed: {e}")
        alignment_results = {"status": "failed", "error": str(e)}

    # Skip visualization and signals if alignment failed
    visualization_results = None
    signal_results = None

    if alignment_results and alignment_results.get("status") == "success":
        # Analyze visualization
        try:
            visualization_results = analyze_visualization(src_path, tgt_path)
        except Exception as e:
            log(f"    Visualization failed: {e}")
            visualization_results = {"status": "failed", "error": str(e)}

        # Detect signals
        try:
            signal_results = detect_signals(src_path, tgt_path)
        except Exception as e:
            log(f"    Signal detection failed: {e}")
            signal_results = {"status": "failed", "error": str(e)}
    else:
        log(f"    Skipping viz/signals (alignment failed)")

    # ROI detection (always runs)
    roi_results = None
    try:
        roi_results = detect_rois_cv(src_path, tgt_path)

        # Count successful tools
        tool_count = sum([
            task_type is not None,
            alignment_results and alignment_results.get("status") != "failed",
            visualization_results and visualization_results.get("status") != "failed",
            signal_results and signal_results.get("status") != "failed",
            roi_results and roi_results.get("status") != "failed",
        ])
        log(f"    ROI detection: {tool_count}/5 tools succeeded")
    except Exception as e:
        log(f"    ROI detection failed: {e}")
        roi_results = {"status": "failed", "error": str(e)}

    elapsed_b = time.time() - t0

    return task_type, alignment_results, visualization_results, signal_results, roi_results, elapsed_b
