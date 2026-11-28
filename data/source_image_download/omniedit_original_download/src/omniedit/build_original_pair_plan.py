"""Freeze B04 cases without altering instructions. Offline repository snapshots required."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
B04 = ROOT.parents[1] / 'source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/04_filter_instruction_llm/outputs/gpt-image-edit-1.5m/omniedit'
PREFIX_TASK = {'task_obj_add': 'addition', 'task_obj_remove': 'removal', 'task_obj_swap_joint_mask': 'swap', 'task_obj_swap_rand_mask': 'swap', 'task_style': 'style'}

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''): h.update(b)
    return h.hexdigest()

def atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.partial')
    with open(tmp, 'w') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--tree', type=Path, required=True)
    a = p.parse_args()
    planpath = ROOT / 'data/omniedit/plans/frozen_plan.json'
    if planpath.exists():
        plan = json.loads(planpath.read_text())
        for f in plan['inputs'] + plan['artifacts']:
            assert sha(f['path']) == f['sha256'], f"Frozen file changed: {f['path']}"
        print('Existing frozen plan validated; no overwrite'); return
    repo, tree = json.loads(a.repo.read_text()), json.loads(a.tree.read_text())
    names = {x['rfilename'] for x in repo['siblings'] if x['rfilename'].startswith('data/train-') and x['rfilename'].endswith('.parquet')}
    shards = [x for x in tree if x['path'] in names]
    assert len(shards) == len(names) and shards
    assert names == {f'data/train-{i:05d}-of-{len(shards):05d}.parquet' for i in range(len(shards))}
    files = [B04 / branch / 'hc_labeled.jsonl' for branch in ('original','rewrite','complex')]
    tsv = ROOT / 'data/omniedit/need_ids/omniedit.tsv'
    inputs = [{'path': str(f), 'sha256': sha(f)} for f in files + [tsv]]
    tsvmap = dict(line.rstrip().split('\t', 1) for line in tsv.open())
    out = ROOT / 'data/omniedit/manifests'; out.mkdir(parents=True, exist_ok=True)
    handles = {name: (out / (name + '.jsonl.partial')).open('w') for name in ('gie_cases','excluded_cases','unresolved_cases','image_requests')}
    def emit(name, row): handles[name].write(json.dumps(row, ensure_ascii=False) + '\n')
    seen, passed, requests = set(), set(), {}
    counts = collections.Counter(); prefixes = collections.Counter()
    for f in files:
        branch = f.parent.name
        for number, line in enumerate(f.open(), 1):
            row = json.loads(line)
            if row.get('label', {}).get('is_human_centric') is not True: continue
            uid = row['uid']; assert uid not in seen, uid
            seen.add(uid); passed.add(uid)
            oid = Path(row['src_image_ref']).stem
            targets = row['tgt_image_ref']
            if isinstance(targets, str): targets = [targets]
            assert targets and all(Path(t).stem == oid for t in targets), uid
            assert uid in tsvmap and Path(tsvmap[uid]).stem == oid, uid
            rec = {'gie_uid': uid, 'omni_edit_id': oid, 'branch': branch, 'input_file': str(f), 'input_line': number, 'instruction_pair_status': 'unverified', 'gie_record': row}
            prefix = oid.rsplit('_', 1)[0]
            if oid.startswith(('task_attr_mod_', 'task_env_')):
                rec['exclusion_reason'] = 'attribute_or_environment_modification'; emit('excluded_cases', rec); counts['excluded'] += 1; continue
            if prefix not in PREFIX_TASK:
                rec['reason'] = 'unknown_id_prefix'; emit('unresolved_cases', rec); counts['unresolved'] += 1; continue
            emit('gie_cases', rec); counts[branch] += 1
            req = requests.setdefault(oid, {'omni_edit_id': oid, 'expected_task': PREFIX_TASK[prefix], 'prefix': prefix, 'sides': ['src','tgt'], 'gie_uids': [], 'branches': [], 'original_refs': []})
            req['gie_uids'].append(uid)
            if branch not in req['branches']: req['branches'].append(branch)
            req['original_refs'].append({'uid': uid, 'src': row['src_image_ref'], 'tgt': targets})
    assert passed == set(tsvmap), 'B04/TSV UID difference'
    for oid, req in sorted(requests.items()): emit('image_requests', req); prefixes[req['prefix']] += 1
    for name, f in handles.items():
        f.flush(); os.fsync(f.fileno()); f.close()
        os.replace(out / (name + '.jsonl.partial'), out / (name + '.jsonl'))
    for item in inputs: assert sha(item['path']) == item['sha256'], 'Input changed during freeze'
    expected = {'original':175018, 'rewrite':13291, 'complex':39969, 'pairs':186406, 'passed':361594}
    actual = dict(counts, pairs=len(requests), passed=len(passed))
    plan = {'dataset':'TIGER-Lab/OmniEdit-Filtered-1.2M', 'revision':repo['sha'], 'split':'train', 'inputs':inputs, 'counts':actual, 'expected':expected, 'differences':{k:actual[k]-v for k,v in expected.items() if actual[k]!=v}, 'prefix_counts':dict(prefixes), 'shards':sorted(shards,key=lambda x:x['path']), 'artifacts':[{'path':str(out/(n+'.jsonl')), 'sha256':sha(out/(n+'.jsonl'))} for n in handles]}
    atomic(planpath, plan)
    print(json.dumps({k:v for k,v in plan.items() if k not in ('shards','inputs','artifacts')}, indent=2))

if __name__ == '__main__': main()
