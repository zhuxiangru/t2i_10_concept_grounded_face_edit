#!/usr/bin/env python3
"""Read-only comparison of 06/04 and 07/01 instructions, matched by dataset path and UID."""
import argparse
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_0604 = ROOT / "outputs/04_judge_and_fix_forward"
DEFAULT_0701 = ROOT.parent / "07_generate_tgt_image/outputs/01_generate_questions"
DEFAULT_REPORT = ROOT / "manual/compare_0604_vs_0701_instructions"


def read_jsonl(path):
    records = {}
    duplicates = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            uid = row.get("uid")
            if not uid:
                continue
            if uid in records:
                duplicates.append({"uid": uid, "line": line_number})
            records[uid] = row
    return records, duplicates


def get_instruction(record, field):
    if field == "forward":
        return record.get("forward_info", {}).get("summary", {}).get("instruction")
    return record.get("question_generation_info", {}).get("instruction")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-04", type=Path, default=DEFAULT_0604)
    parser.add_argument("--stage-07-01", type=Path, default=DEFAULT_0701)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    if not args.stage_04.is_dir():
        parser.error(f"06/04 directory not found: {args.stage_04}")
    if not args.stage_07_01.is_dir():
        parser.error(f"07/01 directory not found: {args.stage_07_01}")

    mismatches = []
    issues = []
    summary = Counter()
    for path_04 in sorted(args.stage_04.rglob("hc_labeled.jsonl")):
        relative = path_04.relative_to(args.stage_04)
        path_07 = args.stage_07_01 / relative
        summary["stage_04_files"] += 1
        if not path_07.is_file():
            summary["missing_stage_07_files"] += 1
            issues.append({"type": "missing_stage_07_file", "relative_file": str(relative)})
            continue

        rows_04, duplicate_04 = read_jsonl(path_04)
        rows_07, duplicate_07 = read_jsonl(path_07)
        summary["stage_04_records"] += len(rows_04)
        summary["stage_07_records"] += len(rows_07)
        for item in duplicate_04:
            issues.append({"type": "duplicate_uid", "stage": "06/04", "relative_file": str(relative), **item})
        for item in duplicate_07:
            issues.append({"type": "duplicate_uid", "stage": "07/01", "relative_file": str(relative), **item})

        for uid in sorted(rows_04.keys() | rows_07.keys()):
            a = rows_04.get(uid)
            b = rows_07.get(uid)
            if a is None:
                summary["only_stage_07_uids"] += 1
                issues.append({"type": "only_in_stage_07", "relative_file": str(relative), "uid": uid})
                continue
            if b is None:
                summary["only_stage_04_uids"] += 1
                issues.append({"type": "only_in_stage_04", "relative_file": str(relative), "uid": uid})
                continue

            instruction_04 = get_instruction(a, "forward")
            instruction_07 = get_instruction(b, "forward")
            if instruction_04 is None or instruction_07 is None:
                key = ("missing_stage_04_instruction" if instruction_04 is None
                       else "missing_stage_07_instruction")
                summary[key] += 1
                issues.append({"type": key, "relative_file": str(relative), "uid": uid})
            elif instruction_04 != instruction_07:
                summary["instruction_mismatches"] += 1
                mismatches.append({"relative_file": str(relative), "uid": uid,
                                   "stage_04_instruction": instruction_04,
                                   "stage_07_instruction": instruction_07})
            else:
                summary["matching_instructions"] += 1

            question_instruction = get_instruction(b, "question")
            if question_instruction is not None and question_instruction != instruction_07:
                summary["stage_07_question_instruction_mismatches"] += 1
                issues.append({"type": "stage_07_question_instruction_mismatch",
                               "relative_file": str(relative), "uid": uid,
                               "stage_07_forward_instruction": instruction_07,
                               "stage_07_question_instruction": question_instruction})

    summary["instruction_mismatches"] = len(mismatches)
    summary["comparison_issues"] = len(issues)
    summary_path = args.report_dir / "summary.json"
    mismatches_path = args.report_dir / "instruction_mismatches.jsonl"
    issues_path = args.report_dir / "comparison_issues.jsonl"
    args.report_dir.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(dict(summary), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    mismatches_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in mismatches), encoding="utf-8")
    issues_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in issues), encoding="utf-8")
    print(json.dumps({"summary": dict(summary), "summary_file": str(summary_path),
                      "mismatches_file": str(mismatches_path),
                      "issues_file": str(issues_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
