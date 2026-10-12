"""Whole-pipeline engine swap: how much accuracy do we lose, how much speed do we gain?

The verifier is too slow (~160-600s/case, the bottleneck for the whole data loop).
This runs the ENTIRE verifier (Detector + Classifier + Judge + Arbiter) on ONE
alternate engine via judge_uid(all_engine=...), against the authoritative GT, and
reports the only two numbers that decide whether to switch:

    accuracy  (vs gpt-5.4 baseline: 70.7% live / 72.8% A2-fixed on train96)
    seconds per case  (vs gpt-5.4 baseline ~161s after P6.28)

Not a research ablation — a cost/perf call. If a fast engine holds accuracy close
to gpt-5.4, switch to it. If it collapses (P6.23 recorded luna-as-Detector at 64.1
alone), the speed is not worth it.

Runs on the real Detector path (no fixed_rois) because "whole pipeline" is the
point — you want the speed and accuracy of what you'd actually run in production.
Detector sampling adds run-to-run variance; that is accepted here — we want the
end-to-end number, not a denoised one.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.run_engine_speed_test \
        --engine gpt-5.6-luna --n 20 --case_workers 3
    python3 -m rubric_learning_v5.scripts.run_engine_speed_test \
        --engine gemini-3.6-flash --n 20 --case_workers 3
    # baseline for comparison on the same cases:
    python3 -m rubric_learning_v5.scripts.run_engine_speed_test \
        --engine gpt-5.4 --n 20 --case_workers 3
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.orchestrator.judge_uid import judge_uid
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths

V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_10_train96.jsonl"
GT_REGISTRY = V5_ROOT / "gt_registry/gt_authoritative.json"

_lock = threading.Lock()


def is_pass(v):
    return v in ("pass", "border-pass")


def run_one(case, engine, out_path, idx, total):
    uid = case["uid"]
    op = case["op"]
    try:
        src, tgt = resolve_paths(uid, op, case.get("source_subset", ""))
    except FileNotFoundError as e:
        print(f"[{idx}/{total}] SKIP {uid}: {e}", flush=True)
        return None

    t0 = time.time()
    try:
        res = judge_uid(
            uid=uid, op=op, instruction=case["instruction"],
            src_path=src, tgt_path=tgt,
            task_context=case.get("task_context", "precision_edit"),
            all_engine=engine,          # <-- one switch, whole pipeline
            verbose=False,
        )
    except Exception as e:
        print(f"[{idx}/{total}] {uid} CRASH {type(e).__name__}: {e}", flush=True)
        rec = {"uid": uid, "op": op, "engine": engine, "status": "crash",
               "error": f"{type(e).__name__}: {e}", "elapsed_s": round(time.time()-t0, 1)}
        _write(out_path, rec)
        return rec
    dt = round(time.time() - t0, 1)

    if res.get("error"):
        # incomplete info -> not scored (信息不完整绝不打分). Still record timing.
        rec = {"uid": uid, "op": op, "engine": engine, "status": "verify_error",
               "error": res["error"], "elapsed_s": dt}
        _write(out_path, rec)
        print(f"[{idx}/{total}] {uid} ERROR {res['error'][:80]} [{dt}s]", flush=True)
        return rec

    agg = res.get("aggregated") or {}
    rec = {
        "uid": uid, "op": op, "engine": engine, "status": "ok",
        "verdict": agg.get("verdict"), "min_score": agg.get("min_score"),
        "min_score_dp": agg.get("min_score_dp"),
        "elapsed_s": dt,
        "phase_elapsed": res.get("elapsed"),
    }
    _write(out_path, rec)
    print(f"[{idx}/{total}] {uid} {agg.get('verdict')} [{dt}s]", flush=True)
    return rec


def _write(path, rec):
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def report(out_path, engine, gt):
    rows = {}
    for l in out_path.open():
        l = l.strip()
        if l:
            d = json.loads(l)
            rows[d["uid"]] = d   # last wins (resume)
    ok = {u: r for u, r in rows.items() if r.get("status") == "ok"}
    errs = {u: r for u, r in rows.items() if r.get("status") != "ok"}

    tp = fp = fn = tn = 0
    for u, r in ok.items():
        g = gt.get(u)
        if g not in ("pass", "fail"):
            continue
        p = is_pass(r["verdict"])
        if g == "fail" and p: fn += 1
        elif g == "fail":     tp += 1
        elif g == "pass" and p: tn += 1
        else:                 fp += 1
    n = tp + fp + fn + tn
    lat = [r["elapsed_s"] for r in ok.values() if r.get("elapsed_s")]
    lat.sort()

    print("\n" + "=" * 62)
    print(f"WHOLE-PIPELINE ENGINE = {engine}")
    print("=" * 62)
    if errs:
        print(f"⚠️  {len(errs)} case(s) errored/crashed (excluded from accuracy):")
        for u, r in list(errs.items())[:5]:
            print(f"     {u}: {r.get('status')} {str(r.get('error'))[:70]}")
    if n:
        print(f"\nscored:    {n} cases")
        print(f"accuracy:  {100.0*(tp+tn)/n:.1f}%   (TP {tp} TN {tn} FP {fp} FN {fn})")
        print(f"           baseline gpt-5.4: 70.7% live / 72.8% A2")
    if lat:
        print(f"\nspeed:     median {lat[len(lat)//2]:.0f}s   "
              f"min {lat[0]:.0f}s   max {lat[-1]:.0f}s   per case")
        print(f"           baseline gpt-5.4: ~161s/case (after P6.28)")
        print(f"           -> {161.0/max(lat[len(lat)//2],1):.1f}x faster (median)")
    print("=" * 62)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True,
                    help="whole-pipeline engine, e.g. gpt-5.6-luna / gemini-3.6-flash / gpt-5.4")
    ap.add_argument("--n", type=int, default=20, help="how many train96 cases")
    ap.add_argument("--case_workers", type=int, default=3)
    ap.add_argument("--report_only", action="store_true")
    args = ap.parse_args()

    out_path = V5_ROOT / f"rounds/round3/engine_speed_{args.engine}.jsonl"
    with GT_REGISTRY.open() as f:
        gt = json.load(f)["gt"]

    if args.report_only:
        report(out_path, args.engine, gt)
        return 0

    cases = [json.loads(l) for l in BLINDED_INPUT.open() if l.strip()][: args.n]
    # resume: skip already-scored uids
    done = set()
    if out_path.exists():
        for l in out_path.open():
            l = l.strip()
            if l:
                d = json.loads(l)
                if d.get("status") == "ok":
                    done.add(d["uid"])
    todo = [c for c in cases if c["uid"] not in done]

    print("=" * 62)
    print(f"engine:       {args.engine}  (WHOLE pipeline: Detector+Classifier+Judge+Arbiter)")
    print(f"cases:        {len(todo)} to run ({len(done)} done)")
    print(f"case_workers: {args.case_workers}")
    print(f"out:          {out_path}")
    print("=" * 62)

    total = len(todo)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.case_workers) as ex:
        futs = [ex.submit(run_one, c, args.engine, out_path, i, total)
                for i, c in enumerate(todo, 1)]
        for f in as_completed(futs):
            try: f.result()
            except Exception as e: print(f"crash: {type(e).__name__}: {e}", flush=True)
    print(f"\nwall clock: {(time.time()-t0)/60:.1f} min")
    report(out_path, args.engine, gt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
