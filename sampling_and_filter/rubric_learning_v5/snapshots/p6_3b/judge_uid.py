"""Phase A→D orchestrator: judge one UID end-to-end.

Steps:
  Phase A: ROI Detector (1 MLLM call) → list of ROIs
  Phase B: cv2 Measurer for each ROI + full-image baseline
  Phase C: Per-ROI Judge (1 MLLM call per ROI)
  Phase D: Aggregate → DP scores → verdict + severity

Skips ROIs whose dp_category has no mini-SOP yet (Piece 6 will add remaining).

Agent (this file) does NOT look at images — all vision goes through MLLM
calls. cv2 is used only for measurement.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, Optional

from ..tools.mllm_roi_detect import detect_rois
from ..tools.mllm_crop_judge import judge_crop, DP_MINI_SOP
from ..tools.cv2_crop import crop_by_bbox_1000
from ..tools.cv2_measure import compute_baseline_stats, measure_pair
from ..tools.stylize_detect import is_stylized, stylized_by_op
from .aggregator import aggregate


def judge_uid(
    uid: str,
    op: str,
    instruction: str,
    src_path: str,
    tgt_path: str,
    engine: Optional[str] = None,
    interaction_logger=None,
    verbose: bool = True,
) -> Dict:
    """Judge one UID. Returns full record with per-ROI + aggregated verdict.

    Args:
      uid, op, instruction: metadata
      src_path, tgt_path: image paths
      engine: MLLM engine override (default None = config.py ENGINE)
      interaction_logger: optional MLLM call logger
      verbose: print progress

    Returns record:
      {
        uid, op, instruction, src_path, tgt_path,
        stylize_hint, baseline,
        rois: [<detector output>],
        per_roi_verdicts: [{roi_idx, dp_category, bbox, label, hypothesis,
                            cv2_stats, verdict, elapsed_sec, ...}],
        aggregated: {dp_scores, min_score, min_score_dp, verdict, severity, notes},
        elapsed: {phase_a, phase_b_plus_c, total}
      }
    """
    t_all = time.time()
    log = print if verbose else (lambda *a, **k: None)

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
    log(f"  Phase A: ROI Detect...")
    t0 = time.time()
    try:
        rois = detect_rois(
            src_path=src_path, tgt_path=tgt_path,
            instruction=instruction, op=op,
            stylize_hint=stylize_hint,
            engine=engine, interaction_logger=interaction_logger,
        )
        elapsed_a = time.time() - t0
        log(f"    → {len(rois)} ROIs in {elapsed_a:.1f}s")
    except Exception as e:
        return {
            "uid": uid, "op": op, "instruction": instruction,
            "src_path": src_path, "tgt_path": tgt_path,
            "error": f"Phase A failed: {type(e).__name__}: {e}",
            "elapsed": {"total": round(time.time() - t_all, 2)},
        }

    # --- Phase B: baseline stats (full image) ---
    log(f"  Phase B: baseline + cv2 per ROI...")
    t_bc = time.time()
    try:
        baseline = compute_baseline_stats(src_path, tgt_path)
    except Exception as e:
        baseline = {"error": str(e)}
        log(f"    baseline failed: {e}")

    # --- Phase C: Judge each ROI ---
    per_roi_verdicts = []
    for j, roi in enumerate(rois):
        dp = roi["dp_category"]
        bbox = roi["bbox"]
        label = roi["label"]
        hypothesis = roi["hypothesis"]

        rec = {"roi_idx": j, "dp_category": dp, "bbox": bbox,
               "label": label, "hypothesis": hypothesis}

        if dp != "no_change" and dp not in DP_MINI_SOP:
            log(f"    [{j+1}/{len(rois)}] {dp:<22} SKIP (no mini-SOP)")
            rec["skipped"] = "no_mini_sop"
            per_roi_verdicts.append(rec)
            continue

        if dp == "no_change":
            # Detector says nothing changed anywhere; skip Judge, pass through
            rec["verdict"] = {"verdict": "no_change", "certainty": "plausible",
                              "visual_observation": "Detector 报告无变化",
                              "reasoning": "Detector Phase A output"}
            per_roi_verdicts.append(rec)
            continue

        try:
            src_crop = crop_by_bbox_1000(src_path, bbox, pad_ratio=0.30)
            tgt_crop = crop_by_bbox_1000(tgt_path, bbox, pad_ratio=0.30)
        except Exception as e:
            rec["error"] = f"crop: {e}"
            per_roi_verdicts.append(rec)
            log(f"    [{j+1}/{len(rois)}] crop failed: {e}")
            continue

        try:
            stats = measure_pair(src_crop, tgt_crop, baseline=baseline if isinstance(baseline, dict) and "baseline_ssim" in baseline else None)
        except Exception as e:
            stats = {"error": str(e)}
        rec["cv2_stats"] = stats

        t_r = time.time()
        try:
            v = judge_crop(
                src_crop=src_crop, tgt_crop=tgt_crop,
                dp_category=dp, hypothesis=hypothesis, label=label,
                instruction=instruction, cv2_stats=stats,
                engine=engine, interaction_logger=interaction_logger,
            )
            rec["verdict"] = v
            rec["elapsed_sec"] = round(time.time() - t_r, 2)
            log(f"    [{j+1}/{len(rois)}] {dp:<22} → {v['verdict']:<14} "
                f"({v['certainty']}, {rec['elapsed_sec']}s)")
        except Exception as e:
            rec["error"] = f"judge: {type(e).__name__}: {e}"
            rec["elapsed_sec"] = round(time.time() - t_r, 2)
            log(f"    [{j+1}/{len(rois)}] {dp:<22} JUDGE FAILED: {e}")

        per_roi_verdicts.append(rec)

    elapsed_bc = time.time() - t_bc
    log(f"  Phase B+C: {elapsed_bc:.1f}s total")

    # --- Phase D: Aggregate ---
    aggregated = aggregate(per_roi_verdicts)

    elapsed_total = time.time() - t_all
    log(f"  Phase D: {aggregated['verdict']} {aggregated['severity']} "
        f"(min={aggregated['min_score']} driver={aggregated['min_score_dp']})")
    log(f"  TOTAL: {elapsed_total:.1f}s")

    return {
        "uid": uid, "op": op, "instruction": instruction,
        "src_path": src_path, "tgt_path": tgt_path,
        "stylize_hint": stylize_hint,
        "baseline": baseline if isinstance(baseline, dict) else None,
        "rois": rois,
        "per_roi_verdicts": per_roi_verdicts,
        "aggregated": aggregated,
        "elapsed": {
            "phase_a": round(elapsed_a, 2),
            "phase_b_plus_c": round(elapsed_bc, 2),
            "total": round(elapsed_total, 2),
        },
    }
