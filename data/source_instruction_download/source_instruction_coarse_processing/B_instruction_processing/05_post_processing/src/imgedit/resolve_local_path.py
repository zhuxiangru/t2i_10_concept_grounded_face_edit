"""Resolve human-centric B/04 records to download-relative image paths.

Records without the selected natural image are omitted, matching the Pico
B/05 contract used by C/05. Add selects the target; verified multi-turn
selections retain their matched natural image. Other missing images remain null.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import time

from PIL import Image


def rows(path):
    with Path(path).open() as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b''):
            h.update(block)
    return h.hexdigest()


def check_image(item, root, physical_ref=lambda ref: ref):
    ref, receipt = item
    path = root / physical_ref(ref)
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            return ref, 'unsafe_path'
        if not path.is_file():
            return ref, 'missing'
        if path.stat().st_size != receipt['size'] or receipt['size'] <= 0:
            return ref, 'size_mismatch'
        if digest(path) != receipt['sha256']:
            return ref, 'sha256_mismatch'
        with Image.open(path) as image:
            if min(image.size) <= 0:
                return ref, 'invalid_dimensions'
        return ref, None
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        return ref, 'invalid_image:' + str(exc)


def resolve_tree(value, states, root, physical_ref=lambda ref: ref):
    if isinstance(value, dict):
        return {k: resolve_tree(v, states, root, physical_ref) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_tree(v, states, root, physical_ref) for v in value]
    if isinstance(value, str):
        if value not in states:
            raise ValueError('Image missing from plan/receipts: ' + value)
        # C/05 joins this relative reference to its input image root, just as
        # the Pico resolver does. The downloader's output root is that root.
        return physical_ref(value) if states[value] is None else None
    return value


def write_json(path, data):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def real_image_ref(subset, local_images):
    if subset == 'add':
        targets = local_images['tgt_image_ref']
        return targets[0] if targets else None
    return local_images['src_image_ref']


def selected_image_refs(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from selected_image_refs(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key != 'turn_index':
                yield from selected_image_refs(item)


def run(args):
    download = args.download_root.resolve()
    image_root = download / 'outputs'
    archive_root = download / 'archive'
    archived_groups = {p.stem for p in (archive_root / 'outputs/records').glob('*.jsonl')}
    archived_subsets = {p.parent.name for p in (archive_root / 'processed_records/B05/00_resolve_local_path').glob('*/hc_labeled.jsonl')}
    add_groups = {f'results_add_laion_part{part}' for part in (0, 1, 4, 5)}
    if all((image_root / 'records' / f'{group}.jsonl').is_file() for group in add_groups):
        archived_subsets.discard('add')
    restored = {}
    installed_path = download / 'data/multiturn_traceable_restore/installed.json'
    if installed_path.is_file():
        installed = json.loads(installed_path.read_text())
        for subset, expected_hash in installed['selection_sha256'].items():
            selection = download / 'data/multiturn_real_ref_matches' / subset / 'hc_labeled.jsonl'
            if digest(selection) != expected_hash:
                raise ValueError('Installed multi-turn selection changed: ' + subset)
            selected = list(rows(selection))
            restored[subset] = {row['uid']: row for row in selected}
            if len(restored[subset]) != len(selected) or len(selected) != installed['counts'][subset]:
                raise ValueError('Invalid multi-turn selection scope: ' + subset)
        archived_subsets.difference_update(restored)
    # Reuse the downloader's exact mapping, including ordered raw multi-turn inputs.
    sys.path.insert(0, str(download / 'src'))
    from download_image_pairs import local_record, physical_ref
    sys.path.insert(0, str(download / 'scripts'))
    from split_multiturn_real_ref_cases import split_row
    plan_path = download / 'data/image_pair_download_plan.json'
    plan_hash = digest(plan_path)
    plan = json.loads(plan_path.read_text())
    inputs = sorted(args.input_root.glob('*/hc_labeled.jsonl'))
    planned_inputs = {Path(p['path']).resolve(): p for p in plan['input_files']}
    if {p.resolve() for p in inputs} != set(planned_inputs):
        raise ValueError('B/04 input scope does not match download plan')
    hashes = {}
    for path in inputs:
        hashes[str(path)] = digest(path)
        if hashes[str(path)] != planned_inputs[path.resolve()]['sha256']:
            raise ValueError('B/04 changed since download plan: ' + str(path))

    expected, retired_refs, ignored_refs, receipts, reported_missing = set(), set(), set(), {}, {}
    intermediate_records = 0
    for group in plan['groups']:
        need = Path(group['need_file'])
        if digest(need) != group['need_sha256']:
            raise ValueError('Changed needs snapshot: ' + str(need))
        required = {p for row in rows(need) for p in row['paths']}
        if expected & required:
            raise ValueError('Image assigned to multiple groups')
        expected.update(required)
        if (args.subset == 'add' and group['name'] not in add_groups
                or args.subset in restored and not group['name'].startswith('results_' + args.subset + '_')):
            ignored_refs.update(required)
            continue
        base = download / 'logs/image_pairs'
        receipt_path = base / (group['name'] + '.images.json')
        completion = json.loads((base / (group['name'] + '.complete.json')).read_text())
        if digest(receipt_path) != completion['images_sha256']:
            raise ValueError('Changed image receipt: ' + group['name'])
        receipt = json.loads(receipt_path.read_text())
        missing = {p for r in rows(base / (group['name'] + '.missing.jsonl')) for p in r['paths']}
        if set(receipt) | missing != required or set(receipt) & missing:
            raise ValueError('Receipt/missing coverage mismatch: ' + group['name'])
        if group['name'] in archived_groups:
            retired_refs.update(required)
        else:
            receipts.update(receipt)
            reported_missing.update({p: group['name'] for p in missing})
        intermediate_root = archive_root / 'outputs' if group['name'] in archived_groups else image_root
        intermediate = intermediate_root / 'records' / (group['name'] + '.jsonl')
        if group['name'] in archived_groups and not intermediate.is_file():
            raise ValueError('Archived pairing record missing: ' + group['name'])
        if intermediate.exists():
            if digest(intermediate) != group['records_sha256']:
                raise ValueError('Changed intermediate pairing records: ' + group['name'])
            intermediate_records += group['records']

    args.output_root.mkdir(parents=True, exist_ok=True)
    hybrid_selection = download / 'data/hybrid_traceable_selection.jsonl'
    hybrid_uids = None
    if hybrid_selection.is_file():
        hybrid_uids = {row['uid'] for row in rows(hybrid_selection)}
        if len(hybrid_uids) != 2915:
            raise ValueError('Unexpected Hybrid provenance selection size')
    if args.subset in restored:
        # Selection scope is already pinned by the installed SHA-256 above.
        # Verify every image used by retained parents; discarded cases do not
        # contribute to this subset's output and need not be read again.
        selected_refs = {ref for row in restored[args.subset].values()
                         for ref in selected_image_refs(row['local_images'])}
        receipts = {ref: item for ref, item in receipts.items() if ref in selected_refs}
        reported_missing = {ref: group for ref, group in reported_missing.items() if ref in selected_refs}
    states = {p: 'reported_missing' for p in reported_missing}
    started = time.monotonic()
    last = started
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, (ref, error) in enumerate(pool.map(lambda item: check_image(item, image_root, physical_ref), receipts.items()), 1):
            states[ref] = error
            now = time.monotonic()
            if now - last >= 10 or i == len(receipts):
                print(f'[images] {i:,}/{len(receipts):,} ({100*i/len(receipts):.2f}%) elapsed={now-started:.0f}s', flush=True)
                last = now
    # Missing-log entries remain null even if an unrelated/stale file exists there.
    seen, used = set(), set()
    counts = Counter()
    subsets = {}
    staged = []
    for source in inputs:
        subset = source.parent.name
        if args.subset and subset != args.subset:
            continue
        if subset in archived_subsets and subset not in restored:
            print('[records] archived subset skipped: ' + subset, flush=True)
            continue
        target = args.output_root / subset / 'hc_labeled.jsonl'
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix('.jsonl.tmp')
        stat = Counter()
        eligible_uids = set()
        with tmp.open('w') as out:
            for original in rows(source):
                if (original.get('label') or {}).get('is_human_centric') is not True:
                    continue
                uid = original['uid']
                if not uid or uid in seen:
                    raise ValueError('Duplicate/missing UID: ' + str(uid))
                seen.add(uid)
                if 'local_images' in original or 'real_image_ref' in original:
                    raise ValueError('B/04 already has destination fields: ' + uid)
                mapped, required = local_record(original)
                used.update(required)
                if subset in restored:
                    if uid not in restored[subset]:
                        continue
                    mapped = dict(restored[subset][uid])
                    selected_refs = set(selected_image_refs(mapped['local_images']))
                    if any(states.get(ref, 'missing_receipt') is not None for ref in selected_refs):
                        raise ValueError('Restored multi-turn image unavailable: ' + uid)
                else:
                    if subset == 'hybrid' and hybrid_uids is not None and uid not in hybrid_uids:
                        continue
                    mapped['local_images'] = resolve_tree(mapped['local_images'], states, image_root, physical_ref)
                    mapped['real_image_ref'] = real_image_ref(subset, mapped['local_images'])
                unavailable = {p: states[p] for p in required if states[p] is not None}
                mapped['local_image_status'] = {'complete': not unavailable, 'unavailable': unavailable}
                # C/05 measures the selected natural image, including matched
                # intermediate multi-turn targets.
                if mapped['real_image_ref'] is None:
                    stat['real_image_null_records'] += 1
                    continue
                if any(mapped[k] != v for k, v in original.items()):
                    raise ValueError('Original field changed: ' + uid)
                out.write(json.dumps(mapped, ensure_ascii=False) + '\n')
                eligible_uids.add(uid)
                stat['records'] += 1
                stat['complete_records' if not unavailable else 'incomplete_records'] += 1
                stat['sequential_records'] += int(original['relation'] == 'sequential')
        # Independently reread serialized output and compare every retained
        # record's original fields and UID. Null-source records are expected
        # to be absent from this output.
        output_rows = list(rows(tmp))
        if len(output_rows) != stat['records']:
            raise ValueError('Output record count mismatch: ' + subset)
        output_by_uid = {r['uid']: r for r in output_rows}
        if set(output_by_uid) != eligible_uids:
            raise ValueError('Output UID scope mismatch: ' + subset)
        if subset in restored and eligible_uids != set(restored[subset]):
            raise ValueError('Restored UID absent from B/04: ' + subset)
        for before in rows(source):
            if (before.get('label') or {}).get('is_human_centric') is not True:
                continue
            after = output_by_uid.get(before['uid'])
            if after is not None and any(after.get(k) != v for k, v in before.items()):
                raise ValueError('Output serialization verification failed: ' + subset)
        if subset in restored:
            # Validate original B04 fields above before deriving two directions.
            # An intermediate match supplies both a prefix (to_initial) and a
            # suffix (to_final); each retains the original instruction order.
            split_records = [child for parent in output_rows for child in split_row(parent)]
            if len({r['uid'] for r in split_records}) != len(split_records):
                raise ValueError('Duplicate split UID: ' + subset)
            with tmp.open('w') as out:
                for record in split_records:
                    out.write(json.dumps(record, ensure_ascii=False) + '\n')
            if list(rows(tmp)) != split_records:
                raise ValueError('Split output serialization differs: ' + subset)
            stat['parent_records'] = len(output_rows)
            stat['records'] = len(split_records)
            stat['to_initial_records'] = sum(r['multiturn_direction'] == 'to_initial' for r in split_records)
            stat['to_final_records'] = sum(r['multiturn_direction'] == 'to_final' for r in split_records)
            stat['complete_records'] = sum(r['local_image_status']['complete'] for r in split_records)
            stat['incomplete_records'] = len(split_records) - stat['complete_records']
            stat['sequential_records'] = sum(r['relation'] == 'sequential' for r in split_records)
        staged.append((tmp, target))
        subsets[subset] = dict(stat)
        counts.update(stat)
        print('[records] ' + subset + ': ' + json.dumps(dict(stat)), flush=True)
    if (sum(s['selected_records'] for s in planned_inputs.values()) != plan['records']
            or used != expected - retired_refs - ignored_refs):
        raise ValueError('Record/image scope differs from download plan')
    if digest(plan_path) != plan_hash or any(digest(p) != h for p, h in hashes.items()):
        raise ValueError('Inputs changed during B/05 run')
    report = {'totals': dict(counts), 'subsets': subsets,
              'archived_groups': sorted(archived_groups),
              'archived_subsets': sorted(archived_subsets),
              'image_root': str(image_root), 'input_sha256': hashes,
              'plan_sha256': plan_hash, 'intermediate_records_checked': intermediate_records,
              'unique_images': len(states), 'valid_images': sum(v is None for v in states.values()),
              'unavailable_images': dict(Counter(v for v in states.values() if v)),
              'reported_missing_by_group': dict(Counter(reported_missing.values())),
              'validation': 'download receipt size + SHA-256 + Pillow format/dimensions; original fields verified',
              'original_b04_unchanged': True}
    for tmp, target in staged:
        tmp.replace(target)
    suffix = '.' + args.subset if args.subset else ''
    write_json(args.output_root / f'summary{suffix}.json', report)
    write_json(args.output_root / f'unavailable_images{suffix}.json', {p: e for p, e in states.items() if e})
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input-root', required=True, type=Path)
    ap.add_argument('--download-root', required=True, type=Path)
    ap.add_argument('--output-root', required=True, type=Path)
    ap.add_argument('--workers', type=int, default=16)
    ap.add_argument('--subset', choices=['add', 'content_memory', 'content_understanding', 'version_backtracking'],
                    help='Process only this subset, including its image validation')
    args = ap.parse_args()
    if not 1 <= args.workers <= 64:
        ap.error('workers must be 1..64')
    run(args)


if __name__ == '__main__':
    main()
