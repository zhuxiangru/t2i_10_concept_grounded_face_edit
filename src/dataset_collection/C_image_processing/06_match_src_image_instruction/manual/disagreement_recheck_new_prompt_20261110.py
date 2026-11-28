#!/usr/bin/env python3
"""Run the current 04 reviewer prompt on all still-disputed pico and imgedit rows."""
import argparse
import hashlib
import importlib
import json
import os
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'manual/disagreement_recheck_new_prompt_20261110'
MODELS = ['qwen3.8-flash', 'MiniMax-M3.1-Flash', 'gemini-3.8-flash']
DATA_ROOT = ROOT.parents[3] / 'data/source_image_download'
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
from image_paths import resolve_image_path

def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + f'.{os.getpid()}.{threading.get_ident()}.new')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    os.replace(temp, path)

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

def checkpoint(uid):
    return WORK / 'checkpoints' / (hashlib.sha256(uid.encode()).hexdigest() + '.json')

def load_rows(dataset):
    cohort = {}
    disputed_path = ROOT / f'manual/{dataset}_dissent_revote_20261109/still_disputed.jsonl'
    for line in disputed_path.open(encoding='utf-8'):
        item = json.loads(line)
        source = Path(item['source_file'])
        cohort[item['uid']] = (source, item)
    rows = []
    for source in sorted({pair[0] for pair in cohort.values()}):
        for line in source.open(encoding='utf-8'):
            record = json.loads(line)
            if record['uid'] in cohort:
                rows.append((dataset, source, record, cohort[record['uid']][1]))
    if len(rows) != len(cohort):
        found = {row[2]['uid'] for row in rows}
        raise ValueError(f'{dataset}: missing source records for {len(set(cohort)-found)} UIDs')
    return rows

def source_image(dataset, record):
    image_root = DATA_ROOT / ('pico_download/outputs/source_images' if dataset == 'pico' else 'imgedit_download/outputs')
    image_ref = ((record.get('local_images') or {}).get('real_image_ref')
                 or record.get('real_image_ref'))
    if not image_ref:
        image_ref = (record.get('local_images') or {}).get('src_image_ref')
    if not image_ref:
        raise ValueError(f"{record['uid']}: no source image reference")
    return resolve_image_path(image_root, image_ref)

def run_one(module, item, prompt_hash):
    dataset, source, record, prior = item
    uid = record['uid']
    path = checkpoint(uid)
    state = json.loads(path.read_text()) if path.exists() else {
        'uid': uid, 'dataset': dataset, 'source_file': str(source),
        'instruction': record['forward_info']['summary']['instruction'],
        'prompt_sha256': prompt_hash, 'models': MODELS, 'votes': {}, 'errors': {},
    }
    if state.get('prompt_sha256') != prompt_hash or state.get('models') != MODELS:
        raise ValueError(f'{uid}: checkpoint prompt/model mismatch')
    try:
        image = source_image(dataset, record)
        if not image.is_file():
            raise FileNotFoundError(str(image))
        pending = [model for model in MODELS if model not in state['votes']]
        if pending:
            with ThreadPoolExecutor(max_workers=len(pending)) as pool:
                futures = {
                    pool.submit(module.judge_single_model, [state['instruction']],
                                record['classify_info']['categories'], image, model): model
                    for model in pending
                }
                for future in as_completed(futures):
                    model = futures[future]
                    try:
                        response = future.result()
                        state['votes'][model] = {
                            'model': model, 'verdict': response['verdict'],
                            'grounding': response['grounding'],
                        }
                        state['errors'].pop(model, None)
                    except Exception as exc:
                        state['errors'][model] = f'{type(exc).__name__}: {exc}'
                    atomic(path, state)
        state.pop('record_error', None)
    except Exception as exc:
        state['record_error'] = f'{type(exc).__name__}: {exc}'
        atomic(path, state)
    return state

def summarize(rows, prompt_hash):
    outcomes = Counter()
    by_dataset = {'pico': Counter(), 'imgedit': Counter()}
    model_counts = {name: Counter() for name in MODELS}
    output = []
    for dataset, source, record, prior in rows:
        path = checkpoint(record['uid'])
        state = json.loads(path.read_text()) if path.exists() else {'votes': {}, 'errors': {}}
        votes = [state.get('votes', {}).get(model) for model in MODELS]
        passed = sum(vote is not None and vote['verdict'] == 'pass' for vote in votes)
        complete = all(vote is not None for vote in votes)
        outcome = f'{passed}/3' if complete else 'incomplete'
        outcomes[outcome] += 1
        by_dataset[dataset][outcome] += 1
        for model, vote in zip(MODELS, votes):
            model_counts[model][vote['verdict'] if vote else 'pending'] += 1
        output.append({
            'uid': record['uid'], 'dataset': dataset, 'source_file': str(source),
            'instruction': record['forward_info']['summary']['instruction'],
            'previous_dissent_model': prior.get('dissent_model'),
            'prompt_sha256': prompt_hash,
            'votes': [vote for vote in votes if vote is not None],
            'errors': state.get('errors', {}),
            'record_error': state.get('record_error'),
            'pass_votes': passed, 'complete': complete,
        })
    out = WORK / 'results.jsonl'
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix('.jsonl.new')
    temp.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in output))
    os.replace(temp, out)
    total = len(rows)
    summary = {
        'total': total,
        'models': MODELS,
        'prompt_sha256': prompt_hash,
        'pass_vote_distribution': dict(outcomes),
        'by_dataset': {name: dict(counts) for name, counts in by_dataset.items()},
        'per_model': {name: dict(counts) for name, counts in model_counts.items()},
        'majority_pass_2_or_3': outcomes['2/3'] + outcomes['3/3'],
        'unanimous_pass_3_of_3': outcomes['3/3'],
        'incomplete': outcomes['incomplete'],
        'production_modified': False,
    }
    atomic(WORK / 'summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False), flush=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['run', 'report'])
    parser.add_argument('--dataset', choices=['pico', 'imgedit', 'all'], default='all')
    parser.add_argument('--workers', type=int, default=12)
    args = parser.parse_args()
    datasets = ['pico', 'imgedit'] if args.dataset == 'all' else [args.dataset]
    rows = [row for dataset in datasets for row in load_rows(dataset)]
    module = importlib.import_module('src.04_judge_and_fix_forward')
    from src.taxonomy import JUDGE_VALID_INSTRUCTION_PROMPT
    prompt_hash = hashlib.sha256(JUDGE_VALID_INSTRUCTION_PROMPT.encode()).hexdigest()
    if args.mode == 'run':
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(run_one, module, row, prompt_hash) for row in rows]
            for n, future in enumerate(as_completed(futures), 1):
                state = future.result()
                if n % 25 == 0:
                    print(json.dumps({'completed': n, 'total': len(rows), 'uid': state['uid']}), flush=True)
                if n % 100 == 0:
                    summarize(rows, prompt_hash)
    summarize(rows, prompt_hash)

if __name__ == '__main__':
    main()
