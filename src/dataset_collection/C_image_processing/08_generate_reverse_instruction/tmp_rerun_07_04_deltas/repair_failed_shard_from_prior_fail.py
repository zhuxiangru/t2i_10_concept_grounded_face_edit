#!/usr/bin/env python3
"""补齐分片检查点中缺失的记录，只复用输入快照里的完整旧 fail 结果。

文件用途与用法：
  当 shard 因 review 调用失败而无法完成，但缺失记录在 prepare 时保存了完整旧 fail
  结果时，用该脚本恢复检查点。脚本只追加既有 fail，不生成结果、不把 fail 改成 pass。
  当前脚本针对 omniedit_original/original/batch1/shard_0000，无需参数：
    python tmp_rerun_07_04_deltas/repair_failed_shard_from_prior_fail.py
  然后用原参数重跑主脚本的 --action run --part 1 完成分片，再执行 --action merge。
  若缺少可复用的完整旧 fail，脚本会停止并提示人工检查。
"""
import fcntl
import json
import os
from pathlib import Path


WORK_DIR = Path(__file__).resolve().parent / "work/omniedit_original/original/batch1"
SHARD_DIR = WORK_DIR / "shard_0000"
INPUT_PATH = SHARD_DIR / "input.jsonl"
CHECKPOINT_PATH = SHARD_DIR / "results.jsonl.tmp"
LOCK_PATH = SHARD_DIR / "run.lock"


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
    if not INPUT_PATH.is_file() or not CHECKPOINT_PATH.is_file():
        raise SystemExit(f"Expected shard input and checkpoint under {SHARD_DIR}")

    lock_fd = os.open(LOCK_PATH, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Shard is running; stop it before repairing the checkpoint")

        inputs = read_jsonl(INPUT_PATH)
        expected = {}
        for item in inputs:
            record = item.get("record") or {}
            uid = record.get("uid")
            if uid is None or uid in expected:
                raise SystemExit(f"Missing or duplicate input UID: {uid}")
            expected[uid] = item

        completed = set()
        for record in read_jsonl(CHECKPOINT_PATH):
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

        with CHECKPOINT_PATH.open("a", encoding="utf-8") as stream:
            for record in rows_to_append:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        print("Appended prior fail result(s): " + ", ".join(row["uid"] for row in rows_to_append))
        print("Now rerun the same action=run command for this shard; it will finalize the checkpoint without model calls.")
    finally:
        os.close(lock_fd)


if __name__ == "__main__":
    main()
