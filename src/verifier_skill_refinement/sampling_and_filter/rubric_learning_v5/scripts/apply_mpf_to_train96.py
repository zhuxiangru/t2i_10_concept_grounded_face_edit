"""Offline M/P/F Router regression tool on existing v5_train96.jsonl.

NOTE: This is a REGRESSION TOOL, not the primary validation path.
Because Judge already ran once on parent ROIs, sub-ROI here would have to
reuse the parent verdict (lossy — sub-ROI dimension hint doesn't get its
own Judge look). Primary validation goes through the integrated pipeline
(judge_uid.py) with fresh sub-ROI Judge calls. Use this script only for
quick regression checks when tweaking Classifier prompt or Router rules.

Offline mode explicitly IGNORES `suggested_subrois` from the Classifier
output (sets the parent label directly), because we cannot honestly run
dimension-focused Judge calls without going online.

Zero Judge API cost. For each ROI in the existing jsonl:
  1. Run Classifier (MLLM, src+bbox+instruction+task_context) -> parent label
  2. Apply Router rules on (parent_label, existing Judge verdict) -> outcome
  3. Re-aggregate case-level verdict

Assumes existing v5_train96.jsonl has:
  - src_path, tgt_path, instruction, op
  - rois: [{bbox, label, dp_category, ...}]
  - per_roi_verdicts: aligned by roi_idx with Judge outputs

New task_context field: read from blinded_input_v4_10_train96.jsonl if
present, else default to "precision_edit".

Output: v5_train96_mpf.jsonl (same schema + _mpf_* metadata + updated
aggregated verdict).

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.apply_mpf_to_train96 [uid_prefix]
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.tools.mpf_classifier import classify_roi
from rubric_learning_v5.tools.mpf_router import route_verdict, all_f_fallback
from rubric_learning_v5.orchestrator.aggregator import aggregate

V5_ROOT = Path(__file__).parent.parent
BASE = V5_ROOT / "rounds/round3/v5_train96.jsonl"
BLINDED = V5_ROOT.parent / "rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl"
OUT = V5_ROOT / "rounds/round3/v5_train96_mpf.jsonl"

CLASSIFIER_WORKERS = 3   # matches Detector N=3 pattern
CASE_WORKERS = 3


# Router lives in rubric_learning_v5.tools.mpf_router (shared with production).

# ---- Task context loading ----------------------------------------------------

def _load_task_context_map():
    """Read blinded_input; map uid -> task_context (default precision_edit)."""
    m = {}
    if not BLINDED.exists():
        return m
    for line in BLINDED.open():
        if not line.strip():
            continue
        r = json.loads(line)
        m[r["uid"]] = r.get("task_context", "precision_edit")
    return m


# ---- Per-case pipeline -------------------------------------------------------

def process_case(case: Dict, task_context: str) -> Dict:
    src_path = case["src_path"]
    instruction = case["instruction"]
    rois = case.get("rois", [])
    per_roi_verdicts = case.get("per_roi_verdicts", [])

    # Index verdicts by roi_idx for pairing after subroi expansion
    verdicts_by_idx = {pr["roi_idx"]: pr for pr in per_roi_verdicts if "roi_idx" in pr}

    # 1. Classifier per ROI (parallel)
    def _classify_one(i, roi):
        result = classify_roi(
            src_path=src_path,
            bbox=roi["bbox"],
            label=roi.get("label", ""),
            dp_hint=roi.get("dp_category", "?"),
            instruction=instruction,
            task_context=task_context,
        )
        return i, roi, result

    classify_results = []
    with ThreadPoolExecutor(max_workers=CLASSIFIER_WORKERS) as ex:
        futures = [ex.submit(_classify_one, i, r) for i, r in enumerate(rois)]
        for f in as_completed(futures):
            classify_results.append(f.result())
    classify_results.sort(key=lambda x: x[0])

    # 2. Apply Router using parent label + existing parent Judge verdict.
    # OFFLINE MODE: sub-ROIs from Classifier are NOT expanded here (see
    # module docstring for why -- we would have to lossy-reuse parent
    # verdict). Sub-ROI expansion is handled by the production pipeline
    # (judge_uid.py) where each sub-ROI gets its own Judge call.
    new_per_roi_verdicts = []
    for parent_idx, parent_roi, cres in classify_results:
        parent_label = cres.get("label", "P")
        parent_reason = cres.get("reason", "")
        parent_verdict = verdicts_by_idx.get(parent_idx, {}).get("verdict")
        routed = route_verdict(
            parent_label, parent_verdict,
            dp_category=parent_roi.get("dp_category"),
        )
        new_rec = {
            "roi_idx": parent_idx,
            "dp_category": parent_roi.get("dp_category"),
            "bbox": parent_roi.get("bbox"),
            "label": parent_roi.get("label"),
            "hypothesis": parent_roi.get("hypothesis"),
            "_mpf_label": parent_label,
            "_mpf_reason": parent_reason,
            "_mpf_subroi_ignored_offline": bool(cres.get("suggested_subrois")),
            "_routed_outcome": routed["_routed_outcome"],
            "_routed_reason": routed["_routed_reason"],
            "verdict": routed["verdict"],
        }
        new_per_roi_verdicts.append(new_rec)

    # 3. Safety fallback: all-F case -> keep original pipeline outcome
    if all_f_fallback(new_per_roi_verdicts):
        case["_mpf_fallback"] = "all_F_or_empty; kept original aggregated"
        case["_mpf_new_per_roi_verdicts"] = new_per_roi_verdicts
        return case

    # 4. Re-aggregate using ONLY ROIs that Router did not skip
    _skip_outcomes = {"skipped_F", "skipped_mismatch"}
    verdicts_for_agg = [r for r in new_per_roi_verdicts
                        if r.get("_routed_outcome") not in _skip_outcomes
                        and r.get("verdict")]
    case["_mpf_new_per_roi_verdicts"] = new_per_roi_verdicts
    case["_mpf_previous_aggregated"] = case.get("aggregated")
    case["aggregated"] = aggregate(verdicts_for_agg)
    return case


# ---- Main --------------------------------------------------------------------

def main():
    uid_prefix = sys.argv[1] if len(sys.argv) > 1 else None

    cases = []
    with BASE.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))
    if uid_prefix:
        cases = [c for c in cases if c["uid"].startswith(uid_prefix)]

    tc_map = _load_task_context_map()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("")

    print(f"Processing {len(cases)} case(s) with CASE_WORKERS={CASE_WORKERS}", flush=True)
    t_start = time.time()

    def _worker(case, idx):
        tc = tc_map.get(case["uid"], "precision_edit")
        t0 = time.time()
        try:
            out = process_case(case, tc)
        except Exception as e:
            print(f"[{idx}] ERROR {case['uid']}: {type(e).__name__}: {e}", flush=True)
            return None
        elapsed = time.time() - t0
        agg = out.get("aggregated", {})
        prev_agg = out.get("_mpf_previous_aggregated", {})
        print(f"[{idx}/{len(cases)}] {case['uid'][:20]} "
              f"prev={prev_agg.get('verdict','?')}/{prev_agg.get('severity','?')} "
              f"→ new={agg.get('verdict','?')}/{agg.get('severity','?')} "
              f"[{elapsed:.1f}s]", flush=True)
        return out

    with ThreadPoolExecutor(max_workers=CASE_WORKERS) as ex:
        futs = [ex.submit(_worker, c, i) for i, c in enumerate(cases, 1)]
        for fu in as_completed(futs):
            out = fu.result()
            if out is not None:
                with OUT.open("a") as f:
                    f.write(json.dumps(out, ensure_ascii=False) + "\n")

    print(f"\ndone -> {OUT}  (wall={time.time()-t_start:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
