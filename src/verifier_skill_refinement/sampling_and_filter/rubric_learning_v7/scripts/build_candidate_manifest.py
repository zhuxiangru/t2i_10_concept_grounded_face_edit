"""Build v7 candidate-group manifests from the 07 step's hc_labeled.jsonl.

Reads the authoritative upstream output of
``07_generate_tgt_image/src/01_collect_and_generate_candidates.py`` and emits
one group per record that actually has generated candidates.

Field mapping (verified against the data on disk, not the docs):
    uid                                  -> group_id, source_uid
    real_image_ref                       -> src_path (joined onto SOURCE_ROOT)
    forward_info.summary.instruction     -> instruction
    target_image_info.candidates[]       -> candidates[]
        .image_id                        -> candidate_id   (e.g. "gen1")
        .image_path                      -> tgt_path       (already absolute)

Records without ``target_image_info.candidates`` are skipped: as of the last
count only 29 of 79,124 records have been through candidate generation.

Preference labels (``preference_rank`` / ``is_winner``) are intentionally NOT
written.  There are no human preference labels yet, and inventing them would
make the eventual top-1 metric meaningless.  Add them with
``--labels-manifest`` once the 29 groups have been annotated.

Usage:
    python -m rubric_learning_v7.scripts.build_candidate_manifest \
        --output rubric_learning_v7/data/candidate_groups_all.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rubric_learning_v7.validators.candidate_group_validator import validate_candidate_group

REPO = Path("/home/featurize/work/t2i_10_concept_grounded_face_edit")

HC_LABELED_ROOT = (
    REPO
    / "src/dataset_collection/C_image_processing/07_generate_tgt_image"
    / "outputs/01_collect_and_generate_candidates/pico-banana-400k/pico"
)
SUBSETS = ("sft", "preference", "multi-turn")

SOURCE_ROOT = REPO / "data/source_image_download/pico_download/outputs/source_images"


def _instruction(record: dict) -> str | None:
    """Prefer the forward-validated instruction, fall back to instructions[0].

    ``forward_info.summary.instruction`` is the wording that passed the 07
    forward check, which is what the generator was actually given.
    """
    summary = ((record.get("forward_info") or {}).get("summary") or {})
    instruction = summary.get("instruction")
    if isinstance(instruction, str) and instruction.strip():
        return instruction

    instructions = record.get("instructions")
    if isinstance(instructions, list) and instructions:
        first = instructions[0]
        if isinstance(first, str) and first.strip():
            return first
    return None


def build_groups(split: str) -> tuple[list[dict], dict]:
    groups: list[dict] = []
    stats = {"records": 0, "no_candidates": 0, "no_instruction": 0, "missing_src": 0, "emitted": 0}

    for subset in SUBSETS:
        path = HC_LABELED_ROOT / subset / "hc_labeled.jsonl"
        with open(path) as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                stats["records"] += 1

                candidates = (record.get("target_image_info") or {}).get("candidates")
                if not isinstance(candidates, list) or len(candidates) < 2:
                    stats["no_candidates"] += 1
                    continue

                instruction = _instruction(record)
                if instruction is None:
                    stats["no_instruction"] += 1
                    continue

                real_ref = record.get("real_image_ref")
                if not isinstance(real_ref, str) or not real_ref:
                    stats["missing_src"] += 1
                    continue
                src_path = SOURCE_ROOT / real_ref
                if not src_path.exists():
                    stats["missing_src"] += 1
                    continue

                groups.append({
                    "group_id": record["uid"],
                    "split": split,
                    # Source IDENTITY, not record identity.  `uid` is unique per
                    # record, so using it here would make the leakage check in
                    # validate_manifests a no-op and let the same photo land in
                    # both train and test: the 29 groups cover only 16 distinct
                    # images, and one image backs up to 3 groups.
                    "source_uid": real_ref,
                    "src_path": str(src_path),
                    "instruction": instruction,
                    # `op` only feeds stylize_detect.stylized_by_op, which does
                    # op.startswith("stylize_") and would crash on None.  The
                    # top-level `edit_type` is an empty dict in this data, so
                    # hc_pre_operation_type is the only populated source -- and
                    # it is absent on 17 of the 29 groups, hence the "" default.
                    "op": record.get("hc_pre_operation_type") or "",
                    "record_uid": record["uid"],
                    "source_subset": record.get("source_subset", f"pico/{subset}"),
                    "real_image_ref": real_ref,
                    "candidates": [
                        {
                            "candidate_id": str(c["image_id"]),
                            "tgt_path": str(c["image_path"]),
                        }
                        for c in candidates
                    ],
                })
                stats["emitted"] += 1

    return groups, stats


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--split",
        default="test",
        choices=("train", "test"),
        help="split label written into every group; with only 29 groups and ~20 "
             "unique source images a train/test split is not yet meaningful, so "
             "everything defaults to a single 'test' evaluation set",
    )
    parser.add_argument("--check-paths", action="store_true", default=True)
    args = parser.parse_args(argv)

    groups, stats = build_groups(args.split)

    errors: list[str] = []
    for group in groups:
        errors.extend(validate_candidate_group(
            group,
            expected_split=args.split,
            require_labels=False,
            check_paths=args.check_paths,
        ))
    if errors:
        print("Invalid groups:\n" + "\n".join(errors), file=sys.stderr)
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w") as handle:
        for group in groups:
            handle.write(json.dumps(group, ensure_ascii=False) + "\n")

    n_cands = sum(len(g["candidates"]) for g in groups)
    uniq_src = len({g["real_image_ref"] for g in groups})
    print(f"scanned records:      {stats['records']}")
    print(f"  no candidates:      {stats['no_candidates']}")
    print(f"  no instruction:     {stats['no_instruction']}")
    print(f"  missing source:     {stats['missing_src']}")
    print(f"groups written:       {stats['emitted']} -> {args.output}")
    print(f"candidate images:     {n_cands}")
    print(f"unique source images: {uniq_src}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())