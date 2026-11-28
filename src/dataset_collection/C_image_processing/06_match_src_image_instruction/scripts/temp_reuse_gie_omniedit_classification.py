#!/usr/bin/env python3
"""Audit or seed reusable omniedit_original 01 results from GIE/OmniEdit.

Matching is deliberately strict: UID must be unique on both sides and the
instructions value must compare exactly. Only classify_info is copied.
"""
import argparse
import json
from collections import Counter
from pathlib import Path


SUBSETS = ("original", "rewrite", "complex")
COMPLETE_KEYS = ("in_taxonomy", "categories", "reason")


def read_jsonl(path):
    rows = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
    return rows


def uid_counts(rows):
    return Counter(row.get("uid") for row in rows if row.get("uid") is not None)


def has_complete_classification(row):
    info = row.get("classify_info")
    return isinstance(info, dict) and all(key in info for key in COMPLETE_KEYS)


def passes_01_thresholds(row):
    info = row.get("real_image_ref_info") or {}
    size = info.get("size") or {}
    return (
        bool((row.get("label") or {}).get("is_human_centric"))
        and size.get("short_side", 0) >= 512
        and info.get("aesthetic_clipscore", 0) >= 5
    )


def audit_and_seed(source_rows, target_rows):
    source_counts = uid_counts(source_rows)
    target_counts = uid_counts(target_rows)
    source_by_uid = {
        row["uid"]: row for row in source_rows
        if row.get("uid") is not None and source_counts[row["uid"]] == 1
    }

    seeded_rows = []
    matched = instruction_mismatch = missing = ambiguous = incomplete = 0
    eligible = eligible_without_classification = threshold_filtered = 0
    for row in target_rows:
        target_is_eligible = passes_01_thresholds(row)
        eligible += target_is_eligible
        uid = row.get("uid")
        if uid is None or target_counts[uid] != 1:
            ambiguous += 1
            eligible_without_classification += target_is_eligible
            continue
        source = source_by_uid.get(uid)
        if source is None:
            if source_counts.get(uid, 0) > 1:
                ambiguous += 1
            else:
                missing += 1
            eligible_without_classification += target_is_eligible
            continue
        if row.get("instructions") != source.get("instructions"):
            instruction_mismatch += 1
            eligible_without_classification += target_is_eligible
            continue
        if not target_is_eligible:
            threshold_filtered += 1
            continue
        if not has_complete_classification(source):
            incomplete += 1
            eligible_without_classification += target_is_eligible
            continue
        seeded = dict(row)
        seeded["classify_info"] = source["classify_info"]
        seeded_rows.append(seeded)
        matched += 1

    stats = {
        "target_records": len(target_rows),
        "target_records_passing_01_thresholds": eligible,
        "gie_01_records": len(source_rows),
        "reusable_exact_matches": matched,
        "matched_records_filtered_by_target_01_thresholds": threshold_filtered,
        "eligible_records_without_reusable_classification": eligible_without_classification,
        "uid_missing_from_gie_01": missing,
        "instruction_mismatch": instruction_mismatch,
        "gie_classify_info_incomplete": incomplete,
        "ambiguous_or_missing_uid": ambiguous,
        "target_duplicate_uids": sum(n > 1 for n in target_counts.values()),
        "gie_duplicate_uids": sum(n > 1 for n in source_counts.values()),
    }
    return stats, seeded_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-seed", action="store_true",
        help="write only exact, complete reusable matches to the target 01 files",
    )
    parser.add_argument(
        "--replace-seed", action="store_true",
        help="replace existing target 01 files (requires --write-seed)",
    )
    parser.add_argument(
        "--project-root", type=Path,
        default=Path(__file__).resolve().parents[5],
    )
    args = parser.parse_args()
    if args.replace_seed and not args.write_seed:
        parser.error("--replace-seed requires --write-seed")

    project = args.project_root.resolve()
    module = project / "src/dataset_collection/C_image_processing/06_match_src_image_instruction"
    source_root = module / "outputs/01_classify_instruction_in_taxonomy/gpt-image-edit-1.5m/omniedit"
    target_input_root = project / "src/dataset_collection/C_image_processing/05_filter_src_image/outputs/02_aesthetic_scoring/omniedit_original"
    target_output_root = module / "outputs/01_classify_instruction_in_taxonomy/omniedit_original"

    reports = {}
    seeds = {}
    for subset in SUBSETS:
        source_path = source_root / subset / "hc_labeled.jsonl"
        target_path = target_input_root / subset / "hc_labeled.jsonl"
        if not source_path.is_file() or not target_path.is_file():
            raise FileNotFoundError(f"Missing input for {subset}: {source_path} or {target_path}")
        stats, seeded_rows = audit_and_seed(read_jsonl(source_path), read_jsonl(target_path))
        reports[subset] = stats
        seeds[subset] = seeded_rows

    print(json.dumps(reports, ensure_ascii=False, indent=2))
    if not args.write_seed:
        return

    destinations = [target_output_root / subset / "hc_labeled.jsonl" for subset in SUBSETS]
    existing = [str(path) for path in destinations if path.exists()]
    if existing and not args.replace_seed:
        raise FileExistsError("Refusing to overwrite existing 01 output: " + ", ".join(existing))
    for subset, destination in zip(SUBSETS, destinations):
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w" if args.replace_seed else "x", encoding="utf-8") as stream:
            for row in seeds[subset]:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"Wrote {destination} ({len(seeds[subset])} rows)")


if __name__ == "__main__":
    main()
