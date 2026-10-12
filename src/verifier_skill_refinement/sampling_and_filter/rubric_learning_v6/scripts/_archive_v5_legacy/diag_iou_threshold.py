"""Diagnostic: Test IoU threshold impact on ROI merge from N=3 sampling.

Given a single case's 3-run Detector outputs (before merge), simulate merge
with thresholds [0.3, 0.4, 0.5, 0.6, 0.7, 0.9] and report:
- Final ROI count
- Duplicate bbox count (exact bbox match after merge)
- _vote_support distribution (how many runs contributed to each ROI)

Usage:
    python3 -m rubric_learning_v6.scripts.diag_iou_threshold <debug_json_path>

where debug_json_path is the output from DETECTOR_DEBUG_DUMP env var.
"""
import json
import sys
from pathlib import Path
from collections import Counter
from typing import List, Dict

def _bbox_iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0

def merge_with_threshold(runs: List[List[Dict]], threshold: float) -> List[Dict]:
    """Simulate _merge_roi_runs with custom IoU threshold."""
    merged = []
    for run_idx, rois in enumerate(runs):
        for roi in rois:
            matched = None
            for m in merged:
                if m.get("dp_category") != roi.get("dp_category"):
                    continue
                if _bbox_iou(m["bbox"], roi["bbox"]) > threshold:
                    matched = m
                    break
            if matched:
                if run_idx not in matched["_vote_support"]:
                    matched["_vote_support"].append(run_idx)
            else:
                new_roi = dict(roi)
                new_roi["_vote_support"] = [run_idx]
                merged.append(new_roi)
    return merged

def analyze_merge(merged: List[Dict]) -> Dict:
    """Analyze merged ROI list."""
    bbox_count = Counter(tuple(r["bbox"]) for r in merged)
    dup_bbox = sum(1 for c in bbox_count.values() if c > 1)
    vote_dist = Counter(len(r["_vote_support"]) for r in merged)
    dp_dist = Counter(r.get("dp_category") for r in merged)
    return {
        "n_rois": len(merged),
        "dup_bbox": dup_bbox,
        "vote_dist": dict(vote_dist),
        "dp_dist": dict(dp_dist),
    }

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    debug_path = Path(sys.argv[1])
    if not debug_path.exists():
        print(f"ERROR: {debug_path} not found")
        sys.exit(1)

    data = json.load(debug_path.open())
    runs = data["runs"]
    print(f"Loaded {len(runs)} runs from {debug_path}")
    for i, run in enumerate(runs):
        print(f"  run{i}: {len(run)} ROIs")
    print()

    thresholds = [0.3, 0.4, 0.5, 0.6, 0.7, 0.9]
    print(f"{'IoU':>5s} {'ROIs':>5s} {'Dup':>4s} {'Vote=1':>7s} {'Vote=2':>7s} {'Vote=3':>7s}  DP4  DP9  DP1")
    print("-" * 70)

    for thr in thresholds:
        merged = merge_with_threshold(runs, thr)
        stats = analyze_merge(merged)
        vd = stats["vote_dist"]
        dd = stats["dp_dist"]
        print(f"{thr:>5.1f} {stats['n_rois']:>5d} {stats['dup_bbox']:>4d} "
              f"{vd.get(1,0):>7d} {vd.get(2,0):>7d} {vd.get(3,0):>7d}  "
              f"{dd.get('DP4_preserve',0):>3d}  {dd.get('DP9_local_texture',0):>3d}  {dd.get('DP1_execution',0):>3d}")

if __name__ == "__main__":
    main()
