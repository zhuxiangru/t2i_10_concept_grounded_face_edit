"""End-to-end run: v5 orchestrator on wrong18 (18 UIDs where v4.10 was wrong).

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.run_wrong18 [uid_prefix]

Env:
    JUDGE_ENGINE=claude-opus-4-8   # override Judge engine
    CASE_WORKERS=10                # concurrent cases (default 10)
"""
from __future__ import annotations

import json
import os
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.orchestrator.judge_uid import judge_uid
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths


V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_9_wrong18.jsonl"
OUTPUT = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"

_WRITE_LOCK = threading.Lock()


def _process_case(case, judge_engine):
    uid = case["uid"]
    op = case["op"]
    instruction = case["instruction"]
    source_subset = case.get("source_subset", "")

    try:
        src_path, tgt_path = resolve_paths(uid, op, source_subset)
    except FileNotFoundError as e:
        return uid, None, f"SKIP path: {e}", 0.0

    task_context = case.get("task_context", "precision_edit")
    t0 = time.time()
    try:
        result = judge_uid(
            uid=uid, op=op, instruction=instruction,
            src_path=src_path, tgt_path=tgt_path,
            task_context=task_context,
            judge_engine=judge_engine,
            verbose=False,
        )
    except Exception as e:
        return uid, None, f"ERROR: {type(e).__name__}: {e}", time.time() - t0
    elapsed = time.time() - t0
    return uid, result, None, elapsed


def main():
    uid_prefix = sys.argv[1] if len(sys.argv) > 1 else None
    case_workers = int(os.environ.get("CASE_WORKERS", "10"))
    judge_engine = os.environ.get("JUDGE_ENGINE") or None

    cases = []
    with BLINDED_INPUT.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))

    if uid_prefix:
        cases = [c for c in cases if c["uid"].startswith(uid_prefix)]
        print(f"Filtered to {len(cases)} case(s) matching {uid_prefix!r}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    done_uids = set()
    if OUTPUT.exists():
        for line in OUTPUT.open():
            if not line.strip():
                continue
            try:
                done_uids.add(json.loads(line)["uid"])
            except Exception:
                pass
    if done_uids:
        before = len(cases)
        cases = [c for c in cases if c["uid"] not in done_uids]
        print(f"Resume: {before - len(cases)} UIDs already done, {len(cases)} remaining")

    print(f"Running {len(cases)} cases with case_workers={case_workers}, judge_engine={judge_engine or 'default'}")

    completed = 0
    with ThreadPoolExecutor(max_workers=case_workers) as ex:
        futs = {ex.submit(_process_case, c, judge_engine): c["uid"] for c in cases}
        for fut in as_completed(futs):
            uid = futs[fut]
            uid_short, result, err, elapsed = fut.result()
            completed += 1
            if err:
                print(f"[{completed}/{len(cases)}] {uid_short[:22]} {err} [{elapsed:.1f}s]")
                continue
            with _WRITE_LOCK:
                with OUTPUT.open("a") as f:
                    f.write(json.dumps(result, ensure_ascii=False) + "\n")
            agg = result.get("aggregated", {}) or {}
            print(f"[{completed}/{len(cases)}] {uid_short[:22]} op={result.get('op','?'):<22} "
                  f"{agg.get('verdict','?')}/{agg.get('severity','?')} "
                  f"min={agg.get('min_score','?')} [{elapsed:.1f}s]")

    print(f"\ndone → {OUTPUT}")


if __name__ == "__main__":
    main()
