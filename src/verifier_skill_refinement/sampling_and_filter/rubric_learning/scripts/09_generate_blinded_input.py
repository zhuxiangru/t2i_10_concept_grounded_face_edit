#!/usr/bin/env python3
"""Generate a blinded input file from an annotations.json.

Purpose: Phase 1 of the blinded-judgment pipeline for v3 SOP scale-up.
Strips out all fields that could leak human ground truth into the judge
agent's context (manual_verdict, manual_causes, manual_note, claude_judge,
aspect pre-computed diffs, etc.). Keeps only the fields the judge needs
to run: uid, op, instruction, source_subset.

Usage
-----
    python3 09_generate_blinded_input.py \
        rounds/round2/annotations.json \
        rounds/round2/blinded_input_v3.jsonl

Why the whitelist approach:
- Explicit deny of fields is fragile — future annotations.json versions
  might add new leakage fields.
- Whitelist by field name; anything not on the list is dropped.

Fields kept:
    uid           — identifies the sample for judging
    op            — the edit operation category (accessory_edit, ...)
    instruction   — the natural-language instruction to fulfill
    source_subset — subdirectory hint for source image location

Fields explicitly excluded (all could leak):
    manual_verdict  — the pass/fail we're trying to predict
    manual_causes   — enum of failure reasons (label-side taxonomy)
    manual_note     — free-text human observations
    claude_judge    — prior API-judge results (would anchor a new judge)
    aspect          — pre-computed pixel dimensions (could leak T1 signal)
    ...             — any other unknown field
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ALLOWED_FIELDS = ("uid", "op", "instruction", "source_subset")


def blind(annotations_path: Path, output_path: Path) -> None:
    with annotations_path.open() as f:
        anns = json.load(f)
    if not isinstance(anns, list):
        raise SystemExit(f"expected top-level list in {annotations_path}, got {type(anns).__name__}")

    n_kept = 0
    n_leaked = 0
    with output_path.open("w") as out:
        for a in anns:
            entry = {k: a[k] for k in ALLOWED_FIELDS if k in a}
            leaked_fields = set(a.keys()) - set(ALLOWED_FIELDS)
            n_leaked += len(leaked_fields)
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")
            n_kept += 1

    print(f"wrote {n_kept} blinded entries to {output_path}")
    print(f"dropped {n_leaked} field-instances that could leak ground truth")
    print(f"whitelisted fields: {ALLOWED_FIELDS}")


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("annotations", type=Path, help="path to annotations.json (with human labels)")
    p.add_argument("output", type=Path, help="path to write blinded_input_v3.jsonl")
    args = p.parse_args(argv)

    if not args.annotations.exists():
        print(f"error: {args.annotations} does not exist", file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    blind(args.annotations, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
