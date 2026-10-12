"""Smoke test: run Phase C (Judge) on Phase A ROIs.

Loads roi_detect_smoke5b.jsonl (from Piece 3), for each ROI:
  1. Crop src and tgt by bbox_1000 with padding
  2. Compute cv2 stats (SSIM/color_dist + baseline-normalized excess)
  3. Call mllm_crop_judge with the appropriate mini-SOP
  4. Collect per-ROI verdict

Skip ROIs whose dp_category has no mini-SOP yet (Piece 6 补齐).

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.test_judge_smoke5b [uid_prefix]

Output:
    rubric_learning_v6/rounds/round3/judge_smoke5b.jsonl
    (one line per UID with all per-ROI verdicts)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v6.tools.cv2_crop import crop_by_bbox_1000
from rubric_learning_v6.tools.cv2_measure import compute_baseline_stats, measure_pair
from rubric_learning_v6.tools.mllm_crop_judge import judge_crop, DP_MINI_SOP


V5_ROOT = Path(__file__).parent.parent
ROI_INPUT = V5_ROOT / "rounds/round3/roi_detect_smoke5b.jsonl"
OUTPUT = V5_ROOT / "rounds/round3/judge_smoke5b.jsonl"


def main():
    uid_prefix = sys.argv[1] if len(sys.argv) > 1 else None

    if not ROI_INPUT.exists():
        print(f"ERROR: {ROI_INPUT} not found. Run test_roi_detect_smoke5b.py first.")
        sys.exit(1)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if uid_prefix is None:
        OUTPUT.write_text("")  # truncate only when running full smoke

    records = []
    with ROI_INPUT.open() as f:
        for line in f:
            line = line.strip()
            if not line: continue
            records.append(json.loads(line))

    if uid_prefix:
        records = [r for r in records if r["uid"].startswith(uid_prefix)]
        print(f"Filtered to UIDs starting with '{uid_prefix}': {len(records)}")

    for i, rec in enumerate(records, 1):
        uid = rec["uid"]
        rois = rec.get("rois") or []
        if not rois:
            print(f"[{i}/{len(records)}] {uid}: no ROIs, skip")
            continue

        src_path = rec["src_path"]
        tgt_path = rec["tgt_path"]
        instruction = rec["instruction"]

        print(f"\n=== [{i}/{len(records)}] {uid} — {len(rois)} ROIs ===")

        # Compute baseline stats (full-image src vs tgt)
        t0 = time.time()
        baseline = compute_baseline_stats(src_path, tgt_path)
        print(f"  baseline: ssim={baseline['baseline_ssim']:.3f}, "
              f"color={baseline['baseline_color_dist']:.3f}")

        per_roi = []
        for j, roi in enumerate(rois):
            dp = roi["dp_category"]
            bbox = roi["bbox"]
            label = roi["label"]
            hypothesis = roi["hypothesis"]

            # Skip if no mini-SOP yet
            if dp not in DP_MINI_SOP and dp != "no_change":
                print(f"  [{j+1}/{len(rois)}] {dp:<22} SKIP (no mini-SOP yet)")
                per_roi.append({
                    "roi_idx": j, "dp_category": dp, "bbox": bbox, "label": label,
                    "skipped": "no_mini_sop",
                })
                continue

            # Crop src/tgt
            try:
                src_crop = crop_by_bbox_1000(src_path, bbox, pad_ratio=0.30)
                tgt_crop = crop_by_bbox_1000(tgt_path, bbox, pad_ratio=0.30)
            except Exception as e:
                print(f"  [{j+1}/{len(rois)}] crop failed: {e}")
                per_roi.append({"roi_idx": j, "dp_category": dp, "bbox": bbox,
                                "label": label, "error": f"crop: {e}"})
                continue

            # Measure
            try:
                stats = measure_pair(src_crop, tgt_crop, baseline=baseline, include_orb=False)
            except Exception as e:
                stats = {"error": str(e)}

            # Judge
            t1 = time.time()
            try:
                verdict = judge_crop(
                    src_crop=src_crop,
                    tgt_crop=tgt_crop,
                    dp_category=dp,
                    hypothesis=hypothesis,
                    label=label,
                    instruction=instruction,
                    cv2_stats=stats,
                )
                dt = time.time() - t1
                print(f"  [{j+1}/{len(rois)}] {dp:<22} → {verdict['verdict']:<14} "
                      f"({verdict['certainty']}, {dt:.1f}s)")
                per_roi.append({
                    "roi_idx": j, "dp_category": dp, "bbox": bbox, "label": label,
                    "hypothesis": hypothesis,
                    "cv2_stats": stats,
                    "verdict": verdict,
                    "elapsed_sec": round(dt, 2),
                })
            except Exception as e:
                dt = time.time() - t1
                print(f"  [{j+1}/{len(rois)}] {dp:<22} FAILED ({dt:.1f}s): {e}")
                per_roi.append({"roi_idx": j, "dp_category": dp, "bbox": bbox,
                                "label": label, "error": f"judge: {e}",
                                "elapsed_sec": round(dt, 2)})

        total = time.time() - t0
        print(f"  total {total:.1f}s")

        out_rec = {
            "uid": uid, "op": rec["op"], "instruction": instruction,
            "baseline": baseline, "per_roi_verdicts": per_roi,
            "total_elapsed_sec": round(total, 2),
        }
        with OUTPUT.open("a") as f:
            f.write(json.dumps(out_rec, ensure_ascii=False) + "\n")

    print(f"\ndone → {OUTPUT}")


if __name__ == "__main__":
    main()
