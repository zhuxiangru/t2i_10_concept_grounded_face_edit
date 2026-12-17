#!/usr/bin/env python3
"""补齐分片检查点中缺失的记录，只复用 prepare 时保存的完整旧 fail 结果。

适用情况：
  shard run 因模型/API/解析错误而无法生成 complete.ok，merge 报 shard incomplete；
  错误 UID 在 prepare 的 input.jsonl 中有完整 existing_reverse_info，且 verdict=fail；
  用户决定接受这些 UID 的旧 fail 结果，不再为它们调用模型。

行为与限制：
  本脚本把缺少结果的 UID 的旧 fail 记录追加进 results.jsonl.tmp，不会重试模型，
  不会把 fail 改成 pass。之后必须用相同 work_id/part 再运行主脚本，生成完整
  results.jsonl 和 complete.ok，最后才能 merge。若缺少可复用的旧 fail，脚本停止。
  不要在仍有 shard 进程运行时执行。

omniedit_original/original 的 batch3 / part 1 示例：
  python scripts/reverse_instruction_delta_rerun/repair_failed_shard_from_prior_fail.py --work_id batch3 --part 1
  python scripts/reverse_instruction_delta_rerun/rerun_deltas_sharded.py --dataset omniedit_original --subset original --action run --work_id batch3 --part 1 --max_image_size 2048 --review_models claude-opus-5-5,gemini-3.8-flash,gpt-6-sol-tiantoken --generator_engine gpt-6.1-sol-tiantoken --fix_model gpt-6.1-sol-tiantoken --workers 10
  python scripts/reverse_instruction_delta_rerun/rerun_deltas_sharded.py --dataset omniedit_original --subset original --action merge --work_id batch3
"""
import argparse
import fcntl
import json
import os
from pathlib import Path


WORK_ROOT = Path(__file__).resolve().parent / "work/omniedit_original/original"


def read_jsonl(path):
    rows = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            if not line.endswith("\n"):
                raise SystemExit(f"Incomplete JSONL line at {path}:{line_number}; resume the shard first")
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
    return rows


def main():
    parser = argparse.ArgumentParser(
        description="补齐指定 work_id 的 shard checkpoint 中缺失的旧 fail 结果")
    parser.add_argument("--work_id", default="batch1",
                        help="目标分片批次名，例如 batch3（默认 batch1）")
    parser.add_argument("--part", type=int, default=1,
                        help="目标分片编号，从 1 开始（默认 1）")
    args = parser.parse_args()
    if not args.work_id or any(
            ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
            for ch in args.work_id):
        parser.error("--work_id may contain only letters, numbers, underscore, and hyphen")
    if args.part < 1:
        parser.error("--part must be >= 1")

    work_dir = WORK_ROOT / args.work_id
    shard_dir = work_dir / f"shard_{args.part - 1:04d}"
    input_path = shard_dir / "input.jsonl"
    checkpoint_path = shard_dir / "results.jsonl.tmp"
    lock_path = shard_dir / "run.lock"

    if not input_path.is_file() or not checkpoint_path.is_file():
        raise SystemExit(f"Expected shard input and checkpoint under {shard_dir}")

    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Shard is running; stop it before repairing the checkpoint")

        inputs = read_jsonl(input_path)
        expected = {}
        for item in inputs:
            record = item.get("record") or {}
            uid = record.get("uid")
            if uid is None or uid in expected:
                raise SystemExit(f"Missing or duplicate input UID: {uid}")
            expected[uid] = item

        completed = set()
        for record in read_jsonl(checkpoint_path):
            uid = record.get("uid")
            reverse = record.get("reverse_info") or {}
            summary = reverse.get("summary") or {}
            if uid not in expected:
                raise SystemExit(f"Unexpected checkpoint UID: {uid}")
            if summary.get("reverse_verdict") in ("pass", "fail"):
                completed.add(uid)

        missing = [uid for uid in expected if uid not in completed]
        if not missing:
            print("No missing checkpoint records.")
            return

        rows_to_append = []
        for uid in missing:
            item = expected[uid]
            prior = item.get("existing_reverse_info")
            summary = (prior or {}).get("summary") or {}
            if not isinstance(prior, dict) or summary.get("reverse_verdict") != "fail":
                raise SystemExit(
                    f"Cannot safely fill {uid}: no complete prior fail result; "
                    "rerun or inspect this record manually")
            record = dict(item["record"])
            record["reverse_info"] = prior
            rows_to_append.append(record)

        with checkpoint_path.open("a", encoding="utf-8") as stream:
            for record in rows_to_append:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        print("Appended prior fail result(s): " + ", ".join(row["uid"] for row in rows_to_append))
        print(f"Now rerun action=run with --work_id {args.work_id} --part {args.part}; "
              "it will finalize the checkpoint without model calls.")
    finally:
        os.close(lock_fd)


if __name__ == "__main__":
    main()
