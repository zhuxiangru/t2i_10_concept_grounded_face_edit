#!/usr/bin/env python3
"""Remove 07/01 imgedit rows whose forward instruction differs from 06/04."""
import argparse
import json
import shutil
import tempfile
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_0604 = ROOT / "outputs/04_judge_and_fix_forward/imgedit/imgedit/action/hc_labeled.jsonl"
DEFAULT_0701 = (ROOT.parent / "07_generate_tgt_image/outputs/01_generate_questions/"
                "imgedit/imgedit/action/hc_labeled.jsonl")


def get_instruction(record):
    return record.get("forward_info", {}).get("summary", {}).get("instruction")


def read_0604(path):
    instructions = {}
    duplicates = set()
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            uid = record.get("uid")
            if not uid:
                continue
            if uid in instructions:
                duplicates.add(uid)
            instruction = get_instruction(record)
            if instruction is not None:
                instructions[uid] = instruction
    return instructions, duplicates


def scan_0701(path, instructions):
    mismatches = []
    duplicates = set()
    seen = set()
    missing_0604 = 0
    missing_0701 = 0
    comparable = 0
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            uid = record.get("uid")
            if not uid:
                continue
            if uid in seen:
                duplicates.add(uid)
            seen.add(uid)
            instruction_04 = instructions.get(uid)
            instruction_07 = get_instruction(record)
            if instruction_04 is None:
                missing_0604 += 1
            elif instruction_07 is None:
                missing_0701 += 1
            else:
                comparable += 1
                if instruction_04 != instruction_07:
                    mismatches.append((uid, line_number, instruction_04, instruction_07))
    return mismatches, duplicates, missing_0604, missing_0701, comparable


def apply_removal(path, mismatch_uids):
    timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    backup = path.with_name(f"{path.name}.bak_before_instruction_mismatch_removal_{timestamp}")
    shutil.copy2(path, backup)

    removed = 0
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with path.open("rb") as source, open(fd, "wb", closefd=True) as target:
            for line in source:
                if line.strip():
                    record = json.loads(line)
                    if record.get("uid") in mismatch_uids:
                        removed += 1
                        continue
                target.write(line)
        Path(temporary_name).replace(path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise
    return removed, backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-04", type=Path, default=DEFAULT_0604)
    parser.add_argument("--stage-07-01", type=Path, default=DEFAULT_0701)
    parser.add_argument("--apply", action="store_true", help="Back up and remove mismatching 07/01 rows")
    args = parser.parse_args()
    if not args.stage_04.is_file():
        parser.error(f"06/04 file not found: {args.stage_04}")
    if not args.stage_07_01.is_file():
        parser.error(f"07/01 file not found: {args.stage_07_01}")

    instructions, duplicates_04 = read_0604(args.stage_04)
    mismatches, duplicates_07, missing_0604, missing_0701, comparable = scan_0701(
        args.stage_07_01, instructions)
    result = {
        "stage_04_uids_with_instruction": len(instructions),
        "comparable_07_records": comparable,
        "matching_records": comparable - len(mismatches),
        "missing_0604_instruction_skipped": missing_0604,
        "missing_0701_instruction_skipped": missing_0701,
        "mismatching_uids": len({row[0] for row in mismatches}),
        "mismatching_rows": len(mismatches),
        "duplicate_0604_uids": len(duplicates_04),
        "duplicate_0701_uids": len(duplicates_07),
        "mode": "apply" if args.apply else "dry-run",
        "sample_mismatches": [
            {"uid": uid, "stage_04_instruction": instruction_04,
             "stage_07_instruction": instruction_07}
            for uid, _, instruction_04, instruction_07 in mismatches[:10]
        ],
    }
    if args.apply:
        if duplicates_04 or duplicates_07:
            parser.error("duplicate UIDs found; refusing to modify the 07/01 file")
        if mismatches:
            removed, backup = apply_removal(args.stage_07_01, {row[0] for row in mismatches})
            result["removed_rows"] = removed
            result["backup_file"] = str(backup)
        else:
            result["removed_rows"] = 0
            result["file_modified"] = False
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
