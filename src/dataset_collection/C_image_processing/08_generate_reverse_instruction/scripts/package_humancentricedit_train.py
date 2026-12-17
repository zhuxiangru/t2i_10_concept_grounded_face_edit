#!/usr/bin/env python3
"""Package reviewed 08/01 image pairs as a train-only HumanCentricEdit-style dataset."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image


HERE = Path(__file__).resolve().parents[1]
PIPELINE_ROOT = HERE.parent
OUTPUT = HERE / "outputs" / "train_dataset"
INPUT = PIPELINE_ROOT / "outputs" / "01_judge_and_fix_reverse"
SHARD_ROWS = 180
MIN_SHORT_SIDE = 512
MIN_CLIP = 5.5
MIN_PORTRAIT_AESTHETIC = 7

PAIR_TYPE = pa.struct([("bytes", pa.binary()), ("path", pa.string())])
CEP_TYPE = pa.struct([
    ("correctness", pa.bool_()),
    ("edit_visual_quality", pa.bool_()),
    ("preserve_quality", pa.bool_()),
])
QUESTION_TYPE = pa.struct([
    ("question_index", pa.int64()),
    ("question_subject", pa.string()),
    ("description", pa.string()),
    ("cep_usage", CEP_TYPE),
])
TAXONOMY_TYPE = pa.struct([
    ("category", pa.string()),
    ("subcategory", pa.string()),
])
RESOLUTION_TYPE = pa.struct([
    ("width", pa.int32()),
    ("height", pa.int32()),
    ("short_side", pa.int32()),
])

FEATURE_INFO = {
    "id": {"dtype": "string", "_type": "Value"},
    "source_image": {"_type": "Image"},
    "target_image": {"_type": "Image"},
    "instruction": {"dtype": "string", "_type": "Value"},
    "category": {"dtype": "string", "_type": "Value"},
    "task": {"dtype": "string", "_type": "Value"},
    "source": {"dtype": "string", "_type": "Value"},
    "question_infos": {"feature": {
        "question_index": {"dtype": "int64", "_type": "Value"},
        "question_subject": {"dtype": "string", "_type": "Value"},
        "description": {"dtype": "string", "_type": "Value"},
        "cep_usage": {
            "correctness": {"dtype": "bool", "_type": "Value"},
            "edit_visual_quality": {"dtype": "bool", "_type": "Value"},
            "preserve_quality": {"dtype": "bool", "_type": "Value"},
        },
    }, "_type": "List"},
    "natural_image_key": {"dtype": "string", "_type": "Value"},
    "source_dataset": {"dtype": "string", "_type": "Value"},
    "source_subset": {"dtype": "string", "_type": "Value"},
    "taxonomy_categories": {"feature": {
        "category": {"dtype": "string", "_type": "Value"},
        "subcategory": {"dtype": "string", "_type": "Value"},
    }, "_type": "List"},
    "natural_image_clipscore": {"dtype": "float64", "_type": "Value"},
    "natural_image_portrait_aesthetic_score": {"dtype": "float64", "_type": "Value"},
    "natural_image_resolution": {"width": {"dtype": "int32", "_type": "Value"},
                                  "height": {"dtype": "int32", "_type": "Value"},
                                  "short_side": {"dtype": "int32", "_type": "Value"}},
}
SCHEMA = pa.schema([
    ("id", pa.string()),
    ("source_image", PAIR_TYPE),
    ("target_image", PAIR_TYPE),
    ("instruction", pa.string()),
    ("category", pa.string()),
    ("task", pa.string()),
    ("source", pa.string()),
    ("question_infos", pa.list_(QUESTION_TYPE)),
    ("natural_image_key", pa.string()),
    ("source_dataset", pa.string()),
    ("source_subset", pa.string()),
    ("taxonomy_categories", pa.list_(TAXONOMY_TYPE)),
    ("natural_image_clipscore", pa.float64()),
    ("natural_image_portrait_aesthetic_score", pa.float64()),
    ("natural_image_resolution", RESOLUTION_TYPE),
], metadata={b"huggingface": json.dumps({"info": {"features": FEATURE_INFO}}, ensure_ascii=False).encode("utf-8")})


def jsonl_files() -> list[Path]:
    ignored = (".tmp_", ".pending_", ".lock", ".candidate_checkpoint")
    return sorted(p for p in INPUT.rglob("hc_labeled.jsonl")
                  if not any(token in p.name for token in ignored))


def source_location(path: Path) -> tuple[str, str, str]:
    rel = path.relative_to(INPUT)
    parts = rel.parts
    source_dataset = parts[0]
    source_subset = "/".join(parts[1:-1])
    return source_dataset, source_subset, rel.as_posix()


def summary_info(record: dict[str, Any], field: str) -> dict[str, Any]:
    value = record.get(field)
    if not isinstance(value, dict):
        return {}
    summary = value.get("summary")
    return summary if isinstance(summary, dict) else {}


def best_target_path(record: dict[str, Any]) -> str | None:
    selected = record.get("select_edited_image_info")
    candidates = record.get("target_image_info")
    qualified = selected.get("best_qualified") if isinstance(selected, dict) else None
    candidates = candidates.get("candidates") if isinstance(candidates, dict) else None
    if not isinstance(qualified, list) or not qualified or type(qualified[0]) is not int:
        return None
    if not isinstance(candidates, list) or qualified[0] >= len(candidates):
        return None
    candidate = candidates[qualified[0]]
    path = candidate.get("image_path") if isinstance(candidate, dict) else None
    return path if isinstance(path, str) and path.strip() else None


def normalized_category(record: dict[str, Any]) -> str:
    edits = (record.get("label") or {}).get("edits")
    if not isinstance(edits, list):
        raise ValueError(f"Missing label.edits for uid={record.get('uid')}")
    mapping = {
        "face": "face", "hair": "face",
        "body": "body", "person": "body", "clothing": "body", "other_human": "body",
        "accessory": "accessory",
    }
    for edit in edits:
        part = edit.get("part") if isinstance(edit, dict) else None
        if part in mapping:
            return mapping[part]
    raise ValueError(f"No supported primary edit part for uid={record.get('uid')}: {edits!r}")


def taxonomy_categories(record: dict[str, Any]) -> list[dict[str, str]]:
    info = record.get("classify_info") or {}
    items = info.get("categories") if isinstance(info, dict) else None
    if not isinstance(items, list):
        raise ValueError(f"Missing classify_info.categories for uid={record.get('uid')}")
    output: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        category, subcategory = item.get("category"), item.get("subcategory")
        if not isinstance(category, str) or not isinstance(subcategory, str):
            raise ValueError(f"Invalid taxonomy pair for uid={record.get('uid')}: {item!r}")
        pair = (category, subcategory)
        if pair not in seen:
            output.append({"category": category, "subcategory": subcategory})
            seen.add(pair)
    return output


def question_infos(record: dict[str, Any]) -> list[dict[str, Any]]:
    qgen = record.get("question_generation_info") or {}
    values = qgen.get("question_infos") if isinstance(qgen, dict) else None
    if not isinstance(values, list) or not values:
        raise ValueError(f"Missing 07/04 question_infos for uid={record.get('uid')}")
    output = []
    for item in values:
        cep = item.get("cep_usage") or {}
        output.append({
            "question_index": int(item["question_index"]),
            "question_subject": str(item["question_subject"]),
            "description": str(item["description"]),
            "cep_usage": {
                "correctness": bool(cep.get("correctness", False)),
                "edit_visual_quality": bool(cep.get("edit_visual_quality", False)),
                "preserve_quality": bool(cep.get("preserve_quality", False)),
            },
        })
    return output


def task_descriptor(record: dict[str, Any], source_subset: str) -> str:
    edit_type = record.get("source_edit_type")
    return str(edit_type).strip() if isinstance(edit_type, str) and edit_type.strip() else source_subset


def image_value(path: str) -> dict[str, Any]:
    with open(path, "rb") as file:
        return {"bytes": file.read(), "path": None}


def review_result(record: dict[str, Any], field: str) -> dict[str, Any]:
    info = record.get(field) or {}
    summary = summary_info(record, field)
    judge = info.get("judge_info") if isinstance(info, dict) else None
    return {
        "summary_verdict": summary.get("forward_verdict" if field == "forward_info" else "reverse_verdict"),
        "judge_verdict": judge.get("verdict") if isinstance(judge, dict) else None,
    }


def main() -> None:
    files = jsonl_files()
    if not files:
        raise FileNotFoundError(f"No 08/01 JSONL inputs under {INPUT}")

    full_dir = OUTPUT / "full"
    data_dir = OUTPUT / "data"
    full_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    task_codes: dict[tuple[str, str, str], str] = {}
    task_map: dict[str, dict[str, str]] = {}
    source_uids: set[str] = set()
    final_ids: set[str] = set()
    prior_ids: set[str] = set()
    duplicate_signatures: set[str] = set()
    existing_manifest = data_dir / "output_manifest.jsonl"
    if existing_manifest.exists():
        with existing_manifest.open(encoding="utf-8") as existing:
            for line in existing:
                if line.strip():
                    item = json.loads(line)
                    prior_ids.add(item["id"])
                    final_ids.add(item["id"])
    existing_shards = list(full_dir.glob("train-*.parquet"))
    shard_numbers = []
    for path in existing_shards:
        digits = path.name.removeprefix("train-").split("-of-")[0].removesuffix(".parquet")
        if digits.isdigit():
            shard_numbers.append(int(digits))
    counts = {
        "input_records": 0, "threshold_pass": 0, "no_best_qualified": 0,
        "valid_pair_candidates": 0, "forward_pass": 0, "reverse_pass": 0,
        "reverse_fail": 0, "forward_records": 0, "reverse_records": 0,
    }
    payload_bytes = 0
    manifest_path = data_dir / "output_manifest.jsonl"
    writer = None
    shard_buffer: list[dict[str, Any]] = []
    shard_index = max(shard_numbers, default=-1) + 1
    shard_rows = 0
    total_rows = len(prior_ids)
    inventory = manifest_path.open("a", encoding="utf-8")

    def write_shard_row(row: dict[str, Any]) -> None:
        nonlocal writer, shard_index, shard_rows, total_rows, shard_buffer
        if writer is None:
            shard_path = full_dir / f"train-{shard_index:05d}.parquet"
            writer = pq.ParquetWriter(shard_path, SCHEMA, compression="snappy", use_dictionary=True)
            shard_rows = 0
        shard_buffer.append(row)
        shard_rows += 1
        total_rows += 1
        if shard_rows >= SHARD_ROWS:
            writer.write_table(pa.Table.from_pylist(shard_buffer, schema=SCHEMA), row_group_size=SHARD_ROWS)
            shard_buffer = []
            writer.close()
            writer = None
            shard_index += 1
            if shard_index % 10 == 0:
                print(f"written rows={total_rows:,} shards={shard_index}", flush=True)

    try:
        scanned_uids: set[str] = set()
        for input_path in files:
            source_dataset, source_subset, relative_input = source_location(input_path)
            with input_path.open(encoding="utf-8") as stream:
                for line_no, line in enumerate(stream, 1):
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    counts["input_records"] += 1
                    uid = record.get("uid")
                    if not isinstance(uid, str) or not uid:
                        continue
                    size_info = (record.get("real_image_ref_info") or {}).get("size") or {}
                    clip = (record.get("real_image_ref_info") or {}).get("aesthetic_clipscore")
                    portrait = record.get("real_image_ref_portrait_info") or {}
                    portrait_score = portrait.get("aesthetic_score")
                    short_side = size_info.get("short_side")
                    if not (isinstance(short_side, (int, float)) and short_side >= MIN_SHORT_SIDE
                            and isinstance(clip, (int, float)) and clip >= MIN_CLIP
                            and isinstance(portrait_score, (int, float))
                            and portrait_score >= MIN_PORTRAIT_AESTHETIC):
                        continue
                    counts["threshold_pass"] += 1

                    natural_path = (record.get("question_generation_info") or {}).get("src_path")
                    edited_path = best_target_path(record)
                    if not edited_path:
                        counts["no_best_qualified"] += 1
                        continue
                    if not isinstance(natural_path, str) or not os.path.isfile(natural_path) or not os.path.isfile(edited_path):
                        raise FileNotFoundError(f"A best_qualified image path is missing: uid={uid} natural={natural_path!r} edited={edited_path!r}")

                    forward = summary_info(record, "forward_info")
                    fwd_instruction = forward.get("instruction")
                    if forward.get("forward_verdict") != "pass" or not isinstance(fwd_instruction, str) or not fwd_instruction.strip():
                        continue
                    counts["forward_pass"] += 1
                    counts["valid_pair_candidates"] += 1
                    reverse = summary_info(record, "reverse_info")
                    reverse_instruction = reverse.get("instruction")
                    reverse_verdict = reverse.get("reverse_verdict")
                    if reverse_verdict == "pass" and isinstance(reverse_instruction, str) and reverse_instruction.strip():
                        counts["reverse_pass"] += 1
                    elif reverse_verdict == "fail":
                        counts["reverse_fail"] += 1
                    else:
                        raise ValueError(f"Unexpected/missing reverse review for eligible uid={uid}: {reverse_verdict!r}")

                    if uid in scanned_uids:
                        raise ValueError(f"Duplicate source uid in 08/01 inputs: {uid}")
                    scanned_uids.add(uid)
                    source_uids.add(uid)
                    category = normalized_category(record)
                    taxa = taxonomy_categories(record)
                    qinfos = question_infos(record)
                    source_image_info = record.get("real_image_ref_info") or {}
                    resolution = source_image_info.get("size") or {}
                    with Image.open(natural_path) as image:
                        actual_width, actual_height = image.size
                    actual_short = min(actual_width, actual_height)
                    if actual_short < MIN_SHORT_SIDE:
                        raise ValueError(f"Actual natural image short side below threshold: uid={uid}, size={actual_width}x{actual_height}")
                    resolution_value = {"width": actual_width, "height": actual_height, "short_side": actual_short}
                    if int(resolution.get("width", actual_width)) != actual_width or int(resolution.get("height", actual_height)) != actual_height:
                        raise ValueError(f"Stored/actual natural image dimensions differ: uid={uid}")

                    descriptor = task_descriptor(record, source_subset)
                    task_key = (source_dataset, source_subset, descriptor)
                    if task_key not in task_codes:
                        code = f"t{len(task_codes) + 1:02d}"
                        task_codes[task_key] = code
                        task_map[code] = {
                            "source_dataset": source_dataset,
                            "source_subset": source_subset,
                            "source_edit_type_or_fallback": descriptor,
                        }
                    task = task_codes[task_key]
                    source_name = str(record.get("source_name") or source_dataset)
                    natural_clip = float(clip)
                    natural_aesthetic = float(portrait_score)

                    directions = [("forward", fwd_instruction, natural_path, edited_path, "source_image", qinfos)]
                    if reverse_verdict == "pass":
                        directions.append(("reverse", reverse_instruction, edited_path, natural_path, "target_image", []))
                    for direction, instruction, src_path, tgt_path, natural_key, attached_qinfos in directions:
                        row_id = uid if direction == "forward" else f"{uid}::reverse"
                        if row_id in final_ids and row_id not in prior_ids:
                            raise ValueError(f"Duplicate final id: {row_id}")
                        is_already_written = row_id in prior_ids
                        final_ids.add(row_id)
                        signature = json.dumps([direction, src_path, tgt_path, instruction], ensure_ascii=False, separators=(",", ":"))
                        if signature in duplicate_signatures and not is_already_written:
                            raise ValueError(f"Duplicate final image/instruction record: {row_id}")
                        duplicate_signatures.add(signature)
                        src_bytes = os.path.getsize(src_path)
                        tgt_bytes = os.path.getsize(tgt_path)
                        payload_bytes += src_bytes + tgt_bytes
                        row = {
                            "id": row_id,
                            "source_image": image_value(src_path),
                            "target_image": image_value(tgt_path),
                            "instruction": instruction,
                            "category": category,
                            "task": task,
                            "source": source_name,
                            "question_infos": attached_qinfos,
                            "natural_image_key": natural_key,
                            "source_dataset": source_dataset,
                            "source_subset": source_subset,
                            "taxonomy_categories": taxa,
                            "natural_image_clipscore": natural_clip,
                            "natural_image_portrait_aesthetic_score": natural_aesthetic,
                            "natural_image_resolution": resolution_value,
                        }
                        counts[f"{direction}_records"] += 1
                        if is_already_written:
                            continue
                        write_shard_row(row)
                        manifest_row = {
                            "id": row_id,
                            "direction": direction,
                            "source_uid": uid,
                            "source_record_path": relative_input,
                            "source_record_line": line_no,
                            "source_dataset": source_dataset,
                            "source_subset": source_subset,
                            "src_image_path": natural_path,
                            "tgt_image_path": edited_path,
                            "real_image_path": natural_path,
                            "unreal_image_path": edited_path,
                            "source_image_path": src_path,
                            "target_image_path": tgt_path,
                            "filter_result": {
                                "natural_image_short_side": actual_short,
                                "min_short_side": MIN_SHORT_SIDE,
                                "natural_image_clipscore": natural_clip,
                                "min_clipscore": MIN_CLIP,
                                "natural_image_portrait_aesthetic_score": natural_aesthetic,
                                "min_portrait_aesthetic_score": MIN_PORTRAIT_AESTHETIC,
                                "passed": True,
                            },
                            "forward_review_result": review_result(record, "forward_info"),
                            "reverse_review_result": review_result(record, "reverse_info"),
                            "category": category,
                            "task": task,
                            "question_infos_attached": bool(attached_qinfos),
                            "natural_image_key": natural_key,
                        }
                        inventory.write(json.dumps(manifest_row, ensure_ascii=False) + "\n")
        if writer is not None:
            if shard_buffer:
                writer.write_table(pa.Table.from_pylist(shard_buffer, schema=SCHEMA), row_group_size=SHARD_ROWS)
                shard_buffer = []
            writer.close()
            writer = None
            shard_index += 1
    finally:
        if writer is not None:
            if shard_buffer:
                writer.write_table(pa.Table.from_pylist(shard_buffer, schema=SCHEMA), row_group_size=SHARD_ROWS)
                shard_buffer = []
            writer.close()
        inventory.flush()
        os.fsync(inventory.fileno())
        inventory.close()

    shard_paths = sorted(full_dir.glob("train-*.parquet"))
    shard_count = len(shard_paths)
    for index, path in enumerate(shard_paths):
        final_path = full_dir / f"train-{index:05d}-of-{shard_count:05d}.parquet"
        if path != final_path:
            path.rename(final_path)

    with (data_dir / "task_mapping.json").open("w", encoding="utf-8") as out:
        json.dump(task_map, out, ensure_ascii=False, indent=2)
        out.write("\n")

    parquet_rows = 0
    for path in sorted(full_dir.glob("train-*.parquet")):
        parquet_rows += pq.ParquetFile(path).metadata.num_rows
        if pq.ParquetFile(path).schema_arrow != SCHEMA:
            raise ValueError(f"Unexpected Parquet schema in {path}")
    if parquet_rows != total_rows:
        raise ValueError(f"Parquet row count mismatch: {parquet_rows} != {total_rows}")
    expected = {
        "threshold_pass": 33452,
        "no_best_qualified": 8785,
        "valid_pair_candidates": 24667,
        "reverse_pass": 24662,
        "reverse_fail": 5,
        "forward_records": 24667,
        "reverse_records": 24662,
        "input_records": 613662,
    }
    for key, value in expected.items():
        if counts[key] != value:
            raise ValueError(f"Input changed or count mismatch for {key}: expected {value}, got {counts[key]}")

    manifest = {
        "dataset": "HumanCentricEdit-Reverse-Train",
        "split": "train",
        "rows": total_rows,
        "source_samples": len(source_uids),
        "forward_records": counts["forward_records"],
        "reverse_records": counts["reverse_records"],
        "shards": shard_count,
        "shard_rows": SHARD_ROWS,
        "image_payload_bytes": payload_bytes,
        "image_payload_gib": round(payload_bytes / (1024 ** 3), 2),
        "counts": counts,
        "filters": {
            "natural_image_short_side_min": MIN_SHORT_SIDE,
            "natural_image_clipscore_min": MIN_CLIP,
            "natural_image_portrait_aesthetic_score_min": MIN_PORTRAIT_AESTHETIC,
        },
        "task_count": len(task_map),
        "schema_fields": SCHEMA.names,
        "source_paths": {"src_image_path": "natural image", "tgt_image_path": "selected edited image"},
        "taxonomy_levels": ["category", "subcategory"],
    }
    with (OUTPUT / "manifest.json").open("w", encoding="utf-8") as out:
        json.dump(manifest, out, ensure_ascii=False, indent=2)
        out.write("\n")
    readme = """---
configs:
- config_name: default
  data_files:
  - split: train
    path: full/train-*-of-*.parquet
task_categories:
- image-to-image
language:
- en
tags:
- image-editing
- human-centric
---

# HumanCentricEdit Reverse Train

Train-only image editing pairs built from reviewed 08/01 records. Each source
sample contributes a natural-to-edited forward record when its forward review
passes. A reverse record is included only when reverse review passes. Images are
embedded as original file bytes in Parquet image fields.

`question_infos` is attached to forward records only. `taxonomy_categories`
preserves all two-level `category` / `subcategory` pairs from 06/01. The output
also retains source dataset and subset columns. See `manifest.json`,
`data/task_mapping.json`, and `data/output_manifest.jsonl` for provenance and
record-level traceability.
"""
    (OUTPUT / "README.md").write_text(readme, encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
