#!/usr/bin/env python3
"""Prepare, resume and selectively extract ImgEdit B/04 human-centric sources.

CLI entry: bash scripts/download_source_images.sh {prepare,download,status}.

Resumable wget + published SHA-256, consolidated from the old add_part0 entry.
Does not rerun classification or modify B outputs. Optional per-group archive cleanup.
"""
import argparse
import bisect
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import threading
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parents[2]
INPUT = PROJECT / 'data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/04_filter_instruction_llm/outputs/imgedit/imgedit'
PLAN = ROOT / 'data/source_download_plan.json'
REMOTE = ROOT / 'data/singleturn_remote_manifest.json'
NEEDS = ROOT / 'data/need_ids'
ARCHIVES = ROOT / 'data/archives'
IMAGES = ROOT / 'outputs/source_images'
LOGS = ROOT / 'logs/source_images'
STOP = threading.Event()

# Verified against actual tar headers (data/archive_layout_probe.json).
# metadata prefix -> (remote archive basename, tar member prefix)
ALIASES = {
    'replace': ('results_replace_part0', 'results'),
    'results_remove': ('results_remove_part0', 'results_remove'),
    'results_compose_part0': ('results_hybrid_part0', 'results_compose_part0'),
    'results_compose_part2': ('results_hybrid_part2', 'results_compose_part2'),
    'results_compose_part6_fix': ('results_hybrid_part6', 'results_compose_part6_fix'),
    'results_style_transfer_part0_cap36472': ('results_style_transfer_part0', 'results_style_transfer_part0_cap36472'),
    'results_adjust_canny_laion_part2': ('results_adjust_canny_laion_part2', ''),
}


def atomic_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def sha256(path, on_progress=None):
    h = hashlib.sha256()
    processed = 0
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 * 1024**2), b''):
            h.update(block)
            processed += len(block)
            if on_progress:
                on_progress(processed)
    return h.hexdigest()


def fetch_part(entry, partial, log):
    """Keep wget attached to this foreground job and print per-part progress."""
    command = [
        'wget', '--continue', '--tries=20', '--timeout=60',
        '--waitretry=5', '--retry-connrefused', '--progress=dot:giga',
        '--output-document', str(partial), entry['url'],
    ]
    previous = partial.stat().st_size if partial.exists() else 0
    last = time.monotonic()
    with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT) as proc:
        try:
            while True:
                if STOP.is_set():
                    raise InterruptedError('Stopped by user; partial file preserved')
                try:
                    code = proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    code = None
                now = time.monotonic()
                if code is not None or now - last >= 4:
                    size = partial.stat().st_size if partial.exists() else 0
                    rate = max(0, size - previous) / max(now - last, 0.001)
                    percent = 100 * size / entry['size']
                    remaining = max(0, entry['size'] - size)
                    eta = f'{int(remaining/rate)//60}m{int(remaining/rate)%60:02d}s' if rate > 0 else '--'
                    print(f"[download] {partial.name.removesuffix('.partial')} "
                          f"{percent:.1f}%  {size/1024**3:.2f}/{entry['size']/1024**3:.2f} GiB  "
                          f"{rate/1024**2:.1f} MiB/s  ETA {eta}", flush=True)
                    previous, last = size, now
                if code is not None:
                    return code
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def download_part(entry):
    """Resume an archive part and publish it only after size/hash verification."""
    name = Path(entry['path']).name
    final = ARCHIVES / name
    partial = ARCHIVES / (name + '.partial')
    expected = entry['size']

    def state(**fields):
        atomic_json(LOGS / (name + '.status.json'), dict(
            updated_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **fields))

    try:
        if STOP.is_set():
            raise InterruptedError('Stopped by user; partial file preserved')
        if final.exists():
            source = final
        else:
            if partial.exists() and partial.stat().st_size > expected:
                raise RuntimeError('Partial file is larger than the manifest size')
            state(status='downloading', expected_bytes=expected)
            with (LOGS / (name + '.log')).open('a') as log:
                code = fetch_part(entry, partial, log)
            if STOP.is_set():
                raise InterruptedError('Stopped by user; partial file preserved')
            if code:
                raise RuntimeError('wget exited with code ' + str(code))
            source = partial
        actual = source.stat().st_size
        if actual != expected:
            raise RuntimeError(f'Size mismatch: expected {expected}, got {actual}')
        state(status='verifying', expected_bytes=expected, downloaded_bytes=actual)
        print(f"[verify] {name}: checking SHA-256", flush=True)
        last_report = time.monotonic()
        def report_hash(processed):
            nonlocal last_report
            if STOP.is_set():
                raise InterruptedError('Stopped during verification; archive preserved')
            now = time.monotonic()
            if now - last_report >= 4:
                print(f"[verify] {name}: {100*processed/expected:.1f}%", flush=True)
                last_report = now
        actual_hash = sha256(source, report_hash)
        if actual_hash != entry['lfs']['oid']:
            raise RuntimeError('SHA-256 mismatch; preserve file for inspection')
        if source == partial:
            partial.replace(final)
        state(status='complete', expected_bytes=expected, downloaded_bytes=actual, sha256=actual_hash)
        print(name + ': verified', flush=True)
        return True
    except Exception as exc:
        state(status='interrupted' if isinstance(exc, InterruptedError) else 'failed', expected_bytes=expected, error=str(exc))
        print(name + ': ' + str(exc), flush=True)
        return False


def safe_ref(value):
    if not isinstance(value, str) or not value or '\\' in value:
        raise ValueError('Invalid image reference: ' + repr(value))
    p = PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or not p.parts:
        raise ValueError('Unsafe image reference: ' + value)
    return p.as_posix()


@contextmanager
def manager_lock():
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / 'manager.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('A source downloader or plan builder is already running')
        yield


def refresh_remote():
    base = 'https://huggingface.co/api/datasets/sysuyy/ImgEdit'
    with urllib.request.urlopen(base + '/revision/main', timeout=60) as r:
        revision = json.load(r)['sha']
    url = base + '/tree/' + revision + '/Singleturn?recursive=true&limit=1000'
    entries = []
    while url:
        with urllib.request.urlopen(url, timeout=60) as r:
            entries.extend(json.load(r))
            match = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get('Link', ''))
            url = match.group(1) if match else None
    atomic_json(REMOTE, {'repo_id': 'sysuyy/ImgEdit', 'revision': revision, 'entries': entries})


def prepare(refresh=False):
    import pyarrow.parquet as pq
    with manager_lock():
        if refresh or not REMOTE.exists():
            refresh_remote()
        remote = json.loads(REMOTE.read_text())
        archives = defaultdict(list)
        for e in remote['entries']:
            match = re.fullmatch(r'Singleturn/(.+)\.tar\.split\.(\d+)', e['path'])
            if not match:
                continue
            if not e.get('lfs', {}).get('oid'):
                raise ValueError('Missing published SHA-256: ' + e['path'])
            entry = dict(e)
            entry['url'] = 'https://huggingface.co/datasets/sysuyy/ImgEdit/resolve/' + remote['revision'] + '/' + e['path'] + '?download=true'
            archives[match.group(1)].append(entry)
        for name, entries in archives.items():
            entries.sort(key=lambda e: e['path'])
            numbers = [int(e['path'].rsplit('.', 1)[1]) for e in entries]
            if numbers != list(range(len(entries))):
                raise ValueError('Non-contiguous archive parts: ' + name)

        # Action metadata contains basenames only. Recover archive membership
        # from the original parquet files, without reclassifying instructions.
        action_parts = defaultdict(set)
        for p in sorted((ROOT / 'data/parquet').glob('action_part*.parquet')):
            for row in pq.read_table(p, columns=['input_images']).to_pylist():
                if row['input_images']:
                    action_parts[safe_ref(row['input_images'][0])].add(p.stem)

        files = sorted(INPUT.glob('*/hc_labeled.jsonl'))
        expected = {'action', 'add', 'adjust_canny', 'background', 'hybrid', 'remove', 'replace', 'style_transfer'}
        if {p.parent.name for p in files} != expected:
            raise RuntimeError('Expected all eight B/04 subsets; refusing a partial plan')
        by_group = defaultdict(dict)
        per_subset = {}
        sources = []
        uids = set()
        for p in files:
            n = 0
            with p.open() as f:
                for line in f:
                    r = json.loads(line)
                    label = r.get('label') or {}
                    if type(label.get('is_human_centric')) is not bool or r.get('llm_label_missing'):
                        raise ValueError('Missing B label in ' + str(p))
                    if label['is_human_centric'] is not True:
                        continue
                    uid = r.get('uid')
                    if not uid or uid in uids:
                        raise ValueError('Missing or duplicate UID: ' + str(uid))
                    uids.add(uid)
                    ref = safe_ref(r.get('src_image_ref'))
                    if p.parent.name == 'action':
                        options = sorted(action_parts.get(ref, []))
                        if not options:
                            raise ValueError('No action parquet matches ' + ref)
                        group = options[0]
                        member = group.removeprefix('action_') + '/' + ref
                    else:
                        prefix, tail = ref.split('/', 1)
                        group, tar_prefix = ALIASES.get(prefix, (prefix, prefix))
                        member = (tar_prefix + '/' if tar_prefix else '') + tail
                    if group not in archives:
                        raise ValueError('No remote archive for ' + group)
                    item = by_group[group].setdefault(ref, {'src_image_ref': ref, 'tar_member': member, 'uids': []})
                    item['uids'].append(uid)
                    n += 1
            per_subset[p.parent.name] = n
            sources.append({'path': str(p), 'sha256': sha256(p), 'selected_records': n})

        NEEDS.mkdir(parents=True, exist_ok=True)
        groups = []
        all_refs = set()
        for name, refs in sorted(by_group.items()):
            need = NEEDS / (name + '.jsonl')
            tmp = need.with_suffix('.jsonl.tmp')
            with tmp.open('w') as f:
                for ref, item in sorted(refs.items()):
                    if ref in all_refs:
                        raise ValueError('Reference assigned to multiple archives: ' + ref)
                    all_refs.add(ref)
                    f.write(json.dumps(item, ensure_ascii=False) + '\n')
            tmp.replace(need)
            groups.append({'name': name, 'need_file': str(need), 'need_sha256': sha256(need),
                           'unique_images': len(refs), 'records': sum(len(x['uids']) for x in refs.values()),
                           'archive_bytes': sum(x['size'] for x in archives[name]), 'parts': archives[name]})
        # Small action archives first so source images become available sooner.
        groups.sort(key=lambda g: (not g['name'].startswith('action_'), g['archive_bytes'], g['name']))
        plan = {'schema_version': 1, 'repo_id': remote['repo_id'], 'revision': remote['revision'],
                'selection': 'B/04 label.is_human_centric == true', 'records': len(uids),
                'unique_images': len(all_refs), 'per_subset': per_subset, 'input_files': sources,
                'archive_count': len(groups), 'part_count': sum(len(g['parts']) for g in groups),
                'archive_bytes': sum(g['archive_bytes'] for g in groups),
                'image_root': str(IMAGES), 'groups': groups}
        atomic_json(PLAN, plan)
        print(json.dumps({k:v for k,v in plan.items() if k not in ('groups','input_files')}, indent=2))


class SplitReader(io.RawIOBase):
    """Seekable concatenation of uncompressed tar parts; no merged copy."""
    def __init__(self, paths):
        super().__init__()
        self.paths = list(paths)
        self.ends = []
        total = 0
        for p in self.paths:
            total += p.stat().st_size
            self.ends.append(total)
        self.size, self.pos = total, 0
        self.handles = {}

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, offset, whence=0):
        pos = offset if whence == 0 else self.pos + offset if whence == 1 else self.size + offset if whence == 2 else -1
        if pos < 0: raise ValueError('Invalid seek')
        self.pos = pos
        return pos

    def read(self, size=-1):
        if size < 0: size = self.size - self.pos
        size = min(size, max(0, self.size - self.pos))
        out = []
        while size:
            idx = bisect.bisect_right(self.ends, self.pos)
            start = self.ends[idx-1] if idx else 0
            if idx not in self.handles: self.handles[idx] = self.paths[idx].open('rb')
            f = self.handles[idx]
            f.seek(self.pos - start)
            block = f.read(min(size, self.ends[idx] - self.pos))
            if not block: raise EOFError('Unexpected end of archive part')
            self.pos += len(block)
            size -= len(block)
            out.append(block)
        return b''.join(out)

    def close(self):
        for f in self.handles.values(): f.close()
        super().close()


def extract_group(group, archive_dir=None, image_root=None, log_dir=None):
    archive_dir = ARCHIVES if archive_dir is None else archive_dir
    image_root = IMAGES if image_root is None else image_root
    log_dir = LOGS if log_dir is None else log_dir
    need = Path(group['need_file'])
    if sha256(need) != group['need_sha256']:
        raise RuntimeError('Need list changed: ' + str(need))
    with need.open() as f:
        rows = [json.loads(line) for line in f if line.strip()]
    by_member = {safe_ref(r['tar_member']): r for r in rows}
    if len(by_member) != len(rows): raise ValueError('Duplicate tar member mapping')
    seen, written, reused = set(), 0, 0
    image_sizes = {}
    paths = [archive_dir / Path(e['path']).name for e in group['parts']]
    image_root.mkdir(parents=True, exist_ok=True)
    root = image_root.resolve()
    with SplitReader(paths) as stream, tarfile.open(fileobj=stream, mode='r:') as tar:
        for member in tar:
            if STOP.is_set():
                raise KeyboardInterrupt
            name = safe_ref(member.name) if member.name not in ('.','./') else '.'
            row = by_member.get(name)
            if row is None: continue
            if not member.isfile() or member.size <= 0:
                raise RuntimeError('Expected a regular nonempty image: ' + name)
            if name in seen: raise RuntimeError('Duplicate requested tar member: ' + name)
            seen.add(name)
            dest = image_root / safe_ref(row['src_image_ref'])
            if not dest.resolve().is_relative_to(root): raise RuntimeError('Destination escapes image root')
            if dest.exists() and dest.stat().st_size == member.size:
                reused += 1
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + '.partial')
                with tar.extractfile(member) as src, tmp.open('wb') as out:
                    shutil.copyfileobj(src, out, length=1024**2)
                if tmp.stat().st_size != member.size: raise RuntimeError('Short extracted image: ' + name)
                tmp.replace(dest)
                written += 1
            image_sizes[safe_ref(row['src_image_ref'])] = member.size
            if len(seen) % 1000 == 0:
                print(f"[extract] {group['name']}: {100*len(seen)/len(rows):.1f}%  "
                      f"{len(seen)}/{len(rows)} images ready", flush=True)
    missing = [r for r in rows if safe_ref(r['tar_member']) not in seen]
    log_dir.mkdir(parents=True, exist_ok=True)
    missing_file = log_dir / (group['name'] + '.missing.jsonl')
    with missing_file.open('w') as f:
        for row in missing: f.write(json.dumps(row) + '\n')
    result = {'status': 'missing_images' if missing else 'complete', 'group': group['name'],
              'expected_images': len(rows), 'ready_images': len(seen), 'new_images': written,
              'reused_images': reused, 'missing_images': len(missing), 'need_sha256': group['need_sha256']}
    # Publish the receipt before completion, so interrupted cleanup is resumable.
    receipt = log_dir / (group['name'] + '.images.json')
    atomic_json(receipt, image_sizes)
    result['images_sha256'] = sha256(receipt)
    result['archive_parts'] = group['parts']
    atomic_json(log_dir / (group['name'] + '.extract.json'), result)
    return result


def completed_images(group, image_root=None, log_dir=None):
    """Validate the completion receipt and every requested image before deletion/skip."""
    image_root = IMAGES if image_root is None else image_root
    log_dir = LOGS if log_dir is None else log_dir
    try:
        result = json.loads((log_dir / (group['name'] + '.extract.json')).read_text())
        receipt = log_dir / (group['name'] + '.images.json')
        need = Path(group['need_file'])
        if (result.get('status') != 'complete' or result.get('missing_images') != 0
                or result.get('need_sha256') != group['need_sha256']
                or result.get('archive_parts') != group['parts']
                or sha256(need) != group['need_sha256']
                or sha256(receipt) != result.get('images_sha256')):
            return False
        sizes = json.loads(receipt.read_text())
        with need.open() as f:
            refs = {safe_ref(json.loads(line)['src_image_ref']) for line in f if line.strip()}
        if set(sizes) != refs or len(refs) != result.get('expected_images'):
            return False
        root = image_root.resolve()
        for ref, size in sizes.items():
            dest = image_root / safe_ref(ref)
            if (type(size) is not int or size <= 0 or not dest.resolve().is_relative_to(root)
                    or not dest.is_file() or dest.stat().st_size != size):
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def cleanup_group(group):
    if not completed_images(group):
        raise RuntimeError('Refusing archive cleanup: source images not complete: ' + group['name'])
    released = 0
    for entry in group['parts']:
        if STOP.is_set():
            raise KeyboardInterrupt
        path = ARCHIVES / Path(entry['path']).name
        if path.is_symlink():
            raise RuntimeError('Refusing to delete symlink: ' + str(path))
        if path.exists():
            released += path.stat().st_size
            path.unlink()
    print(f"[cleanup] {group['name']}: released {released/1024**3:.2f} GiB", flush=True)
    return released


def run_download(workers, selected=None, cleanup_archives=False):
    with manager_lock():
        plan = json.loads(PLAN.read_text())
        groups = plan['groups']
        if selected:
            groups = [g for g in groups if g['name'] in selected]
            if {g['name'] for g in groups} != set(selected): raise ValueError('Unknown archive selection')
        ARCHIVES.mkdir(parents=True, exist_ok=True)
        IMAGES.mkdir(parents=True, exist_ok=True)
        # Share the old manager lock: existing add_part0 partials must have one writer.
        old_lock = ROOT / 'logs/download_add_part0/download.lock'
        old_lock.parent.mkdir(parents=True, exist_ok=True)
        with old_lock.open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            completed = []
            failures = []
            def state(status, **kw):
                atomic_json(LOGS/'manager.status.json', dict(status=status, pid=os.getpid(),
                            updated_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                            groups_total=len(groups), groups_complete=len(completed), failures=failures, **kw))
            (LOGS/'manager.pid').write_text(str(os.getpid())+'\n')
            state('running')
            try:
                for group_index, g in enumerate(groups, start=1):
                    if STOP.is_set():
                        raise KeyboardInterrupt
                    name = g['name']
                    if completed_images(g):
                        if cleanup_archives:
                            cleanup_group(g)
                        completed.append(name)
                        print(f'[skip] {name}: all source images already ready', flush=True)
                        continue
                    remaining = 0
                    for e in g['parts']:
                        p = ARCHIVES / Path(e['path']).name
                        if not p.exists(): p = p.with_name(p.name + '.partial')
                        remaining += max(0, e['size'] - (p.stat().st_size if p.exists() else 0))
                    # Check each group, allowing earlier archives to be reclaimed.
                    reserve = remaining + g['archive_bytes'] + 2*1024**3
                    if shutil.disk_usage(ARCHIVES).free < reserve:
                        raise RuntimeError('Insufficient space for current group plus worst-case extraction: ' + name)
                    state('downloading', current_group=name)
                    print(f"[group {group_index}/{len(groups)}] {name}: {len(g['parts'])} parts, "
                          f"{g['unique_images']} source images", flush=True)
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        ok = list(pool.map(download_part, g['parts']))
                    if STOP.is_set():
                        raise KeyboardInterrupt
                    if not all(ok):
                        failures.append({'group': name, 'reason': 'download_or_checksum_failed'})
                        continue
                    state('extracting', current_group=name)
                    result = extract_group(g)
                    if result['missing_images']:
                        failures.append({'group': name, 'reason': 'missing_images', 'count': result['missing_images']})
                    else:
                        completed.append(name)
                        if cleanup_archives:
                            cleanup_group(g)
                    print(json.dumps(result), flush=True)
                state('incomplete' if failures else 'complete')
            except BaseException as exc:
                state('interrupted' if isinstance(exc, KeyboardInterrupt) else 'failed', error=str(exc))
                raise
            if failures: raise SystemExit(1)


def status():
    plan = json.loads(PLAN.read_text())
    downloaded = local_bytes = completed_bytes = 0
    for group in plan['groups']:
        local = 0
        for e in group['parts']:
            p = ARCHIVES / Path(e['path']).name
            if not p.exists(): p = p.with_name(p.name+'.partial')
            if p.exists(): local += min(e['size'],p.stat().st_size)
        local_bytes += local
        if completed_images(group):
            completed_bytes += group['archive_bytes']
            downloaded += group['archive_bytes']
        else:
            downloaded += local
    state_file = LOGS/'manager.status.json'
    state = json.loads(state_file.read_text()) if state_file.exists() else {'status':'not_started'}
    pid = state.get('pid')
    if state.get('status') in ('paused', 'interrupted', 'complete', 'failed', 'incomplete'):
        state['process_alive'] = False
    elif pid:
        try:
            args = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
            state['process_alive'] = any(x.endswith(b'download_source_images.py') for x in args)
        except (FileNotFoundError,PermissionError):
            # A sandbox may not expose the host downloader's PID namespace.
            state['process_alive'] = None
            state['process_check'] = 'PID unavailable in this process namespace; verify on the download host'
    print(json.dumps({'manager':state,'records':plan['records'],'unique_images':plan['unique_images'],
                      'archive_bytes':plan['archive_bytes'],'downloaded_archive_bytes':downloaded,
                      'local_archive_bytes':local_bytes, 'completed_archive_bytes':completed_bytes,
                      'remaining_archive_bytes':plan['archive_bytes']-downloaded},indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    subs = ap.add_subparsers(dest='command',required=True)
    p = subs.add_parser('prepare'); p.add_argument('--refresh-remote',action='store_true')
    p = subs.add_parser('download'); p.add_argument('--workers',type=int,default=4)
    p.add_argument('--group',action='append')
    p.add_argument('--cleanup-archives', action='store_true',
                   help='Delete each archive group only after all requested source images are ready')
    subs.add_parser('status')
    args = ap.parse_args()
    if args.command=='prepare': prepare(args.refresh_remote)
    elif args.command=='status': status()
    else:
        if args.cleanup_archives:
            ap.error('Source-only cleanup is disabled. Use scripts/download_source_images.sh for validated source/target pairs.')
        if not 1 <= args.workers <= 8: ap.error('--workers must be between 1 and 8')
        if not PLAN.exists(): ap.error('Run prepare first')
        def request_stop(signum, frame):
            STOP.set()
        signal.signal(signal.SIGINT, request_stop)
        signal.signal(signal.SIGTERM, request_stop)
        try:
            run_download(args.workers,args.group,args.cleanup_archives)
        except KeyboardInterrupt:
            print('已停止，下载分片已保留。重新运行 download 可续传。', flush=True)
            raise SystemExit(130)
        except RuntimeError as exc:
            print(f'下载未完成：{exc}', file=sys.stderr, flush=True)
            raise SystemExit(1)


if __name__=='__main__': main()
