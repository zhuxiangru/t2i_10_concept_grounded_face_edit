#!/usr/bin/env python3
"""Re-verify v5 pass samples with v6 verifier.

Reads rubric_learning_v6/rounds/round3/sft_train_pass_only_fixed.jsonl (3799 rows),
re-runs judge_one on each with the v6 pipeline (DP2/DP10/DP13 + Phase C.7
spatial verifier), and writes results to a new jsonl.

The goal is to lower the false-negative rate: cases that v5 passed but v6
catches as violations are filtered out of the training set.

Usage (on featurize server):
    cd ~/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
    nohup python3 -u /tmp/run_reverify_pass_samples.py \
        --case_workers 6 \
        --out rubric_learning_v6/rounds/round3/reverified_pass_v6.jsonl \
        > /tmp/reverify_pass.log 2>&1 &

    # check progress
    tail -f /tmp/reverify_pass.log

    # or probe first 20 to sanity-check
    python3 -u /tmp/run_reverify_pass_samples.py --probe 20 \
        --out rubric_learning_v6/rounds/round3/reverified_pass_v6_probe20.jsonl

Resume: if --out file already exists, already-done uids are skipped automatically.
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

BASE = Path("/home/featurize/work/t2i_10_concept_grounded_face_edit")
SF   = BASE / "src/verifier_skill_refinement/sampling_and_filter"
sys.path.insert(0, str(SF))

from rubric_learning_v6.orchestrator.judge_one import judge_one
from rubric_learning_v6.tools.llm_client import config as cfg

INPUT = SF / "rubric_learning_v6/rounds/round3/sft_train_pass_only_fixed.jsonl"

_lock = threading.Lock()


def _write(path: Path, rec: dict) -> None:
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run_one(case: dict, out_path: Path, idx: int, total: int) -> dict:
    uid = case["uid"]
    op  = case["op"]
    t0  = time.time()

    try:
        res = judge_one(
            uid=uid,
            op=op,
            instruction=case["instruction"],
            src_path=case["src_path"],
            tgt_path=case["tgt_path"],
            task_context="precision_edit",
            verbose=False,
        )
    except Exception as e:
        rec = {
            "uid": uid, "op": op, "status": "crash",
            "error": f"{type(e).__name__}: {e}",
            "elapsed_s": round(time.time() - t0, 1),
        }
        _write(out_path, rec)
        print(f"[{idx}/{total}] CRASH {uid}: {e}", flush=True)
        return rec

    dt = round(time.time() - t0, 1)
    if res.get("error"):
        rec = {
            "uid": uid, "op": op, "status": "verify_error",
            "error": res["error"], "elapsed_s": dt,
        }
        _write(out_path, rec)
        print(f"[{idx}/{total}] ERROR {uid}: {res['error'][:70]} [{dt}s]", flush=True)
        return rec

    agg = res.get("aggregated") or {}
    verdict = agg.get("verdict")

    rec = {
        "uid": uid,
        "op": op,
        "status": "ok",
        "instruction": case["instruction"],
        "source_subset": case.get("source_subset", ""),
        "src_path": case["src_path"],
        "tgt_path": case["tgt_path"],
        "v5_verdict": case.get("verdict"),          # original v5 verdict (always pass)
        "v6_verdict": verdict,                       # new v6 verdict
        "verdict": verdict,                          # alias for downstream filter scripts
        "min_score": agg.get("min_score"),
        "min_score_dp": agg.get("min_score_dp"),
        "dp_scores": agg.get("dp_scores"),
        "elapsed_s": dt,
        "elapsed": res.get("elapsed"),
        "full_result": res,
    }
    _write(out_path, rec)

    # highlight cases where v6 flips v5's pass verdict
    flip = " ⚠️ FLIP" if verdict != "pass" else ""
    print(f"[{idx}/{total}] {uid} {op} -> {verdict} [{dt}s]{flip}", flush=True)
    return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case_workers", type=int, default=6)
    ap.add_argument("--out", default="")
    ap.add_argument("--probe", type=int, default=0,
                    help="run only N cases for smoke test")
    args = ap.parse_args()

    print(f"ENABLE_SPATIAL_VERIFIER = {cfg.ENABLE_SPATIAL_VERIFIER}", flush=True)
    print(f"SPATIAL_VERIFIER_ENGINE = {cfg.SPATIAL_VERIFIER_ENGINE}", flush=True)
    print(f"ENABLE_ARBITER          = {cfg.ENABLE_ARBITER}", flush=True)
    print(f"input: {INPUT}", flush=True)

    # Load all 3799 pass cases
    all_cases = []
    with open(INPUT) as f:
        for line in f:
            line = line.strip()
            if line:
                all_cases.append(json.loads(line))
    print(f"loaded {len(all_cases)} cases from input", flush=True)

    # Determine output path
    if args.out:
        out_path = SF / args.out
    else:
        ts = time.strftime("%Y%m%d_%H%M%S")
        n = args.probe if args.probe else len(all_cases)
        out_path = SF / f"rubric_learning_v6/rounds/round3/reverified_pass_v6_{n}_{ts}.jsonl"
    print(f"output: {out_path}", flush=True)

    # Resume: skip already-done uids
    done: set[str] = set()
    if out_path.exists():
        for line in open(out_path):
            line = line.strip()
            if line:
                d = json.loads(line)
                if d.get("status") == "ok":
                    done.add(d["uid"])
    print(f"already done: {len(done)}", flush=True)

    todo = [c for c in all_cases if c["uid"] not in done]
    if args.probe:
        todo = todo[:args.probe]

    print(f"to run: {len(todo)}, workers: {args.case_workers}", flush=True)

    if not todo:
        print("nothing to do", flush=True)
        return

    t0 = time.time()
    total = len(todo)
    with ThreadPoolExecutor(max_workers=args.case_workers) as ex:
        futs = [ex.submit(run_one, c, out_path, i, total)
                for i, c in enumerate(todo, 1)]
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as e:
                print(f"[main] unexpected crash: {e}", flush=True)

    elapsed = time.time() - t0

    # Summary stats
    results = []
    with open(out_path) as f:
        for line in f:
            line = line.strip()
            if line:
                results.append(json.loads(line))

    ok      = [r for r in results if r.get("status") == "ok"]
    flipped = [r for r in ok if r.get("v6_verdict") != "pass"]
    stayed  = [r for r in ok if r.get("v6_verdict") == "pass"]

    print(f"\n{'='*60}", flush=True)
    print(f"Done. wall={elapsed/60:.1f}min", flush=True)
    print(f"Total processed : {len(ok)}/{len(results)}", flush=True)
    print(f"Stayed pass (v6): {len(stayed)}", flush=True)
    print(f"Flipped to fail  : {len(flipped)} "
          f"({len(flipped)/len(ok)*100:.1f}% of ok)", flush=True)
    if flipped:
        print(f"\nFlipped cases (v5=pass -> v6!=pass):", flush=True)
        by_op: dict[str, int] = {}
        for r in flipped:
            by_op[r["op"]] = by_op.get(r["op"], 0) + 1
        for op, cnt in sorted(by_op.items(), key=lambda x: -x[1]):
            print(f"  {op}: {cnt}", flush=True)
    print(f"{'='*60}", flush=True)
    print(f"output: {out_path}", flush=True)


if __name__ == "__main__":
    main()
