"""Fetch small original OmniEdit train samples via HF viewer; never fetch shards."""
import concurrent.futures as cf
import html
import json
from pathlib import Path
import time
import shutil

import requests
from PIL import Image, ImageOps, ImageDraw

ROOT = Path(__file__).resolve().parents[2] / 'outputs/review/omniedit_original/sample_review'
DATASET = 'TIGER-Lab/OmniEdit-Filtered-1.2M'
ROOT.mkdir(parents=True, exist_ok=True)


def get(url, params=None):
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, timeout=45)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(2)


def rows(offset):
    cache = ROOT / f'rows_{offset}.json'
    old = Path(f'/tmp/omni_rows_{offset}.json')
    if not cache.exists() and old.exists():
        cache.write_bytes(old.read_bytes())
    if cache.exists():
        return json.loads(cache.read_text())['rows']
    r = get('https://datasets-server.huggingface.co/rows', {
        'dataset': DATASET, 'config': 'default', 'split': 'train',
        'offset': offset, 'length': 10,
    })
    cache.write_text(r.text)
    return r.json()['rows']


def main():
    selected = {}
    manifest = ROOT / 'manifest.jsonl'
    if manifest.exists():
        for line in manifest.read_text().splitlines():
            record = json.loads(line)
            selected.setdefault(record.get('review_group', record['task']), {})[record['omni_edit_id']] = {
                'row_idx': record['row_idx'], 'row': record,
            }
    offsets = sorted(set(range(0, 1200001, 100000)) | {1120000, 1150000, 1180000})
    with cf.ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(rows, o): o for o in offsets}
        for f in cf.as_completed(futures):
            try:
                batch = f.result()
                print(futures[f], sorted({x['row']['task'] for x in batch}), flush=True)
            except Exception as e:
                print('ERROR', futures[f], str(e), flush=True)
    # Fixed offset order makes selection reproducible regardless of response order.
    for p in sorted(ROOT.glob('rows_*.json'), key=lambda p: int(p.stem.split('_')[1])):
        for item in json.loads(p.read_text())['rows']:
            row = item['row']
            group = selected.setdefault(row['task'], {})
            if len(group) < 10:
                group.setdefault(row['omni_edit_id'], item)
    # Explicitly manual candidates, NOT an official Background Swap label.
    candidate_rows = {450004, 500001, 500005, 500008, 600000,
                      700000, 720002, 720003, 720009, 740008}
    candidates = selected.setdefault('background_candidates', {})
    for p in ROOT.glob('rows_*.json'):
        for item in json.loads(p.read_text())['rows']:
            if item['row_idx'] in candidate_rows:
                candidates[item['row']['omni_edit_id']] = item
    jobs = []
    records = []
    for task, group in sorted(selected.items()):
        for item in group.values():
            row = item['row']
            folder = ROOT / task
            folder.mkdir(exist_ok=True)
            record = dict(row, row_idx=item['row_idx'], dataset=DATASET, split='train', review_group=task)
            record['review_group_basis'] = ('Manual instruction-based background/scene candidate; official task remains swap; not verified as paper Background Swap pipeline' if task == 'background_candidates' else 'official task')
            for side, field in [('src', 'src_img'), ('tgt', 'edited_img')]:
                path = folder / f"{row['omni_edit_id']}_{side}.jpg"
                record[side + '_local'] = str(path.relative_to(ROOT))
                jobs.append((row[field]['src'], path, item['row_idx'], field))
            records.append(record)

    def download(job):
        url, path, row_idx, field = job
        if not path.exists():
            for existing in ROOT.glob('*/' + path.name):
                if existing != path:
                    shutil.copyfile(existing, path)
                    break
        if not path.exists():
            try:
                data = get(url).content
            except requests.HTTPError as exc:
                if exc.response.status_code != 403:
                    raise
                refreshed = get('https://datasets-server.huggingface.co/rows', {
                    'dataset': DATASET, 'config': 'default', 'split': 'train',
                    'offset': row_idx, 'length': 1,
                }).json()['rows'][0]['row']
                data = get(refreshed[field]['src']).content
            tmp = path.with_suffix('.tmp')
            tmp.write_bytes(data)
            with Image.open(tmp) as im:
                im.verify()
            tmp.replace(path)
        with Image.open(path) as im:
            im.verify()

    failures = []
    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(download, job): job[1] for job in jobs}
        for f in cf.as_completed(futures):
            try:
                f.result()
            except Exception as e:
                failures.append({'path': str(futures[f]), 'error': str(e)})
    (ROOT / 'manifest.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records))
    (ROOT / 'errors.json').write_text(json.dumps(failures, indent=2))
    page = ['<!doctype html><meta charset="utf-8"><title>OmniEdit SRC / TGT review</title>',
            '<style>body{font-family:sans-serif;margin:24px}article{border-top:1px solid #aaa;padding:15px} .pair{display:flex;gap:16px}.pair a{width:48%}img{width:100%;height:380px;object-fit:contain;background:#eee}</style>',
            '<h1>Original OmniEdit: SRC (left) / TGT (right)</h1>',
            '<p>Train split; convenience samples, not random or representative. Six official task labels plus 10 manually selected background/scene candidates (official task=swap), NOT verified Background Swap pipeline samples. Some candidate pairs also appear in swap. Viewer images may differ in encoding from parquet originals. Appearance alone cannot establish provenance.</p>']
    for task in sorted(selected):
        page.append('<h2>' + html.escape(task) + '</h2>')
        sheet = Image.new('RGB', (800, 10 * 290), 'white')
        draw = ImageDraw.Draw(sheet)
        for i, rec in enumerate(r for r in records if r['review_group'] == task):
            page.append('<article><b>' + html.escape(rec['omni_edit_id']) + '</b><p>' + html.escape(' | '.join(rec['edited_prompt_list'])) + '</p><div class="pair">')
            for j, side in enumerate(['src', 'tgt']):
                rel = rec[side + '_local']
                page.append(f'<a href="{rel}">{side.upper()}<img loading="lazy" src="{rel}"></a>')
                p = ROOT / rel
                if p.exists():
                    with Image.open(p) as im:
                        thumb = ImageOps.contain(im.convert('RGB'), (390, 250))
                        sheet.paste(thumb, (j * 400 + (400-thumb.width)//2, i*290+30))
                draw.text((j*400+5, i*290+5), side.upper() + ' ' + rec['omni_edit_id'], fill='black')
            page.append('</div></article>')
        sheet.save(ROOT / f'{task}_contact.jpg', quality=88)
    (ROOT / 'index.html').write_text('\n'.join(page))
    summary = {'dataset': DATASET, 'counts': {k: len(v) for k,v in selected.items()}, 'unique_ids': len({r['omni_edit_id'] for r in records}), 'images_ok': len(jobs)-len(failures), 'errors': len(failures), 'sampling': 'fixed-offset convenience sample, not random; background_candidates manually selected from swap', 'unresolved': 'Official Background Swap category/pipeline not established; candidates are not a substitute for provenance.'}
    (ROOT / 'summary.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary), flush=True)
    if len(selected) != 7 or failures or any(len(v) != 10 for v in selected.values()):
        raise SystemExit('Incomplete sample; inspect summary/errors and rerun.')


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--dev-probe':
        def dev_probe(offset):
            r = get('https://datasets-server.huggingface.co/rows', {'dataset': DATASET, 'config': 'default', 'split': 'dev', 'offset': offset, 'length': 10})
            (ROOT / f'dev_{offset}.json').write_text(r.text)
            print(offset, sorted({x['row']['task'] for x in r.json()['rows']}), flush=True)
        with cf.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(dev_probe, range(0, 700, 100)))
    elif len(sys.argv) > 1 and sys.argv[1] == '--probe':
        with cf.ThreadPoolExecutor(max_workers=3) as pool:
            for batch in pool.map(rows, map(int, sys.argv[2:])):
                print([(x['row_idx'], x['row']['task']) for x in batch][:1], flush=True)
    else:
        main()
