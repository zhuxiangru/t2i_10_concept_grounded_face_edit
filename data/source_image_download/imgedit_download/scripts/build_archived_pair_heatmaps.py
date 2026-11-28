#!/usr/bin/env python3
"""Build side-by-side source, target, and difference overlays for archived samples.

The heatmap is symmetric: it locates changed pixels, not the original side or
whether either image was AI-generated. Resizing for alignment can add weak
background differences, so interpret broad low-level heat cautiously.
"""

import base64
import html
import io
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PREVIEWS = ROOT / 'archive/previews'
SUBSETS = ('content_memory', 'content_understanding', 'version_backtracking', 'add')


def sample_rows():
    multi = json.loads((PREVIEWS / 'multiturn_origin_examples.json').read_text())
    add = json.loads((PREVIEWS / 'add_source_target_examples.json').read_text())
    rows = multi + add
    for subset in SUBSETS:
        if sum(row['subset'] == subset for row in rows) != 6:
            raise ValueError('Expected six samples for ' + subset)
    return rows


def panels(row):
    with Image.open(row['source_path']) as image:
        source = np.asarray(image.convert('RGB'))
    with Image.open(row['target_path']) as image:
        target = np.asarray(image.convert('RGB'))
    # Preserve the pair's approximate aspect ratio while aligning both arrays.
    width = round((source.shape[1] / source.shape[0] +
                   target.shape[1] / target.shape[0]) * 240)
    size = (width, 480)
    src = cv2.resize(source, size, interpolation=cv2.INTER_AREA)
    tgt = cv2.resize(target, size, interpolation=cv2.INTER_AREA)
    diff = cv2.absdiff(src, tgt).mean(axis=2).astype(np.uint8)
    diff = cv2.GaussianBlur(diff, (7, 7), 0)
    heat = np.clip((diff.astype(np.float32) - 12) * 4, 0, 255).astype(np.uint8)
    color = cv2.cvtColor(cv2.applyColorMap(heat, cv2.COLORMAP_JET), cv2.COLOR_BGR2RGB)
    opacity = (heat.astype(np.float32) / 255 * 0.65)[..., None]
    overlay = np.clip(tgt * (1 - opacity) + color * opacity, 0, 255).astype(np.uint8)
    return Image.fromarray(src), Image.fromarray(tgt), Image.fromarray(overlay)


def data_uri(image):
    stream = io.BytesIO()
    image.save(stream, format='JPEG', quality=92, subsampling=0)
    return 'data:image/jpeg;base64,' + base64.b64encode(stream.getvalue()).decode('ascii')


def main():
    rows = sample_rows()
    css = '''body{font:15px/1.5 system-ui,sans-serif;color:#202124;max-width:1900px;margin:24px auto;padding:0 18px;background:#f5f6f8}.note{background:#eaf3ff;padding:12px;border-radius:8px}.card{background:white;border:1px solid #ddd;border-radius:10px;padding:14px;margin:18px 0}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}figure{margin:0;min-width:0}img{width:100%;height:auto;object-fit:contain;background:#eee}figcaption{text-align:center;font-weight:600}.path{font:12px/1.4 ui-monospace,monospace;overflow-wrap:anywhere;background:#f3f4f5;padding:7px}details{margin-top:8px}@media(max-width:900px){.grid{grid-template-columns:1fr}}'''
    parts = ['<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>ImgEdit 源图目标图差异热力图</title><style>',
             css, '</style></head><body><h1>ImgEdit 源图 / 目标图差异热力图</h1>',
             '<p class="note">四类各 6 组。左：起始源图；中：最终目标图；右：差异热力图叠加在目标图上。暖色表示像素变化较大。热力图只定位变化，不判断哪张是自然原图或 AI 生成图。为对齐不同宽度，预览时两图缩放到同一尺寸，边缘和轻微亮度变化也可能发亮。下方有原始绝对路径。</p>']
    for subset in SUBSETS:
        parts.append('<h2>' + html.escape(subset) + '</h2>')
        subset_rows = [row for row in rows if row['subset'] == subset]
        sheet = Image.new('RGB', (3 * 370, 6 * 280), 'white')
        draw = ImageDraw.Draw(sheet)
        for index, row in enumerate(subset_rows):
            source, target, overlay = panels(row)
            parts.append('<article class="card"><div>' + html.escape(row['uid']) + '</div><div class="grid">')
            for col, (label, image) in enumerate((('SOURCE', source), ('TARGET', target),
                                                   ('DIFF overlay on TARGET', overlay))):
                parts.append(f'<figure><img loading="lazy" src="{data_uri(image)}" alt="{html.escape(label)}"><figcaption>{html.escape(label)}</figcaption></figure>')
                thumb = image.resize((360, 240), Image.Resampling.LANCZOS)
                sheet.paste(thumb, (col * 370 + 5, index * 280 + 5))
                draw.text((col * 370 + 5, index * 280 + 248),
                          f'{index + 1} {label}', fill='black')
            instructions = ''.join('<li>' + html.escape(str(x)) + '</li>' for x in
                                   row.get('instructions', row.get('instruction', [])))
            parts.append('</div><details><summary>指令及原图路径</summary><ol>' + instructions +
                         '</ol><div class="path">SOURCE: ' + html.escape(row['source_path']) +
                         '</div><div class="path">TARGET: ' + html.escape(row['target_path']) +
                         '</div></details></article>')
        sheet.save(PREVIEWS / f'{subset}_difference_contact.jpg', quality=90)
        print(subset, '6 pairs', flush=True)
    parts.append('</body></html>')
    output = PREVIEWS / 'source_target_difference_heatmaps.html'
    temporary = output.with_suffix('.html.tmp')
    temporary.write_text(''.join(parts), encoding='utf-8')
    temporary.replace(output)
    print('saved', output, flush=True)


if __name__ == '__main__':
    main()
