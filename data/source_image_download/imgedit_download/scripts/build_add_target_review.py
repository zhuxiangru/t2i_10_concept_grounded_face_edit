#!/usr/bin/env python3
"""Build a stratified visual review of Add targets not matching Remove sources."""

import hashlib
import html
import json
import os
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'archive/previews'
REMOVE_DIRS = ('results_remove', 'results_remove_laion_part1',
               'results_remove_laion_part4', 'results_remove_laion_part5')
ADD_PARTS = ('part0', 'part1', 'part4', 'part5')
SAMPLES_PER_PART = 40


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.digest()


def sha_index(directories, filename):
    index = set()
    for directory in directories:
        if not directory.is_dir():
            continue
        for entry in os.scandir(directory):
            if not entry.is_dir():
                continue
            path = Path(entry.path) / filename
            if path.is_file():
                index.add(digest(path))
    return index


def remove_index(directories):
    index = {}
    ids = set()
    for directory in directories:
        if not directory.is_dir():
            continue
        for entry in os.scandir(directory):
            if not entry.is_dir():
                continue
            path = Path(entry.path) / 'original.png'
            if path.is_file():
                ids.add(entry.name)
                index.setdefault(path.stat().st_size, []).append(path)
    return ids, index


def relative(path):
    return html.escape(os.path.relpath(path, OUT), quote=True)


def main():
    remove_sources = [ROOT / 'outputs/source_images' / name for name in REMOVE_DIRS]
    remove_ids, remove_by_size = remove_index(remove_sources)
    eligible = {}
    for part in ADD_PARTS:
        directory = ROOT / 'outputs/target_images' / f'results_add_laion_{part}'
        rows = []
        for entry in os.scandir(directory):
            if not entry.is_dir():
                continue
            image_path = Path(entry.path) / 'result.png'
            source_path = ROOT / 'outputs/source_images' / f'results_add_laion_{part}' / entry.name / 'original.png'
            if not image_path.is_file() or not source_path.is_file():
                continue
            # Most cross-category copies share their source image ID. Keep this
            # inexpensive candidate filter, then verify selected samples by bytes.
            if entry.name in remove_ids:
                continue
            rows.append((entry.name, source_path, image_path))
        rows.sort(key=lambda row: row[0])
        eligible[part] = rows

    selected = []
    for part, rows in eligible.items():
        ranked = sorted(rows, key=lambda row: hashlib.sha256((part + row[0]).encode()).digest())
        accepted = 0
        for row in ranked:
            ident, _, target = row
            if any(target.stat().st_size == candidate.stat().st_size and
                   target.read_bytes() == candidate.read_bytes()
                   for candidate in remove_by_size.get(target.stat().st_size, ())):
                continue
            selected.append((part, *row))
            accepted += 1
            if accepted == SAMPLES_PER_PART:
                break

    manifest = []
    style = '''body{font:16px/1.5 system-ui,sans-serif;max-width:1900px;margin:24px auto;padding:0 18px;background:#f4f6f8;color:#202124}
    .note,.item{padding:16px;background:white;border:1px solid #d8dce1;border-radius:8px;margin:16px 0}.note{background:#eaf3ff}
    .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}figure{margin:0;min-width:0}img{display:block;width:100%;height:auto;max-height:820px;object-fit:contain;background:#eceff1}
    figcaption{text-align:center;font-weight:650}.meta{font:12px/1.4 ui-monospace,monospace;overflow-wrap:anywhere;color:#40464d}.instruction{padding:8px 0}
    @media(max-width:900px){.grid{grid-template-columns:1fr}}'''
    parts = ['<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Add 目标图人工抽样审阅</title><style>',
             style, '</style></head><body><h1>Add 目标图人工抽样审阅</h1>',
             '<p class="note">按 part 分层，从样本 ID 不在已下载 Remove 源图中的 Add 目标图候选里抽样；本页每个样本又逐一核对过图片内容，确认不与已下载 Remove 源图文件完全相同。左侧为 Add 源图，右侧为 Add 目标图。点击图片可打开原始文件。抽样用于人工检查目标图是否像自然图像；它不能证明整个集合都可靠，也不能证明来源确为 LAION-Aesthetics。</p>',
             f'<p>按 ID 初筛的候选：{sum(map(len, eligible.values()))} 张；本页精确核对后的样本：{len(selected)} 张，每个 part 最多 {SAMPLES_PER_PART} 张。</p>']
    current = None
    for part, ident, source_path, target_path in selected:
        if current != part:
            current = part
            parts.append(f'<h2>{html.escape(part)} · {len(eligible[part])} 张候选</h2>')
        with Image.open(source_path) as image:
            source_size = image.size
        with Image.open(target_path) as image:
            target_size = image.size
        instructions = []
        record = ROOT / 'outputs/records' / f'results_add_laion_{part}.jsonl'
        # The directory sample ID maps to the instruction record without loading images into memory.
        for line in record.open(encoding='utf-8'):
            row = json.loads(line)
            if ident in row.get('src_image_ref', ''):
                instructions = row.get('instructions') or []
                break
        item = {'part': part, 'sample_id': ident, 'source_path': str(source_path),
                'target_path': str(target_path), 'source_size': source_size,
                'target_size': target_size, 'instructions': instructions}
        manifest.append(item)
        parts.append(f'<article class="item"><h3>{html.escape(part)} · {html.escape(ident)}</h3><div class="grid">')
        for path, label, size in [(source_path, 'ADD SOURCE', source_size),
                                  (target_path, 'ADD TARGET', target_size)]:
            parts.append(f'<figure><a href="{relative(path)}" target="_blank"><img loading="lazy" src="{relative(path)}" alt="{label}"></a><figcaption>{label} · {size[0]}×{size[1]}</figcaption><div class="meta">{html.escape(str(path))}</div></figure>')
        parts.append('</div><div class="instruction"><b>指令：</b>' + html.escape(' / '.join(instructions)) + '</div></article>')

    (OUT / 'add_target_review_sample.json').write_text(
        __import__('json').dumps({'eligible_counts': {part: len(rows) for part, rows in eligible.items()},
                                  'sample_count_per_part': SAMPLES_PER_PART,
                                  'samples': manifest}, ensure_ascii=False, indent=2), encoding='utf-8')
    parts.append('</body></html>')
    destination = OUT / 'add_target_review.html'
    destination.write_text(''.join(parts), encoding='utf-8')
    print('eligible', {part: len(rows) for part, rows in eligible.items()})
    print('samples', len(selected), 'saved', destination)


if __name__ == '__main__':
    main()
