"""Smoke test: run ROI Detector on 5 smoke5b cases, dump ROIs to inspect.

Runs Phase A (Detector) only. No cv2 measurement, no Judge, no aggregator.
Purpose: verify Detector produces valid ROIs, covers evidence we know exists
(from v4.10 audit), and doesn't crash on retry/format errors.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.tests.test_roi_detect_smoke5b

Output:
    rubric_learning_v6/rounds/round3/roi_detect_smoke5b.jsonl
    (one line per UID with detected ROIs + optional stylize_hint)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List

# Add sys.path so we can import as rubric_learning_v6.xxx
ROOT = Path(__file__).parent.parent.parent  # sampling_and_filter/
sys.path.insert(0, str(ROOT))

from rubric_learning_v6.tools.mllm_roi_detect import detect_rois
from rubric_learning_v6.tools.stylize_detect import is_stylized
from rubric_learning_v6.tools.path_resolver import resolve_paths


V6_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"

BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_smoke5b.jsonl"

OUTPUT = V6_ROOT / "rounds/round3/roi_detect_smoke5b.jsonl"


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("")  # truncate

    cases: List[Dict] = []
    with BLINDED_INPUT.open() as f:
        for line in f:
            line = line.strip()
            if not line: continue
            cases.append(json.loads(line))

    print(f"Loaded {len(cases)} smoke5b cases from {BLINDED_INPUT.name}")

    for i, case in enumerate(cases, 1):
        uid = case["uid"]
        op = case["op"]
        instruction = case["instruction"]
        source_subset = case.get("source_subset", "")

        print(f"\n=== [{i}/{len(cases)}] {uid} (op={op}) ===")
        print(f"  instruction: {instruction[:100]}...")

        try:
            src_path, tgt_path = resolve_paths(uid, op, source_subset)
        except FileNotFoundError as e:
            print(f"  SKIP: {e}")
            continue

        # Stylize check on src
        try:
            stylize_hint = is_stylized(src_path)
            print(f"  stylize_hint: is_stylized={stylize_hint['is_stylized']} "
                  f"({stylize_hint['reason']})")
        except Exception as e:
            print(f"  stylize_detect failed: {e}")
            stylize_hint = None

        # Run detector
        t0 = time.time()
        try:
            rois = detect_rois(
                src_path=src_path,
                tgt_path=tgt_path,
                instruction=instruction,
                op=op,
                stylize_hint=stylize_hint,
            )
            elapsed = time.time() - t0
            print(f"  detected {len(rois)} ROIs in {elapsed:.1f}s")
            for r in rois:
                print(f"    - {r['dp_category']:<22} bbox={r['bbox']} "
                      f"label={r['label'][:40]}")
        except Exception as e:
            elapsed = time.time() - t0
            print(f"  FAILED after {elapsed:.1f}s: {type(e).__name__}: {e}")
            rois = None

        # Append to output
        record = {
            "uid": uid,
            "op": op,
            "instruction": instruction,
            "src_path": src_path,
            "tgt_path": tgt_path,
            "stylize_hint": stylize_hint,
            "rois": rois,
            "elapsed_sec": round(elapsed, 2),
            "error": str(e) if rois is None else None,
        }
        with OUTPUT.open("a") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"\ndone → {OUTPUT}")


if __name__ == "__main__":
    main()
