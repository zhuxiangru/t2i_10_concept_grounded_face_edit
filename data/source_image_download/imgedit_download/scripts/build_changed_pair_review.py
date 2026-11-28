#!/usr/bin/env python3
"""Review archived ImgEdit pairs with unchanged pairs removed and local crops."""

import html
import json
import os
from pathlib import Path

from PIL import Image, ImageChops


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'archive/previews'
CROPS = OUT / 'changed_pair_crops'

# Normalized source-image coordinates. These cover the details flagged in review.
DETAILS = {
    '00089_00004_000043030': ('左侧人物举起的手臂', (0.13, 0.09, 0.43, 0.56)),
    '00121_00018_000185321': ('右侧两位人物面部', (0.61, 0.23, 1.00, 0.68)),
    '00086_00031_000318384': ('中间人物面部', (0.39, 0.12, 0.69, 0.55)),
    '00042_00005_000058984': ('右二小男孩面部', (0.69, 0.16, 0.93, 0.51)),
    '00024_00003_000038767': ('歌手面部', (0.46, 0.07, 0.77, 0.46)),
    '00112_00030_000303658': ('左侧女性嘴唇', (0.25, 0.24, 0.56, 0.63)),
}


def rows():
    return (json.loads((OUT / 'multiturn_origin_examples.json').read_text()) +
            json.loads((OUT / 'add_source_target_examples.json').read_text()))


def url(path):
    return html.escape(os.path.relpath(path, OUT), quote=True)


def make_crop(image, box, dest):
    w, h = image.size
    pixels = tuple(round(v * (w if i % 2 == 0 else h)) for i, v in enumerate(box))
    image.crop(pixels).save(dest, quality=94, subsampling=0)


def main():
    CROPS.mkdir(exist_ok=True)
    kept, excluded = [], []
    for row in rows():
        src_path, tgt_path = Path(row['source_path']), Path(row['target_path'])
        with Image.open(src_path) as source_file, Image.open(tgt_path) as target_file:
            source, target = source_file.convert('RGB'), target_file.convert('RGB')
            identical = source.size == target.size and ImageChops.difference(source, target).getbbox() is None
            if identical:
                excluded.append({'subset': row['subset'], 'uid': row['uid'], 'reason': 'pixel_identical'})
                continue
            name = src_path.parent.name
            if name in DETAILS:
                label, box = DETAILS[name]
                crop_paths = []
                for side, image in [('source', source), ('target', target)]:
                    dest = CROPS / f'{name}_{side}.jpg'
                    make_crop(image, box, dest)
                    crop_paths.append(str(dest))
                row['detail'] = {'label': label, 'source_crop': crop_paths[0], 'target_crop': crop_paths[1]}
        kept.append(row)

    manifest = {'included': kept, 'excluded': excluded,
                'rule': 'Exclude pixel-identical source/target pairs; retain visible local edits.'}
    (OUT / 'changed_pair_review.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    style = '''body{font:16px/1.5 system-ui,sans-serif;max-width:1800px;margin:24px auto;padding:0 18px;background:#f5f6f8;color:#202124}
    .note,.card{padding:16px;border-radius:10px;background:white;margin:18px 0}.note{background:#eaf3ff}
    .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}figure{margin:0;min-width:0}
    img{display:block;width:100%;height:auto;object-fit:contain;background:#eee}figcaption{text-align:center;font-weight:650}
    .crop img{max-height:650px;object-fit:contain}.path{font:12px/1.4 ui-monospace,monospace;overflow-wrap:anywhere}
    summary{cursor:pointer;font-weight:600} @media(max-width:900px){.grid{grid-template-columns:1fr}}'''
    parts = ['<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>ImgEdit 有变化配对局部审阅</title><style>',
             style, '</style></head><body><h1>ImgEdit 有变化配对：源图 / 目标图</h1>',
             f'<p class="note">原有 24 组，排除 {len(excluded)} 组逐像素完全相同的配对，保留 {len(kept)} 组。优先展示你指出的 6 组局部细节。点击整图可打开原始分辨率。局部裁切只是放大相同位置，仍需人工比较结构、清晰度与不自然痕迹；差异本身不证明哪一侧是自然来源。</p>']
    for group, selected in [('重点局部', [r for r in kept if 'detail' in r]),
                            ('其他有变化的配对', [r for r in kept if 'detail' not in r])]:
        parts.append(f'<h2>{group}（{len(selected)} 组）</h2>')
        for row in selected:
            name = Path(row['source_path']).parent.name
            parts.append(f'<article class="card"><h3>{html.escape(row["subset"])} · {html.escape(name)}</h3>')
            if 'detail' in row:
                detail = row['detail']
                parts.append(f'<p>局部放大：{html.escape(detail["label"])}</p><div class="grid crop">')
                for side, label in [('source_crop', 'SOURCE 局部'), ('target_crop', 'TARGET 局部')]:
                    parts.append(f'<figure><img src="{url(detail[side])}" alt="{label}"><figcaption>{label}</figcaption></figure>')
                parts.append('</div>')
            parts.append('<details open><summary>查看整图与原始路径</summary><div class="grid">')
            for side, label in [('source_path', 'SOURCE'), ('target_path', 'TARGET')]:
                path = row[side]
                parts.append(f'<figure><a href="{url(path)}" target="_blank"><img loading="lazy" src="{url(path)}" alt="{label}"></a><figcaption>{label}</figcaption><div class="path">{html.escape(path)}</div></figure>')
            parts.append('</div></details></article>')
    parts.append('<h2>排除的完全相同配对</h2><ul>')
    parts.extend(f'<li>{html.escape(row["subset"])} · {html.escape(row["uid"])}</li>' for row in excluded)
    parts.append('</ul></body></html>')
    dest = OUT / 'changed_pair_review.html'
    dest.write_text(''.join(parts), encoding='utf-8')
    print(f'Included {len(kept)} pairs; excluded {len(excluded)} identical pairs; wrote {dest}')


if __name__ == '__main__':
    main()
