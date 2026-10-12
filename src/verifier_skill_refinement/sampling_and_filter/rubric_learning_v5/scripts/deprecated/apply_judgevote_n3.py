"""Loop 1 v2: Judge vote-N3 on uncertain ROIs.

For each per_roi_verdict whose ORIGINAL certainty is plausible/speculative,
invoke judge_crop() 2 additional times independently (no prior verdict, no
tension prompt). Aggregate 3 votes via majority; certainty encodes agreement:
    3/3 same -> certain
    2/3 same -> plausible
    1/1/1 or degenerate -> speculative
Only DP1_execution/DP3_scope/... ROIs (i.e. those with a real verdict) are
considered. Skipped ROIs (no mini-SOP) untouched.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.apply_judgevote_n3
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.tools.mllm_crop_judge import judge_crop
from rubric_learning_v5.tools.cv2_crop import crop_by_bbox_1000
from rubric_learning_v5.orchestrator.aggregator import aggregate

V5_ROOT = Path(__file__).parent.parent
BASE = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"
OUT = V5_ROOT / "rounds/round3/v5_wrong18_judgevote.jsonl"

UNCERTAIN = {"plausible", "speculative"}
EXTRA_SAMPLES = 2  # 1 original + 2 more = N=3
MAX_WORKERS = 4    # per-case parallelism budget


def _one_judge(src_crop, tgt_crop, dp, hypothesis, label, instruction, cv2_stats):
    return judge_crop(
        src_crop=src_crop, tgt_crop=tgt_crop,
        dp_category=dp, hypothesis=hypothesis, label=label,
        instruction=instruction, cv2_stats=cv2_stats,
    )


def _vote_aggregate(votes: List[Dict]) -> Tuple[Dict, Dict]:
    """Take up to 3 verdict dicts, return (merged verdict, meta)."""
    if not votes:
        return None, {"vote_n": 0}
    tally = {}
    for v in votes:
        vt = v.get("verdict")
        tally[vt] = tally.get(vt, 0) + 1
    winner, count = max(tally.items(), key=lambda kv: kv[1])
    n = len(votes)
    if count == n:
        cert = "certain"
    elif count == 2:
        cert = "plausible"
    else:
        cert = "speculative"
    # Pick representative obs/reasoning from a winning vote
    rep = next(v for v in votes if v.get("verdict") == winner)
    merged = {
        "verdict": winner,
        "certainty": cert,
        "visual_observation": rep.get("visual_observation", ""),
        "reasoning": rep.get("reasoning", ""),
        "severity_hint": rep.get("severity_hint"),
    }
    meta = {
        "vote_n": n,
        "vote_tally": tally,
        "vote_agreement": f"{count}/{n}",
        "all_certainties": [v.get("certainty") for v in votes],
    }
    return merged, meta


def process_case(case: Dict) -> Tuple[Dict, int]:
    """Return (updated_case, num_ROIs_voted)."""
    uid = case["uid"]
    instruction = case["instruction"]
    src_path = case["src_path"]
    tgt_path = case["tgt_path"]

    voted = 0
    for rec in case.get("per_roi_verdicts", []):
        v0 = rec.get("verdict")
        if not v0 or not isinstance(v0, dict):
            continue
        if rec.get("skipped") or rec.get("error"):
            continue
        c0 = v0.get("certainty")
        if c0 not in UNCERTAIN:
            continue
        dp = rec["dp_category"]
        bbox = rec["bbox"]
        label = rec["label"]
        hypothesis = rec["hypothesis"]
        cv2_stats = rec.get("cv2_stats") or {}

        try:
            src_crop = crop_by_bbox_1000(src_path, bbox, pad_ratio=0.30)
            tgt_crop = crop_by_bbox_1000(tgt_path, bbox, pad_ratio=0.30)
        except Exception as e:
            rec["_judgevote_error"] = f"crop: {e}"
            continue

        # Run EXTRA_SAMPLES extra judge calls in parallel.
        extra_votes: List[Dict] = []
        with ThreadPoolExecutor(max_workers=EXTRA_SAMPLES) as ex:
            futures = [
                ex.submit(_one_judge, src_crop, tgt_crop,
                          dp, hypothesis, label, instruction, cv2_stats)
                for _ in range(EXTRA_SAMPLES)
            ]
            for f in futures:
                try:
                    extra_votes.append(f.result())
                except Exception as e:
                    print(f"  [{uid[:20]} roi{rec['roi_idx']}] extra judge failed: {e}")

        all_votes = [v0] + extra_votes
        merged, meta = _vote_aggregate(all_votes)
        rec["_judgevote_orig"] = v0
        rec["_judgevote_extra"] = extra_votes
        rec["_judgevote_meta"] = meta
        rec["verdict"] = merged
        voted += 1

    # Re-aggregate at case level.
    case["aggregated"] = aggregate(case["per_roi_verdicts"])
    case["_judgevote_n_voted"] = voted
    return case, voted


def main():
    cases = []
    with BASE.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as fout:
        for i, case in enumerate(cases, 1):
            t0 = time.time()
            case, voted = process_case(case)
            elapsed = time.time() - t0
            agg = case.get("aggregated", {})
            print(f"[{i}/{len(cases)}] {case['uid'][:22]}  "
                  f"voted={voted:<3}  {agg.get('verdict','?')}/{agg.get('severity','?')}  "
                  f"min={agg.get('min_score','?')}  [{elapsed:.1f}s]")
            fout.write(json.dumps(case, ensure_ascii=False) + "\n")
            fout.flush()

    print(f"\ndone -> {OUT}")


if __name__ == "__main__":
    main()
