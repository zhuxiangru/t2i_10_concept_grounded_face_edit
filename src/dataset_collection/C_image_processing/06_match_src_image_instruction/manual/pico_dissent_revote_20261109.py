#!/usr/bin/env python3
"""Re-review the one dissenting vote in each passing pico 2/3 result."""
import argparse
import copy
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
SOURCE = None
WORK = None
IMAGE_ROOT = None
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
from image_paths import resolve_image_path

def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + f'.{os.getpid()}.{threading.get_ident()}.new')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    os.replace(temp, path)

def rows():
    result = []
    for path in sorted(SOURCE.glob('*/hc_labeled.jsonl')):
        for line in path.open():
            record = json.loads(line)
            info = record.get('forward_info') or {}
            votes = (info.get('judge_info') or {}).get('model_votes') or []
            if (info.get('summary') or {}).get('forward_verdict') != 'pass':
                continue
            if len(votes) != 3 or sum(v.get('verdict') == 'pass' for v in votes) != 2:
                continue
            result.append((path, record, next(i for i, v in enumerate(votes) if v['verdict'] == 'fail')))
    return result

def checkpoint(uid):
    return WORK / 'checkpoints' / (hashlib.sha256(uid.encode()).hexdigest() + '.json')

def run_one(module, item):
    path, record, index = item
    uid = record['uid']
    dest = checkpoint(uid)
    if dest.exists():
        saved = json.loads(dest.read_text())
        if saved.get('status') == 'ok':
            return saved
    info = record['forward_info']
    old_vote = info['judge_info']['model_votes'][index]
    image_ref = (record.get('local_images') or {}).get('real_image_ref') or record['real_image_ref']
    image_path = resolve_image_path(IMAGE_ROOT, image_ref)
    result = dict(uid=uid, source_file=str(path), old_model=old_vote['model'], old_vote=old_vote,
                  original_instruction=info['summary']['instruction'], status='error')
    try:
        if not image_path.is_file():
            raise FileNotFoundError(str(image_path))
        response = module.judge_single_model([info['summary']['instruction']],
                                             record['classify_info']['categories'], image_path, old_vote['model'])
        result['new_vote'] = dict(model=old_vote['model'], verdict=response['verdict'], grounding=response['grounding'])
        result['status'] = 'ok'
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    atomic(dest, result)
    return result

def report(items):
    counts = Counter()
    for _, record, _ in items:
        path = checkpoint(record['uid'])
        if not path.exists():
            counts['pending'] += 1
        else:
            saved = json.loads(path.read_text())
            counts[saved['new_vote']['verdict'] if saved['status'] == 'ok' else 'error'] += 1
    summary = dict(total=len(items), counts=dict(counts), instruction_changed=0)
    atomic(WORK / 'summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False), flush=True)

def export_disagreements(items):
    all_rows = []
    still_disputed = []
    counts = Counter()
    records = {}
    for source in sorted(SOURCE.glob('*/hc_labeled.jsonl')):
        for line in source.open():
            record = json.loads(line)
            records[record['uid']] = (source, record)
    for saved_path in sorted((WORK / 'checkpoints').glob('*.json')):
        saved = json.loads(saved_path.read_text())
        uid = saved['uid']
        if uid not in records:
            continue
        source, record = records[uid]
        info = record.get('forward_info') or {}
        judge = info.get('judge_info') or {}
        old_votes = copy.deepcopy(judge.get('model_votes') or [])
        old_index = next((i for i, vote in enumerate(old_votes) if vote.get('model') == saved.get('old_model')), None)
        if old_index is not None:
            old_votes[old_index] = saved['old_vote']
        row = dict(uid=uid, source_file=str(source), instruction=info.get('summary', {}).get('instruction') or saved.get('original_instruction'),
                   dissent_model=saved.get('old_model'), original_votes=old_votes,
                   revote=(saved.get('new_vote') if saved.get('status') == 'ok' else None),
                   status=saved.get('status', 'error'), error=saved.get('error'))
        all_rows.append(row)
        if saved.get('status') != 'ok' or saved['new_vote']['verdict'] != 'pass':
            still_disputed.append(row)
        counts[row['status']] += 1
    for name, data in (('all_dissenting_samples.jsonl', all_rows), ('still_disputed.jsonl', still_disputed)):
        target = WORK / name
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + '.new')
        temp.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in data))
        os.replace(temp, target)
    print(json.dumps(dict(all_dissenting=len(all_rows), still_disputed=len(still_disputed), statuses=dict(counts)), ensure_ascii=False), flush=True)
    atomic(WORK / 'summary.json', dict(total=len(all_rows), counts={
        'revote_pass': len(all_rows) - len(still_disputed), 'still_disputed': len(still_disputed),
        'pending_at_export': max(0, len(items) - len(all_rows))}, instruction_changed=0,
        production_merged=len(all_rows) - len(still_disputed), production_modified=True))

def unanimous_grounding(votes, categories):
    grounding = []
    for i, category in enumerate(categories):
        points = [vote['grounding'][i] for vote in votes]
        if not all(all(point[key] for key in ('present', 'grounded', 'workable')) for point in points):
            raise ValueError('New three-vote result is not unanimous')
        merged = dict(category=category['category'], subcategory=category['subcategory'],
                      looked_for=points[0].get('looked_for', ''), present=True, grounded=True, workable=True)
        for key in ('where', 'how_big', 'note'):
            merged[key] = '\n'.join(f"[{vote['model']}] {point[key]}" for vote, point in zip(votes, points) if point.get(key))
        merged['vote_distribution'] = {key: '3/3' for key in ('present', 'grounded', 'workable')}
        grounding.append(merged)
    return grounding

def merge(items):
    by_file = {}
    for path, record, index in items:
        cp = checkpoint(record['uid'])
        if not cp.exists():
            continue
        saved = json.loads(cp.read_text())
        if saved['status'] != 'ok' or saved['new_vote']['verdict'] != 'pass':
            continue
        by_file.setdefault(path, {})[record['uid']] = (record, index, saved)
    for path, updates in by_file.items():
        original = path.read_bytes()
        backup = WORK / 'backup' / path.relative_to(SOURCE)
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            backup.write_bytes(original)
        output = []
        applied = set()
        for line in original.decode().splitlines():
            record = json.loads(line)
            uid = record['uid']
            if uid in updates:
                expected, index, saved = updates[uid]
                if record != expected:
                    raise RuntimeError(f'Source changed: {uid}')
                record = copy.deepcopy(record)
                judge = record['forward_info']['judge_info']
                judge.setdefault('dissent_revote_history', []).append(dict(old_vote=saved['old_vote'], new_vote=saved['new_vote']))
                judge['model_votes'][index] = saved['new_vote']
                judge['grounding'] = unanimous_grounding(judge['model_votes'], record['classify_info']['categories'])
                judge.setdefault('review_history', []).append(dict(
                    attempt=record['forward_info']['summary'].get('fix_attempts', 0),
                    instruction=record['forward_info']['summary']['instruction'],
                    ensemble_verdict='pass', ensemble_grounding=copy.deepcopy(judge['grounding']),
                    model_votes=copy.deepcopy(judge['model_votes']), evidence_source='single_dissent_revote'))
                applied.add(uid)
                line = json.dumps(record, ensure_ascii=False)
            output.append(line)
        if applied != set(updates):
            raise RuntimeError(f'Missing UIDs: {path}')
        temp = path.with_suffix('.jsonl.revote_new')
        temp.write_text('\n'.join(output) + '\n')
        os.replace(temp, path)
    print(json.dumps({'merged_pass': sum(map(len, by_file.values()))}), flush=True)

def main():
    global SOURCE, WORK, IMAGE_ROOT
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['run','report','merge','export-disagreements'])
    parser.add_argument('--dataset', choices=['pico','imgedit'], default='pico')
    parser.add_argument('--workers', type=int, default=8)
    args = parser.parse_args()
    if args.dataset == 'pico':
        SOURCE = ROOT / 'outputs/04_judge_and_fix_forward/pico-banana-400k/pico'
        WORK = ROOT / 'manual/pico_dissent_revote_20261109'
        IMAGE_ROOT = ROOT.parents[3] / 'data/source_image_download/pico_download/outputs/source_images'
    else:
        SOURCE = ROOT / 'outputs/04_judge_and_fix_forward/imgedit/imgedit'
        WORK = ROOT / 'manual/imgedit_dissent_revote_20261109'
        IMAGE_ROOT = ROOT.parents[3] / 'data/source_image_download/imgedit_download/outputs'
    items = rows()
    if args.mode == 'run':
        module = importlib.import_module('src.04_judge_and_fix_forward')
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(run_one, module, item) for item in items]
            for n, future in enumerate(as_completed(futures), 1):
                result = future.result()
                if n % 25 == 0:
                    print(json.dumps({'completed': n, 'total': len(items), 'last_status': result['status']}), flush=True)
    elif args.mode == 'merge':
        merge(items)
        return
    elif args.mode == 'export-disagreements':
        export_disagreements(items)
        return
    report(items)

if __name__ == '__main__':
    main()
