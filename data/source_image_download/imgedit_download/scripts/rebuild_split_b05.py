#!/usr/bin/env python3
"""Install the B05 split integration, rebuild three subsets, clear their C05.

Run with permission to write the formal B05/C05 directories. Original B05
files and scripts are backed up here; C05 results are deleted at user request.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from datetime import datetime, timezone

from split_multiturn_real_ref_cases import SUBSETS, read_jsonl, split_row

DOWNLOAD = Path(__file__).resolve().parents[1]
PROJECT = DOWNLOAD.parents[2]
B05 = PROJECT / 'data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing'
C05 = PROJECT / 'src/dataset_collection/C_image_processing/05_filter_src_image'
CODE = DOWNLOAD / 'data/multiturn_traceable_restore/code'
OUTPUT = B05 / 'outputs/00_resolve_local_path/imgedit/imgedit'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b''):
            h.update(block)
    return h.hexdigest()


def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    receipt = DOWNLOAD / 'data/multiturn_split_install' / stamp
    receipt.mkdir(parents=True)
    files = {
        'src/imgedit/resolve_local_path.py': CODE / 'resolve_local_path_split.py',
        'scripts/run_imgedit.sh': CODE / 'run_imgedit_split.sh',
        'scripts/run.sh': CODE / 'b05_run_split.sh',
    }
    for subset in SUBSETS:
        path = OUTPUT / subset / 'hc_labeled.jsonl'
        backup = receipt / 'before' / subset / path.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)
    for relative, staged in files.items():
        target = B05 / relative
        backup = receipt / 'code_before' / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, backup)
        temporary = target.with_suffix(target.suffix + '.split.tmp')
        shutil.copy2(staged, temporary)
        temporary.chmod(target.stat().st_mode)
        os.replace(temporary, target)
        print('Installed', target, flush=True)
    deleted = []
    for stage in ('01_resolution_measuring', '02_aesthetic_scoring'):
        for subset in SUBSETS:
            directory = C05 / 'outputs' / stage / 'imgedit/imgedit' / subset
            if directory.exists():
                deleted.append({'path': str(directory), 'files': [str(p.relative_to(directory)) for p in directory.rglob('*') if p.is_file()]})
                shutil.rmtree(directory)
                print('Deleted C05 results', directory, flush=True)
    (receipt / 'deleted_c05.json').write_text(json.dumps(deleted, indent=2) + '\n')
    result = {}
    for subset in SUBSETS:
        print('Rebuilding B05', subset, flush=True)
        with (receipt / (subset + '.log')).open('w') as log:
            subprocess.run(['bash', 'scripts/run.sh', 'imgedit', subset], cwd=B05,
                           env={**os.environ, 'WORKERS': '64'},
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        canonical = list(read_jsonl(DOWNLOAD / 'data/multiturn_real_ref_matches' / subset / 'hc_labeled.jsonl'))
        expected = {r['uid']: r for parent in canonical for r in split_row(parent)}
        active = list(read_jsonl(OUTPUT / subset / 'hc_labeled.jsonl'))
        actual = {r['uid']: r for r in active}
        assert len(actual) == len(active) and actual.keys() == expected.keys(), subset
        for uid, row in actual.items():
            reference = expected[uid]
            for key in ('instructions', 'real_image_ref', 'local_images', 'multiturn_parent_uid',
                        'multiturn_direction', 'multiturn_match_state_index', 'multiturn_candidate_ref',
                        'multiturn_instruction_slice', 'provenance_match'):
                assert row[key] == reference[key], (uid, key)
        result[subset] = {'parents': len(canonical), 'records': len(active),
                          'sha256': digest(OUTPUT / subset / 'hc_labeled.jsonl')}
        print('Verified B05', subset, result[subset], flush=True)
        (receipt / 'verified.json').write_text(json.dumps(result, indent=2) + '\n')
    print('Completed; receipt:', receipt, flush=True)


if __name__ == '__main__':
    main()
