#!/usr/bin/env python3
"""Read-only UID/field audit of the current 05–08 pipeline. Standard library only."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile


MODULE = Path(__file__).resolve().parents[1]
DEFAULT_PROJECT = MODULE.parents[3]
STAGES = {
    'source': 'data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path',
    '05/01': '05_filter_src_image/outputs/01_resolution_measuring',
    '05/02': '05_filter_src_image/outputs/02_aesthetic_scoring',
    '06/01': '06_match_src_image_instruction/outputs/01_classify_instruction_in_taxonomy',
    '06/02': '06_match_src_image_instruction/outputs/02_judge_image_quality',
    '06/03': '06_match_src_image_instruction/outputs/03_classify_image_in_taxonomy',
    '06/04': '06_match_src_image_instruction/outputs/04_judge_and_fix_forward',
    '07/01': '07_generate_tgt_image/outputs/01_generate_questions',
    '07/02': '07_generate_tgt_image/outputs/02_collect_and_generate_candidates',
    '07/03': '07_generate_tgt_image/outputs/03_judge_and_select_best',
    '07/04': '07_generate_tgt_image/outputs/04_loop_generate_until_pass',
    '08/01': '08_generate_reverse_instruction/outputs/01_judge_and_fix_reverse',
}
# A stage may ADD its own fields. Existing values remain checked, not hidden.
ADDITIONS = {
    '05/01': ['/real_image_ref_info/size'],
    '05/02': ['/real_image_ref_info/aesthetic_clipscore'],
    '06/01': ['/classify_info'],
    '06/02': ['/real_image_ref_portrait_info'],
    '06/03': ['/image_in_taxonomy'],
    '06/04': ['/forward_info'],
    '07/01': ['/question_generation_info'],
    '07/02': ['/target_image_info'],
    '07/03': ['/select_edited_image_info', '/question_generation_info'],
    '07/04': ['/loop_edited_image_info', '/target_image_info/candidates',
              '/select_edited_image_info', '/pipeline_drop'],
    '08/01': ['/reverse_info'],
}
ORDER = list(STAGES)
EDGES = {stage: (ORDER[i-1], stage) for i, stage in enumerate(ORDER) if i}
EDGES['07/03-questions'] = ('07/01', '07/03')
BLOCKED = re.compile(r'archive|backup|resume|pending|checkpoint|snapshot|shard|(?:^|[_.-])(?:tmp|temp)(?:$|[_.-])|\d{4}[-_]\d{2}[-_]\d{2}', re.I)
MISSING = object()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def pointer(key):
    return str(key).replace('~', '~0').replace('/', '~1')


def under(path, roots):
    return any(path == root or path.startswith(root + '/') for root in roots)


def differences(a, b, path=''):
    """Compare objects recursively; preserve missing/null distinction and list order."""
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(a.keys() | b.keys()):
            yield from differences(a.get(key, MISSING), b.get(key, MISSING), path + '/' + pointer(key))
    elif a is MISSING and isinstance(b, dict) and b:
        for key in sorted(b):
            yield from differences(MISSING, b[key], path + '/' + pointer(key))
    elif a is MISSING:
        yield 'added', path, a, b
    elif b is MISSING:
        yield 'removed', path, a, b
    elif canonical(a) != canonical(b):
        yield 'changed', path, a, b


def category(edge, kind, path, before, after):
    if edge == '07/03-questions':
        return 'question_source_mismatch'
    if edge == '07/04':
        if under(path, ['/select_edited_image_info', '/loop_edited_image_info', '/pipeline_drop']):
            return 'declared_stage04_update'
        if path == '/target_image_info/candidates' and kind == 'changed':
            if (isinstance(before, list) and isinstance(after, list)
                    and len(after) >= len(before)
                    and canonical(after[:len(before)]) == canonical(before)):
                return 'declared_candidate_append'
            return 'candidate_removed_changed_or_reordered'
    if kind == 'added' and under(path, ADDITIONS[edge]):
        return 'allowed_addition'
    if kind == 'added' and any(root.startswith(path + '/') for root in ADDITIONS[edge]) and after == {}:
        return 'allowed_addition'
    if edge == '07/03' and path == '/question_generation_info' and kind == 'removed' and before is None:
        return 'declared_null_question_cleanup'
    if under(path, ADDITIONS[edge]):
        return 'existing_stage_field_' + kind
    return 'inherited_field_' + kind


EXPECTED = {'allowed_addition', 'declared_stage04_update', 'declared_candidate_append', 'declared_null_question_cleanup'}


def files(root, subset):
    """Only current formal filenames; prune forbidden directories before descent."""
    result = {}
    if not root.is_dir():
        return result
    for base, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and not BLOCKED.search(d)
                         and not (Path(base) / d).is_symlink())
        if 'hc_labeled.jsonl' in names:
            p = Path(base) / 'hc_labeled.jsonl'
            rel = p.relative_to(root).as_posix()
            if not p.is_symlink() and (not subset or rel == subset.rstrip('/') + '/hc_labeled.jsonl'
                                      or rel.startswith(subset.rstrip('/') + '/')):
                result[rel] = p
    return result


def metadata(path):
    s = path.stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns]


def scan(path, side, counts, emit, limit):
    """Yield valid records; count invalid physical lines instead of silently losing them."""
    h = hashlib.sha256()
    counts[side + '_start_signature'] = metadata(path)
    lines = valid = 0
    with path.open('rb') as stream:
        while not limit or lines < limit:
            raw = stream.readline()
            if not raw:
                break
            lines += 1; h.update(raw)
            if not raw.strip():
                emit('blank_line', side=side, line=lines); continue
            try:
                r = json.loads(raw, parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))
                if not isinstance(r, dict):
                    emit('non_object_record', side=side, line=lines); continue
                uid = r.get('uid')
                if not isinstance(uid, str) or not uid:
                    emit('missing_or_invalid_uid', side=side, line=lines); continue
                canonical(r)
            except (ValueError, UnicodeError, TypeError, RecursionError) as exc:
                emit('invalid_json', side=side, line=lines, error=type(exc).__name__); continue
            valid += 1
            yield lines, uid, r
    counts[side + '_physical_lines'] = lines
    counts[side + '_valid_records'] = valid
    counts[side + '_sha256'] = h.hexdigest()
    counts[side + '_end_signature'] = metadata(path)


def compare_pair(edge, upstream, downstream, details, max_examples=20, limit=0):
    result = {'input': str(upstream), 'output': str(downstream), 'counts': {}, 'examples': []}
    counts = collections.Counter(); field_counts = collections.Counter(); mismatched = set()
    def emit(kind, **info):
        counts[kind] += 1
        item = {'edge': edge, 'input': str(upstream), 'output': str(downstream), 'kind': kind, **info}
        details.write(json.dumps(item, ensure_ascii=False) + '\n')
        if len(result['examples']) < max_examples:
            result['examples'].append(item)
    if not upstream or not downstream or not upstream.is_file() or not downstream.is_file():
        emit('missing_file', input_exists=bool(upstream and upstream.is_file()),
             output_exists=bool(downstream and downstream.is_file()))
        result.update(status='incomplete', counts=dict(counts)); return result
    # Disk index holds one record per UID, so multi-GB JSONL files never load at once.
    with tempfile.TemporaryDirectory(prefix='pipeline-audit-') as work:
        db = sqlite3.connect(str(Path(work) / 'index.sqlite'))
        db.execute('CREATE TABLE source(uid TEXT PRIMARY KEY, record TEXT, line INTEGER, copies INTEGER, seen INTEGER DEFAULT 0)')
        db.execute('CREATE TABLE target(uid TEXT PRIMARY KEY, line INTEGER)')
        for line, uid, record in scan(upstream, 'input', result, emit, limit):
            stored = ({'question_generation_info': record['question_generation_info']}
                      if edge == '07/03-questions' and 'question_generation_info' in record else
                      {} if edge == '07/03-questions' else record)
            try:
                db.execute('INSERT INTO source(uid,record,line,copies) VALUES(?,?,?,1)', (uid, canonical(stored), line))
            except sqlite3.IntegrityError:
                db.execute('UPDATE source SET copies=copies+1 WHERE uid=?', (uid,))
                emit('duplicate_input_uid', uid=uid, line=line)
        db.commit()
        for line, uid, record in scan(downstream, 'output', result, emit, limit):
            try:
                db.execute('INSERT INTO target VALUES(?,?)', (uid,line))
            except sqlite3.IntegrityError:
                emit('duplicate_output_uid', uid=uid, line=line)
            row = db.execute('SELECT record,line,copies FROM source WHERE uid=?', (uid,)).fetchone()
            if row is None:
                emit('output_uid_not_in_input', uid=uid, line=line); continue
            db.execute('UPDATE source SET seen=1 WHERE uid=?', (uid,))
            if row[2] != 1:
                emit('ambiguous_input_uid', uid=uid, line=line); continue
            before = json.loads(row[0])
            if edge == '07/03-questions':
                record = {'question_generation_info': record['question_generation_info']} if 'question_generation_info' in record else {}
                # 01 may have questions for cases 03 legitimately filtered before attaching them.
                # Check only a present non-null downstream question; absence is reported separately.
                if record.get('question_generation_info') is None:
                    counts['question_not_carried_unverified'] += 1; continue
            counts['matched_records'] += 1
            for kind, path, a, b in differences(before, record):
                label = category(edge, kind, path, a, b)
                field_counts[(label, path)] += 1
                if label in EXPECTED:
                    counts[label] += 1
                else:
                    mismatched.add(uid)
                    emit(label, uid=uid, input_line=row[1], output_line=line, path=path,
                         before_sha256=None if a is MISSING else digest(a),
                         after_sha256=None if b is MISSING else digest(b))
        for uid, line in db.execute('SELECT uid,line FROM source WHERE seen=0'):
            emit('input_uid_missing_from_output', uid=uid, input_line=line)
        result['input_unique_uids'] = db.execute('SELECT COUNT(*) FROM source').fetchone()[0]
        result['output_unique_uids'] = db.execute('SELECT COUNT(*) FROM target').fetchone()[0]
        db.close()
    # Recheck input after the entire pair, not only immediately after its scan.
    for side, path in [('input',upstream),('output',downstream)]:
        result[side + '_final_signature'] = metadata(path)
        if result[side + '_final_signature'] != result[side + '_start_signature']:
            emit('file_changed_during_audit', side=side)
    counts['field_mismatch_uids'] = len(mismatched)
    result['counts'] = dict(counts)
    result['field_counts'] = [{'kind': k, 'path': p, 'count': n} for (k,p),n in sorted(field_counts.items())]
    issues = sum(v for k,v in counts.items() if k not in EXPECTED | {'matched_records','field_mismatch_uids','question_not_carried_unverified'})
    result['status'] = ('sampled_not_conclusive' if limit else 'unstable' if counts['file_changed_during_audit']
                        else 'differences' if issues else 'pass')
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-root', type=Path, default=DEFAULT_PROJECT)
    ap.add_argument('--source-root', type=Path, help='Override input directory of 05/01')
    ap.add_argument('--edge', action='append', choices=list(EDGES), help='Repeatable; default: every edge')
    ap.add_argument('--subset', default='', help='Relative subset or dataset prefix, e.g. pico-banana-400k/pico/sft')
    ap.add_argument('--list', action='store_true', help='List paths only; do not read JSONL or write reports')
    ap.add_argument('--report-dir', type=Path, help='New directory outside pipeline outputs; required unless --list')
    ap.add_argument('--sample-lines', type=int, default=0, help='Diagnostic only; independently samples each file, never establishes UID completeness')
    ap.add_argument('--max-examples', type=int, default=20)
    args = ap.parse_args()
    if args.sample_lines < 0 or args.max_examples < 0:
        ap.error('Counts cannot be negative')
    project = args.project_root.resolve()
    base = project / 'src/dataset_collection/C_image_processing'
    roots = {k:(project / v if k == 'source' else base / v) for k,v in STAGES.items()}
    if args.source_root:
        roots['source'] = args.source_root.resolve()
    for root in roots.values():
        if root.resolve() != root.absolute():
            ap.error('Symlink stage root refused: ' + str(root))
    edges = args.edge or list(EDGES)
    jobs = []
    inventories = {k:files(v,args.subset) for k,v in roots.items() if any(k in EDGES[e] for e in edges)}
    for edge in edges:
        a,b = EDGES[edge]
        keys = sorted(inventories[a].keys() | inventories[b].keys())
        if not keys:
            jobs.append((edge,None,None))
        for rel in keys:
            jobs.append((edge, roots[a]/rel, roots[b]/rel))
    if args.list:
        print(json.dumps([{'edge':e,'input':str(a),'output':str(b)} for e,a,b in jobs],ensure_ascii=False,indent=2)); return 0
    if not args.report_dir:
        ap.error('--report-dir required (or use --list)')
    report = args.report_dir.resolve()
    protected = [base / name / 'outputs' for name in
                 ['05_filter_src_image','06_match_src_image_instruction','07_generate_tgt_image','08_generate_reverse_instruction']] + [roots['source']]
    if any(report == p or p in report.parents for p in protected):
        ap.error('Report directory must be outside pipeline output trees')
    report.mkdir(parents=True, exist_ok=False)
    summary = {'policy':'new stage fields allowed; existing fields compared; explicit 04 mutations counted',
               'sample_lines':args.sample_lines,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               'edges':{e:{'input_stage':EDGES[e][0],'output_stage':EDGES[e][1],
                           'allowed_additions':ADDITIONS.get(e,[])} for e in edges},'pairs':[],'state':'running'}
    def save():
        p=report/'summary.json.tmp'
        p.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
        os.replace(p,report/'summary.json')
    save()
    try:
        with (report/'differences.jsonl').open('x') as details:
            for i,(edge,a,b) in enumerate(jobs,1):
                print(f'[{i}/{len(jobs)}] {edge} {a}',flush=True)
                result=compare_pair(edge,a,b,details,args.max_examples,args.sample_lines)
                result['edge']=edge; summary['pairs'].append(result); details.flush(); save()
                print(f"  {result['status']}: {result['counts']}",flush=True)
        summary['state']='complete'; save()
    except BaseException as exc:
        summary.update(state='interrupted',error=str(exc)); save(); raise
    return 0 if all(p['status']=='pass' for p in summary['pairs']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
