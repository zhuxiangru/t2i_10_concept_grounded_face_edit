#!/usr/bin/env python3
"""Replace only the final review round with complete majority-pass rechecks."""
import copy
import json
import os
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECHECK = ROOT / 'manual/disagreement_recheck_new_prompt_20261110'
WORK = ROOT / 'manual/merge_last_round_recheck_20261111'
MODELS = ['qwen3.8-flash', 'MiniMax-M3.1-Flash', 'gemini-3.8-flash']

def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f'.{os.getpid()}.new')
    temp.write_bytes(content)
    os.replace(temp, path)

def grounding(votes, categories):
    merged = []
    for i, category in enumerate(categories):
        points = [vote['grounding'][i] for vote in votes]
        point = dict(category=category['category'], subcategory=category['subcategory'],
                     looked_for=points[0].get('looked_for', ''))
        for key in ('present', 'grounded', 'workable'):
            point[key] = sum(p[key] for p in points) >= 2
        for key in ('where', 'how_big', 'note'):
            point[key] = '\n'.join(f"[{vote['model']}] {p[key]}" for vote, p in zip(votes, points) if p.get(key))
        point['vote_distribution'] = {key: f"{sum(p[key] for p in points)}/3"
                                      for key in ('present', 'grounded', 'workable')}
        merged.append(point)
    return merged

def main():
    candidates = {}
    for line in (RECHECK / 'results.jsonl').open(encoding='utf-8'):
        row = json.loads(line)
        if not row['complete'] or row['pass_votes'] < 2:
            continue
        if row['uid'] in candidates or [v['model'] for v in row['votes']] != MODELS:
            raise ValueError(f"Invalid new vote set: {row['uid']}")
        candidates[row['uid']] = row
    if len(candidates) != 1285:
        raise ValueError(f'Expected 1285 majority-pass rechecks, got {len(candidates)}')

    files = {Path(row['source_file']) for row in candidates.values()}
    changes = {}
    manifest = []
    found = set()
    for source in sorted(files):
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
            history = judge.get('review_history') or []
            if not history or info['summary']['instruction'] != row['instruction'] or history[-1]['instruction'] != row['instruction']:
                raise ValueError(f'Final instruction/history changed: {uid}')
            if history[-1]['model_votes'] != judge['model_votes']:
                raise ValueError(f'Last history votes differ from final votes: {uid}')
            if info['summary']['forward_verdict'] != 'pass':
                raise ValueError(f'Unexpected old verdict: {uid}')
            before = copy.deepcopy(history[-1])
            votes = copy.deepcopy(row['votes'])
            combined = grounding(votes, record['classify_info']['categories'])
            if not all(p['present'] and p['grounded'] and p['workable'] for p in combined):
                raise ValueError(f'New majority votes do not yield pass: {uid}')
            judge['model_votes'] = votes
            judge['grounding'] = combined
            judge['verdict'] = 'pass'
            judge['fail_reasons'] = []
            judge['fail_type'] = None
            last = history[-1]
            last['model_votes'] = copy.deepcopy(votes)
            last['ensemble_grounding'] = copy.deepcopy(combined)
            last['ensemble_verdict'] = 'pass'
            last['evidence_source'] = 'new_prompt_three_model_recheck'
            last['prompt_sha256'] = row['prompt_sha256']
            judge.setdefault('final_round_replacement_history', []).append({
                'prompt_sha256': row['prompt_sha256'],
                'previous_final_round': before,
            })
            manifest.append(dict(uid=uid, dataset=row['dataset'], pass_votes=row['pass_votes'],
                                 source_file=str(source), old_models=[v['model'] for v in before['model_votes']],
                                 new_models=[v['model'] for v in votes]))
            lines.append(json.dumps(record, ensure_ascii=False))
            changed = True
        if changed:
            changes[source] = (original, ('\n'.join(lines) + '\n').encode('utf-8'))
    if found != set(candidates):
        raise ValueError(f'Missing UIDs: {len(set(candidates) - found)}')

    for source, (original, _) in changes.items():
        if source.read_bytes() != original:
            raise ValueError(f'Source changed while preparing merge: {source}')
    for source, (original, output) in changes.items():
        backup = WORK / 'backup' / source.relative_to(ROOT / 'outputs/04_judge_and_fix_forward')
        if backup.exists():
            if backup.read_bytes() != original:
                raise ValueError(f'Existing backup differs: {backup}')
        else:
            atomic(backup, original)
        atomic(source, output)

    counts = {dataset: dict(Counter(f"{m['pass_votes']}/3" for m in manifest if m['dataset'] == dataset))
              for dataset in ('pico', 'imgedit')}
    summary = dict(updated=len(manifest), by_dataset=counts, source_files_updated=len(changes),
                   instruction_changed=0, previous_rounds_preserved=True)
    atomic(WORK / 'manifest.jsonl', ''.join(json.dumps(m, ensure_ascii=False) + '\n' for m in manifest).encode('utf-8'))
    atomic(WORK / 'summary.json', (json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps(summary, ensure_ascii=False))

if __name__ == '__main__':
    main()
