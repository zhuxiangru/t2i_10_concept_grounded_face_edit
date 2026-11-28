#!/usr/bin/env python3
"""Temporary strict 3/3 repair; never writes production results."""
import argparse
import copy
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = Path(__file__).resolve().parent
STAGE = HERE.parents[1]
PROJECT = STAGE.parents[3]
SOURCE = STAGE / 'outputs/04_judge_and_fix_forward'
MODELS = ['gpt-6-sol', 'MiniMax-M3.1-Flash', 'gemini-3.8-flash']
KEYS = ('present', 'grounded', 'workable')
sys.path.insert(0, str(STAGE.parent))
from image_paths import resolve_image_path


def read(path):
    with path.open(encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.new')
    with temporary.open('w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n'); f.flush(); os.fsync(f.fileno())
    temporary.replace(path)


def hash_value(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def checkpoint_path(uid):
    return HERE / 'work/checkpoints' / (hashlib.sha256(uid.encode()).hexdigest() + '.json')


def validate_votes(votes, categories):
    if len(votes) != 3 or len({v['model'] for v in votes}) != 3 or not categories:
        raise ValueError('Expected three distinct votes and nonempty categories')
    for vote in votes:
        if len(vote['grounding']) != len(categories):
            raise ValueError('Grounding/category count mismatch')
        for point, category in zip(vote['grounding'], categories):
            # Production reviews align target points by list position. Some saved
            # responses paraphrase taxonomy labels; preserve that raw evidence.
            if any(type(point[k]) is not bool for k in KEYS):
                raise ValueError('Non-boolean grounding')
        unanimous = all(p[k] for p in vote['grounding'] for k in KEYS)
        if vote['verdict'] != ('pass' if unanimous else 'fail'):
            raise ValueError('Vote verdict inconsistent with grounding')


def strict_judge(votes, categories):
    validate_votes(votes, categories)
    grounding = []
    reasons = []
    for i, category in enumerate(categories):
        points = [vote['grounding'][i] for vote in votes]
        point = {k: category[k] for k in ('category', 'subcategory')}
        point['looked_for'] = points[0]['looked_for']
        for key in KEYS:
            point[key] = all(p[key] for p in points)
        for key in ('where', 'how_big', 'note'):
            point[key] = '\n'.join(f"[{v['model']}] {p[key]}" for v, p in zip(votes, points) if p.get(key))
        point['vote_distribution'] = {k: f"{sum(p[k] for p in points)}/3" for k in KEYS}
        if not all(point[k] for k in KEYS):
            reasons.append(f"{category['category']}/{category['subcategory']}: " +
                           ', '.join(k + ' lacks 3/3 agreement' for k in KEYS if not point[k]))
        grounding.append(point)
    return dict(verdict='fail' if reasons else 'pass', grounding=grounding,
                fail_reasons=reasons, fail_type='instruction_problem' if reasons else None,
                model_votes=copy.deepcopy(votes), voting_rule='all_3_models_all_points_all_fields')


def image_path(record, relative):
    data = PROJECT / 'data/source_image_download'
    parts = relative.parts
    if parts[0] == 'imgedit':
        root = data / 'imgedit_download/outputs'
    elif parts[0] == 'pico-banana-400k':
        root = data / 'pico_download/outputs/source_images'
    elif parts[0] == 'gpt-image-edit-1.5m':
        root = (data / 'omniedit_original_download' if parts[1] == 'omniedit'
                else data / 'gpt_image_1_5m_download/outputs/source_images' / parts[1])
    else:
        raise ValueError(f'Unknown image dataset: {relative}')
    ref = (record.get('local_images') or {}).get('real_image_ref') or record['real_image_ref']
    return resolve_image_path(root, ref)


def prepare():
    plan = HERE / 'work/plan.jsonl'
    if plan.exists():
        rows = read(plan)
        for row in rows:
            row['image_path'] = str(image_path(row['original_record'], Path(row['relative_file'])))
        print(json.dumps({'frozen_plan_records': len(rows)}, ensure_ascii=False), flush=True)
        return rows
    rows = []; counts = Counter(); missing = []
    for source in sorted(SOURCE.rglob('hc_labeled.jsonl')):
        relative = source.relative_to(SOURCE)
        with source.open(encoding='utf-8') as f:
            for line in f:
                record = json.loads(line)
                info = record.get('forward_info') or {}
                if (info.get('summary') or {}).get('forward_verdict') != 'pass':
                    continue
                categories = record['classify_info']['categories']
                baseline = strict_judge(info['judge_info']['model_votes'], categories)
                if baseline['verdict'] == 'pass':
                    continue
                image = image_path(record, relative)
                if not image.is_file():
                    missing.append({'uid': record['uid'], 'image': str(image)})
                rows.append(dict(uid=record['uid'], source_file=str(source),
                                 relative_file=str(relative), image_path=str(image),
                                 original_record=record, source_record_sha256=hash_value(record),
                                 baseline_strict_judge=baseline))
                counts[str(relative.parent)] += 1
    if len({r['uid'] for r in rows}) != len(rows):
        raise ValueError('Duplicate UID in cohort')
    atomic(HERE / 'work/preparation.json', dict(records=len(rows), subsets=dict(counts), missing_images=missing))
    if len(rows) != 6613:
        raise ValueError(f'Expected audited cohort of 6613; now {len(rows)}. Inspect preparation before running.')
    temp = plan.with_name('plan.new')
    with temp.open('w', encoding='utf-8') as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
        f.flush(); os.fsync(f.fileno())
    temp.replace(plan)
    print(json.dumps({'prepared': len(rows), 'subsets': dict(counts), 'missing_images': len(missing)}, ensure_ascii=False), flush=True)
    return rows


def verify_source(rows):
    wanted = {}
    for row in rows:
        wanted.setdefault(row['source_file'], {})[row['uid']] = row
    for filename, expected in wanted.items():
        found = set()
        with Path(filename).open(encoding='utf-8') as f:
            for line in f:
                record = json.loads(line); uid = record['uid']
                if uid not in expected:
                    continue
                if uid in found or hash_value(record) != expected[uid]['source_record_sha256']:
                    raise ValueError(f'Production source changed: {uid}')
                found.add(uid)
        if found != set(expected):
            raise ValueError(f'UID coverage changed: {filename}')


def repair(module, row, args):
    path = checkpoint_path(row['uid'])
    state = json.loads(path.read_text()) if path.exists() else dict(
        uid=row['uid'], source_record_sha256=row['source_record_sha256'],
        review_models=MODELS, fix_model=args.fix_model, max_new_fixes=3,
        rounds=[], status='running')
    if (state['source_record_sha256'] != row['source_record_sha256'] or
            state['fix_model'] != args.fix_model or state['review_models'] != MODELS):
        raise ValueError('Checkpoint/source/config mismatch')
    if state['status'] == 'ok':
        return state
    state.pop('error', None); state['status'] = 'running'
    original = row['original_record']['forward_info']
    instruction = original['summary']['instruction']
    judge = row['baseline_strict_judge']
    categories = row['original_record']['classify_info']['categories']
    try:
        if not Path(row['image_path']).is_file():
            raise FileNotFoundError(row['image_path'])
        for attempt in range(1, 4):
            if len(state['rounds']) < attempt:
                fix = module.fix_forward_instruction([instruction], categories, Path(row['image_path']), judge, args.fix_model)
                state['rounds'].append(dict(attempt=attempt, before=instruction, fix_info=fix,
                                            instruction=fix['instruction'], model_votes=[]))
                atomic(path, state)
            round_info = state['rounds'][attempt-1]
            if round_info['before'] != instruction:
                raise ValueError('Checkpoint instruction chain mismatch')
            instruction = round_info['instruction']
            for model in MODELS:
                if any(v['model'] == model for v in round_info['model_votes']):
                    continue
                response = module.judge_single_model([instruction], categories, Path(row['image_path']), model)
                vote = dict(model=model, verdict=response['verdict'], grounding=response['grounding'])
                round_info['model_votes'].append(vote)
                atomic(path, state)
            judge = strict_judge(round_info['model_votes'], categories)
            round_info['judge'] = judge
            atomic(path, state)
            if judge['verdict'] == 'pass':
                break
        history = [dict(attempt=0, instruction=original['summary']['instruction'],
                        ensemble_verdict='fail', ensemble_grounding=row['baseline_strict_judge']['grounding'],
                        model_votes=original['judge_info']['model_votes'],
                        voting_rule='all_3_models_all_points_all_fields', evidence_source='saved_final_votes')]
        for current in state['rounds']:
            history.append(dict(attempt=current['attempt'], instruction=current['instruction'],
                                ensemble_verdict=current['judge']['verdict'],
                                ensemble_grounding=current['judge']['grounding'],
                                model_votes=current['model_votes'], fix_info=current['fix_info']))
        judge = copy.deepcopy(judge); judge['review_history'] = history
        fix = state['rounds'][-1]['fix_info']
        summary = dict(instruction=instruction, forward_verdict=judge['verdict'],
                       fix_attempts=len(state['rounds']), overwritten_steps=fix.get('overwritten_steps', []),
                       dropped=fix.get('dropped', []), reason='temporary strict 3/3 continuation',
                       prior_fix_attempts=original['summary'].get('fix_attempts', 0))
        if judge['verdict'] != 'pass':
            summary.update(fail_type=judge['fail_type'], final_fail_reasons=judge['fail_reasons'])
        result = dict(summary=summary, judge_info=judge, fix_info=fix,
                      pre_unanimous_repair_forward_info=copy.deepcopy(original))
        state.update(status='ok', forward_info=result,
                     outcome='unanimous_pass' if judge['verdict']=='pass' else 'unresolved',
                     instruction_changed=instruction != original['summary']['instruction'])
    except Exception as exc:
        state.update(status='error', outcome='api_or_processing_error', error=f'{type(exc).__name__}: {exc}')
    atomic(path, state)
    return state


def export(rows):
    counts = Counter(); outputs = {}; changed = []
    for row in rows:
        path = checkpoint_path(row['uid'])
        if not path.exists():
            counts['pending' if Path(row['image_path']).is_file() else 'blocked_missing_image'] += 1
            continue
        state = json.loads(path.read_text())
        counts[state.get('outcome', state['status'])] += 1
        if state['status'] != 'ok':
            continue
        record = copy.deepcopy(row['original_record']); record['forward_info'] = state['forward_info']
        # Old downstream results must not accompany a new instruction/verdict.
        for key in ('question_generation_info', 'target_image_info', 'select_edited_image_info', 'reverse_info', 'reuse_info'):
            record.pop(key, None)
        outputs.setdefault(row['relative_file'], []).append(record)
        if state['instruction_changed'] and state['outcome'] == 'unanimous_pass':
            changed.append(dict(uid=row['uid'], source_file=row['source_file'],
                                instruction=state['forward_info']['summary']['instruction'],
                                note='Only rerun 07 if this UID already has results for an old instruction'))
    for relative, records in outputs.items():
        path = HERE / 'work/proposed_06' / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix('.new')
        with temp.open('w') as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False)+'\n')
        temp.replace(path)
    atomic(HERE / 'work/changed_pass_manifest.json', changed)
    report = dict(total=len(rows), counts=dict(counts), changed_pass=len(changed), production_modified=False)
    atomic(HERE / 'work/summary.json', report)
    print(json.dumps(report, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('prepare','run','export'), nargs='?', default='prepare')
    parser.add_argument('--workers', type=int, default=12)
    parser.add_argument('--limit', type=int, default=0, help='Process only the first N pending UIDs')
    parser.add_argument('--fix-model', default='gpt-6-luna')
    args = parser.parse_args()
    if args.workers < 1 or args.limit < 0:
        parser.error('Invalid workers/limit')
    (HERE / 'work').mkdir(exist_ok=True)
    with (HERE / 'work/runner.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = prepare()
        if args.mode == 'prepare':
            return
        if args.mode == 'export':
            export(rows); return
        verify_source(rows)
        sys.path.insert(0, str(STAGE))
        module = importlib.import_module('src.04_judge_and_fix_forward')
        todo = []
        for row in rows:
            path = checkpoint_path(row['uid'])
            if not Path(row['image_path']).is_file():
                continue
            if not path.exists() or json.loads(path.read_text())['status'] != 'ok':
                todo.append(row)
        if args.limit:
            todo = todo[:args.limit]
        print(json.dumps(dict(to_process=len(todo), models=MODELS, fix_model=args.fix_model, max_new_fixes=3)), flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(repair, module, row, args) for row in todo]
            for n, future in enumerate(as_completed(futures), 1):
                result = future.result()
                print(json.dumps(dict(completed=n, total=len(todo), uid=result['uid'], outcome=result['outcome'])), flush=True)
                if n % 25 == 0:
                    export(rows)
        export(rows)


if __name__ == '__main__':
    main()
