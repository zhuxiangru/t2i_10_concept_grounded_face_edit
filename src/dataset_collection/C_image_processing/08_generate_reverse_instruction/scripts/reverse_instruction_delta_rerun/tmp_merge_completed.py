"""Merge finished reverse results from interrupted shards without using base.jsonl.

文件用途与用法：
  从分片检查点收集已经有完整 pass/fail 结论的记录，并安全写回 08 输出；未完成、
  未通过筛选或缺少完整结论的记录会跳过。默认只预览，不改输出。示例：
    python scripts/reverse_instruction_delta_rerun/tmp_merge_completed.py --work_root scripts/reverse_instruction_delta_rerun/work/imgedit/action/batch1 --min_short_side 512
    python scripts/reverse_instruction_delta_rerun/tmp_merge_completed.py --work_root scripts/reverse_instruction_delta_rerun/work/imgedit/action/batch1 --min_short_side 512 --execute
  仅用于需要从中断分片回收已完成记录的恢复场景；合并前应停止 shard worker。
"""

import argparse
import json
import os
from pathlib import Path
import tempfile


def signature(path):
    stat = path.stat()
    return {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def without_reverse(record):
    return {key: value for key, value in record.items() if key != "reverse_info"}


def collect_results(work, manifest, min_short_side):
    results = {}
    snapshots = {}
    skipped = 0
    for index in range(manifest["shard_count"]):
        shard = work / f"shard_{index:04d}"
        candidates = [shard / "results.jsonl", shard / "results.jsonl.tmp"]
        available = [path for path in candidates if path.exists()]
        if len(available) > 1:
            raise SystemExit(f"Both result files exist; inspect before merging: {shard}")
        if not available:
            continue
        path = available[0]
        snapshots[path] = signature(path)
        pending = {}
        with path.open("rb") as stream:
            for line in stream:
                # A writer may have stopped midway through the last JSON line.
                if not line.endswith(b"\n"):
                    print(f"Ignoring unfinished last line: {path}")
                    break
                if not line.strip():
                    continue
                record = json.loads(line)
                uid = record.get("uid")
                if not uid or uid in pending or uid in results:
                    raise SystemExit(f"Missing or duplicate result UID: {uid}")
                pending[uid] = record
        if signature(path) != snapshots[path]:
            raise SystemExit(f"Results are still changing; stop shard workers first: {path}")
        if not pending:
            continue
        matched = set()
        with (shard / "input.jsonl").open() as stream:
            for line in stream:
                item = json.loads(line)
                source = item["record"]
                uid = source.get("uid")
                if uid not in pending:
                    continue
                if uid in matched:
                    raise SystemExit(f"Duplicate shard input UID: {uid}")
                matched.add(uid)
                record = pending[uid]
                if without_reverse(record) != without_reverse(source):
                    raise SystemExit(f"Result fields differ from shard input: {uid}")
                reverse = record.get("reverse_info")
                summary = reverse.get("summary", {}) if isinstance(reverse, dict) else {}
                if summary.get("reverse_verdict") not in ("pass", "fail"):
                    skipped += 1
                    continue
                short_side = source.get("real_image_ref_info", {}).get("size", {}).get("short_side", 0)
                if short_side < min_short_side:
                    skipped += 1
                    continue
                results[uid] = record
        if matched != set(pending):
            raise SystemExit(f"Result UID absent from shard input: {set(pending) - matched}")
    return results, snapshots, skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work_root", type=Path, required=True)
    parser.add_argument("--min_short_side", type=int, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.min_short_side < 1:
        parser.error("--min_short_side must be positive")
    work = args.work_root.resolve()
    manifest = json.loads((work / "manifest.json").read_text())
    if args.min_short_side < manifest["config"]["min_short_side"]:
        parser.error("This recovery only supports the same or a stricter short-side threshold")
    source = Path(manifest["input_file"])
    output = Path(manifest["output_file"])
    if signature(source) != manifest["input_signature"]:
        raise SystemExit("Authoritative 07 input changed after prepare; merge stopped")
    original_signature = signature(output)
    results, snapshots, skipped = collect_results(work, manifest, args.min_short_side)
    print(f"Finished results eligible for merge={len(results)}; skipped={skipped}", flush=True)
    if not results:
        return
    seen = set()
    merged = set()
    temporary_path = None
    try:
        if args.execute:
            fd, name = tempfile.mkstemp(prefix=output.name + ".partial_merge_", dir=output.parent)
            temporary_path = Path(name)
            destination = os.fdopen(fd, "wb")
        else:
            destination = None
        with output.open("rb") as stream:
            for raw in stream:
                if not raw.strip():
                    if destination:
                        destination.write(raw)
                    continue
                record = json.loads(raw)
                uid = record.get("uid")
                if uid is None or uid in seen:
                    raise SystemExit(f"Missing or duplicate UID in current 08: {uid}")
                seen.add(uid)
                if uid in results:
                    raw = (json.dumps(results[uid], ensure_ascii=False) + "\n").encode()
                    merged.add(uid)
                if destination:
                    destination.write(raw)
        # Completed 07 records absent from current 08 are appended explicitly.
        absent = set(results) - merged
        if destination:
            for uid in sorted(absent):
                destination.write((json.dumps(results[uid], ensure_ascii=False) + "\n").encode())
            destination.flush()
            os.fsync(destination.fileno())
            destination.close()
        if signature(source) != manifest["input_signature"] or signature(output) != original_signature:
            raise SystemExit("07 or 08 changed during merge; merge stopped")
        for path, previous in snapshots.items():
            if not path.exists() or signature(path) != previous:
                raise SystemExit(f"Shard results changed during merge; stop workers first: {path}")
        print(f"Replace existing UIDs={len(merged)}; append missing UIDs={len(absent)}; other 08 rows kept unchanged")
        if args.execute:
            os.replace(temporary_path, output)
            temporary_path = None
            print(f"Merged into {output}")
        else:
            print("Dry run only; add --execute to merge")
    finally:
        if 'destination' in locals() and destination is not None and not destination.closed:
            destination.close()
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
