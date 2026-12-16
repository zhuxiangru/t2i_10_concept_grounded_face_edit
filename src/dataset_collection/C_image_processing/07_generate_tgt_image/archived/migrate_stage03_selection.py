#!/usr/bin/env python3
"""Stopped-run migration: verify selection-only formal changes, refresh shard history, rebase manifest.
Run repeatedly with --budget 8 until complete. No model calls; existing files are backed up.
"""
import argparse
import json
import os
from pathlib import Path
import time
from shard_stage03 import file_signature, atomic_write_json
from reselect_existing import process_file
from scripts.selection_refresh import DEFAULT_THRESHOLDS
from rubric_learning_v10.src.orchestrator.preference import SELECTION_VERSION


def evidence(record):
    info = record.get('select_edited_image_info')
    if isinstance(info, dict):
        for key in ('best', 'best_qualified', 'selected', 'judged_candidates', 'best_tgt_path',
                    'best_tgt_index', 'status', 'selection_version', 'Q_threshold',
                    'C_threshold', 'E_threshold', 'P_threshold'):
            info.pop(key, None)
        for key in ('Q_threshold', 'C_threshold', 'E_threshold', 'P_threshold'):
            (info.get('evaluation_config') or {}).pop(key, None)
        for entry in info.get('results') or []:
            entry.pop('rating', None)
            entry.pop('score', None)
    return record


def migrate(root, budget):
    root = Path(root)
    manifest_path = root / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    state_path = root / ('selection_migration_' + SELECTION_VERSION + '.json')
    state = json.loads(state_path.read_text()) if state_path.exists() else {'done_files': {}, 'offsets': [0,0], 'records': 0}
    if state.get('complete'):
        print('Migration already complete:', root)
        return
    for key in ('input', 'questions'):
        if file_signature(manifest[key+'_file']) != manifest[key+'_signature']:
            raise RuntimeError(key+' changed; migration requires unchanged input/questions')
    output = Path(manifest['output_file'])
    current_signature = file_signature(output)
    if 'current_signature' not in state:
        matches = [p for p in [output, *output.parent.glob(output.name+'.*')] if p.is_file() and file_signature(p)==manifest['output_signature']]
        if not matches:
            raise RuntimeError('No original formal backup matching manifest signature')
        state.update(current_signature=current_signature, original=str(matches[0]), original_signature=manifest['output_signature'])
        atomic_write_json(state_path, state)
    if current_signature != state['current_signature'] or file_signature(state['original']) != state['original_signature']:
        raise RuntimeError('Formal output or original backup changed during migration')
    if not state.get('verified'):
        started=time.monotonic()
        with Path(state['original']).open('rb') as before, output.open('rb') as after:
            before.seek(state['offsets'][0]); after.seek(state['offsets'][1])
            while True:
                a,b=before.readline(),after.readline()
                if not a or not b:
                    if a!=b: raise RuntimeError('Formal record count changed')
                    state['verified']=True
                    break
                if a!=b and evidence(json.loads(a))!=evidence(json.loads(b)):
                    raise RuntimeError('Non-selection evidence changed at record '+str(state['records']))
                state['records']+=1
                if time.monotonic()-started >= budget: break
            state['offsets']=[before.tell(),after.tell()]
        atomic_write_json(state_path,state)
        print('Formal evidence verified:', state['records'], 'complete=',state.get('verified',False),flush=True)
        return
    paths=sorted(list(root.glob('shard_*/results.jsonl'))+list(root.glob('shard_*/results.jsonl.resume.jsonl'))+list(root.glob('shard_*/history.jsonl')))
    for path in paths:
        if str(path) in state['done_files']: continue
        row=process_file(path,apply=True,budget=budget)
        if not row.get('pending'):
            state['done_files'][str(path)]=row
            atomic_write_json(state_path,state)
        print(json.dumps(row,ensure_ascii=False),flush=True)
        return
    # Preserve the initial manifest and require all source signatures to remain stable.
    for key in ('input', 'questions'):
        if file_signature(manifest[key+'_file']) != manifest[key+'_signature']:
            raise RuntimeError(key+' changed during migration')
    backup=root/('manifest.json.before_' + SELECTION_VERSION)
    if not backup.exists():
        os.link(manifest_path,backup)
    manifest.update(**DEFAULT_THRESHOLDS,
                    selection_version=SELECTION_VERSION,output_signature=current_signature)
    atomic_write_json(manifest_path,manifest)
    for marker in root.glob('shard_*/complete.ok'):
        marker.unlink()
    state['complete']=True
    atomic_write_json(state_path,state)
    print('Migration complete; resume the same 15 shards. Merge still verifies input, questions, formal output, and shard completion.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work-root',required=True)
    p.add_argument('--budget',type=float,default=8)
    a=p.parse_args();migrate(a.work_root,a.budget)
