"""Run v5 P6.11 pipeline on test264 evaluation set.

Only scores cases with GT (~142 valid). Resume-safe via output file check.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.run_test264 [uid_prefix]
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.orchestrator.judge_uid import judge_uid
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths


V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_10_test264.jsonl"
ANNOTATIONS = ARCHIVE / "rounds/round2/annotations_updated.json"
OUTPUT = V5_ROOT / "rounds/round3/v5_test264.jsonl"


def main():
    uid_prefix = sys.argv[1] if len(sys.argv) > 1 else None

    # Load GT: only run cases with pass/fail annotation
    gt = {}
    for r in json.load(open(ANNOTATIONS)):
        v = r.get("manual_verdict")
        if v in ("pass", "fail"):
            gt[r["uid"]] = v

    cases = []
    with BLINDED_INPUT.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))

    total_before = len(cases)
    cases = [c for c in cases if c["uid"] in gt]
    print(f"Loaded {total_before} test264 cases, {len(cases)} have pass/fail GT")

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

    _judge_engine = os.environ.get("JUDGE_ENGINE") or None

    for i, case in enumerate(cases, 1):
        uid = case["uid"]
        op = case["op"]
        instruction = case["instruction"]
        source_subset = case.get("source_subset", "")

        print(f"\n{'='*70}\n[{i}/{len(cases)}] {uid} (op={op}) GT={gt[uid]}\n{'='*70}")
        print(f"instruction: {instruction[:120]}")

        try:
            src_path, tgt_path = resolve_paths(uid, op, source_subset)
        except FileNotFoundError as e:
            print(f"SKIP: {e}")
            continue

        task_context = case.get("task_context", "precision_edit")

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
