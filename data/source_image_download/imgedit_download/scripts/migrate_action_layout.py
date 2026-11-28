#!/usr/bin/env python3
"""Move flat ImgEdit Action images into action/ and repoint B/05, C/05, C/06.

Run once from this repository:
    python3 -B imgedit_download/scripts/migrate_action_layout.py

Inputs: existing Action download plan, image files, and six published JSONL files.
Outputs: source_images/action/, target_images/action/, updated B/05–C/06 JSONL.
The original B/04 fields, download plan, receipts, and group records are kept.
Files are first hard-linked into the new directories, then records are switched,
then flat links are removed. Re-running resumes an interrupted migration.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

PROJECT = Path('/home/featurize/work/t2i_10_concept_grounded_face_edit')
DOWNLOAD = PROJECT / 'data/source_image_download/imgedit_download'
IMAGE_ROOT = DOWNLOAD / 'outputs'
COARSE = PROJECT / 'data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing'
CROOT = PROJECT / 'src/dataset_collection/C_image_processing'
FILES = [
    COARSE / '05_post_processing/outputs/00_resolve_local_path/imgedit/imgedit/action/hc_labeled.jsonl',
    CROOT / '05_filter_src_image/outputs/01_resolution_measuring/imgedit/imgedit/action/hc_labeled.jsonl',
    CROOT / '05_filter_src_image/outputs/02_aesthetic_scoring/imgedit/imgedit/action/hc_labeled.jsonl',
    CROOT / '06_match_src_image_instruction/outputs/01_classify_edit_taxonomy/imgedit/imgedit/action/hc_labeled.jsonl',
    CROOT / '06_match_src_image_instruction/outputs/02_judge_image_quality/imgedit/imgedit/action/hc_labeled.jsonl',
    CROOT / '06_match_src_image_instruction/outputs/03_judge_and_fix_forward/imgedit/imgedit/action/hc_labeled.jsonl',
]
EXPECTED_RECORDS = 150570


def rows(path):
    with path.open() as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def action_ref(value):
    if not isinstance(value, str):
        return value
    prefix = ''
    ref = value
    root = str(IMAGE_ROOT) + '/'
    if value.startswith(root):
        prefix, ref = root, value[len(root):]
    parts = Path(ref).parts
    if len(parts) == 2 and parts[0] in ('source_images', 'target_images'):
        return prefix + parts[0] + '/action/' + parts[1]
    return value


def change_tree(value):
    if isinstance(value, dict):
        return {key: change_tree(item) for key, item in value.items()}
    if isinstance(value, list):
        return [change_tree(item) for item in value]
    return action_ref(value)


def expected_names():
    plan = json.loads((DOWNLOAD / 'data/image_pair_download_plan.json').read_text())
    names = {'source_images': set(), 'target_images': set()}
    groups = [g for g in plan['groups'] if g['name'].startswith('action_')]
    if len(groups) != 4 or sum(g['records'] for g in groups) != EXPECTED_RECORDS:
        raise RuntimeError('Unexpected Action plan scope')
    for group in groups:
        for need in rows(Path(group['need_file'])):
            for ref in need['paths']:
                parts = Path(ref).parts
                if len(parts) != 2 or parts[0] not in names:
                    raise RuntimeError('Unexpected Action plan path: ' + ref)
                names[parts[0]].add(parts[1])
    return names


def check_image_layout(names):
    for role, expected in names.items():
        base = IMAGE_ROOT / role
        flat = {entry.name for entry in os.scandir(base) if entry.is_file(follow_symlinks=False)}
        nested = base / 'action'
        grouped = ({entry.name for entry in os.scandir(nested) if entry.is_file(follow_symlinks=False)}
                   if nested.is_dir() else set())
        if (flat | grouped) != expected or flat & grouped != set() and any(
                (base / name).stat().st_ino != (nested / name).stat().st_ino for name in flat & grouped):
            raise RuntimeError('Unexpected/mismatched Action image files in ' + role)
        print(role, 'expected', len(expected), 'flat', len(flat), 'action_dir', len(grouped), flush=True)


def stage_records(stage):
    ids = None
    staged = []
    for index, source in enumerate(FILES):
        if not source.is_file():
            raise RuntimeError('Missing published stage: ' + str(source))
        target = stage / f'{index}.jsonl'
        seen = set()
        changed = 0
        with target.open('w') as out:
            for record in rows(source):
                uid = record['uid']
                if uid in seen:
                    raise RuntimeError('Duplicate UID in ' + str(source))
                seen.add(uid)
                updated = change_tree(record)
                if updated != record:
                    changed += 1
                ref = updated.get('real_image_ref')
                if not isinstance(ref, str) or not ref.startswith('source_images/action/'):
                    raise RuntimeError('Unmapped Action source reference: ' + uid)
                out.write(json.dumps(updated, ensure_ascii=False) + '\n')
        if len(seen) != EXPECTED_RECORDS or ids is not None and seen != ids:
            raise RuntimeError('UID scope mismatch in ' + str(source))
        ids = seen
        staged.append((target, source))
        print('staged', index + 1, '/', len(FILES), len(seen), 'rows; changed', changed, flush=True)
    return staged


def link_images(names):
    for role, expected in names.items():
        base = IMAGE_ROOT / role
        grouped = base / 'action'
        grouped.mkdir(exist_ok=True)
        n = 0
        for name in sorted(expected):
            source, target = base / name, grouped / name
            if target.exists():
                if source.exists() and source.stat().st_ino != target.stat().st_ino:
                    raise RuntimeError('Different Action files share name: ' + name)
            elif source.is_file():
                os.link(source, target)
            else:
                raise RuntimeError('Missing Action file: ' + str(source))
            n += 1
            if n % 25000 == 0:
                print(role, 'linked', n, '/', len(expected), flush=True)
        print(role, 'linked', n, '/', len(expected), flush=True)


def publish(staged):
    # Same-filesystem hard-link backups make a failed publication recoverable.
    backups = []
    try:
        for stage, source in staged:
            backup = source.with_suffix('.jsonl.before_action_layout')
            if not backup.exists():
                os.link(source, backup)
            backups.append((backup, source))
            temp = source.with_suffix('.jsonl.tmp_action_layout')
            shutil.copyfile(stage, temp)
            os.replace(temp, source)
            print('published', source, flush=True)
    except Exception:
        for backup, source in backups:
            if backup.exists():
                os.replace(backup, source)
        raise
    return backups


def update_summary():
    path = FILES[0].parents[1] / 'summary.json'
    summary = json.loads(path.read_text())
    summary['action_physical_layout'] = 'source_images/action/ and target_images/action/'
    temp = path.with_suffix('.json.tmp_action_layout')
    temp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    os.replace(temp, path)


def update_previews():
    previews = DOWNLOAD / 'outputs/previews'
    for name in ('imgedit_source_target_review', 'imgedit_non_results_pairs'):
        manifest = previews / (name + '.json')
        page = previews / (name + '.html')
        if not manifest.is_file():
            continue
        data = json.loads(manifest.read_text())
        changes = []
        for row in data:
            if row.get('subset') != 'action':
                continue
            for key in ('source_path', 'target_path', 'source_ref', 'target_ref', 'real_image_ref'):
                old = row.get(key)
                if isinstance(old, str):
                    new = action_ref(old)
                    if new != old:
                        row[key] = new
                        changes.append((old, new))
        if changes:
            manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2))
            if page.is_file():
                text = page.read_text()
                for old, new in changes:
                    text = text.replace(old, new)
                page.write_text(text)
            print('updated preview', name, flush=True)


def remove_flat_links(names):
    for role, expected in names.items():
        base = IMAGE_ROOT / role
        n = 0
        for name in sorted(expected):
            old, new = base / name, base / 'action' / name
            if old.exists():
                if old.stat().st_ino != new.stat().st_ino:
                    raise RuntimeError('Refusing to unlink nonidentical file: ' + str(old))
                old.unlink()
            n += 1
            if n % 25000 == 0:
                print(role, 'unlinked flat', n, '/', len(expected), flush=True)
        print(role, 'unlinked flat', n, '/', len(expected), flush=True)


def main():
    names = expected_names()
    check_image_layout(names)
    with tempfile.TemporaryDirectory(prefix='imgedit_action_layout_') as temp:
        staged = stage_records(Path(temp))
        link_images(names)
        backups = publish(staged)
        update_summary()
        update_previews()
        remove_flat_links(names)
        check_image_layout(names)
        for backup, _ in backups:
            backup.unlink()
    print('Action layout migration complete', flush=True)


if __name__ == '__main__':
    main()
