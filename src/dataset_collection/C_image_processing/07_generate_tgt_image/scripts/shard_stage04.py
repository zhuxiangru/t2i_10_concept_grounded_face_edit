#!/usr/bin/env python3
"""Prepare/run/verify/merge UID-isolated 04 shards without discarding resume data."""
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import signal
import sys

MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE))
sys.path.insert(0, str(MODULE.parents[2] / 'verifier_skill_refinement/sampling_and_filter'))
import shard_stage03 as common
from scripts.selection_refresh import DEFAULT_THRESHOLDS
from rubric_learning_v10.src.orchestrator.preference import SELECTION_VERSION
loop = importlib.import_module('src.04_loop_generate_until_pass_new')


def bucket(uid, count):
    return int.from_bytes(hashlib.sha256(uid.encode()).digest()[:8], 'big') % count


def lock(stack, path):
    stream = stack.enter_context(path.open('a'))
    try:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit(f'Already running: {path}')
    return stream


def check_sources(m):
    for path, sig in m['source_signatures'].items():
        if common.file_signature(path) != sig:
            raise SystemExit(f'Source changed after prepare: {path}; use a new shard directory.')


def prepare(root, dataset, subset, count):
    if count < 1 or count > 99:
        raise SystemExit('Shard count must be between 1 and 99')
    if (root / 'manifest.json').exists():
        m = common.load_manifest(root)
        check_sources(m)
        if m['shard_count'] != count or m['selection_version'] != SELECTION_VERSION:
            raise SystemExit('Existing shard configuration differs')
        print(f'Reusing {count} shards: {root}')
        return
    if root.exists():
        raise SystemExit(f'Incomplete preparation exists: {root}; use a new SHARD_WORK_ROOT')
    source = MODULE / 'outputs/03_judge_and_select_best' / dataset / subset / 'hc_labeled.jsonl'
    output = MODULE / 'outputs/04_loop_generate_until_pass' / dataset / subset / 'hc_labeled.jsonl'
    if not source.is_file():
        raise SystemExit(f'Missing formal 03 input: {source}')
    paths = [source, output, Path(str(output)+'.resume.jsonl'), Path(str(output)+'.candidate_checkpoint.jsonl')]
    signatures = {str(p): common.file_signature(p) for p in paths}
    root.mkdir(parents=True)
    assignments = {}; counts = [0]*count
    with ExitStack() as stack:
        inputs = []; results = []; resumes = []; checkpoints = []
        for i in range(count):
            d = root / f'shard_{i:04d}'; d.mkdir()
            for streams, name in [(inputs,'input.jsonl'), (results,'results.jsonl'),
                                  (resumes,'results.jsonl.resume.jsonl'),
                                  (checkpoints,'results.jsonl.candidate_checkpoint.jsonl')]:
                streams.append(stack.enter_context((d/name).open('wb')))
        for _, raw, r in common.iter_jsonl_with_raw(source):
            uid = r.get('uid')
            if not isinstance(uid,str) or not uid or uid in assignments:
                raise SystemExit(f'Duplicate/missing UID: {uid}')
            i = bucket(uid,count); assignments[uid]=i; counts[i]+=1
            inputs[i].write(raw.rstrip(b'\n')+b'\n')
        for path, streams in zip(paths[1:], [results,resumes,checkpoints]):
            if not path.exists():continue
            with path.open('rb') as f:
                for raw in f:
                    if not raw.strip():continue
                    try:r=json.loads(raw)
                    except json.JSONDecodeError:
                        if streams is checkpoints:continue  # Same crash-tail handling as runtime.
                        raise
                    i=assignments.get(r.get('uid'))
                    if i is not None:streams[i].write(raw.rstrip(b'\n')+b'\n')
        for streams in (inputs,results,resumes,checkpoints):
            for f in streams:f.flush();os.fsync(f.fileno())
    m = dict(version=1, stage='04', selection_version=SELECTION_VERSION,
             dataset=dataset, subset=subset, shard_count=count, counts=counts,
             input_count=sum(counts), input_file=str(source), output_file=str(output),
             input_signature=signatures[str(source)], output_signature=signatures[str(output)],
             questions_file=str(source), questions_signature=signatures[str(source)],
             source_signatures=signatures)
    check_sources(m)
    (root/'passthrough.jsonl').touch()
    common.atomic_write_json(root/'manifest.json',m)
    print(f'Prepared {count} shards, records per shard: {counts}')


def verify_shard(work_root, shard_index, create_marker=True):
    root=Path(work_root); d=root/f'shard_{shard_index:04d}'
    cfg=json.loads((d/'run_config.json').read_text())
    expected={r['uid']:loop.extract_candidates(r) for _,_,r in common.iter_jsonl_with_raw(d/'input.jsonl')}
    seen=set(); errors=[]
    for _,_,r in common.iter_jsonl_with_raw(d/'results.jsonl'):
        uid=r.get('uid')
        if uid not in expected or uid in seen:raise SystemExit(f'Unexpected/duplicate UID: {uid}')
        seen.add(uid)
        passed,_,_=loop.filter_records([r],cfg['min_short_side'],cfg['min_aesthetic_clip'],cfg['min_aesthetic_portrait'],log_stats=False)
        if passed and not loop.has_complete_field(r,max_images=cfg['max_images'],candidates=expected[uid]):errors.append(uid)
    if errors or seen!=expected.keys():
        raise SystemExit(f'Shard {shard_index+1}: unfinished={len(errors)}, missing={len(expected.keys()-seen)}')
    if create_marker:(d/'complete.ok').write_text(str(len(seen))+'\n')
    print(f'Shard {shard_index+1} verified: {len(seen)} records')


def run_worker(command, env):
    """Keep the shard lock until the worker process group has stopped."""
    def interrupted(signum, frame):
        raise KeyboardInterrupt

    previous = {sig: signal.signal(sig, interrupted)
                for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    child = None
    try:
        child = subprocess.Popen(command, env=env, start_new_session=True)
        return child.wait()
    except KeyboardInterrupt:
        print('Stopping shard and all worker subprocesses...', flush=True)
        raise SystemExit(130)
    finally:
        for sig in previous:
            signal.signal(sig, signal.SIG_IGN)
        try:
            if child is not None:
                # The shell may have exited while its Python worker is still alive.
                try:
                    os.killpg(child.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',choices=['omniedit_original']);p.add_argument('subset',choices=['original','rewrite','complex'])
    p.add_argument('action',choices=['prepare','04','status','merge'])
    p.add_argument('numbers',nargs='*',type=int);a=p.parse_args()
    root=Path(os.environ.get('SHARD_WORK_ROOT', str(MODULE/'outputs/04_loop_generate_until_pass_shards'/a.dataset/a.subset))).resolve()
    root.parent.mkdir(parents=True,exist_ok=True)
    with ExitStack() as stack:
        control=lock(stack,root.parent/(root.name+'.control.lock'))
        if a.action=='prepare':
            if len(a.numbers)!=1:p.error('prepare requires total shard count')
            prepare(root,a.dataset,a.subset,a.numbers[0]);return
        m=common.load_manifest(root)
        if m['dataset']!=a.dataset or m['subset']!=a.subset:p.error('Dataset/subset mismatch')
        if a.action=='status':
            done=[i+1 for i in range(m['shard_count']) if (root/f'shard_{i:04d}/complete.ok').exists()]
            print(f"shards={m['shard_count']} verified={len(done)} pending={[i+1 for i in range(m['shard_count']) if i+1 not in done]} merged={(root/'merged.json').exists()}");return
        if m['selection_version'] != SELECTION_VERSION:
            raise SystemExit('Selection policy changed; prepare a new batch')
        check_sources(m)
        if (root/'merged.json').exists():raise SystemExit('Already merged; prepare a new batch for further runs')
        if a.action=='merge':
            for i in range(m['shard_count']):lock(stack,root/f'shard_{i:04d}/run.lock')
            configs=[json.loads((root/f'shard_{i:04d}/run_config.json').read_text()) for i in range(m['shard_count'])]
            if any(c!=configs[0] for c in configs):raise SystemExit('Shard selection/filter/image-limit configurations differ')
            common.verify_shard=verify_shard
            common.merge(argparse.Namespace(work_root=root));return
        if len(a.numbers)!=2:p.error('04 requires part and total count')
        part,total=a.numbers
        if total!=m['shard_count'] or not 1<=part<=total:p.error('Part/total mismatch')
        d=root/f'shard_{part-1:04d}';lock(stack,d/'run.lock')
        # Release only the control lock: different shards may run simultaneously.
        fcntl.flock(control, fcntl.LOCK_UN)
        env=dict(os.environ,STAGE04_SHARD_INPUT=str(d/'input.jsonl'),STAGE04_SHARD_OUTPUT=str(d/'results.jsonl'),STAGE04_SHARD_CONFIG=str(d/'run_config.json'))
        (d/'complete.ok').unlink(missing_ok=True)
        returncode=run_worker(['bash',str(MODULE/'scripts/run.sh'),a.dataset,a.subset,'04'],env)
        if returncode:raise SystemExit(returncode)
        verify_shard(root,part-1)

if __name__=='__main__':main()
