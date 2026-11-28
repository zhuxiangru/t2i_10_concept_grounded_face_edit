#!/usr/bin/env python3
"""Select the reverse-direction cases whose real image is the published TGT.

The official OmniEdit ``swap`` task contains both object replacement and
background/scene changes, so both are intentionally kept together.  The
downstream metadata does not distinguish those two task types reliably.
"""
import argparse
import json
from pathlib import Path


def is_reverse_target(dataset, subset, record):
    ref = str(record.get("real_image_ref") or "")
    if dataset == "imgedit" and subset == "add":
        return "target_images/" in ref
    if dataset == "omniedit_original":
        # In the current OmniEdit C05 inputs, every target-side real image is
        # one of the selected reverse-direction task families. Removal/style
        # records use source_images instead.
        return "target_images/omniedit_original/" in ref
    return False


def filter_file(input_path, output_path, dataset, subset):
    total = selected = target = source = 0
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with input_path.open(encoding="utf-8") as source_file, output_path.open(
        "w", encoding="utf-8"
    ) as selected_file:
        for line in source_file:
            if not line.strip():
                continue
            record = json.loads(line)
            total += 1
            ref = str(record.get("real_image_ref") or "")
            if "target_images/" in ref:
                target += 1
            if "source_images/" in ref:
                source += 1
            if is_reverse_target(dataset, subset, record):
                selected_file.write(json.dumps(record, ensure_ascii=False) + "\n")
                selected += 1
    return {"total": total, "target_ref": target, "source_ref": source, "selected": selected}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, default=Path("outputs/manual/reverse_target_inputs"))
    args = parser.parse_args()
    jobs = [
        (
            "omniedit_original",
            "original",
            Path("outputs/03_classify_image_in_taxonomy/omniedit_original/original/hc_labeled.jsonl"),
        ),
        (
            "omniedit_original",
            "complex",
            Path("outputs/03_classify_image_in_taxonomy/omniedit_original/complex/hc_labeled.jsonl"),
        ),
        (
            "omniedit_original",
            "rewrite",
            Path("outputs/03_classify_image_in_taxonomy/omniedit_original/rewrite/hc_labeled.jsonl"),
        ),
        (
            "imgedit",
            "add",
            Path("outputs/03_classify_image_in_taxonomy/imgedit/imgedit/add/hc_labeled.jsonl"),
        ),
    ]
    for dataset, subset, input_path in jobs:
        output_path = args.output_root / dataset / subset / "hc_labeled.jsonl"
        stats = filter_file(input_path, output_path, dataset, subset)
        print(json.dumps({"dataset": dataset, "subset": subset, **stats}, ensure_ascii=False))


if __name__ == "__main__":
    main()
