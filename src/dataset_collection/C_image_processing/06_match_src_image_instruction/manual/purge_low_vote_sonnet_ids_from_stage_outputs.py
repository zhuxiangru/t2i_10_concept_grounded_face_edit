#!/usr/bin/env python3
"""Remove selected low-vote UID rows from 06/04 and 07/01-07/04 stage outputs."""
import argparse
import json
import os
import re
import shutil
import stat
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STAGE_06 = ROOT / "outputs/04_judge_and_fix_forward/imgedit"
STAGE_07_OUTPUTS = ROOT.parent / "07_generate_tgt_image/outputs"
STAGE_07_NAMES = {
    "01_generate_questions",
    "02_collect_and_generate_candidates",
    "03_judge_and_select_best",
    "04_loop_generate_until_pass",
}
DEFAULT_IDS = ROOT / "manual/remove_low_vote_sonnet_cohort_20261113T183334Z/cleared_ids.jsonl"
UID_RE = re.compile(rb'"uid"\s*:\s*"([^"\\]+)"')
JSONL_NAME_PARTS = (".jsonl", ".resume", ".tmp", ".bak", ".backup")


def load_targets(path):
    targets = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            uid = row["uid"]
            if uid in targets:
                raise RuntimeError(f"duplicate target UID: {uid}")
            targets[uid] = row
    distribution = Counter(row["pass_votes"] for row in targets.values())
    expected = {0: 204, 1: 243, 2: 588}
    if len(targets) != 1035 or dict(distribution) != expected:
        raise RuntimeError(f"expected 1035 target UIDs with 588/243/204 vote split, got {len(targets)} {dict(distribution)}")
    return set(targets), dict(distribution)


def is_record_file(path):
    name = path.name.lower()
    return any(part in name for part in JSONL_NAME_PARTS)


def candidate_files():
    files = set()
    for path in STAGE_06.rglob("*"):
        if path.is_file() and is_record_file(path):
            files.add(path)
    for path in STAGE_07_OUTPUTS.rglob("*"):
        if (path.is_file() and is_record_file(path)
                and "imgedit" in path.parts
                and any(stage in path.parts for stage in STAGE_07_NAMES)):
            files.add(path)
    return sorted(files)


def rewrite_file(path, target_uids, temp_root):
    before = path.stat()
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    hits = Counter()
    try:
        with path.open("rb") as source, os.fdopen(fd, "wb") as target:
            for line in source:
                match = UID_RE.search(line)
                if match and match.group(1).decode("utf-8", errors="ignore") in target_uids:
                    hits[match.group(1).decode("utf-8")] += 1
                    continue
                target.write(line)
        after_scan = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after_scan.st_size, after_scan.st_mtime_ns):
            raise RuntimeError(f"file changed while scanning: {path}")
        if not hits:
            Path(temp_name).unlink(missing_ok=True)
            return None, hits, (before.st_size, before.st_mtime_ns)
        os.chmod(temp_name, stat.S_IMODE(before.st_mode))
        backup = temp_root / path.relative_to(ROOT)
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)
        return Path(temp_name), hits, (before.st_size, before.st_mtime_ns)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ids-file", type=Path, default=DEFAULT_IDS)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.ids_file.is_file():
        parser.error(f"target UID file not found: {args.ids_file}")

    target_uids, vote_distribution = load_targets(args.ids_file)
    paths = candidate_files()
    print(json.dumps({"target_uids": len(target_uids), "vote_distribution": vote_distribution,
                      "candidate_files": len(paths), "mode": "apply" if args.apply else "dry-run"},
                     ensure_ascii=False), flush=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_root = Path("/tmp") / f"sonnet_low_vote_stage_cleanup_{stamp}"
    changed = []
    for path in paths:
        print(f"Scanning {path}", flush=True)
        temp, hits, snapshot = rewrite_file(path, target_uids, backup_root)
        if hits:
            changed.append((path, temp, hits, snapshot))

    rows_by_file = {str(path): sum(hits.values()) for path, _, hits, _ in changed}
    uid_hits = Counter()
    for _, _, hits, _ in changed:
        uid_hits.update(hits)
    if not args.apply:
        for _, temp, _, _ in changed:
            temp.unlink(missing_ok=True)
        print(json.dumps({"files_with_target_rows": len(changed),
                          "target_rows_found": sum(uid_hits.values()),
                          "target_uids_found": len(uid_hits), "rows_by_file": rows_by_file},
                         ensure_ascii=False, indent=2))
        return

    missing = target_uids - set(uid_hits)
    if missing:
        for _, temp, _, _ in changed:
            temp.unlink(missing_ok=True)
        raise RuntimeError(f"target UIDs were not found in stage output trees: {len(missing)}")

    replaced = []
    try:
        for path, temp, _, snapshot in changed:
            stat_now = path.stat()
            if (stat_now.st_size, stat_now.st_mtime_ns) != snapshot:
                raise RuntimeError(f"file changed before replacement: {path}")
            os.replace(temp, path)
            replaced.append(path)
    except BaseException:
        for path in replaced:
            backup = backup_root / path.relative_to(ROOT)
            shutil.copy2(backup, path)
        for _, temp, _, _ in changed:
            temp.unlink(missing_ok=True)
        raise

    remaining = Counter()
    for path in candidate_files():
        with path.open("rb") as stream:
            for line in stream:
                match = UID_RE.search(line)
                if match:
                    uid = match.group(1).decode("utf-8", errors="ignore")
                    if uid in target_uids:
                        remaining[uid] += 1
    if remaining:
        raise RuntimeError(f"verification found {sum(remaining.values())} target rows after cleanup")

    report = {
        "target_uids": len(target_uids),
        "vote_distribution": {f"{votes}/3": vote_distribution[votes] for votes in (2, 1, 0)},
        "files_changed": len(changed),
        "rows_removed": sum(uid_hits.values()),
        "rows_removed_by_file": rows_by_file,
        "verification_remaining_rows": 0,
        "backup_root": str(backup_root),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
