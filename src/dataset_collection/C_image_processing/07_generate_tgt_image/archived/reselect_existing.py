#!/usr/bin/env python3
"""按统一新规则离线重算正式 03/04 结果；--apply 备份并原子替换，无模型调用。"""
from __future__ import annotations

import argparse
import fcntl
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import time

MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE))
sys.path.insert(0, str(MODULE.parents[2] / "verifier_skill_refinement/sampling_and_filter"))
from scripts.selection_refresh import DEFAULT_THRESHOLDS, refresh_record


def signature(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def process_file(path, apply=False, budget=None, thresholds=None):
    thresholds = dict(thresholds or DEFAULT_THRESHOLDS)
    counts = Counter()
    temporary = None
    target = None
    examples = []
    backup = None
    checkpoint = path.with_name(path.name + ".reselect_progress.json")
    resume = json.loads(checkpoint.read_text()) if apply and checkpoint.exists() else None
    started = time.monotonic()
    paused = False
    try:
        with path.open("rb") as source:
            initial = os.fstat(source.fileno())
            if resume:
                if list(signature(initial)) != resume["signature"]:
                    raise RuntimeError(f"input changed since checkpoint: {path}")
                counts.update(resume["counts"])
                examples = resume["examples"]
                source.seek(resume["offset"])
                if resume["temporary"]:
                    temporary = Path(resume["temporary"])
                    if not temporary.exists():
                        # A competing/aborted scan may have lost its temp; safely restart from source.
                        checkpoint.unlink(missing_ok=True)
                        resume = None
                        counts.clear()
                        examples = []
                        source.seek(0)
                        temporary = None
                    else:
                        target = temporary.open("r+b")
                        target.truncate(resume["output_size"])
                        target.seek(resume["output_size"])
            while True:
                offset = source.tell()
                raw = source.readline()
                if not raw:
                    break
                changed = False
                if raw.strip():
                    record = json.loads(raw)
                    counts["records"] += 1
                    info = record.get("select_edited_image_info")
                    if isinstance(info, dict):
                        counts["evaluation_records"] += 1
                        old_qualified = bool(info.get("best_qualified"))
                        counts["qualified_before"] += old_qualified
                        counts["before_status_" + str(info.get("status"))] += 1
                        # 只比较会被修改的选择字段，避免复制庞大模型交互。
                        before = json.dumps({k:v for k,v in info.items() if k not in (
                            "interactions", "question_generation_info", "question_infos", "results")}, sort_keys=True)
                        old_ratings = [(e.get("score"), e.get("rating")) for e in info.get("results") or []]
                        refreshed = refresh_record(record, thresholds)
                        if refreshed:
                            after = json.dumps({k:v for k,v in info.items() if k not in (
                                "interactions", "question_generation_info", "question_infos", "results")}, sort_keys=True)
                            changed = before != after or old_ratings != [(e.get("score"), e.get("rating")) for e in info["results"]]
                        new_qualified = bool(info.get("best_qualified"))
                        counts["qualified_after"] += new_qualified
                        counts["newly_qualified"] += new_qualified and not old_qualified
                        counts["lost_qualified"] += old_qualified and not new_qualified
                        counts["after_status_" + str(info.get("status"))] += 1
                        counts["with_best_after"] += bool(info.get("best"))
                        counts["updated"] += changed
                        if new_qualified and not old_qualified and len(examples) < 3:
                            examples.append({"uid":record.get("uid"), "best":info["best"],
                                             "best_qualified":info["best_qualified"]})
                        if refreshed:
                            candidate_count = len(info.get("results") or [])
                            selected = info.get("best_qualified") or []
                            if any(not isinstance(index, int) or index < 0 or index >= candidate_count
                                   for index in selected):
                                raise ValueError(
                                    f"{record.get('uid')}: best_qualified contains an invalid candidate index"
                                )
                if apply and changed and target is None:
                    target = tempfile.NamedTemporaryFile(mode="wb", dir=path.parent,
                        prefix=path.name + ".reselect_tmp_", delete=False)
                    temporary = Path(target.name)
                    with path.open("rb") as prefix:
                        remaining = offset
                        while remaining:
                            chunk = prefix.read(min(remaining, 8 * 1024 * 1024))
                            if not chunk:
                                raise RuntimeError(f"file truncated during scan: {path}")
                            target.write(chunk)
                            remaining -= len(chunk)
                if target is not None:
                    target.write((json.dumps(record, ensure_ascii=False) + "\n").encode()
                                 if changed else raw)
                if budget is not None and time.monotonic() - started >= budget:
                    if not apply:
                        raise ValueError("budget checkpoints require --apply")
                    if target is not None:
                        target.flush()
                        os.fsync(target.fileno())
                    state = {"signature":list(signature(initial)), "counts":dict(counts),
                             "examples":examples, "offset":source.tell(),
                             "temporary":str(temporary) if temporary else None,
                             "output_size":target.tell() if target is not None else 0}
                    state_path = checkpoint.with_suffix(checkpoint.suffix + ".tmp")
                    state_path.write_text(json.dumps(state))
                    os.replace(state_path, checkpoint)
                    paused = True
                    return {"file":str(path), "pending":True, "records":counts["records"],
                            "percent":round(source.tell()/initial.st_size*100,1)}
            if signature(os.fstat(source.fileno())) != signature(initial):
                raise RuntimeError(f"file changed during scan: {path}")
        if target is not None:
            target.flush()
            os.fsync(target.fileno())
            target.close()
            target = None
            os.chmod(temporary, initial.st_mode & 0o7777)
            if signature(path.stat()) != signature(initial):
                raise RuntimeError(f"file replaced during scan: {path}")
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = path.with_name(path.name + ".selection_backup_" + stamp)
            os.link(path, backup)
            os.replace(temporary, path)
            temporary = None
        checkpoint.unlink(missing_ok=True)
        return {"file":str(path), **dict(counts), "examples":examples,
                "backup":str(backup) if backup else None, "applied":bool(apply),
                "thresholds":thresholds}
    finally:
        if target is not None:
            target.close()
        if temporary is not None and not paused:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--Q-threshold", type=float, default=DEFAULT_THRESHOLDS["Q_threshold"])
    parser.add_argument("--C-threshold", type=float, default=DEFAULT_THRESHOLDS["C_threshold"])
    parser.add_argument("--E-threshold", type=float, default=DEFAULT_THRESHOLDS["E_threshold"])
    parser.add_argument("--P-threshold", type=float, default=DEFAULT_THRESHOLDS["P_threshold"])
    parser.add_argument("--budget", type=float, help="每次最多处理此秒数，保存文件内断点后退出；重跑续接")
    parser.add_argument("--report", type=Path, required=True, help="追加逐文件统计；已完成的同路径文件自动跳过")
    args = parser.parse_args()
    thresholds = {"Q_threshold": args.Q_threshold, "C_threshold": args.C_threshold,
                  "E_threshold": args.E_threshold, "P_threshold": args.P_threshold}
    files = set()
    for path in args.paths:
        if not path.exists():
            parser.error(f"not found: {path}")
        files.update(path.rglob("hc_labeled.jsonl") if path.is_dir() else [path])
    done = set()
    if args.report.exists():
        for line in args.report.read_text().splitlines():
            row = json.loads(line)
            if row.get("applied") == args.apply:
                done.add(row["file"])
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("a") as report:
        for path in sorted(files):
            if str(path) in done:
                continue
            lock_path = path.with_name(path.name + ".reselect.lock")
            with lock_path.open("a") as lock_stream:
                fcntl.flock(lock_stream.fileno(), fcntl.LOCK_EX)
                row = process_file(path, args.apply, args.budget, thresholds)
            if row.get("pending"):
                print(json.dumps(row, ensure_ascii=False), flush=True)
                return
            report.write(json.dumps(row, ensure_ascii=False) + "\n")
            report.flush()
            os.fsync(report.fileno())
            print(json.dumps(row, ensure_ascii=False), flush=True)
            if args.budget is not None:
                return


if __name__ == "__main__":
    main()
