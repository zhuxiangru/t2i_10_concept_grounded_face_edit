# encoding=utf-8
"""原始数据读取器：把各种物理格式统一成 dict 迭代器。

Parser 只关心「一条原始记录长什么样」，不关心它来自 JSON / JSONL.gz / CSV /
Parquet 还是目录结构。所有函数都是惰性生成器（除 load_json 必须整体加载），
可以安全处理超过内存的文件。

读取约定与 01_inspect_sources/src/inspect_source.py 保持一致，这样 Phase 1
报告里的 examples 可以直接当作 Parser 的测试输入。
"""

import csv
import gzip
import json
import sys
from pathlib import Path

# CSV 单元格可能很长（SFHQ-T2I 的 prompt + configs），放开默认限制
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


def iter_json(path, limit=None):
    """读取 JSON 文件（顶层为 list，或单个 dict）。

    GPT-Image-Edit 的 training_json/*.json 是巨大的 JSON 数组，只能整体加载。
    """
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        records = data
    else:
        records = [data]

    for i, rec in enumerate(records):
        if limit is not None and i >= limit:
            break
        yield rec


def iter_jsonl(path, limit=None):
    """读取 JSONL 文件，自动识别 .gz 压缩。坏行跳过并告警。"""
    path = str(path)
    is_gz = path.endswith(".gz")
    open_func = gzip.open if is_gz else open
    mode = "rt" if is_gz else "r"

    n = 0
    with open_func(path, mode, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            if limit is not None and n >= limit:
                break
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as e:
                print("[WARN] {0}:{1} JSON decode error - {2}".format(path, lineno, e))
                continue
            yield rec
            n += 1


def iter_csv(path, limit=None):
    """读取 CSV 文件，每行为一个 dict。"""
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if limit is not None and i >= limit:
                break
            yield dict(row)


def iter_parquet(path, limit=None):
    """按 row group 流式读取 Parquet，避免一次性加载整个文件。"""
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(str(path))
    n = 0
    for rg in range(pf.metadata.num_row_groups):
        if limit is not None and n >= limit:
            break
        table = pf.read_row_group(rg)
        for rec in table.to_pylist():
            if limit is not None and n >= limit:
                break
            yield rec
            n += 1


def iter_parquet_dir(path, limit=None, pattern="*.parquet"):
    """读取目录下所有 parquet；单文件路径也接受。

    额外注入 `_parquet_file`（文件名），因为 ImgEdit 的 edit_type 编码在文件名里
    （action_part1.parquet -> "action"）。
    """
    path = Path(path)
    files = sorted(path.glob(pattern)) if path.is_dir() else [path]

    n = 0
    for fpath in files:
        if limit is not None and n >= limit:
            break
        for rec in iter_parquet(fpath, limit=None if limit is None else limit - n):
            rec["_parquet_file"] = fpath.name
            yield rec
            n += 1
            if limit is not None and n >= limit:
                break


def iter_jsonl_dir(path, limit=None, pattern="*.jsonl.gz"):
    """读取目录下所有 JSONL(.gz) 分片；单文件路径也接受。

    额外注入 `_shard_file`，用于溯源（Inter-Edit 有 275 个分片）。
    """
    path = Path(path)
    files = sorted(path.glob(pattern)) if path.is_dir() else [path]

    n = 0
    for fpath in files:
        if limit is not None and n >= limit:
            break
        for rec in iter_jsonl(fpath, limit=None if limit is None else limit - n):
            rec["_shard_file"] = fpath.name
            yield rec
            n += 1
            if limit is not None and n >= limit:
                break


def iter_image_dir(path, limit=None):
    """读取纯图片目录（源图池：只有图，没有任何标注文件）。

    用于 2026-08-11 新增的两个人脸源图池：
      FFHQ          : outputs/Part1/00000.png ...   （递归扫子目录）
      CelebAMask-HQ : outputs/images/00000.jpg ...

    产出记录与 Phase 1 报告字段一致（不含 mask —— CelebAMask 的语义 mask
    在本 pipeline 里用不上，不记录）：
      {id, file}

    file 是相对 path 的路径，Parser 负责拼成 src_image_ref。
    不读图片内容（不取宽高），避免为几万张图各开一次文件。

    跳过隐藏目录：`.cache/`（huggingface 下载缓存，里面有同名 blob）和
    `.ipynb_checkpoints/`（Jupyter 副本），否则同一张图会被算两次。
    """
    base = Path(path)
    exts = (".png", ".jpg", ".jpeg", ".webp")

    def visible(p):
        return not any(part.startswith(".") for part in p.relative_to(base).parts)

    n = 0
    for img in sorted(
        p for p in base.rglob("*")
        if p.suffix.lower() in exts and p.is_file() and visible(p)
    ):
        if limit is not None and n >= limit:
            break
        yield {
            "id": img.stem,
            "file": str(img.relative_to(base)),
        }
        n += 1


# format 名 -> 读取函数，供 dispatcher 按配置分派
READERS = {
    "json": iter_json,
    "jsonl": iter_jsonl,
    "jsonl.gz": iter_jsonl,
    "jsonl_dir": iter_jsonl_dir,
    "csv": iter_csv,
    "parquet": iter_parquet,
    "parquet_dir": iter_parquet_dir,
    "image_dir": iter_image_dir,
}


def get_reader(fmt):
    """按格式名取读取函数。"""
    if fmt not in READERS:
        raise ValueError(
            "unknown format {0!r}, available: {1}".format(fmt, sorted(READERS))
        )
    return READERS[fmt]
