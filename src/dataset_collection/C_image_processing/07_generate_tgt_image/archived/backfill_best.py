#!/usr/bin/env python3
"""用现有评分补齐空 best；默认预览，--apply 原子替换并保留原文件备份。

省略路径时扫描 03/04 的正式 hc_labeled.jsonl，不处理 checkpoint、历史备份或分片。
只更新 select_edited_image_info.best，不重新评分或改变合格选择。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE))
sys.path.insert(0, str(MODULE.parents[2] / "verifier_skill_refinement" / "sampling_and_filter"))


def backfill_best(info):
    """仅用已有逐题评分补齐空 best；不改变合格选择，也不调用模型。"""
    if not isinstance(info, dict) or info.get("best"):
        return False
    entries = info.get("results") or []
    valid = {index: entry for index, entry in enumerate(entries)
             if isinstance(entry, dict) and not entry.get("error") and entry.get("results")}
    if not valid:
        return False
    from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates
    config = info.get("evaluation_config") or {}
    thresholds = {key: info.get(key, config.get(key, default)) for key, default in (
        ("Q_threshold", 5.0), ("C_threshold", 6.0),
        ("E_threshold", 6.0), ("P_threshold", 6.0))}
    best = select_candidates(valid, **thresholds)["best"]
    if not best:
        return False
    info["best"] = best
    return True


def fingerprint(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def repair_file(path, apply=False):
    path = Path(path)
    stats = {"file": str(path), "records": 0, "repaired": 0,
             "without_usable_scores": 0, "examples": []}
    temporary = None
    target = None
    try:
        with path.open("rb") as source:
            original = os.fstat(source.fileno())
            while True:
                offset = source.tell()
                raw = source.readline()
                if not raw:
                    break
                changed = False
                if raw.strip():
                    record = json.loads(raw)
                    stats["records"] += 1
                    info = record.get("select_edited_image_info")
                    if isinstance(info, dict) and not info.get("best"):
                        changed = backfill_best(info)
                        if changed:
                            stats["repaired"] += 1
                            if len(stats["examples"]) < 3:
                                stats["examples"].append({"uid": record.get("uid"), "best": info["best"]})
                        else:
                            stats["without_usable_scores"] += 1
                if apply and changed and target is None:
                    # 首次发现修改才创建临时文件；之前的内容逐块原样复制。
                    target = tempfile.NamedTemporaryFile(mode="wb", dir=path.parent,
                                                         prefix=path.name + ".best_tmp_", delete=False)
                    temporary = Path(target.name)
                    with path.open("rb") as prefix:
                        remaining = offset
                        while remaining:
                            chunk = prefix.read(min(remaining, 8 * 1024 * 1024))
                            if not chunk:
                                raise RuntimeError(f"file changed during repair: {path}")
                            target.write(chunk)
                            remaining -= len(chunk)
                if target is not None:
                    target.write((json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
                                 if changed else raw)
            if fingerprint(os.fstat(source.fileno())) != fingerprint(original):
                raise RuntimeError(f"file changed during repair: {path}")
        if target is not None:
            target.flush()
            os.fsync(target.fileno())
            target.close()
            target = None
            os.chmod(temporary, original.st_mode & 0o7777)
            if fingerprint(path.stat()) != fingerprint(original):
                raise RuntimeError(f"file changed during repair: {path}")
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = path.with_name(path.name + ".best_backup_" + stamp)
            os.link(path, backup)
            os.replace(temporary, path)
            temporary = None
            stats["backup"] = str(backup)
        stats["applied"] = bool(apply and stats["repaired"])
        return stats
    finally:
        if target is not None:
            target.close()
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="正式 JSONL 文件或包含它们的目录")
    parser.add_argument("--apply", action="store_true", help="实际修复；默认只读预览")
    args = parser.parse_args()
    roots = args.paths or [MODULE / "outputs" / stage for stage in
                           ("03_judge_and_select_best", "04_loop_generate_until_pass")]
    files = set()
    for root in roots:
        if not root.exists():
            parser.error(f"path does not exist: {root}")
        files.update(root.rglob("hc_labeled.jsonl") if root.is_dir() else [root])
    total = 0
    for path in sorted(files):
        stats = repair_file(path, apply=args.apply)
        total += stats["repaired"]
        print(json.dumps(stats, ensure_ascii=False), flush=True)
    print(json.dumps({"files": len(files), "repaired": total, "apply": args.apply}), flush=True)


if __name__ == "__main__":
    main()
