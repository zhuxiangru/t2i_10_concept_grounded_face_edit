#!/usr/bin/env python3
"""Clear forward_info for non-unanimous Sonnet-cohort rows in active 06/04 files."""
import argparse
import json
import os
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT / "outputs/04_judge_and_fix_forward/imgedit/imgedit"
AUDIT = ROOT / "outputs/manual/sonnet_minimax_reaudit_20261109/audit_canonical.jsonl"
SUBSETS = ("action", "add", "adjust_canny")
EXPECTED_DISTRIBUTION = {3: 23544, 2: 588, 1: 243, 0: 204}


def load_cohort():
    uids = set()
    with AUDIT.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                uid = json.loads(line).get("uid")
                if uid:
                    uids.add(uid)
    if len(uids) != 24579:
        raise RuntimeError(f"expected 24579 unique cohort UIDs, found {len(uids)}")
    return uids


def pass_vote_count(record):
    votes = record.get("forward_info", {}).get("judge_info", {}).get("model_votes", [])
    if len(votes) != 3 or len({vote.get("model") for vote in votes}) != 3:
        raise RuntimeError(f"{record.get('uid')}: expected three distinct model votes")
    return sum(vote.get("verdict") == "pass" for vote in votes)


def collect_targets(cohort):
    selected = {}
    distribution = Counter()
    by_subset = Counter()
    found = Counter()
    snapshots = {}

    for subset in SUBSETS:
        path = OUTPUT_ROOT / subset / "hc_labeled.jsonl"
        print(f"Scanning current 06/04 {subset} output...", flush=True)
        if not path.is_file():
            raise RuntimeError(f"missing active 06/04 output: {path}")
        stat = path.stat()
        snapshots[path] = (stat.st_size, stat.st_mtime_ns)
        with path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                record = json.loads(line)
                uid = record.get("uid")
                if uid not in cohort:
                    continue
                found[uid] += 1
                votes = pass_vote_count(record)
                distribution[votes] += 1
                if votes < 3:
                    by_subset[subset] += 1
                    selected[uid] = {
                        "uid": uid,
                        "subset": subset,
                        "source_line": line_number,
                        "pass_votes": votes,
                        "forward_verdict": record.get("forward_info", {}).get("summary", {}).get("forward_verdict"),
                        "instruction": record.get("forward_info", {}).get("summary", {}).get("instruction"),
                    }
        stat_after = path.stat()
        if (stat_after.st_size, stat_after.st_mtime_ns) != snapshots[path]:
            raise RuntimeError(f"source changed while being scanned: {path}")

    missing = cohort - set(found)
    duplicates = [uid for uid, count in found.items() if count != 1]
    if missing or duplicates:
        raise RuntimeError(f"cohort coverage error: missing={len(missing)}, duplicate={len(duplicates)}")
    actual = {votes: distribution[votes] for votes in range(4)}
    if actual != EXPECTED_DISTRIBUTION:
        raise RuntimeError(f"vote distribution changed since the reviewed count: {actual}")
    if len(selected) != 1035:
        raise RuntimeError(f"expected 1035 non-3/3 rows, found {len(selected)}")
    return selected, actual, dict(by_subset), snapshots


def write_cleared_temp(path, selected_uids):
    cleared = 0
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with path.open("rb") as source, os.fdopen(fd, "wb") as target:
            for line in source:
                if line.strip() and json.loads(line).get("uid") in selected_uids:
                    record = json.loads(line)
                    if "forward_info" not in record:
                        raise RuntimeError(f"{record.get('uid')}: forward_info already missing")
                    record.pop("forward_info")
                    target.write((json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))
                    cleared += 1
                else:
                    target.write(line)
        return Path(temp_name), cleared
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up files and clear forward_info for 1035 rows")
    parser.add_argument("--run-dir", type=Path, help="Reuse a prior run directory with verified backups")
    args = parser.parse_args()

    cohort = load_cohort()
    selected, distribution, by_subset, snapshots = collect_targets(cohort)
    report = {
        "cohort_records": len(cohort),
        "pass_vote_distribution": {f"{votes}/3": distribution[votes] for votes in range(4)},
        "rows_to_clear": len(selected),
        "rows_to_clear_by_subset": by_subset,
        "mode": "apply" if args.apply else "dry-run",
    }
    if not args.apply:
        report["sample_uids"] = list(sorted(selected))[:10]
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = args.run_dir or ROOT / "manual" / f"remove_low_vote_sonnet_cohort_{stamp}"
    backup_root = run_dir / "backup/imgedit/imgedit"
    run_dir.mkdir(parents=True, exist_ok=args.run_dir is not None)
    grouped = {subset: {uid for uid, item in selected.items() if item["subset"] == subset}
               for subset in SUBSETS}
    temps = {}
    backups = {}
    removed_counts = {}
    ids_path = run_dir / "cleared_ids.jsonl"
    with ids_path.open("w", encoding="utf-8") as stream:
        for uid in sorted(selected):
            stream.write(json.dumps(selected[uid], ensure_ascii=False) + "\n")
    print(f"Validated {len(cohort)} cohort rows; clearing {len(selected)} forward_info fields.", flush=True)
    try:
        for subset in SUBSETS:
            print(f"Preparing {subset} backup and replacement...", flush=True)
            path = OUTPUT_ROOT / subset / "hc_labeled.jsonl"
            stat = path.stat()
            expected_snapshot = snapshots[path]
            if (stat.st_size, stat.st_mtime_ns) != expected_snapshot:
                raise RuntimeError(f"source changed after validation: {path}")

            backup = backup_root / subset / path.name
            backup.parent.mkdir(parents=True, exist_ok=True)
            if backup.exists():
                backup_stat = backup.stat()
                if (backup_stat.st_size, backup_stat.st_mtime_ns) != expected_snapshot:
                    raise RuntimeError(f"existing backup does not match current source metadata: {backup}")
            else:
                shutil.copy2(path, backup)
            backups[path] = backup
            temp, cleared = write_cleared_temp(path, grouped[subset])
            if cleared != len(grouped[subset]):
                temp.unlink(missing_ok=True)
                raise RuntimeError(f"{subset}: expected to clear {len(grouped[subset])}, cleared {cleared}")
            temps[path] = temp
            removed_counts[subset] = cleared

        for path, temp in temps.items():
            path_stat = path.stat()
            expected_snapshot = snapshots[path]
            if (path_stat.st_size, path_stat.st_mtime_ns) != expected_snapshot:
                raise RuntimeError(f"source changed before replacement: {path}")
        for path, temp in temps.items():
            os.replace(temp, path)
    except BaseException:
        for path, backup in backups.items():
            if backup.exists():
                shutil.copy2(backup, path)
        for temp in temps.values():
            temp.unlink(missing_ok=True)
        raise

    report.update({
        "forward_info_cleared": sum(removed_counts.values()),
        "forward_info_cleared_by_subset": removed_counts,
        "backup_dir": str(backup_root),
        "cleared_ids_file": str(run_dir / "cleared_ids.jsonl"),
    })
    (run_dir / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
