#!/usr/bin/env python3
"""Restore complete old-GIE image judgments for matching OmniEdit SRC refs."""
import argparse
import json
from collections import defaultdict
from pathlib import Path, PurePosixPath


SUBSETS = ("original", "rewrite", "complex")
QUALITY_KEYS = ("is_portrait", "aesthetic_score", "aesthetic_note")


def rows(path):
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc


def complete_quality(row):
    value = row.get("real_image_ref_portrait_info")
    return isinstance(value, dict) and all(key in value for key in QUALITY_KEYS)


def image_id(ref):
    if not isinstance(ref, str) or not ref.strip():
        return None
    return PurePosixPath(ref.replace("\\", "/")).stem


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the three 02 output files")
    parser.add_argument(
        "--merge-existing", action="store_true",
        help="preserve prior recovered image judgments while adding newer 01 rows",
    )
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[5])
    args = parser.parse_args()
    if args.merge_existing and not args.write:
        parser.error("--merge-existing requires --write")

    project = args.project_root.resolve()
    module = project / "src/dataset_collection/C_image_processing/06_match_src_image_instruction"
    gie_root = module / "outputs/02_judge_image_quality/gpt-image-edit-1.5m/omniedit"
    target_01_root = module / "outputs/01_classify_instruction_in_taxonomy/omniedit_original"
    target_02_root = module / "outputs/02_judge_image_quality/omniedit_original"
    image_root = project / "data/source_image_download/omniedit_original_download"

    # Old GIE real_image_ref is an alias for the same SRC image identified by src_image_ref.
    judgments = defaultdict(dict)
    counts = defaultdict(int)
    for subset in SUBSETS:
        for row in rows(gie_root / subset / "hc_labeled.jsonl"):
            counts["gie_records"] += 1
            ref_id = image_id(row.get("real_image_ref"))
            src_id = image_id(row.get("src_image_ref"))
            if ref_id is None or src_id is None or ref_id != src_id:
                counts["gie_ref_src_id_mismatch"] += 1
                continue
            if not complete_quality(row):
                continue
            quality = row["real_image_ref_portrait_info"]
            key = json.dumps(quality, ensure_ascii=False, sort_keys=True)
            judgments[src_id][key] = quality
            counts["gie_complete_judgment_rows"] += 1

    conflicted_ids = {image_id for image_id, values in judgments.items() if len(values) > 1}
    judgments = {
        image_id: next(iter(values.values()))
        for image_id, values in judgments.items()
        if len(values) == 1
    }
    counts["gie_src_ids_with_complete_result"] = len(judgments)
    counts["gie_src_ids_with_conflicting_results"] = len(conflicted_ids)

    destinations = [target_02_root / subset / "hc_labeled.jsonl" for subset in SUBSETS]
    existing = [str(path) for path in destinations if path.exists()]
    if args.write and existing and not args.merge_existing:
        raise FileExistsError("Refusing to overwrite existing 02 output: " + ", ".join(existing))
    if args.merge_existing and len(existing) != len(destinations):
        raise FileNotFoundError("Expected all three existing 02 outputs before merging")

    existing_by_subset = {}
    if args.merge_existing:
        for subset, destination in zip(SUBSETS, destinations):
            rows_by_uid = {}
            for old_row in rows(destination):
                uid = old_row.get("uid")
                if uid in rows_by_uid:
                    raise ValueError(f"Duplicate UID in existing {destination}: {uid}")
                rows_by_uid[uid] = old_row
            existing_by_subset[subset] = rows_by_uid

    output_rows = {}
    matched_ids = set()
    for subset in SUBSETS:
        subset_rows = []
        for row in rows(target_01_root / subset / "hc_labeled.jsonl"):
            counts["target_01_rows"] += 1
            ref = row.get("real_image_ref", "")
            parts = PurePosixPath(ref).parts if isinstance(ref, str) else ()
            # TGT references are deliberately excluded even when their basename matches GIE.
            is_src = len(parts) >= 3 and parts[:2] == ("outputs", "source_images")
            updated = dict(row)
            old = existing_by_subset.get(subset, {}).get(row.get("uid"))
            if old is not None and complete_quality(old):
                old_parts = PurePosixPath(old.get("real_image_ref", "")).parts
                if old_parts[:2] != ("outputs", "source_images"):
                    raise ValueError(f"Existing non-SRC judgment found for {row.get('uid')}")
                if old.get("real_image_ref") == ref:
                    updated["real_image_ref_portrait_info"] = old["real_image_ref_portrait_info"]
                    counts["existing_src_results_preserved"] += 1
            if is_src:
                counts["target_src_rows"] += 1
                src_id = image_id(ref)
                quality = judgments.get(src_id) if src_id not in conflicted_ids else None
                if quality is not None and not complete_quality(updated):
                    source_path = image_root / ref
                    if not source_path.is_file():
                        raise FileNotFoundError(f"Missing target SRC image: {source_path}")
                    current = updated.get("real_image_ref_portrait_info")
                    if current is not None and current != quality:
                        raise ValueError(f"Existing quality result conflicts for {row.get('uid')}")
                    updated["real_image_ref_portrait_info"] = quality
                    subset_rows.append(updated)
                    matched_ids.add(src_id)
                    counts["target_rows_recovered"] += 1
                    continue
                if complete_quality(updated):
                    subset_rows.append(updated)
                    continue
                counts["target_src_rows_without_reusable_result"] += 1
            elif len(parts) >= 3 and parts[:2] == ("outputs", "target_images"):
                counts["target_tgt_rows_excluded"] += 1
            subset_rows.append(updated)
        output_rows[subset] = subset_rows

    counts["unique_src_images_recovered"] = len(matched_ids)
    report = {key: counts[key] for key in sorted(counts)}
    report["subsets"] = {subset: len(output_rows[subset]) for subset in SUBSETS}
    report["output_root"] = str(target_02_root)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if not args.write:
        return

    temp_paths = []
    for subset, destination in zip(SUBSETS, destinations):
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        if temporary.exists():
            raise FileExistsError(f"Refusing to overwrite temporary output: {temporary}")
        with temporary.open("x", encoding="utf-8") as stream:
            for row in output_rows[subset]:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        temp_paths.append((temporary, destination))
    for temporary, destination in temp_paths:
        temporary.replace(destination)
        print(f"Wrote {destination}")


if __name__ == "__main__":
    main()
