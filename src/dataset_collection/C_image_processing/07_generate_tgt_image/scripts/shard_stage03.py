#!/usr/bin/env python3
"""Prepare, validate, and merge independent stage-03 JSONL shards."""

import argparse
from collections import OrderedDict
import json
import os
import shutil
import time
from pathlib import Path


def iter_jsonl_with_raw(path):
    with Path(path).open("rb") as stream:
        while True:
            offset = stream.tell()
            raw = stream.readline()
            if not raw:
                return
            if raw.strip():
                yield offset, raw, json.loads(raw)


def file_signature(path):
    path = Path(path)
    if not path.exists():
        return None
    stat = path.stat()
    return {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def candidates(record):
    info = record.get("target_image_info")
    if not isinstance(info, dict):
        return [] if info is None else [info]
    value = info.get("candidates")
    return value if isinstance(value, list) else ([] if value is None else [value])


def completion_summary(record):
    info = record.get("select_edited_image_info")
    if not isinstance(info, dict):
        return None
    judged = info.get("judged_candidates")
    if not isinstance(judged, list):
        judged = []
    return {
        "status": info.get("status"),
        "selection_version": info.get("selection_version"),
        "config": info.get("evaluation_config") or {},
        "paths": {
            str(Path(item["image_path"]))
            for item in judged
            if isinstance(item, dict) and item.get("image_path")
        },
    }


def is_complete(summary, record, e_threshold, p_threshold, q_threshold=5.0, c_threshold=6.0):
    if not summary or summary["status"] not in ("accepted", "exhausted"):
        return False
    if summary.get("selection_version") != "max_gap_single_defect_e_band_p_v2":
        return False
    if any(summary["config"].get(k) != v for k, v in
           (("Q_threshold", q_threshold), ("C_threshold", c_threshold))):
        return False
    current = candidates(record)
    effective_e = e_threshold
    effective_p = p_threshold
    if summary["config"].get("E_threshold") != effective_e:
        return False
    if summary["config"].get("P_threshold") != effective_p:
        return False
    return all(
        isinstance(item, dict)
        and item.get("image_path")
        and str(Path(item["image_path"])) in summary["paths"]
        for item in current
    )


def passes_filter(record, min_short_side, min_aesthetic_clip, min_aesthetic_portrait):
    body = record.get("image_in_taxonomy")
    if not isinstance(body, dict) or body.get("in_taxonomy") is not True:
        return False
    if not (record.get("label") or {}).get("is_human_centric"):
        return False
    image_info = record.get("real_image_ref_info") or {}
    if (image_info.get("size") or {}).get("short_side", 0) < min_short_side:
        return False
    if image_info.get("aesthetic_clipscore", 0) < min_aesthetic_clip:
        return False
    if not (record.get("classify_info") or {}).get("in_taxonomy"):
        return False
    portrait = record.get("real_image_ref_portrait_info") or {}
    if not portrait.get("is_portrait"):
        return False
    if portrait.get("aesthetic_score", 0) < min_aesthetic_portrait:
        return False
    if (record.get("forward_info") or {}).get("summary", {}).get("forward_verdict") != "pass":
        return False
    return bool(candidates(record))


def load_manifest(work_root):
    path = Path(work_root) / "manifest.json"
    if not path.is_file():
        raise SystemExit(f"Missing shard manifest: {path}. Run prepare first.")
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def atomic_write_json(path, value):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def prepare(args):
    work_root = Path(args.work_root)
    manifest_path = work_root / "manifest.json"
    if manifest_path.exists():
        manifest = load_manifest(work_root)
        expected = {
            "version": 2,
            "selection_version": "max_gap_single_defect_e_band_p_v2",
            "Q_threshold": getattr(args, "Q_threshold", 5.0),
            "C_threshold": getattr(args, "C_threshold", 6.0),
            "input_file": str(Path(args.input_file).resolve()),
            "questions_file": str(Path(args.questions_file).resolve()),
            "output_file": str(Path(args.output_file).resolve()),
            "shard_size": args.shard_size,
            "E_threshold": args.E_threshold,
            "P_threshold": args.P_threshold,
            "min_short_side": args.min_short_side,
            "min_aesthetic_clip": args.min_aesthetic_clip,
            "min_aesthetic_portrait": args.min_aesthetic_portrait,
        }
        signatures_match = all(
            file_signature(manifest[key]) == manifest.get(signature_key)
            for key, signature_key in (
                ("input_file", "input_signature"),
                ("questions_file", "questions_signature"),
                ("output_file", "output_signature"),
            )
        )
        if all(manifest.get(key) == value for key, value in expected.items()) and signatures_match:
            print(f"Reusing prepared shards: {work_root} ({manifest['shard_count']} shards)")
            return
        raise SystemExit(
            f"Shard directory already contains a different run: {work_root}\n"
            "Set SHARD_WORK_ROOT to a new directory or archive the old directory first."
        )

    for source_path in (args.input_file, args.questions_file):
        if not Path(source_path).is_file():
            raise SystemExit(f"Missing source JSONL: {source_path}")
    if work_root.exists():
        raise SystemExit(
            f"Shard directory exists without a reusable manifest: {work_root}\n"
            "Set SHARD_WORK_ROOT to a new directory or archive the incomplete directory first."
        )
    output_path = Path(args.output_file)
    output_index = {}
    duplicate_output_uids = set()
    if output_path.exists():
        for offset, _raw, record in iter_jsonl_with_raw(output_path):
            uid = record.get("uid")
            if uid is None:
                continue
            if uid in output_index:
                duplicate_output_uids.add(uid)
            output_index[uid] = (offset, completion_summary(record))
    if duplicate_output_uids:
        raise SystemExit(f"Formal stage-03 output has duplicate UIDs: {len(duplicate_output_uids)}")
    work_root.mkdir(parents=True)

    shard_count = 0
    uid_to_shard = {}
    input_count = complete_count = filtered_count = todo_count = 0
    formal_stream = output_path.open("rb") if output_path.exists() else None
    input_stream = history_stream = None
    passthrough_path = work_root / "passthrough.jsonl"
    with passthrough_path.open("wb") as passthrough_stream:
        try:
            for _offset, raw, record in iter_jsonl_with_raw(args.input_file):
                input_count += 1
                uid = record.get("uid")
                indexed = output_index.get(uid)
                summary = indexed[1] if indexed else None
                body = record.get("image_in_taxonomy")
                body_passes = isinstance(body, dict) and body.get("in_taxonomy") is True
                if (uid is not None and body_passes
                        and is_complete(summary, record, args.E_threshold, args.P_threshold,
                                    getattr(args, "Q_threshold", 5.0), getattr(args, "C_threshold", 6.0))):
                    complete_count += 1
                    continue
                if not passes_filter(
                    record,
                    args.min_short_side,
                    args.min_aesthetic_clip,
                    args.min_aesthetic_portrait,
                ):
                    passthrough_stream.write(raw if raw.endswith(b"\n") else raw + b"\n")
                    filtered_count += 1
                    continue

                shard_index = todo_count // args.shard_size
                if shard_index == shard_count:
                    if input_stream is not None:
                        input_stream.close()
                        history_stream.close()
                    shard_dir = work_root / f"shard_{shard_index:04d}"
                    shard_dir.mkdir()
                    input_stream = (shard_dir / "input.jsonl").open("wb")
                    history_stream = (shard_dir / "history.jsonl").open("wb")
                    shard_count += 1
                input_stream.write(raw if raw.endswith(b"\n") else raw + b"\n")
                if uid is not None:
                    if uid in uid_to_shard:
                        raise SystemExit(f"Duplicate UID in stage-02 input: {uid}")
                    uid_to_shard[uid] = shard_index
                    if indexed and formal_stream is not None:
                        formal_stream.seek(indexed[0])
                        history_stream.write(formal_stream.readline())
                todo_count += 1
        finally:
            if formal_stream is not None:
                formal_stream.close()
            if input_stream is not None:
                input_stream.close()
                history_stream.close()
            passthrough_stream.flush()
            os.fsync(passthrough_stream.fileno())

    for index in range(shard_count):
        (work_root / f"shard_{index:04d}" / "questions.jsonl").touch()
    question_streams = OrderedDict()
    try:
        for _offset, raw, record in iter_jsonl_with_raw(args.questions_file):
            shard_index = uid_to_shard.get(record.get("uid"))
            if shard_index is not None:
                stream = question_streams.pop(shard_index, None)
                if stream is None:
                    path = work_root / f"shard_{shard_index:04d}" / "questions.jsonl"
                    stream = path.open("ab")
                question_streams[shard_index] = stream
                stream.write(raw if raw.endswith(b"\n") else raw + b"\n")
                if len(question_streams) > 32:
                    _old_index, old_stream = question_streams.popitem(last=False)
                    old_stream.close()
    finally:
        for stream in question_streams.values():
            stream.close()

    for index in range(shard_count):
        shard_dir = work_root / f"shard_{index:04d}"
        shutil.copyfile(shard_dir / "history.jsonl", shard_dir / "results.jsonl")

    manifest = {
        "version": 2,
            "selection_version": "max_gap_single_defect_e_band_p_v2",
            "Q_threshold": getattr(args, "Q_threshold", 5.0),
            "C_threshold": getattr(args, "C_threshold", 6.0),
        "created_at": int(time.time()),
        "input_file": str(Path(args.input_file).resolve()),
        "questions_file": str(Path(args.questions_file).resolve()),
        "output_file": str(output_path.resolve()),
        "input_signature": file_signature(args.input_file),
        "questions_signature": file_signature(args.questions_file),
        "output_signature": file_signature(output_path),
        "shard_size": args.shard_size,
        "shard_count": shard_count,
        "input_count": input_count,
        "complete_count": complete_count,
        "filtered_count": filtered_count,
        "todo_count": todo_count,
        "E_threshold": args.E_threshold,
        "P_threshold": args.P_threshold,
        "min_short_side": args.min_short_side,
        "min_aesthetic_clip": args.min_aesthetic_clip,
        "min_aesthetic_portrait": args.min_aesthetic_portrait,
    }
    atomic_write_json(manifest_path, manifest)
    print(
        f"Prepared {todo_count} model records in {shard_count} shards "
        f"(max {args.shard_size} each); complete={complete_count}, "
        f"filtered passthrough={filtered_count}, total={input_count}."
    )


def verify_shard(work_root, shard_index, create_marker=True):
    manifest = load_manifest(work_root)
    shard_dir = Path(work_root) / f"shard_{shard_index:04d}"
    input_path = shard_dir / "input.jsonl"
    result_path = shard_dir / "results.jsonl"
    if not input_path.is_file() or not result_path.is_file():
        raise SystemExit(f"Missing input or result for shard {shard_index}: {shard_dir}")

    results = {}
    for offset, _raw, record in iter_jsonl_with_raw(result_path):
        uid = record.get("uid")
        if uid is None or uid in results:
            raise SystemExit(f"Shard {shard_index} result has duplicate/missing UID at byte {offset}")
        results[uid] = completion_summary(record)

    errors = []
    input_count = 0
    for _offset, _raw, record in iter_jsonl_with_raw(input_path):
        input_count += 1
        uid = record.get("uid")
        if uid not in results:
            errors.append((uid, "missing result"))
            continue
        summary = results[uid]
        if is_complete(summary, record, manifest["E_threshold"], manifest["P_threshold"],
                       manifest.get("Q_threshold", 5.0), manifest.get("C_threshold", 6.0)):
            continue
        if not passes_filter(
            record,
            manifest["min_short_side"],
            manifest["min_aesthetic_clip"],
            manifest["min_aesthetic_portrait"],
        ):
            continue
        errors.append((uid, summary["status"] if summary else "missing select info"))

    if len(results) != input_count:
        errors.append((None, f"result/input count mismatch: {len(results)}/{input_count}"))
    if errors:
        preview = ", ".join(f"{uid}:{reason}" for uid, reason in errors[:10])
        raise SystemExit(f"Shard {shard_index} is incomplete ({len(errors)} records): {preview}")
    if create_marker:
        (shard_dir / "complete.ok").write_text(f"{input_count}\n", encoding="ascii")
    print(f"Shard {shard_index} verified: {input_count} records")


def merge(args):
    work_root = Path(args.work_root)
    manifest = load_manifest(work_root)
    for key, signature_key in (
        ("input_file", "input_signature"),
        ("questions_file", "questions_signature"),
        ("output_file", "output_signature"),
    ):
        if file_signature(manifest[key]) != manifest[signature_key]:
            raise SystemExit(f"{key} changed after prepare; refusing to merge stale shards.")

    update_index = {}
    result_streams = {}
    try:
        passthrough_path = work_root / "passthrough.jsonl"
        passthrough_stream = passthrough_path.open("rb")
        result_streams[-1] = passthrough_stream
        while True:
            offset = passthrough_stream.tell()
            raw = passthrough_stream.readline()
            if not raw:
                break
            if not raw.strip():
                continue
            uid = json.loads(raw).get("uid")
            if uid is None or uid in update_index:
                raise SystemExit(f"Duplicate/missing UID in filtered passthrough: {uid}")
            update_index[uid] = (-1, offset)

        for index in range(manifest["shard_count"]):
            verify_shard(work_root, index, create_marker=True)
            result_path = work_root / f"shard_{index:04d}" / "results.jsonl"
            stream = result_path.open("rb")
            result_streams[index] = stream
            while True:
                offset = stream.tell()
                raw = stream.readline()
                if not raw:
                    break
                if not raw.strip():
                    continue
                uid = json.loads(raw).get("uid")
                if uid in update_index:
                    raise SystemExit(f"Duplicate UID across shard results: {uid}")
                update_index[uid] = (index, offset)

        output_path = Path(manifest["output_file"])
        tmp_path = output_path.with_name(f"{output_path.name}.sharded_tmp_{int(time.time())}")
        seen = set()
        with tmp_path.open("wb") as target:
            if output_path.exists():
                for _offset, raw, record in iter_jsonl_with_raw(output_path):
                    uid = record.get("uid")
                    replacement = update_index.get(uid)
                    if replacement:
                        shard_index, shard_offset = replacement
                        result_streams[shard_index].seek(shard_offset)
                        raw = result_streams[shard_index].readline()
                        seen.add(uid)
                    target.write(raw if raw.endswith(b"\n") else raw + b"\n")
            for uid, (shard_index, shard_offset) in update_index.items():
                if uid in seen:
                    continue
                result_streams[shard_index].seek(shard_offset)
                raw = result_streams[shard_index].readline()
                target.write(raw if raw.endswith(b"\n") else raw + b"\n")
            target.flush()
            os.fsync(target.fileno())

        backup_path = None
        if output_path.exists():
            backup_path = output_path.with_name(
                f"{output_path.name}.pre_sharded_{int(time.time())}.bak"
            )
            os.link(output_path, backup_path)
        os.replace(tmp_path, output_path)
        marker = {
            "merged_at": int(time.time()),
            "updated_records": len(update_index),
            "backup_file": str(backup_path) if backup_path else None,
            "output_signature": file_signature(output_path),
        }
        atomic_write_json(work_root / "merged.json", marker)
        print(f"Merged {len(update_index)} records into {output_path}")
        if backup_path:
            print(f"Previous formal output retained at {backup_path}")
    finally:
        for stream in result_streams.values():
            stream.close()


def status(args):
    manifest = load_manifest(args.work_root)
    complete = 0
    for index in range(manifest["shard_count"]):
        if (Path(args.work_root) / f"shard_{index:04d}" / "complete.ok").is_file():
            complete += 1
    print(
        f"model_records={manifest['todo_count']} filtered={manifest['filtered_count']} "
        f"shards={manifest['shard_count']} "
        f"available=01-{manifest['shard_count']:02d} "
        f"verified={complete} pending={manifest['shard_count'] - complete} "
        f"merged={(Path(args.work_root) / 'merged.json').is_file()}"
    )


def build_parser():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare_parser = subparsers.add_parser("prepare")
    prepare_parser.add_argument("--input-file", required=True)
    prepare_parser.add_argument("--questions-file", required=True)
    prepare_parser.add_argument("--output-file", required=True)
    prepare_parser.add_argument("--work-root", required=True)
    prepare_parser.add_argument("--shard-size", type=int, default=200)
    prepare_parser.add_argument("--Q-threshold", type=float, default=5.0)
    prepare_parser.add_argument("--C-threshold", type=float, default=6.0)
    prepare_parser.add_argument("--E-threshold", type=float, default=6.0)
    prepare_parser.add_argument("--P-threshold", type=float, default=6.0)
    prepare_parser.add_argument("--min-short-side", type=int, required=True)
    prepare_parser.add_argument("--min-aesthetic-clip", type=float, required=True)
    prepare_parser.add_argument("--min-aesthetic-portrait", type=float, required=True)
    prepare_parser.set_defaults(func=prepare)

    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--work-root", required=True)
    verify_parser.add_argument("--shard-index", type=int, required=True)
    verify_parser.set_defaults(
        func=lambda args: verify_shard(args.work_root, args.shard_index, create_marker=True)
    )

    merge_parser = subparsers.add_parser("merge")
    merge_parser.add_argument("--work-root", required=True)
    merge_parser.set_defaults(func=merge)

    status_parser = subparsers.add_parser("status")
    status_parser.add_argument("--work-root", required=True)
    status_parser.set_defaults(func=status)
    return parser


def main():
    args = build_parser().parse_args()
    if getattr(args, "shard_size", 1) < 1 or getattr(args, "shard_size", 1) > 200:
        raise SystemExit("shard-size must be between 1 and 200")
    args.func(args)


if __name__ == "__main__":
    main()
