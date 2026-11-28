#!/usr/bin/env python3
"""Build a standalone local review page for low-agreement forward instructions."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'manual/rewrite_review_20261111'
SOURCE = ROOT / 'manual/disagreement_recheck_new_prompt_20261110/results.jsonl'
DATA_ROOT = ROOT.parents[3] / 'data/source_image_download'
sys.path.insert(0, str(ROOT.parent))
from image_paths import resolve_image_path


def load_candidates():
    selected = {}
    for line in SOURCE.open(encoding='utf-8'):
        row = json.loads(line)
        if row['complete'] and row['pass_votes'] >= 2:
            continue
        selected[row['uid']] = row
    if len(selected) != 702:
        raise ValueError(f'Expected 702 rows, got {len(selected)}')
    records = {}
    for source in {Path(row['source_file']) for row in selected.values()}:
        for line in source.open(encoding='utf-8'):
            record = json.loads(line)
            if record['uid'] in selected:
                records[record['uid']] = record
    if set(records) != set(selected):
        raise ValueError(f'Missing source rows: {len(set(selected) - set(records))}')
    return selected, records


def image_path(dataset, record):
    root = DATA_ROOT / ('pico_download/outputs/source_images' if dataset == 'pico'
                        else 'imgedit_download/outputs')
    ref = ((record.get('local_images') or {}).get('real_image_ref')
           or record.get('real_image_ref')
           or (record.get('local_images') or {}).get('src_image_ref'))
    return resolve_image_path(root, ref)


def build():
    selected, records = load_candidates()
    assets = HERE / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    data = []
    distribution = Counter()
    for uid, row in selected.items():
        record = records[uid]
        source = image_path(row['dataset'], record)
        if not source.is_file():
            raise FileNotFoundError(source)
        name = hashlib.sha256(uid.encode('utf-8')).hexdigest()[:20] + '.jpg'
        target = assets / name
        if not target.is_file():
            with Image.open(source) as opened:
                image = ImageOps.exif_transpose(opened).convert('RGB')
                image.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
                image.save(target, 'JPEG', quality=86, optimize=True)
        status = 'incomplete' if not row['complete'] else f"{row['pass_votes']}/3"
        distribution[(row['dataset'], status)] += 1
        data.append({
            'uid': uid,
            'dataset': row['dataset'],
            'status': status,
            'instruction': row['instruction'],
            'image': 'assets/' + name,
            'categories': [f"{c['category']}/{c['subcategory']}" for c in record['classify_info']['categories']],
            'votes': row['votes'],
            'errors': row.get('errors') or {},
            'source_file': str(Path(row['source_file']).relative_to(ROOT)),
        })
    data.sort(key=lambda item: (item['dataset'], {'incomplete': 0, '0/3': 1, '1/3': 2}[item['status']], item['uid']))
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    template = (Path(__file__).with_name('rewrite_review_template_20261111.html')).read_text(encoding='utf-8')
    html = template.replace('/* REVIEW_DATA */', payload)
    target = HERE / 'index.html'
    target.write_text(html, encoding='utf-8')
    print(json.dumps({'html': str(target), 'records': len(data),
                      'distribution': {f'{dataset}:{status}': n for (dataset, status), n in distribution.items()},
                      'assets': len(list(assets.glob('*.jpg')))}, ensure_ascii=False))


if __name__ == '__main__':
    build()
