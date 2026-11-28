#!/usr/bin/env python3
"""List exact real_image_ref filename matches between GIE and OmniEdit Original."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path, PurePosixPath
import sys


SUBSETS = ("original", "rewrite", "complex")
QUALITY_KEYS = ("is_portrait", "aesthetic_score", "aesthetic_note")
FIELDS = (
    "filename",
    "target_subset",
    "target_uid",
    "target_real_image_ref",
    "target_local_path",
    "target_side_folder",
    "target_file_exists",
    "gie_subset",
    "gie_uid",
    "gie_real_image_ref",
    "gie_local_path",
    "gie_side_folder",
    "gie_file_exists",
    "resolved_path_exact_match",
    "gie_judgment_complete",
    "gie_is_portrait",
    "gie_aesthetic_score",
    "gie_aesthetic_note",
)


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc


def filename(ref):
    if not isinstance(ref, str) or not ref.strip():
        return None
    return PurePosixPath(ref.replace("\\", "/")).name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-root", type=Path,
        default=Path(__file__).resolve().parents[5],
    )
    parser.add_argument(
        "--output", type=Path,
        help="CSV destination (default: outputs/manual/omniedit_original_ref_basename_matches.csv)",
    )
    args = parser.parse_args()

    project = args.project_root.resolve()
    module = project / "src/dataset_collection/C_image_processing/06_match_src_image_instruction"
    sys.path.insert(0, str(module.parent))
    from image_paths import resolve_image_path

    gie_root = module / "outputs/02_judge_image_quality/gpt-image-edit-1.5m/omniedit"
    target_root = project / "src/dataset_collection/C_image_processing/05_filter_src_image/outputs/02_aesthetic_scoring/omniedit_original"
    image_root = project / "data/source_image_download/omniedit_original_download"
    output = args.output or module / "outputs/manual/omniedit_original_ref_basename_matches.csv"

    gie_by_filename = defaultdict(list)
    gie_records = 0
    for subset in SUBSETS:
        path = gie_root / subset / "hc_labeled.jsonl"
        for row in read_jsonl(path):
            gie_records += 1
            ref = row.get("real_image_ref")
            name = filename(ref)
            if name:
                quality = row.get("real_image_ref_portrait_info")
                complete = isinstance(quality, dict) and all(key in quality for key in QUALITY_KEYS)
                resolved = resolve_image_path(image_root, ref)
                gie_by_filename[name].append((subset, row, ref, resolved, quality or {}, complete))

    output.parent.mkdir(parents=True, exist_ok=True)
    target_records = matches = judged_pairs = target_unique_names = 0
    target_name_set = set()
    matched_names = set()
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for subset in SUBSETS:
            path = target_root / subset / "hc_labeled.jsonl"
            for row in read_jsonl(path):
                target_records += 1
                target_ref = row.get("real_image_ref")
                name = filename(target_ref)
                if not name:
                    continue
                target_name_set.add(name)
                candidates = gie_by_filename.get(name, ())
                if not candidates:
                    continue
                matched_names.add(name)
                target_local = resolve_image_path(image_root, target_ref)
                for gie_subset, gie_row, gie_ref, gie_local, quality, complete in candidates:
                    writer.writerow({
                        "filename": name,
                        "target_subset": subset,
                        "target_uid": row.get("uid", ""),
                        "target_real_image_ref": target_ref,
                        "target_local_path": str(target_local),
                        "target_side_folder": next((p for p in ("source_images", "target_images") if p in target_local.parts), ""),
                        "target_file_exists": target_local.is_file(),
                        "gie_subset": gie_subset,
                        "gie_uid": gie_row.get("uid", ""),
                        "gie_real_image_ref": gie_ref,
                        "gie_local_path": str(gie_local),
                        "gie_side_folder": next((p for p in ("source_images", "target_images") if p in gie_local.parts), ""),
                        "gie_file_exists": gie_local.is_file(),
                        "resolved_path_exact_match": target_local == gie_local,
                        "gie_judgment_complete": complete,
                        "gie_is_portrait": quality.get("is_portrait", ""),
                        "gie_aesthetic_score": quality.get("aesthetic_score", ""),
                        "gie_aesthetic_note": quality.get("aesthetic_note", ""),
                    })
                    matches += 1
                    judged_pairs += int(complete)

    target_unique_names = len(target_name_set)
    print(json.dumps({
        "target_records": target_records,
        "target_unique_filenames": target_unique_names,
        "gie_02_records": gie_records,
        "gie_unique_filenames": len(gie_by_filename),
        "exact_filename_overlap": len(matched_names),
        "target_gie_record_pairs": matches,
        "pairs_with_complete_gie_judgment": judged_pairs,
        "pairs_without_complete_gie_judgment": matches - judged_pairs,
        "csv": str(output),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
