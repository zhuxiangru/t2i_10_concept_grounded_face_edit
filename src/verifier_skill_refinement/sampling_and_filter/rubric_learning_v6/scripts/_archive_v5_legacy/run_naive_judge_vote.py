"""Naive judge, N=3 concurrent per case, DP scores averaged (not verdict-voted).

Design (user, 2026-08-05): every scoring call fires N luna requests IN PARALLEL,
then fuses ONE result from the N runs BEFORE thresholding:
  - each DP score  = mean of the N runs' scores  (smooths sampling noise)
  - min_score      = min over averaged DP scores, ROUNDED to int
                     (derive_verdict uses exact int branches; a float like 6.3
                      falls through every branch to fail -> must round)
  - has_certain    = MAJORITY of the N runs (>= ceil(N/2) say certain)
  - num_violations = mean of the N runs

Averaging-before-threshold is deliberately smoother than verdict-voting
(threshold-then-vote). It stabilises run-to-run jitter; it does NOT fix
systematic blindness (N confident misses average to a confident miss).

This reuses run_naive_judge_baseline's prompt / validator / to_verdict, so the
only new thing under test is the N=3 concurrent-average fusion.

Usage:
    cd sampling_and_filter
    # 5-case self-check (step 1):
    python3 -m rubric_learning_v6.scripts.run_naive_judge_vote \
        --engine gpt-5.6-luna --n_vote 3 --limit 5 --debug
    # full train96 (step 2):
    python3 -m rubric_learning_v6.scripts.run_naive_judge_vote \
        --engine gpt-5.6-luna --n_vote 3 --case_workers 3
    # report only:
    python3 -m rubric_learning_v6.scripts.run_naive_judge_vote \
        --engine gpt-5.6-luna --report_only
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v6.scripts.run_naive_judge_baseline import (
    judge_naive, DP_KEYS, V5_ROOT, BLINDED_INPUT, GT_REGISTRY, report,
)
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import resolve_paths
from rubric_learning_v6.orchestrator.aggregator import derive_verdict

_write_lock = threading.Lock()


def fuse(parsed_runs, n_vote):
    """Fuse N parsed judge outputs into one averaged verdict record.

    parsed_runs: list of the raw dicts judge_naive returns (each has dp_scores).
    Returns the same shape run_naive_judge_baseline.to_verdict returns, plus
    the per-run min_scores so the self-check can show the spread.
    """
    # per-DP mean score
    avg_scores = {}
    for k in DP_KEYS:
        xs = [r["dp_scores"][k]["score"] for r in parsed_runs
              if k in r.get("dp_scores", {})]
        avg_scores[k] = sum(xs) / len(xs) if xs else 10.0

    min_dp = min(avg_scores, key=lambda k: avg_scores[k])
    min_score_f = avg_scores[min_dp]
    min_score = int(round(min_score_f))          # <-- mandatory round to int

    # has_certain: majority of runs
    certains = [bool(r.get("has_certain_violation")) for r in parsed_runs]
    need = math.ceil(len(certains) / 2)
    has_certain = sum(certains) >= need

    # num_violations: mean across runs (rounded for the >=2 severe branch)
    viol_per_run = [
        sum(len(r["dp_scores"][k].get("violations") or []) for k in DP_KEYS)
        for r in parsed_runs
    ]
    n_viol = int(round(sum(viol_per_run) / len(viol_per_run))) if viol_per_run else 0

    verdict, severity = derive_verdict(min_score, has_certain, n_viol)
    return {
        "verdict": verdict, "severity": severity,
        "min_score": min_score, "min_score_dp": min_dp,
        "min_score_float": round(min_score_f, 2),
        "avg_dp_scores": {k: round(v, 2) for k, v in avg_scores.items()},
        "num_violations": n_viol,
        "has_certain_violation": has_certain,
        "n_runs_ok": len(parsed_runs),
        # per-run diagnostics (for self-check / jitter measurement)
        "per_run_min": [
            int(min(r["dp_scores"][k]["score"] for k in DP_KEYS
                    if k in r.get("dp_scores", {})))
            for r in parsed_runs
        ],
        "per_run_certain": certains,
    }


def run_case(case, args, out_path, idx, total):
    uid = case["uid"]
    try:
        src, tgt = resolve_paths(uid, case["op"], case.get("source_subset", ""))
    except FileNotFoundError as e:
        print(f"[{idx}/{total}] SKIP {uid}: {e}", flush=True)
        return None

    t0 = time.time()
    # fire n_vote judge calls IN PARALLEL for this one case
    parsed_runs, errs = [], []
    with ThreadPoolExecutor(max_workers=args.n_vote) as ex:
        futs = [ex.submit(judge_naive, case["instruction"], src, tgt, args.engine)
                for _ in range(args.n_vote)]
        for f in as_completed(futs):
            try:
                parsed_runs.append(f.result())
            except Exception as e:
                errs.append(f"{type(e).__name__}: {e}")
    elapsed = round(time.time() - t0, 1)

    # 信息不完整绝不打分: if ANY of the N runs failed, do not score this case.
    if errs or len(parsed_runs) < args.n_vote:
        rec = {"uid": uid, "op": case["op"], "engine": args.engine,
               "status": "error", "n_vote": args.n_vote,
               "error": f"{len(errs)} of {args.n_vote} runs failed: {errs[:2]}",
               "elapsed_s": elapsed}
        _write(out_path, rec)
        print(f"[{idx}/{total}] {uid} ERROR {rec['error'][:70]} [{elapsed}s]", flush=True)
        return rec

    agg = fuse(parsed_runs, args.n_vote)
    rec = {"uid": uid, "op": case["op"], "engine": args.engine, "status": "ok",
           "n_vote": args.n_vote, "instruction": case["instruction"],
           "src_path": str(src), "tgt_path": str(tgt),
           "elapsed_s": elapsed, **agg}
    _write(out_path, rec)
    print(f"[{idx}/{total}] {uid} -> {agg['verdict']} "
          f"min={agg['min_score']}(runs={agg['per_run_min']}) "
          f"driver={agg['min_score_dp']} [{elapsed}s]", flush=True)
    if args.debug:
        print(f"     avg_dp={agg['avg_dp_scores']}", flush=True)
        print(f"     min_float={agg['min_score_float']} certain={agg['has_certain_violation']} "
              f"(runs={agg['per_run_certain']}) n_viol={agg['num_violations']}", flush=True)
    return rec


def _write(path, rec):
    with _write_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="gpt-5.6-luna")
    ap.add_argument("--n_vote", type=int, default=3, help="parallel runs per case")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--case_workers", type=int, default=3)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--report_only", action="store_true")
    args = ap.parse_args()

    out_path = (V5_ROOT /
                f"rounds/round3/naive_judge_vote_{args.engine}_n{args.n_vote}.jsonl")

    with GT_REGISTRY.open() as f:
        gt = json.load(f)["gt"]

    if args.report_only:
        report(out_path, args.engine)
        return 0

    cases = [json.loads(l) for l in BLINDED_INPUT.open() if l.strip()]
    if args.limit:
        cases = cases[: args.limit]
    done = set()
    if out_path.exists():
        for l in out_path.open():
            l = l.strip()
            if l:
                d = json.loads(l)
                if d.get("status") == "ok":
                    done.add(d["uid"])
    todo = [c for c in cases if c["uid"] not in done]

    print("=" * 64)
    print(f"engine={args.engine}  N_VOTE={args.n_vote} (parallel/case, DP-avg fuse)")
    print(f"cases={len(todo)} to run ({len(done)} done)  case_workers={args.case_workers}")
    print(f"out={out_path}")
    print("=" * 64)

    total = len(todo)
    t0 = time.time()
    # NOTE: total concurrency = case_workers * n_vote against ONE key.
    with ThreadPoolExecutor(max_workers=args.case_workers) as ex:
        futs = [ex.submit(run_case, c, args, out_path, i, total)
                for i, c in enumerate(todo, 1)]
        for f in as_completed(futs):
            try:
                f.result()
            except Exception as e:
                print(f"case crashed: {type(e).__name__}: {e}", flush=True)
    print(f"\nwall clock: {(time.time()-t0)/60:.1f} min", flush=True)
    report(out_path, args.engine)
    return 0


if __name__ == "__main__":
    sys.exit(main())
