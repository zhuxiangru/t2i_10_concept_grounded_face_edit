"""补丁版 train96 全量跑 → 独立输出, 绝不碰主文件 v5_train96.jsonl.

版本 = 精简Detector(P6.11基座, 255行, relocation已删) + 补丁1(目标物覆盖)
       + 补丁2(风格vs身份), 引擎 gpt-5.4.

输出: rounds/round3/v5_train96_resizeonly.jsonl  (独立文件)
resume: 跳过已完成uid; Ctrl-C安全.

Usage:
    cd sampling_and_filter
    CASE_WORKERS=3 python3 -m rubric_learning_v6.scripts.run_train96_patched [uid_prefix]
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v6.orchestrator.judge_uid import judge_uid
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import resolve_paths

V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_10_train96.jsonl"
# ★ 独立输出, 与主文件 v5_train96.jsonl 完全隔离
OUTPUT = V5_ROOT / "rounds/round3/v5_train96_resizeonly.jsonl"

CASE_WORKERS = int(os.environ.get("CASE_WORKERS", "3"))
JUDGE_ENGINE = os.environ.get("JUDGE_ENGINE") or None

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
            task_context=task_context, judge_engine=JUDGE_ENGINE, verbose=False,
        )
    except Exception as e:
        print(f"[{idx}/{total}] ERROR {uid} after {time.time()-t0:.1f}s: "
              f"{type(e).__name__}: {e}", flush=True)
        return None
    elapsed = time.time() - t0
    with _write_lock:
        with OUTPUT.open("a") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
    agg = result.get("aggregated", {})
    print(f"[{idx}/{total}] DONE  {uid} → {agg.get('verdict','?')}/{agg.get('severity','?')} "
          f"min={agg.get('min_score','?')} driver={agg.get('min_score_dp','?')} [{elapsed:.1f}s]",
          flush=True)
    return result


def main():
    uid_prefix = sys.argv[1] if len(sys.argv) > 1 else None
    cases = [json.loads(l) for l in BLINDED_INPUT.open() if l.strip()]
    if uid_prefix:
        cases = [c for c in cases if c["uid"].startswith(uid_prefix)]
        print(f"Filtered to {len(cases)} case(s) matching {uid_prefix!r}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    done_uids = set()
    if OUTPUT.exists():
        for line in OUTPUT.open():
            if line.strip():
                try:
                    done_uids.add(json.loads(line)["uid"])
                except Exception:
                    pass
    if done_uids:
        before = len(cases)
        cases = [c for c in cases if c["uid"] not in done_uids]
        print(f"Resume: {before-len(cases)} done, {len(cases)} remaining")
    total = len(cases)
    print(f"OUTPUT → {OUTPUT}", flush=True)
    print(f"Dispatching {total} case(s) CASE_WORKERS={CASE_WORKERS}", flush=True)
    t_start = time.time()
    with ThreadPoolExecutor(max_workers=CASE_WORKERS) as ex:
        futures = [ex.submit(_process_case, c, i, total) for i, c in enumerate(cases, 1)]
        for fu in as_completed(futures):
            try:
                fu.result()
            except Exception as e:
                print(f"UNCAUGHT: {type(e).__name__}: {e}", flush=True)
    print(f"\ndone → {OUTPUT}  (wall={time.time()-t_start:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
