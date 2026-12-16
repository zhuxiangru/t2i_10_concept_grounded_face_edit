#!/usr/bin/env python3
"""Read-only audit of saved 03/04 selections. Never calls models or writes inputs.

Counts are record occurrences per file, not unique cases across stages/shards.
Reruns reuse completed, unchanged file reports. Changed inputs are rescanned.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE.parents[2] / 'verifier_skill_refinement/sampling_and_filter'))
from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates

DATASETS = {'gie': 'gpt-image-edit-1.5m', 'omniedit_original': 'omniedit_original',
            'pico': 'pico-banana-400k', 'imgedit': 'imgedit'}
STAGES = ['03_judge_and_select_best', '04_loop_generate_until_pass']

def signature(path):
    s = path.stat()
    return [s.st_ino, s.st_size, s.st_mtime_ns]

def audit_record(record):
    info = record.get('select_edited_image_info') or {}
    entries = info.get('results') or []
    clip = (record.get('real_image_ref_info') or {}).get('aesthetic_clipscore')
    aesthetic = (record.get('real_image_ref_portrait_info') or {}).get('aesthetic_score')
    low_clip = isinstance(clip, (int, float)) and clip < 5.5
    low_aesthetic = isinstance(aesthetic, (int, float)) and aesthetic < 7
    group = 'low_source' if low_clip or low_aesthetic else 'other_source'
    counts = Counter(records=1)
    counts[group] += 1
    counts['low_clip'] += low_clip
    counts['low_portrait_aesthetic'] += low_aesthetic
    counts['missing_source_scores'] += clip is None or aesthetic is None
    row = dict(uid=record.get('uid'), clip=clip, portrait_aesthetic=aesthetic, group=group)
    if not entries:
        counts[group + '_without_answers'] += 1
        if info.get('best') or info.get('best_qualified'):
            counts['selection_without_answers'] += 1
            row.update(issue='selection_without_answers', old_best=info.get('best'),
                       old_best_qualified=info.get('best_qualified'))
            return counts, row
        return counts, None
    counts[group + '_with_results'] += 1
    runtime_error = (info.get('status') == 'error' or bool(info.get('error')) or
                     any(e.get('error') or not e.get('results') for e in entries))
    counts['runtime_error_records'] += runtime_error
    new = select_candidates(dict(enumerate(entries)), Q_threshold=5, C_threshold=6,
                            E_threshold=6, P_threshold=6)
    old = {k: info.get(k) or [] for k in new}
    changed = [k for k in new if old[k] != new[k]]
    for k in new:
        counts[k + '_before'] += bool(old[k])
        counts[k + '_after'] += bool(new[k])
        counts[k + '_changed'] += old[k] != new[k]
    counts[group + '_qualified_after'] += bool(new['best_qualified'])
    if not changed:
        return counts, None
    counts['changed_records'] += 1
    counts[group + '_changed'] += 1
    counts['changed_with_runtime_error'] += runtime_error
    candidates = []
    for i, e in enumerate(entries):
        candidates.append(dict(index=i, image_path=(e.get('image_paths') or {}).get('target'),
                               error=e.get('error'), answers=[
                                   {k: a.get(k) for k in ('question_index', 'quality_score', 'cep_usage')}
                                   for a in e.get('results') or []]))
    row.update(issue='selection_changed', changed=changed, old=old, new=new,
               runtime_error=runtime_error, candidates=candidates)
    return counts, row

def discover(root, datasets, shards=True):
    for stage in STAGES:
        for alias in datasets:
            folder = DATASETS[alias]
            for p in sorted((root/stage/folder).rglob('hc_labeled.jsonl')):
                if any('.pre_' in part or part.startswith('.') for part in p.parts):
                    continue
                yield alias, stage, 'formal', p
            if shards:
                for p in sorted((root/(stage+'_shards')/folder).rglob('results.jsonl')):
                    if any('.pre_' in part or part.startswith('.') for part in p.parts):
                        continue
                    yield alias, stage, 'shard', p

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--datasets', nargs='+', choices=list(DATASETS), default=list(DATASETS))
    ap.add_argument('--input-root', type=Path, default=MODULE/'outputs')
    ap.add_argument('--report-dir', type=Path, default=MODULE/'outputs/selection_audit')
    ap.add_argument('--formal-only', action='store_true')
    args = ap.parse_args()
    out = args.report_dir.resolve(); out.mkdir(parents=True, exist_ok=True)
    totals = Counter(); reports = []
    # Include implementation hashes so cached audits never hide a rule change.
    from rubric_learning_v10.src.orchestrator import dataset_selector, preference, rubric_aggregator
    policy = hashlib.sha256(b''.join(Path(m.__file__).read_bytes() for m in
                           (dataset_selector, preference, rubric_aggregator)) + Path(__file__).read_bytes()).hexdigest()
    specs = list(discover(args.input_root, args.datasets, not args.formal_only))
    for n, (dataset, stage, kind, path) in enumerate(specs, 1):
        path = path.resolve(); sig = signature(path)
        key = hashlib.sha256(str(path).encode()).hexdigest()[:16]
        summary_path = out/(key+'.summary.json'); detail = out/(key+'.changes.jsonl')
        prior = json.loads(summary_path.read_text()) if summary_path.exists() else {}
        if prior.get('signature') == sig and prior.get('policy') == policy and prior.get('stable') and detail.exists():
            report = prior
            print(f'[{n}/{len(specs)}] cached {path}', flush=True)
        else:
            print(f'[{n}/{len(specs)}] scanning {path}', flush=True)
            counts = Counter(); tmp = Path(str(detail) + '.tmp')
            tmp.unlink(missing_ok=True)
            with path.open('rb') as source, tmp.open('w') as target:
                for line_no, raw in enumerate(source, 1):
                    if not raw.strip(): continue
                    try:
                        record = json.loads(raw)
                        c, row = audit_record(record); counts.update(c)
                    except Exception as e:
                        counts['audit_errors'] += 1
                        row = dict(issue='audit_error', error=f'{type(e).__name__}: {e}')
                    if row:
                        row.update(line=line_no, file=str(path))
                        target.write(json.dumps(row, ensure_ascii=False)+'\n')
            tmp.replace(detail)
            report = dict(file=str(path), dataset=dataset, stage=stage, kind=kind,
                          signature=sig, stable=signature(path)==sig, policy=policy,
                          counts=dict(counts), details=str(detail))
            summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        reports.append(report); totals.update(report['counts'])
        result = dict(counting='file occurrences; formal/shards and stages may overlap',
                      qualification='Q>=5; each applicable C/E/P>=6; at most one question with gap<=1, Q floor never waived',
                      thresholds=dict(Q=5,C=6,E=6,P=6), files=reports, totals=dict(totals),
                      completed=len(reports)==len(specs), stable=all(r['stable'] for r in reports))
        (out/'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps(report['counts']), flush=True)
    print(f'Report: {out}/summary.json', flush=True)

if __name__ == '__main__': main()
