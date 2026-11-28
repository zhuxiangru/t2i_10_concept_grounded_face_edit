#!/usr/bin/env python3
"""Run: python3 interedit_download/src/audit_completeness.py

Reads existing metadata and A/B outputs; writes only outputs/audit/summary.json.
No downloads, model calls, or changes to pipeline outputs.
"""
import collections
import gzip
import hashlib
import json
from pathlib import Path
import sys

IE = Path(__file__).resolve().parents[1]
C = IE.parent.parent / 'source_instruction_download/source_instruction_coarse_processing'
A = C / 'A_ingest_and_format/02_unified_parser/outputs/inter-edit-train/interedit'
B = C / 'B_instruction_processing/03_filter_instruction_rule/outputs/inter-edit-train/interedit'
D = C / 'B_instruction_processing/04_filter_instruction_llm'
sys.path[:0] = [str(D / 'scripts'), str(D / 'src')]
from extract_unique import instruction_key
from taxonomy import validate_label

def rows(p):
    if p.exists():
        with p.open() as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)

def digest(r):
    return hashlib.sha256(json.dumps(r, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def main():
    report = {'metadata': {}, 'subsets': {}}
    raw = {}
    source_ids = set()
    types = collections.Counter()
    cjk = collections.Counter()
    files = sorted((IE / 'data/metadata').glob('*.jsonl.gz'))
    duplicates = 0
    for i, p in enumerate(files):
        with gzip.open(p, 'rt') as f:
            for line in f:
                r = json.loads(line)
                sid = r['sample_id']
                duplicates += sid in raw
                r['_shard_file'] = p.name
                raw[sid] = digest(r)
                source_ids.add(r['source_id'])
                types[r['edit_type'].lower()] += 1
                cjk[r['edit_type'].lower()] += any('\u4e00' <= x <= '\u9fff' for x in r['instruction'])
        if (i + 1) % 25 == 0:
            print(f'metadata {i+1}/{len(files)} ({100*(i+1)/len(files):.1f}%)', flush=True)
    expected = {f'train-{i:05d}-of-00275.jsonl.gz' for i in range(275)}
    report['metadata'] = dict(files=len(files), records=sum(types.values()), duplicate_sample_ids=duplicates,
        unique_sources=len(source_ids), counts=dict(types), cjk_counts=dict(cjk),
        missing_shards=sorted(expected-{p.name for p in files}), extra_shards=sorted({p.name for p in files}-expected))
    all_a_ids = set()
    for subset in sorted(types):
        out = collections.Counter()
        a = {}
        for r in rows(A / subset / 'unified_train_dev.jsonl'):
            uid = r['uid']
            out['a02_duplicate_uid'] += uid in a
            sid = r['source_original_id']
            all_a_ids.add(sid)
            out['a02_raw_mismatch'] += raw.get(sid) != digest(r['source_info'])
            out['a02_mapping_mismatch'] += not (uid == f'ie_{sid}_v0' and r['instructions'] == [r['source_info']['instruction'].strip()] and r['relation'] == 'single' and r['src_image_ref'] == r['source_info']['source_file'] and r['tgt_image_ref'] == [r['source_info']['target_file']] and r['source_subset'] == f'interedit/{subset}')
            a[uid] = digest(r)
        out['raw'] = types[subset]
        out['a02'] = len(a)
        seen = set()
        candidates = {}
        keys = collections.Counter()
        for verdict in ('keep', 'pending', 'bypass', 'drop_samples'):
            for r in rows(B / subset / f'hc_{verdict}.jsonl'):
                uid = r['uid']
                out[verdict] += 1
                out['b03_duplicate_or_overlap'] += uid in seen
                seen.add(uid)
                base = {k: v for k,v in r.items() if not k.startswith('hc_')}
                out['b03_original_mismatch'] += a.get(uid) != digest(base)
                if verdict in ('keep', 'pending'):
                    candidates[uid] = digest(r)
                    keys[instruction_key(r)] += 1
        stats = json.loads((B / subset / 'hc_stats.json').read_text())
        out['drop_inferred'] = len(a) - out['keep'] - out['pending'] - out['bypass']
        out['b03_stats_mismatch'] = int(any(out[v] != stats['verdicts'].get(v, 0) for v in ('keep','pending','bypass')) or out['drop_inferred'] != stats['verdicts'].get('drop',0))
        leaf = D / 'outputs/inter-edit-train/interedit' / subset
        unique = list(rows(leaf / 'unique_instructions.jsonl'))
        out['unique'] = len(unique)
        out['unique_key_or_count_mismatch'] = int(dict(keys) != {r['instruction']:r['n_records'] for r in unique})
        labels = {}
        for r in rows(leaf / 'llm_labeled.jsonl'):
            out['label_rows'] += 1
            out['duplicate_label_key'] += r['instruction'] in labels
            out['label_error'] += bool(r.get('_error'))
            out['invalid_label'] += bool(validate_label(r.get('label')))
            labels[r['instruction']] = r.get('label')
        out['missing_label_keys'] = len(set(keys) - labels.keys())
        out['extra_label_keys'] = len(labels.keys() - set(keys))
        labeled_ids = set()
        assets = {k:set() for k in ('src','tgt','mask')}
        for r in rows(leaf / 'hc_labeled.jsonl'):
            uid = r['uid']
            out['b04_records'] += 1
            out['b04_duplicate_uid'] += uid in labeled_ids
            labeled_ids.add(uid)
            original = {k:v for k,v in r.items() if k not in ('label','llm_label_missing')}
            out['b04_original_mismatch'] += candidates.get(uid) != digest(original)
            out['b04_label_mapping_mismatch'] += r.get('label') != labels.get(instruction_key(r))
            out['b04_missing_label'] += bool(r.get('llm_label_missing')) or not isinstance(r.get('label',{}).get('is_human_centric'), bool)
            if r.get('label',{}).get('is_human_centric') is True:
                out['human'] += 1
                info = r['source_info']
                for role, archive, name in [('src','source_archive','source_file'),('tgt','asset_archive','target_file'),('mask','asset_archive','mask_file')]:
                    assets[role].add((info[archive], info[name]))
        out['b04_missing_uid'] = len(candidates.keys() - labeled_ids)
        out['b04_extra_uid'] = len(labeled_ids - candidates.keys())
        for role, refs in assets.items():
            out[f'{role}_required_unique'] = len(refs)
        report['subsets'][subset] = dict(out)
        print(subset, json.dumps(dict(out)), flush=True)
    report['metadata']['a02_missing_sample_ids'] = len(raw.keys() - all_a_ids)
    report['metadata']['a02_extra_sample_ids'] = len(all_a_ids - raw.keys())
    output = IE / 'outputs/audit/summary.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')

if __name__ == '__main__':
    main()
