"""End-to-end run: v5 P6.5 orchestrator on train96.

Reuses run_wrong18.py's resume-on-existing-uids logic. Reads
blinded_input_v4_10_train96.jsonl and writes v5_train96.jsonl one line per
UID.

Estimated runtime: ~9-15h depending on API throughput (18 wrong18 took ~1.5h;
96 is 5.3x). Runs Detector N=3 in parallel per case, so bottleneck is Judge.
Safe to Ctrl-C — resume will skip completed UIDs on restart.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.run_train96 [uid_prefix]
"""
from __future__ import annotations

import json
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
OUTPUT = V5_ROOT / "rounds/round3/v5_train96.jsonl"

# Case-level parallelism. Each case internally bursts Detector N=3 concurrent
# calls, so peak concurrent MLLM calls ~= CASE_WORKERS * 3 during Detector
# window; steady Judge concurrency ~= CASE_WORKERS. Keep total under API cap.
CASE_WORKERS = 3

_write_lock = threading.Lock()


def _process_case(case, idx, total):
    uid = case["uid"]
    op = case["op"]
    instruction = case["instruction"]
    source_subset = case.get("source_subset", "")

    print(f"[{idx}/{total}] START {uid} op={op}", flush=True)

    try:
        src_path, tgt_path = resolve_paths(uid, op, source_subset)
    except FileNotFoundError as e:
        print(f"[{idx}/{total}] SKIP  {uid}: {e}", flush=True)
        return None

    task_context = case.get("task_context", "precision_edit")

    t0 = time.time()
    try:
        result = judge_uid(
            uid=uid, op=op, instruction=instruction,
            src_path=src_path, tgt_path=tgt_path,
            task_context=task_context,
            verbose=False,
        )
    except Exception as e:
        elapsed = time.time() - t0
        print(f"[{idx}/{total}] ERROR {uid} after {elapsed:.1f}s: {type(e).__name__}: {e}", flush=True)
        return None
    elapsed = time.time() - t0

    with _write_lock:
        with OUTPUT.open("a") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")

    agg = result.get("aggregated", {})
    print(
        f"[{idx}/{total}] DONE  {uid} → {agg.get('verdict','?')}/{agg.get('severity','?')} "
        f"min={agg.get('min_score','?')} driver={agg.get('min_score_dp','?')} [{elapsed:.1f}s]",
        flush=True,
    )
    return result


def main():
    uid_prefix = sys.argv[1] if len(sys.argv) > 1 else None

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
    # Resume: skip UIDs already in output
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

    total = len(cases)
    print(f"Dispatching {total} case(s) with CASE_WORKERS={CASE_WORKERS}", flush=True)
    t_start = time.time()
    with ThreadPoolExecutor(max_workers=CASE_WORKERS) as ex:
        futures = [ex.submit(_process_case, c, i, total) for i, c in enumerate(cases, 1)]
        for fu in as_completed(futures):
            try:
                fu.result()
            except Exception as e:
                print(f"UNCAUGHT worker exception: {type(e).__name__}: {e}", flush=True)

    print(f"\ndone → {OUTPUT}  (wall={time.time()-t_start:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
