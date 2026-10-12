"""Read generated pico samples from upstream instruction JSON/JSONL files."""
import json
from pathlib import Path


def read_pico_records(instruction_json: Path):
    with instruction_json.open(encoding="utf-8") as handle:
        if instruction_json.suffix == ".jsonl":
            yield from (json.loads(line) for line in handle if line.strip())
        else:
            data = json.load(handle)
            yield from data if isinstance(data, list) else [data]


def prepare_pico_sample(record: dict, instruction: str, src_root: Path, tgt_root: Path) -> dict:
    subset = Path(record["source_subset"]).name
    tgt_paths = []
    for candidate in record["target_image_info"]["candidates"]:
        parts = Path(candidate["image_path"]).parts
        relative_path = Path(*parts[parts.index(subset):])
        tgt_paths.append(str(tgt_root / relative_path))
    return {**record, "instruction": instruction,
            "src_path": str(src_root / record["real_image_ref"]), "tgt_paths": tgt_paths}


def load_pico_samples(instruction_json: Path, src_root: Path, tgt_root: Path) -> list[dict]:
    return [
        prepare_pico_sample(record, record["forward_info"]["summary"]["instruction"], src_root, tgt_root)
        for record in read_pico_records(instruction_json)
        if "target_image_info" in record and record["target_image_info"]["candidates"]
    ]
