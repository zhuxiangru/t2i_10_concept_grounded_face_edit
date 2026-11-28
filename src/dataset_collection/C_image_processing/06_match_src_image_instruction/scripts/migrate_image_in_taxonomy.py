#!/usr/bin/env python3
"""Offline split of legacy 03 into 03 body check and 04 forward results.

No API calls. Stage 02 is authoritative for all upstream fields.
Missing forward_info without an explicit rejection remains pending.
"""
import argparse
from collections import Counter
import json
import logging
from pathlib import Path
import sqlite3
import sys
import tempfile
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import importlib
_body_stage = importlib.import_module("src.03_classify_image_in_taxonomy")
filter_records = _body_stage.filter_records
from src.taxonomy import TAXONOMY


def records(path, tolerate_tail=False):
    if not Path(path).exists():
        return
    with open(path, encoding='utf-8') as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                if tolerate_tail and not line.endswith('\n'):
                    log.warning('忽略中断残留尾行: %s', path)
                else:
                    raise


def recover(record, old, explicit, thresholds):
    eligible, _, _ = filter_records([record], *thresholds, log_stats=False)
    if not eligible:
        return None
    categories = list(dict.fromkeys(c["category"] for c in record["classify_info"]["categories"]))
    if isinstance(explicit, str) and explicit.strip():
        if len(categories) != 1:
            return None  # 总失败不足以恢复多个类别的独立结论。
        return {"categories": [{"category": categories[0], "in_taxonomy": False, "reason": explicit}],
                "in_taxonomy": False}
    if old and old.get("forward_info"):
        return {"categories": [{"category": c, "in_taxonomy": True,
                                "reason": "Recovered from existing legacy forward_info"}
                               for c in categories], "in_taxonomy": True}
    return None


def migrate(root, legacy_root, thresholds):
    report = {}
    for upstream in sorted((root / '02_judge_image_quality').rglob('hc_labeled.jsonl')):
        relative = upstream.relative_to(root / '02_judge_image_quality')
        if relative.parts[0] not in ('pico-banana-400k', 'gpt-image-edit-1.5m', 'imgedit'):
            continue
        old_path = legacy_root / relative
        out03 = root / '03_classify_image_in_taxonomy' / relative
        out04 = root / '04_judge_and_fix_forward' / relative
        # Never silently overwrite a stage that may have accumulated new paid work.
        if out03.exists() or out04.exists():
            raise FileExistsError(f'Destination already exists: {relative}')
        counts = Counter()
        with tempfile.TemporaryDirectory(prefix='migrate-body-') as directory:
            db = sqlite3.connect(str(Path(directory) / 'index.sqlite'))
            db.execute('CREATE TABLE old (uid TEXT PRIMARY KEY, record TEXT)')
            db.execute('CREATE TABLE failures (uid TEXT PRIMARY KEY, reason TEXT)')
            # Only explicit evidence is harvested from temporary files.
            for path in [*sorted(old_path.parent.glob(old_path.name + '.tmp_*')), old_path]:
                for row in records(path, tolerate_tail=True):
                    uid = row.get('uid')
                    if not uid:
                        continue
                    if path == old_path:
                        db.execute('INSERT OR REPLACE INTO old VALUES (?, ?)',
                                   (uid, json.dumps(row, ensure_ascii=False)))
                    reason = (row.get('classify_info') or {}).get('pre_check_fail_reason')
                    if reason is not None:
                        db.execute('INSERT OR REPLACE INTO failures VALUES (?, ?)', (uid, reason))
                db.commit()
            for target in (out03, out04):
                target.parent.mkdir(parents=True, exist_ok=True)
            tmp03 = out03.with_suffix('.jsonl.migration.tmp')
            tmp04 = out04.with_suffix('.jsonl.migration.tmp')
            with tmp03.open('w', encoding='utf-8') as f03, tmp04.open('w', encoding='utf-8') as f04:
                for row in records(upstream):
                    old_row = db.execute('SELECT record FROM old WHERE uid=?', (row['uid'],)).fetchone()
                    old = json.loads(old_row[0]) if old_row else None
                    explicit = db.execute('SELECT reason FROM failures WHERE uid=?', (row['uid'],)).fetchone()
                    info = recover(row, old, explicit[0] if explicit else None, thresholds)
                    if info is not None:
                        row["image_in_taxonomy"] = info
                        counts["passed" if info["in_taxonomy"] else "failed"] += 1
                    else:
                        eligible, _, _ = filter_records([row], *thresholds, log_stats=False)
                        counts["pending" if eligible else "skipped"] += 1
                    f03.write(json.dumps(row, ensure_ascii=False) + '\n')
                    if old and old.get('forward_info'):
                        row['forward_info'] = old['forward_info']
                        counts['forward_preserved'] += 1
                    f04.write(json.dumps(row, ensure_ascii=False) + '\n')
                    counts['total'] += 1
                for stream in (f03, f04):
                    stream.flush()
                    os.fsync(stream.fileno())
            tmp03.replace(out03)
            tmp04.replace(out04)
            db.close()
        report[str(relative)] = dict(counts)
        print(str(relative), json.dumps(dict(counts)), flush=True)
    report_path = root / '03_classify_image_in_taxonomy' / 'migration_report.json'
    report_path.write_text(json.dumps(dict(thresholds=thresholds, subsets=report), ensure_ascii=False, indent=2) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--outputs', type=Path, default=Path(__file__).resolve().parents[1] / 'outputs')
    parser.add_argument('--legacy_root', type=Path, required=True,
                        help='明确指定要迁移的旧结果目录')
    parser.add_argument('--min_short_side', type=int, default=512)
    parser.add_argument('--min_aesthetic_clip', type=float, default=5)
    parser.add_argument('--min_aesthetic_portrait', type=float, default=6)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    migrate(args.outputs, args.legacy_root,
            [args.min_short_side, args.min_aesthetic_clip, args.min_aesthetic_portrait])
