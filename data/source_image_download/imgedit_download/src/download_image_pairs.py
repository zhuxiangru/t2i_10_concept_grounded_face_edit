#!/usr/bin/env python3
"""Download B/04 human-centric image pairs, preserving complete multi-turn sequences."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import fcntl
import hashlib
import json
from pathlib import Path
import re
import shutil
import signal
import tarfile
import time
import urllib.request
import uuid

import download_source_images as transport

ROOT = transport.ROOT
INPUT = transport.INPUT
ARCHIVES = transport.ARCHIVES
OUTPUT = ROOT / 'outputs'
LOGS = ROOT / 'logs/image_pairs'
PLAN = ROOT / 'data/image_pair_download_plan.json'
SNAPSHOTS = ROOT / 'data/image_pair_plans'
SINGLE_MANIFEST = transport.REMOTE
MULTI_MANIFEST = ROOT / 'data/multiturn_remote_manifest.json'
SUBSETS = {'action', 'add', 'adjust_canny', 'background', 'hybrid', 'remove',
           'replace', 'style_transfer', 'content_memory', 'content_understanding',
           'version_backtracking'}
safe_ref = transport.safe_ref
sha256 = transport.sha256
atomic_json = transport.atomic_json
STOP = transport.STOP


@contextmanager
def lock_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Another job holds ' + str(path) + '; stop it before switching download modes')
        yield


def read_jsonl(path):
    with Path(path).open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w') as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    tmp.replace(path)


def remote_archives(refresh=False):
    # Keep the revision pinned to the existing single-turn downloads.
    single = json.loads(SINGLE_MANIFEST.read_text())
    if refresh or not MULTI_MANIFEST.exists():
        entries = []
        url = ('https://huggingface.co/api/datasets/sysuyy/ImgEdit/tree/' +
               single['revision'] + '/Multiturn?recursive=true&limit=1000')
        while url:
            with urllib.request.urlopen(url, timeout=60) as response:
                entries.extend(json.load(response))
                match = re.search(r'<([^>]+)>;\s*rel="next"', response.headers.get('Link', ''))
                url = match.group(1) if match else None
        atomic_json(MULTI_MANIFEST, dict(repo_id=single['repo_id'], revision=single['revision'], entries=entries))
    multi = json.loads(MULTI_MANIFEST.read_text())
    if multi['revision'] != single['revision']:
        raise ValueError('Manifest revisions differ; run prepare --refresh-remote')
    archives = defaultdict(list)
    for entry in single['entries'] + multi['entries']:
        match = re.fullmatch(r'(Singleturn|Multiturn)/(.+)\.tar\.split\.(\d+)', entry['path'])
        if not match:
            continue
        if not entry.get('lfs', {}).get('oid') or entry['size'] <= 0:
            raise ValueError('Missing size or SHA-256: ' + entry['path'])
        e = dict(entry)
        e['url'] = ('https://huggingface.co/datasets/sysuyy/ImgEdit/resolve/' +
                    single['revision'] + '/' + entry['path'] + '?download=true')
        archives[match[2]].append(e)
    for name, parts in archives.items():
        parts.sort(key=lambda e: int(e['path'].rsplit('.', 1)[1]))
        if [int(e['path'].rsplit('.', 1)[1]) for e in parts] != list(range(len(parts))):
            raise ValueError('Non-contiguous or duplicate archive parts: ' + name)
    return single, archives


def image_list(value):
    if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value):
        raise ValueError('Expected a list of image references')
    return [safe_ref(v) for v in value]


def local_record(record):
    """Keep original metadata and ordered turns; add paths relative to outputs/."""
    required = {}

    def image(ref, role):
        ref = safe_ref(ref)
        path = ('source_images/' if role == 'src' else 'target_images/') + ref
        required[path] = ref
        return path

    def images(refs, role):
        return [image(ref, role) for ref in image_list(refs)]

    local = {'src_image_ref': image(record['src_image_ref'], 'src'),
             'tgt_image_ref': images(record.get('tgt_image_ref', []), 'tgt')}
    if record.get('relation') == 'sequential':
        turns = record.get('source_info', {}).get('raw', {}).get('data')
        if not isinstance(turns, list) or not turns:
            raise ValueError('Sequential record has no raw ordered turns: ' + record['uid'])
        if [t['prompt'] for t in turns] != record['instructions']:
            raise ValueError('Turn/instruction order mismatch: ' + record['uid'])
        local['turns'] = [dict(turn_index=i,
                               input_images=images(turn['input_images'], 'src'),
                               output_images=images(turn['output_images'], 'tgt'))
                          for i, turn in enumerate(turns)]
        intermediates = record.get('intermediate_images')
        if not isinstance(intermediates, list) or len(intermediates) != len(turns):
            raise ValueError('Intermediate image order missing: ' + record['uid'])
        local['intermediate_images'] = [image(ref, 'tgt') if ref is not None else None
                                        for ref in intermediates]
        local['final_image_ref'] = image(record['final_image_ref'], 'tgt')
        if not any(t['output_images'] for t in local['turns']):
            raise ValueError('Sequential record has no target images: ' + record['uid'])
    else:
        if record.get('relation') != 'single' or not local['tgt_image_ref']:
            raise ValueError('Unsupported relation or missing target: ' + record['uid'])
        # Preserve additional single-turn inputs if present (rather than silently dropping them).
        info = record.get('source_info', {})
        local['input_images'] = images(info.get('input_images', [record['src_image_ref']]), 'src')
        local['output_images'] = images(info.get('output_images', record['tgt_image_ref']), 'tgt')
    return dict(record, local_images=local), required


def physical_ref(path):
    """Map legacy flat Action plan paths to their physical subdirectory.

    The immutable download plan and receipts keep the original flat logical
    references. All selected root-level images belong to Action; other
    datasets already have a directory component and are left unchanged.
    """
    path = safe_ref(path)
    parts = Path(path).parts
    if len(parts) == 2 and parts[0] in ('source_images', 'target_images'):
        return parts[0] + '/action/' + parts[1]
    return path


def archive_member(ref, action_group=None):
    if action_group:
        return action_group, action_group.removeprefix('action_') + '/' + ref
    prefix, tail = ref.split('/', 1)
    group, prefix = transport.ALIASES.get(prefix, (prefix, prefix))
    # Verified against the pinned remote tar header; see multiturn_archive_layout_probe.json.
    if group == 'results_content_understanding_part2':
        prefix = 'mnt/data/lzj/codes/shitedit_comfyui/results_content_understanding_part2'
    return group, (prefix + '/' if prefix else '') + tail


def prepare(refresh=False):
    import pyarrow.parquet as pq
    with lock_file(LOGS / 'manager.lock'):
        remote, archives = remote_archives(refresh)
        files = sorted(INPUT.glob('*/hc_labeled.jsonl'))
        if {p.parent.name for p in files} != SUBSETS:
            raise ValueError('Expected all eleven B/04 subsets; refusing to omit or silently include unknown subsets')
        action_parts = defaultdict(set)
        for p in sorted((ROOT / 'data/parquet').glob('action_part*.parquet')):
            for batch in pq.ParquetFile(p).iter_batches(columns=['input_images', 'output_images']):
                for row in batch.to_pylist():
                    for ref in row['input_images'] + row['output_images']:
                        action_parts[safe_ref(ref)].add(p.stem)
        snapshot = SNAPSHOTS / uuid.uuid4().hex
        snapshot.mkdir(parents=True)
        needs, owners = defaultdict(dict), {}
        counts, sources, uids = defaultdict(int), [], set()
        with ExitStack() as stack:
            handles = {}
            for p in files:
                n = 0
                before = sha256(p)
                for record in read_jsonl(p):
                    label = record.get('label') or {}
                    if type(label.get('is_human_centric')) is not bool or record.get('llm_label_missing'):
                        raise ValueError('Missing B/04 label: ' + str(p))
                    if not label['is_human_centric']:
                        continue
                    uid = record.get('uid')
                    if not uid or uid in uids:
                        raise ValueError('Missing or duplicate UID: ' + str(uid))
                    uids.add(uid)
                    output, refs = local_record(record)
                    action_group = None
                    if p.parent.name == 'action':
                        options = set.intersection(*(action_parts[ref] for ref in refs.values()))
                        if not options:
                            raise ValueError('No action archive contains all images: ' + uid)
                        action_group = sorted(options)[0]
                    mapped = {path: archive_member(ref, action_group) for path, ref in refs.items()}
                    groups = {g for g, _ in mapped.values()}
                    if len(groups) != 1:
                        raise ValueError('Record spans archives; cannot clean up independently: ' + uid)
                    group = groups.pop()
                    if group not in archives:
                        raise ValueError('No remote archive: ' + group)
                    for path, (g, member) in mapped.items():
                        if path in owners and owners[path] != (g, member):
                            raise ValueError('Destination maps to multiple archives: ' + path)
                        owners[path] = (g, member)
                        needs[g].setdefault(member, set()).add(path)
                    if group not in handles:
                        handles[group] = stack.enter_context((snapshot / (group + '.records.jsonl')).open('w'))
                    handles[group].write(json.dumps(output, ensure_ascii=False) + '\n')
                    counts[group] += 1
                    n += 1
                if sha256(p) != before:
                    raise RuntimeError('B/04 changed during preparation: ' + str(p))
                sources.append(dict(path=str(p), sha256=before, selected_records=n))
        groups = []
        for name, members in needs.items():
            need = snapshot / (name + '.needs.jsonl')
            records = snapshot / (name + '.records.jsonl')
            write_jsonl(need, (dict(member=m, paths=sorted(paths)) for m, paths in sorted(members.items())))
            groups.append(dict(name=name, need_file=str(need), need_sha256=sha256(need),
                               records_file=str(records), records_sha256=sha256(records), records=counts[name],
                               unique_images=sum(len(p) for p in members.values()),
                               archive_bytes=sum(e['size'] for e in archives[name]), parts=archives[name]))
        groups.sort(key=lambda g: (not g['name'].startswith('action_'), g['archive_bytes'], g['name']))
        plan = dict(schema_version=2, selection='B/04 label.is_human_centric == true',
                    repo_id=remote['repo_id'], revision=remote['revision'], records=len(uids),
                    source_images=sum(p.startswith('source_images/') for p in owners),
                    target_images=sum(p.startswith('target_images/') for p in owners),
                    unique_images=len(owners), input_files=sources, groups=groups,
                    archive_bytes=sum(g['archive_bytes'] for g in groups), output_root=str(OUTPUT))
        atomic_json(PLAN, plan)
        print(json.dumps({k:v for k,v in plan.items() if k not in ('groups', 'input_files')}, indent=2))


def destination(path, root=None):
    root = OUTPUT if root is None else root
    path = physical_ref(path)
    if path.split('/')[0] not in ('source_images', 'target_images'):
        raise ValueError('Invalid image destination: ' + path)
    dest = root / path
    if not dest.resolve().is_relative_to(root.resolve()) or dest.is_symlink():
        raise ValueError('Image destination escapes output directory: ' + path)
    return dest


def load_group(group):
    for field, digest in (('need_file', 'need_sha256'), ('records_file', 'records_sha256')):
        if sha256(Path(group[field])) != group[digest]:
            raise ValueError('Plan snapshot changed: ' + group[field])
    members, paths = {}, set()
    for row in read_jsonl(group['need_file']):
        member = safe_ref(row['member'])
        if member in members or not row['paths']:
            raise ValueError('Duplicate or empty archive requirement: ' + member)
        for path in row['paths']:
            destination(path)
            if path in paths:
                raise ValueError('Duplicate output path: ' + path)
            paths.add(path)
        members[member] = row['paths']
    used, uids = set(), set()
    for record in read_jsonl(group['records_file']):
        rebuilt, required = local_record(record)
        if rebuilt['local_images'] != record['local_images'] or record['uid'] in uids:
            raise ValueError('Invalid pairing or duplicate UID')
        uids.add(record['uid'])
        used.update(required)
    if used != paths or len(uids) != group['records'] or len(paths) != group['unique_images']:
        raise ValueError('Record/image requirements do not match')
    return members


def group_output_root(group):
    archived = ROOT / 'archive/outputs'
    return archived if (archived / 'records' / (group['name'] + '.jsonl')).is_file() else OUTPUT


def output_records(group):
    return group_output_root(group) / 'records' / (group['name'] + '.jsonl')


def signature(group):
    return {k:group[k] for k in ('need_sha256', 'records_sha256', 'parts')}


def check_complete(group, deep=True):
    try:
        result = json.loads((LOGS / (group['name'] + '.complete.json')).read_text())
        if result['status'] != 'complete' or result['signature'] != signature(group):
            return False
        output_root = group_output_root(group)
        needs = load_group(group)
        if sha256(output_records(group)) != group['records_sha256']:
            return False
        receipt = LOGS / (group['name'] + '.images.json')
        if sha256(receipt) != result['images_sha256']:
            return False
        images = json.loads(receipt.read_text())
        if set(images) != {p for paths in needs.values() for p in paths}:
            return False
        for path, info in images.items():
            if STOP.is_set():
                raise InterruptedError('Stopped while checking images')
            dest = destination(path, output_root)
            if not dest.is_file() or info['size'] <= 0 or dest.stat().st_size != info['size']:
                return False
            if deep and sha256(dest) != info['sha256']:
                return False
        return True
    except InterruptedError:
        raise
    except (OSError, ValueError, KeyError, TypeError):
        return False


def extract_group(group):
    needs = load_group(group)
    seen, images = set(), {}
    paths = [ARCHIVES / Path(e['path']).name for e in group['parts']]
    LOGS.mkdir(parents=True, exist_ok=True)
    atomic_json(LOGS / (group['name'] + '.complete.json'), dict(status='extracting'))
    # Do not leave an old pairing manifest at the ready-output location during repair.
    previous_records = output_records(group)
    if previous_records.exists():
        previous_records.replace(LOGS / (group['name'] + '.previous_records.jsonl'))
    last_report = time.monotonic()
    with transport.SplitReader(paths) as stream, tarfile.open(fileobj=stream, mode='r:') as tar:
        for member in tar:
            if STOP.is_set():
                raise InterruptedError('Stopped during extraction; archives preserved')
            name = safe_ref(member.name) if member.name not in ('.', './') else '.'
            if name not in needs:
                continue
            if name in seen or not member.isfile() or member.size <= 0:
                raise ValueError('Duplicate or invalid required member: ' + name)
            seen.add(name)
            destinations = [destination(p) for p in needs[name]]
            first = destinations[0]
            first.parent.mkdir(parents=True, exist_ok=True)
            tmp = first.with_name(first.name + '.partial')
            digest = hashlib.sha256()
            with tar.extractfile(member) as source, tmp.open('wb') as out:
                for block in iter(lambda: source.read(1024**2), b''):
                    if STOP.is_set():
                        raise InterruptedError('Stopped during extraction; archives preserved')
                    out.write(block)
                    digest.update(block)
            if tmp.stat().st_size != member.size:
                raise ValueError('Short extracted image: ' + name)
            expected_hash = digest.hexdigest()
            for path, dest in zip(needs[name], destinations):
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not (dest.is_file() and dest.stat().st_size == member.size and sha256(dest) == expected_hash):
                    if dest == first:
                        # Publish first last, keeping the temporary source for other destinations.
                        continue
                    copy = dest.with_name(dest.name + '.partial')
                    shutil.copyfile(tmp, copy)
                    copy.replace(dest)
                images[path] = dict(size=member.size, sha256=expected_hash)
            if first.is_file() and first.stat().st_size == member.size and sha256(first) == expected_hash:
                tmp.unlink()
            else:
                tmp.replace(first)
            images[needs[name][0]] = dict(size=member.size, sha256=expected_hash)
            if time.monotonic() - last_report >= 4:
                print(f"[extract] {group['name']}: {len(seen)}/{len(needs)} requested members", flush=True)
                last_report = time.monotonic()
    missing = [dict(member=m, paths=paths) for m, paths in needs.items() if m not in seen]
    write_jsonl(LOGS / (group['name'] + '.missing.jsonl'), missing)
    receipt = LOGS / (group['name'] + '.images.json')
    atomic_json(receipt, images)
    result = dict(status='missing_images' if missing else 'complete', signature=signature(group),
                  ready_images=len(images), missing_images=sum(len(r['paths']) for r in missing),
                  records=group['records'], images_sha256=sha256(receipt))
    if not missing:
        output = output_records(group)
        output.parent.mkdir(parents=True, exist_ok=True)
        tmp = output.with_suffix('.jsonl.tmp')
        shutil.copyfile(group['records_file'], tmp)
        tmp.replace(output)
    atomic_json(LOGS / (group['name'] + '.complete.json'), result)
    return result


def cleanup_group(group):
    # Check all source/target hashes and the published paired records before any deletion.
    if not check_complete(group):
        raise RuntimeError('Refusing cleanup: image pairs or records incomplete: ' + group['name'])
    released = 0
    for entry in group['parts']:
        if STOP.is_set():
            raise InterruptedError('Stopped during cleanup; completed pairs preserved')
        path = ARCHIVES / Path(entry['path']).name
        if path.is_symlink():
            raise ValueError('Refusing archive symlink: ' + str(path))
        if path.exists():
            released += path.stat().st_size
            path.unlink()
    atomic_json(LOGS / (group['name'] + '.cleanup.json'), dict(status='cleaned', signature=signature(group)))
    print(f"[cleanup] {group['name']}: released {released/1024**3:.2f} GiB", flush=True)
    return released


def local_bytes(group):
    total = 0
    for entry in group['parts']:
        path = ARCHIVES / Path(entry['path']).name
        if not path.exists():
            path = path.with_name(path.name + '.partial')
        if path.exists():
            total += min(entry['size'], path.stat().st_size)
    return total


def run_download(workers=4, selected=None, cleanup=True):
    with ExitStack() as stack:
        for path in (LOGS / 'manager.lock', ROOT / 'logs/source_images/manager.lock',
                     ROOT / 'logs/download_add_part0/download.lock'):
            stack.enter_context(lock_file(path))
        plan = json.loads(PLAN.read_text())
        if plan.get('schema_version') != 2:
            raise ValueError('Run pair prepare first; source-only plans cannot authorize cleanup')
        groups = plan['groups']
        if selected:
            groups = [g for g in groups if g['name'] in selected]
            if {g['name'] for g in groups} != set(selected):
                raise ValueError('Unknown archive selection')
        ARCHIVES.mkdir(parents=True, exist_ok=True)
        transport.ARCHIVES, transport.LOGS = ARCHIVES, LOGS
        completed, failures = [], []

        def state(status, **kw):
            atomic_json(LOGS / 'manager.status.json', dict(status=status, updated_at=time.time(),
                        groups_complete=len(completed), groups_total=len(groups), failures=failures, **kw))

        try:
            for group in groups:
                if STOP.is_set():
                    raise InterruptedError('Stopped by user')
                name = group['name']
                state('checking', current_group=name)
                if group_output_root(group) != OUTPUT:
                    if not check_complete(group, deep=False):
                        raise RuntimeError('Archived image pairs are incomplete; refusing to redownload: ' + name)
                    completed.append(name)
                    print('[skip] archived image pairs: ' + name, flush=True)
                    continue
                if check_complete(group):
                    if cleanup:
                        cleanup_group(group)
                    completed.append(name)
                    print('[skip] complete image pairs: ' + name, flush=True)
                    continue
                # New output may occupy twice the archive size if a member has both src/tgt roles.
                required = group['archive_bytes'] - local_bytes(group) + 2*group['archive_bytes'] + 2*1024**3
                if shutil.disk_usage(ARCHIVES).free < required:
                    raise RuntimeError('Insufficient disk space for current group: ' + name)
                load_group(group)
                state('downloading', current_group=name)
                print(f"[group] {name}: {group['records']} records, {len(group['parts'])} parts", flush=True)
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    ok = list(pool.map(transport.download_part, group['parts']))
                if STOP.is_set():
                    raise InterruptedError('Stopped by user')
                if not all(ok):
                    failures.append(dict(group=name, reason='download_or_checksum_failed'))
                    continue
                state('extracting', current_group=name)
                result = extract_group(group)
                if result['missing_images']:
                    failures.append(dict(group=name, reason='missing_images', count=result['missing_images']))
                else:
                    state('validating', current_group=name)
                    if cleanup:
                        cleanup_group(group)
                    elif not check_complete(group):
                        raise RuntimeError('Pair validation failed: ' + name)
                    completed.append(name)
                print(json.dumps(dict(group=name, **{k:v for k,v in result.items() if k != 'signature'})), flush=True)
            state('incomplete' if failures else 'complete')
        except BaseException as exc:
            state('interrupted' if isinstance(exc, (InterruptedError, KeyboardInterrupt)) else 'failed', error=str(exc))
            raise
        if failures:
            raise SystemExit(1)


def status():
    plan = json.loads(PLAN.read_text())
    completed, downloaded, local = [], 0, 0
    for group in plan['groups']:
        size = local_bytes(group)
        local += size
        if check_complete(group, deep=False):
            completed.append(group)
            downloaded += group['archive_bytes']
        else:
            downloaded += size
    state_file = LOGS / 'manager.status.json'
    state = json.loads(state_file.read_text()) if state_file.exists() else dict(status='not_started')
    print(json.dumps(dict(manager=state, records=plan['records'], source_images=plan['source_images'],
                         target_images=plan['target_images'], groups_complete=len(completed),
                         groups_total=len(plan['groups']), complete_records=sum(g['records'] for g in completed),
                         archive_bytes=plan['archive_bytes'], local_archive_bytes=local,
                         downloaded_archive_bytes=downloaded,
                         remaining_archive_bytes=plan['archive_bytes']-downloaded), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('prepare'); p.add_argument('--refresh-remote', action='store_true')
    p = commands.add_parser('download'); p.add_argument('--workers', type=int, default=4)
    p.add_argument('--group', action='append'); p.add_argument('--keep-archives', action='store_true')
    commands.add_parser('status')
    args = parser.parse_args()
    signal.signal(signal.SIGINT, lambda *_: STOP.set())
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    try:
        if args.command == 'prepare':
            prepare(args.refresh_remote)
        elif args.command == 'status':
            status()
        else:
            if not 1 <= args.workers <= 8:
                parser.error('--workers must be between 1 and 8')
            run_download(args.workers, args.group, not args.keep_archives)
    except (InterruptedError, KeyboardInterrupt):
        print('Stopped; incomplete archives preserved. Rerun download to resume.', flush=True)
        raise SystemExit(130)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
