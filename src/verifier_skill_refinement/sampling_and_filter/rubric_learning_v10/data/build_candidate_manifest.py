"""Build annotation manifests from pico instruction files and explicit image roots."""
import argparse
import json
import sys
from pathlib import Path

from data.candidate_group_validator import validate_candidate_group
from data.pico import prepare_pico_sample, read_pico_records


def build_groups(instruction_jsons: list[Path], src_root: Path, tgt_root: Path,
                 split: str = "test") -> tuple[list[dict], dict]:
    groups = []
    stats = {"records": 0, "no_candidates": 0, "no_instruction": 0, "missing_src": 0, "emitted": 0}
    for path in instruction_jsons:
        for record in read_pico_records(path):
            stats["records"] += 1
            candidates = (record.get("target_image_info") or {}).get("candidates")
            if not isinstance(candidates, list) or len(candidates) < 2:
                stats["no_candidates"] += 1
                continue

            # Annotation retains the earlier-instruction fallback; judging
            # still requires forward_info.summary.instruction.
            instruction = ((record.get("forward_info") or {}).get("summary") or {}).get("instruction")
            if not isinstance(instruction, str) or not instruction.strip():
                instructions = record.get("instructions")
                instruction = instructions[0] if isinstance(instructions, list) and instructions else None
            if not isinstance(instruction, str) or not instruction.strip():
                stats["no_instruction"] += 1
                continue

            real_ref = record.get("real_image_ref")
            if not isinstance(real_ref, str) or not real_ref or not (src_root / real_ref).exists():
                stats["missing_src"] += 1
                continue
            record = {**record, "source_subset": record.get("source_subset", f"pico/{path.parent.name}")}
            sample = prepare_pico_sample(record, instruction, src_root, tgt_root)
            groups.append({
                "group_id": sample["uid"], "split": split,
                "source_uid": real_ref, "src_path": sample["src_path"],
                "instruction": sample["instruction"], "op": sample.get("hc_pre_operation_type") or "",
                "record_uid": sample["uid"], "source_subset": sample["source_subset"], "real_image_ref": real_ref,
                "candidates": [
                    {"candidate_id": str(candidate["image_id"]), "tgt_path": target}
                    for candidate, target in zip(candidates, sample["tgt_paths"])
                ],
            })
            stats["emitted"] += 1
    return groups, stats


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instruction-json", type=Path, nargs="+", required=True)
    parser.add_argument("--src-root", type=Path, required=True)
    parser.add_argument("--tgt-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", default="test", choices=("train", "test"))
    args = parser.parse_args(argv)

    groups, stats = build_groups(
        [path.expanduser() for path in args.instruction_json],
        args.src_root.expanduser().resolve(), args.tgt_root.expanduser().resolve(), args.split,
    )
    errors = [error for group in groups for error in validate_candidate_group(
        group, expected_split=args.split, check_paths=True,
    )]
    if errors:
        print("Invalid groups:\n" + "\n".join(errors), file=sys.stderr)
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for group in groups:
            handle.write(json.dumps(group, ensure_ascii=False) + "\n")
    print(json.dumps({**stats, "candidate_images": sum(len(g["candidates"]) for g in groups),
                      "unique_sources": len({g["source_uid"] for g in groups}),
                      "output": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
