"""End-to-end run: v5 P6.2 orchestrator on wrong18 (18 UIDs where v4.10 was wrong).

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.run_wrong18 [uid_prefix]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.orchestrator.judge_uid import judge_uid
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths


V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_9_wrong18.jsonl"
OUTPUT = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"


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
            if not line.strip(): continue
            try:
                done_uids.add(json.loads(line)['uid'])
            except Exception:
                pass
    if done_uids:
        before = len(cases)
        cases = [c for c in cases if c['uid'] not in done_uids]
        print(f"Resume: {before - len(cases)} UIDs already done, {len(cases)} remaining")

    for i, case in enumerate(cases, 1):
        uid = case["uid"]
        op = case["op"]
        instruction = case["instruction"]
        source_subset = case.get("source_subset", "")

        print(f"\n{'='*70}\n[{i}/{len(cases)}] {uid} (op={op})\n{'='*70}")
        print(f"instruction: {instruction[:120]}")

        try:
            src_path, tgt_path = resolve_paths(uid, op, source_subset)
        except FileNotFoundError as e:
            print(f"SKIP: {e}")
            continue

        task_context = case.get("task_context", "precision_edit")

        import os as _os
        _judge_engine = _os.environ.get("JUDGE_ENGINE") or None

        t0 = time.time()
        result = judge_uid(
            uid=uid, op=op, instruction=instruction,
            src_path=src_path, tgt_path=tgt_path,
            task_context=task_context,
            judge_engine=_judge_engine,
            verbose=True,
        )
        elapsed = time.time() - t0

        with OUTPUT.open("a") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")

        agg = result.get("aggregated", {})
        print(f"\nRESULT: {agg.get('verdict','?')} {agg.get('severity','?')} "
              f"min={agg.get('min_score','?')} driver={agg.get('min_score_dp','?')}  "
              f"[{elapsed:.1f}s]")

    print(f"\ndone → {OUTPUT}")


if __name__ == "__main__":
    main()
