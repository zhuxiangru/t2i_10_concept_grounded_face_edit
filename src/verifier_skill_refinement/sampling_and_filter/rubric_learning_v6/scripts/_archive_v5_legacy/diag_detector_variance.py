"""Detector variance diagnostic.

For each of a handful of canonical UIDs, call `detect_rois` N times and
measure how stable the ROI list is across runs. Clusters ROIs by
(dp_category exact match, bbox IoU > 0.3). Reports:
  - ROI count range per case
  - #clusters (unique ROIs) per case
  - support distribution: how many runs each cluster appeared in (1/2/3)
  - qualitative labels of clusters that appeared in only 1 or 2 runs

Guides Step 2 vote design: high dp-level miss rate → union; high spurious
rate → majority; case-specific splits → hybrid.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.diag_detector_variance
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from collections import defaultdict
from typing import List, Dict, Tuple

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v6.tools.mllm_roi_detect import detect_rois
from rubric_learning_v6.tools.stylize_detect import is_stylized, stylized_by_op
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import resolve_paths


V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_9_wrong18.jsonl"

# Canonical diagnostic cases:
#   gie_37cf : P6.4→P6.4b regressed from moderate_fail to clean_pass (GT severe_fail)
#              — Detector likely dropped critical violation ROI
#   gie_a38c : P6.4→P6.4b regressed from clean_pass to moderate_fail (GT clean_pass)
#              — Detector likely added spurious violation ROI
#   gie_747c : Loop 2 target case — multi-instance edit, want ROI list stability
#              on left/right player attribute checks
DIAG_UID_PREFIXES = [
    "gie_37cf",
    "gie_a38c",
    "gie_747c",
]

N_RUNS = 3

OUTPUT_DIR = V5_ROOT / "rounds/round3"
OUTPUT_JSONL = OUTPUT_DIR / "detector_variance_diag.jsonl"


def _iou_1000(b1: List[int], b2: List[int]) -> float:
    """IoU between two bboxes in [0,1000] coords."""
    x1 = max(b1[0], b2[0]); y1 = max(b1[1], b2[1])
    x2 = min(b1[2], b2[2]); y2 = min(b1[3], b2[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    a1 = (b1[2] - b1[0]) * (b1[3] - b1[1])
    a2 = (b2[2] - b2[0]) * (b2[3] - b2[1])
    union = a1 + a2 - inter
    return inter / union if union > 0 else 0.0


def cluster_rois(runs: List[List[Dict]], iou_thr: float = 0.3) -> List[Dict]:
    """Greedy cluster ROIs across N runs.

    Two ROIs are in the same cluster iff:
      - same dp_category (exact match), AND
      - bbox IoU > iou_thr

    Returns list of clusters:
      [{
         dp_category, support: set(run_idx), members: [(run_idx, roi_dict), ...],
         labels: [str], mean_bbox: [int,int,int,int]
      }, ...]
    """
    clusters: List[Dict] = []
    for run_idx, rois in enumerate(runs):
        for roi in rois:
            dp = roi.get("dp_category")
            bbox = roi.get("bbox")
            if dp is None or bbox is None:
                continue
            placed = False
            for c in clusters:
                if c["dp_category"] != dp:
                    continue
                # match against any existing member's bbox
                if any(_iou_1000(bbox, m[1]["bbox"]) > iou_thr for m in c["members"]):
                    c["members"].append((run_idx, roi))
                    c["support"].add(run_idx)
                    c["labels"].append(roi.get("label", ""))
                    placed = True
                    break
            if not placed:
                clusters.append({
                    "dp_category": dp,
                    "support": {run_idx},
                    "members": [(run_idx, roi)],
                    "labels": [roi.get("label", "")],
                })
    # sort by support desc, then dp
    clusters.sort(key=lambda c: (-len(c["support"]), c["dp_category"]))
    return clusters


def load_cases(prefixes: List[str]) -> List[Dict]:
    cases = []
    with BLINDED_INPUT.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            c = json.loads(line)
            if any(c["uid"].startswith(p) for p in prefixes):
                cases.append(c)
    return cases


def run_one_case(case: Dict, n_runs: int) -> Dict:
    uid = case["uid"]
    op = case["op"]
    instruction = case["instruction"]
    src_path, tgt_path = resolve_paths(uid, op, case.get("source_subset", ""))

    # stylize hint once (same for all runs)
    try:
        stylize_hint = is_stylized(src_path)
    except Exception:
        stylize_hint = None
    if stylized_by_op(op) and stylize_hint:
        stylize_hint["is_stylized"] = True
        stylize_hint["reason"] = (stylize_hint.get("reason") or "") + f"; op={op}"

    runs = []
    for i in range(n_runs):
        t0 = time.time()
        print(f"  run {i+1}/{n_runs} ...", flush=True)
        try:
            rois = detect_rois(
                src_path=src_path, tgt_path=tgt_path,
                instruction=instruction, op=op,
                stylize_hint=stylize_hint,
            )
            elapsed = time.time() - t0
            print(f"    → {len(rois)} ROIs in {elapsed:.1f}s")
        except Exception as e:
            print(f"    FAILED: {type(e).__name__}: {e}")
            rois = []
        runs.append(rois)

    clusters = cluster_rois(runs)
    n_full = sum(1 for c in clusters if len(c["support"]) == n_runs)
    n_partial = sum(1 for c in clusters if 1 < len(c["support"]) < n_runs)
    n_solo = sum(1 for c in clusters if len(c["support"]) == 1)

    return {
        "uid": uid,
        "op": op,
        "instruction": instruction,
        "n_runs": n_runs,
        "roi_counts": [len(r) for r in runs],
        "runs": runs,
        "clusters": [
            {
                "dp_category": c["dp_category"],
                "support_count": len(c["support"]),
                "support_runs": sorted(c["support"]),
                "labels": c["labels"],
                "member_bboxes": [m[1]["bbox"] for m in c["members"]],
            }
            for c in clusters
        ],
        "cluster_stats": {
            "total": len(clusters),
            "full_support": n_full,
            "partial_support": n_partial,
            "solo": n_solo,
        },
    }


def main():
    cases = load_cases(DIAG_UID_PREFIXES)
    print(f"Loaded {len(cases)} case(s) matching {DIAG_UID_PREFIXES}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # fresh output
    if OUTPUT_JSONL.exists():
        OUTPUT_JSONL.unlink()

    for case in cases:
        print(f"\n{'='*70}\nUID: {case['uid']}  op: {case['op']}\n{'='*70}")
        print(f"instruction: {case['instruction'][:120]}")
        rec = run_one_case(case, N_RUNS)
        with OUTPUT_JSONL.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        # summary
        print(f"\n  ROI counts across runs: {rec['roi_counts']}")
        cs = rec["cluster_stats"]
        print(f"  clusters: total={cs['total']}  full={cs['full_support']}  "
              f"partial={cs['partial_support']}  solo={cs['solo']}")
        print(f"  stability = {cs['full_support']/max(cs['total'],1):.2f} "
              f"(full-support / total unique)")

        # Show partial/solo clusters (the interesting variance)
        for c in rec["clusters"]:
            if c["support_count"] < N_RUNS:
                bar = "★" * c["support_count"] + "·" * (N_RUNS - c["support_count"])
                print(f"    [{bar}] {c['dp_category']:<22} {c['labels']}")

    print(f"\ndone → {OUTPUT_JSONL}")


if __name__ == "__main__":
    main()
