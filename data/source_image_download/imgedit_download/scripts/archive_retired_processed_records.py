#!/usr/bin/env python3
"""Archive published B/05 and C/05 records for retired ImgEdit image groups.

The three multi-turn subsets remain archived. C/06 has no published records
for them. This script checks every UID and
source-image group before atomically moving each JSONL on the same filesystem.
It can be rerun after an interruption.
"""

import json
import os
from pathlib import Path
import sys

PROJECT = Path('/home/featurize/work/t2i_10_concept_grounded_face_edit')
DOWNLOAD = PROJECT / 'data/source_image_download/imgedit_download'
ARCHIVE = DOWNLOAD / 'archive'
B05 = PROJECT / 'data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path/imgedit/imgedit'
C05 = PROJECT / 'src/dataset_collection/C_image_processing/05_filter_src_image/outputs'
STAGES = {
    'B05/00_resolve_local_path': B05,
    'C05/01_resolution_measuring': C05 / '01_resolution_measuring/imgedit/imgedit',
    'C05/02_aesthetic_scoring': C05 / '02_aesthetic_scoring/imgedit/imgedit',
}
GROUPS = {
    'content_memory': {'results_content_memory_part2'},
    'content_understanding': {'results_content_understanding_part2'},
    'version_backtracking': {'results_version_backtracking_part0'},
}


def check_file(path, groups):
    uids = set()
    counts = {group: 0 for group in groups}
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            uid = row['uid']
            if uid in uids:
                raise RuntimeError(f'Duplicate UID in {path}: {uid}')
            uids.add(uid)
            ref = row['real_image_ref']
            parts = Path(ref).parts
            if len(parts) < 3 or parts[0] != 'source_images' or parts[1] not in groups:
                raise RuntimeError(f'Unexpected source image in {path}: {ref}')
            counts[parts[1]] += 1
    return uids, counts


def main():
    if sys.argv[1:] not in ([], ['--check']):
        raise SystemExit('Usage: archive_retired_processed_records.py [--check]')
    check_only = sys.argv[1:] == ['--check']
    moves = []
    for subset, groups in GROUPS.items():
        for group in groups:
            if not (ARCHIVE / 'outputs/records' / f'{group}.jsonl').is_file():
                raise RuntimeError(f'Archived download record missing: {group}')
        baseline = None
        for stage, root in STAGES.items():
            source = root / subset / 'hc_labeled.jsonl'
            target = ARCHIVE / 'processed_records' / stage / subset / 'hc_labeled.jsonl'
            if source.is_file() and target.exists():
                raise RuntimeError(f'Both active and archived records exist: {source}')
            if not source.is_file() and not target.is_file():
                raise RuntimeError(f'Records missing: {source}')
            current = source if source.is_file() else target
            uids, counts = check_file(current, groups)
            if baseline is not None and uids != baseline:
                raise RuntimeError(f'UID mismatch for {subset} at {stage}')
            baseline = uids
            print(stage, subset, len(uids), counts, flush=True)
            if current == source:
                moves.append((source, target))
    if check_only:
        print(f'Preflight passed; {len(moves)} files ready to archive', flush=True)
        return
    for source, target in moves:
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.stat().st_dev != target.parent.stat().st_dev:
            raise RuntimeError(f'Cross-filesystem move refused: {source}')
        os.rename(source, target)
        print('moved', source, '->', target, flush=True)
    print(f'Archived {len(moves)} processed record files', flush=True)


if __name__ == '__main__':
    main()
