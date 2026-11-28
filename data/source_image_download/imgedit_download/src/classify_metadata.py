#!/usr/bin/env python3
"""Optional raw metadata export by shard category; not the taxonomy classifier."""
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data' / 'parquet'
DEST = ROOT / 'outputs' / 'metadata_by_category'


def encode(record):
    return json.dumps(record, ensure_ascii=False, separators=(',', ':'))


def csv_write(name, rows):
    with (DEST / name).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    groups = defaultdict(list)
    for path in sorted(SOURCE.glob('*.parquet')):
        category = re.sub(r'_part\d+$', '', path.stem)
        groups[category].append(path)
    if not groups:
        raise SystemExit('No source parquet files')
    DEST.mkdir(parents=True, exist_ok=True)
    summaries, shards = [], []
    for category, paths in sorted(groups.items()):
        target = DEST / (category + '.jsonl')
        if target.exists():
            raise SystemExit(f'Output already exists; not overwriting: {target}')
        temp = target.with_suffix('.jsonl.partial')
        expected_digest = hashlib.sha256()
        count = turns = input_refs = 0
        preview = []
        expected_rows = {}
        with temp.open('w', encoding='utf-8') as stream:
            for path in paths:
                parquet = pq.ParquetFile(path)
                nested = parquet.schema_arrow.names == ['data']
                if not nested and set(parquet.schema_arrow.names) != {'input_images', 'output_images', 'prompt'}:
                    raise ValueError(f'Unexpected schema in {path}')
                row_id = shard_turns = shard_inputs = 0
                for batch in parquet.iter_batches(batch_size=4096):
                    for row in batch.to_pylist():
                        row_id += 1
                        record = dict(category=category, source_shard=path.name, source_row_1based=row_id, **row)
                        text = encode(record) + '\n'
                        expected_digest.update(text.encode('utf-8'))
                        stream.write(text)
                        if len(preview) < 3:
                            preview.append(record)
                        items = row['data'] if nested else [row]
                        shard_turns += len(items or [])
                        shard_inputs += sum(len(item.get('input_images') or []) for item in items or [])
                if row_id != parquet.metadata.num_rows:
                    raise ValueError(f'Incomplete read of {path}')
                expected_rows[path.name] = row_id
                count += row_id
                turns += shard_turns
                input_refs += shard_inputs
                shards.append(dict(category=category, source_shard=path.name, records=row_id,
                                   turns=shard_turns, input_image_references=shard_inputs,
                                   structure='multi_turn' if nested else 'single_turn',
                                   source_bytes=path.stat().st_size, output_jsonl=target.name))
        actual_digest = hashlib.sha256()
        seen = defaultdict(int)
        with temp.open('rb') as stream:
            for line in stream:
                actual_digest.update(line)
                row = json.loads(line)
                if row['category'] != category or row['source_shard'] not in expected_rows:
                    raise ValueError('Category/source mismatch')
                seen[row['source_shard']] += 1
                if row['source_row_1based'] != seen[row['source_shard']]:
                    raise ValueError('Missing or reordered source row')
        if actual_digest.digest() != expected_digest.digest() or dict(seen) != expected_rows:
            raise ValueError('Output integrity check failed')
        temp.replace(target)
        (DEST / (category + '.preview.json')).write_text(json.dumps(preview, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        summaries.append(dict(category=category, shards=len(paths), records=count, turns=turns,
                              input_image_references=input_refs, jsonl_bytes=target.stat().st_size,
                              sha256=actual_digest.hexdigest(), output_jsonl=target.name))
        print(f'{category}: {len(paths)} shards, {count:,} records, verified', flush=True)
    csv_write('category_summary.csv', summaries)
    csv_write('shard_manifest.csv', shards)
    totals = dict(source_shards=len(shards), categories=len(summaries), records=sum(x['records'] for x in summaries),
                  turns=sum(x['turns'] for x in summaries), input_image_references=sum(x['input_image_references'] for x in summaries),
                  jsonl_bytes=sum(x['jsonl_bytes'] for x in summaries), validation='All JSON lines parsed; category, source row coverage, ordering, and byte hashes checked')
    (DEST / 'validation.json').write_text(json.dumps(totals, indent=2) + '\n')
    report = ['# ImgEdit 元数据分类', '',
              '已读取本地全部 parquet，按来源文件名去掉 `_part数字` 后缀得到 category。',
              '这是来源分片的编辑类型分组，不是根据 prompt 新推断的人像、场景或物体类别。',
              '不下载图片，也不解包图片 tar。原始 parquet 保留。', '',
              '## 文件说明', '',
              '- `<category>.jsonl`：该类别全部记录，每行一个 JSON 对象。',
              '- `<category>.preview.json`：该类别前 3 条记录。',
              '- `category_summary.csv`：类别、记录数、轮次数、输入图片引用数、文件大小和校验值。',
              '- `shard_manifest.csv`：37 个来源分片的分类及记录数。',
              '- `validation.json`：全量导出验证结果。', '',
              '## 记录结构', '',
              '新增 `category`、`source_shard`、`source_row_1based`（来源文件内从 1 开始的行号）。',
              '单轮的 `input_images` / `output_images` / `prompt` 和多轮的 `data` 均按原样保留。',
              '多轮一行仍为一个完整会话，不展开为多个记录；`turns` 单独统计编辑轮次。',
              '输入图片引用数未去重，可能含多张参考图或多轮中间结果。', '',
              '| Category | 分片数 | 记录数 | 编辑轮次 |', '|---|---:|---:|---:|']
    report.extend(f"| {x['category']} | {x['shards']} | {x['records']:,} | {x['turns']:,} |" for x in summaries)
    report.extend(['', f"总计：{totals['source_shards']} 个分片，{totals['categories']} 类，{totals['records']:,} 条记录。", '',
                   '后续可按类别和 prompt 筛选，将命中的 source_shard 与 input_images 用于定位图片归档；本次分类完成后不会自动恢复图片下载。'])
    (DEST / 'README.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
    print(json.dumps(totals, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
