#!/usr/bin/env python3
"""Apply matching-model votes from unanimous new-prompt rechecks to the final round."""
import copy
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECHECK = ROOT / 'manual/disagreement_recheck_new_prompt_20261110'
WORK = ROOT / 'manual/merge_unanimous_recheck_20261111'
MODELS = {'qwen3.8-flash', 'MiniMax-M3.1-Flash', 'gemini-3.8-flash'}

def atomic_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f'.{os.getpid()}.new')
    temp.write_bytes(content)
    os.replace(temp, path)

def combined_grounding(votes, categories):
    result = []
    for i, category in enumerate(categories):
        points = [vote['grounding'][i] for vote in votes]
        point = dict(category=category['category'], subcategory=category['subcategory'],
                     looked_for=points[0].get('looked_for', ''))
        for key in ('present', 'grounded', 'workable'):
            point[key] = sum(bool(p[key]) for p in points) >= 2
        for key in ('where', 'how_big', 'note'):
            point[key] = '\n'.join(f"[{vote['model']}] {p[key]}" for vote, p in zip(votes, points) if p.get(key))
        point['vote_distribution'] = {key: f"{sum(bool(p[key]) for p in points)}/3"
                                      for key in ('present', 'grounded', 'workable')}
        result.append(point)
    return result

def main():
    candidates = {}
    for line in (RECHECK / 'results.jsonl').open(encoding='utf-8'):
        row = json.loads(line)
        if row['complete'] and row['pass_votes'] == 3:
            if row['uid'] in candidates:
                raise ValueError(f"Duplicate UID: {row['uid']}")
            if {vote['model'] for vote in row['votes']} != MODELS:
                raise ValueError(f"Unexpected models: {row['uid']}")
            candidates[row['uid']] = row
    if len(candidates) != 495:
        raise ValueError(f'Expected 495 unanimous rechecks, found {len(candidates)}')

    sources = {Path(row['source_file']) for row in candidates.values()}
    updates = []
    rendered = {}
    found = set()
    for source in sorted(sources):
        original = source.read_bytes()
        lines = []
        changed = False
        for line in original.decode('utf-8').splitlines():
            record = json.loads(line)
            uid = record['uid']
            row = candidates.get(uid)
            if row is None or row['source_file'] != str(source):
                lines.append(line)
                continue
            found.add(uid)
            info = record['forward_info']
            judge = info['judge_info']
            last = judge['review_history'][-1]
            if (info['summary']['instruction'] != row['instruction'] or
                    last['instruction'] != row['instruction'] or
                    last['model_votes'] != judge['model_votes'] or
                    len(judge['model_votes']) != 3):
                raise ValueError(f'Source final round changed: {uid}')
            new_by_model = {vote['model']: vote for vote in row['votes']}
            replaced = [vote['model'] for vote in judge['model_votes'] if vote['model'] in new_by_model]
            if not replaced:
                updates.append(dict(uid=uid, dataset=row['dataset'], replaced_models=[],
                                    final_pass_votes=sum(v['verdict'] == 'pass' for v in judge['model_votes'])))
                lines.append(line)
                continue
            before = copy.deepcopy(judge['model_votes'])
            judge['model_votes'] = [copy.deepcopy(new_by_model.get(vote['model'], vote))
                                    for vote in before]
            grounding = combined_grounding(judge['model_votes'], record['classify_info']['categories'])
            judge['grounding'] = grounding
            judge['verdict'] = 'pass' if all(p['present'] and p['grounded'] and p['workable'] for p in grounding) else 'fail'
            if judge['verdict'] != info['summary']['forward_verdict']:
                raise ValueError(f'Overall verdict changed unexpectedly: {uid}')
            last['model_votes'] = copy.deepcopy(judge['model_votes'])
            last['ensemble_grounding'] = copy.deepcopy(grounding)
            last['ensemble_verdict'] = judge['verdict']
            judge.setdefault('new_prompt_recheck_history', []).append(dict(
                prompt_sha256=row['prompt_sha256'],
                recheck_models=[vote['model'] for vote in row['votes']],
                recheck_votes=copy.deepcopy(row['votes']),
                replaced_models=replaced,
                previous_final_votes=before,
            ))
            updates.append(dict(uid=uid, dataset=row['dataset'], replaced_models=replaced,
                                final_pass_votes=sum(v['verdict'] == 'pass' for v in judge['model_votes'])))
            lines.append(json.dumps(record, ensure_ascii=False))
            changed = True
        if changed:
            rendered[source] = (original, ('\n'.join(lines) + '\n').encode('utf-8'))
    if found != set(candidates):
        raise ValueError(f'Missing candidate UIDs: {len(set(candidates) - found)}')

    # Validate every source before writing any production file.
    for source, (original, _) in rendered.items():
        if source.read_bytes() != original:
            raise ValueError(f'Source changed during audit: {source}')
    for source, (original, output) in rendered.items():
        backup = WORK / 'backup' / source.relative_to(ROOT / 'outputs/04_judge_and_fix_forward')
        if backup.exists():
            if backup.read_bytes() != original:
                raise ValueError(f'Backup already exists with different content: {backup}')
        else:
            atomic_bytes(backup, original)
        atomic_bytes(source, output)

    counts = Counter()
    by_dataset = {'pico': Counter(), 'imgedit': Counter()}
    for update in updates:
        key = 'no_matching_model' if not update['replaced_models'] else f"final_{update['final_pass_votes']}_of_3"
        counts[key] += 1
        by_dataset[update['dataset']][key] += 1
    summary = dict(candidates=len(candidates), updated=sum(bool(u['replaced_models']) for u in updates),
                   counts=dict(counts), by_dataset={k: dict(v) for k, v in by_dataset.items()},
                   source_files_updated=len(rendered), instruction_changed=0)
    atomic_bytes(WORK / 'manifest.jsonl', ''.join(json.dumps(u, ensure_ascii=False) + '\n' for u in updates).encode('utf-8'))
    atomic_bytes(WORK / 'summary.json', (json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps(summary, ensure_ascii=False))

if __name__ == '__main__':
    main()
