# encoding=utf-8
"""调度器：按配置文件批量运行 Parser，输出统一 JSONL。

配置格式（sources_config.py）：

    SOURCES = [
        {
            "key": "gie",
            "subset": "hqedit/edit",
            "path": "<相对 dataset_root 的路径>",
            "fmt": "json",
            "enabled": True,
            "options": {"emit": "both"}
        },
        ...
    ]

调度器职责：
  1. 读取配置
  2. 拼接完整路径（相对 dataset_root）
  3. 按 fmt 调用 reader
  4. 按 key 实例化 Parser
  5. 流式解析 + 写出
  6. 汇总统计
"""

import json
from pathlib import Path

from . import readers
from .parsers import get_parser
from . import schema

# role -> 输出文件名。保留 train_dev / source_pool 的区分，下游 glob
# `**/unified_train_dev.jsonl` 就能精确拿到编辑对，不必再维护排除名单。
ROLE_FILENAME = {
    "train_dev": "unified_train_dev.jsonl",
    "source_pool": "unified_source_pool.jsonl",
}


class ShardedWriter:
    """按 (source_name, source_subset) 把记录分发到各自目录。

    落盘路径 `<root>/<source_name>/<source_subset>/<role 对应文件名>`，两段都是
    记录里的**字段原值**，不做任何加工 —— 路径和字段一对一可逆，切分脚本和下游
    都不需要知道额外规则。代价是 `pico-banana-400k/pico/sft` 这类前缀会重复一次。

    subset 含 `/`（如 `hqedit/edit`）时自然成为多层目录，因此各数据集的目录深度
    不齐（`ultraedit/` 两层、`hqedit/edit/` 三层）。下游 glob 一律用 `**` 配文件名，
    不要按固定层数写。

    文件句柄惰性打开：一次 --all 会落到 28 个目录，但单个数据源只碰自己那几个。
    """

    def __init__(self, root):
        self.root = Path(root)
        self._handles = {}
        self.counts = {}

    @staticmethod
    def _segments(value, field):
        """把字段值切成路径段，拒绝会跳出 root 的取值。"""
        parts = [p for p in str(value or "").split("/") if p]
        if not parts:
            raise ValueError("{0} 为空，无法定位输出目录".format(field))
        for p in parts:
            if p == ".." or p.startswith("/"):
                raise ValueError("{0} 含非法路径段 {1!r}".format(field, p))
        return parts

    def _key(self, rec):
        name = self._segments(rec.get("source_name"), "source_name")
        subset = self._segments(rec.get("source_subset"), "source_subset")
        role = rec.get("role")
        if role not in ROLE_FILENAME:
            raise ValueError("未知 role {0!r}，无法决定输出文件名".format(role))
        return tuple(name + subset), role

    def write(self, rec):
        key, role = self._key(rec)
        handle = self._handles.get((key, role))
        if handle is None:
            leaf = self.root.joinpath(*key)
            leaf.mkdir(parents=True, exist_ok=True)
            handle = open(leaf / ROLE_FILENAME[role], "w", encoding="utf-8")
            self._handles[(key, role)] = handle
            self.counts[(key, role)] = 0
        schema.write_record(handle, rec)
        self.counts[(key, role)] += 1

    def close(self):
        """关闭所有句柄，并在每个叶子目录写一份 stats.json 供对账。"""
        for (key, role), handle in self._handles.items():
            handle.close()
            leaf = self.root.joinpath(*key)
            stats = {
                "source_name": key[0],
                "source_subset": "/".join(key[1:]),
                "role": role,
                "records": self.counts[(key, role)],
            }
            with open(leaf / "stats.json", "w", encoding="utf-8") as f:
                json.dump(stats, f, ensure_ascii=False, indent=2)
        self._handles.clear()

    def leaves(self):
        """已写出的叶子目录（相对 root），按路径排序。"""
        return sorted("/".join(key) for key, _ in self._handles)


def run_source(
    key,
    path,
    fmt,
    output,
    subset=None,
    options=None,
    dataset_root=None,
    validate=True,
    strict=False,
    limit=None,
):
    """运行单个数据源的解析。

    Args:
        key:          parser key
        path:         数据路径（相对 dataset_root，或绝对路径）
        fmt:          readers 格式名
        output:       ShardedWriter 实例，或已打开的输出文件句柄
        subset:       覆盖 Parser 默认 subset
        options:      Parser 选项（emit, ...）
        dataset_root: 数据集根目录（用于拼接相对路径）
        validate:     是否校验输出记录
        strict:       校验失败时抛异常
        limit:        限制读取记录数（用于测试）

    Returns:
        解析后的记录数
    """
    # 拼接完整路径
    path = Path(path)
    if not path.is_absolute() and dataset_root:
        path = Path(dataset_root) / path

    if not path.exists():
        print("[WARN] path not found, skip: {0}".format(path))
        return 0

    print("[INFO] {0} ({1}) -> parsing...".format(key, subset or "default"))
    print("       path: {0}".format(path))

    # 获取 reader 和 parser
    reader_func = readers.get_reader(fmt)
    parser = get_parser(key, subset=subset, options=options)

    # 流式解析
    raw_stream = reader_func(path, limit=limit)
    unified_stream = parser.parse_stream(raw_stream, validate=validate, strict=strict)

    seen_uids = set()
    n_written = 0

    if isinstance(output, ShardedWriter):
        for rec in unified_stream:
            seen_uids.add(rec.get("uid"))
            n_written += 1
            output.write(rec)
    else:
        for rec in unified_stream:
            seen_uids.add(rec.get("uid"))
            n_written += 1
            schema.write_record(output, rec)

    print("       {0}".format(parser.summary()))

    # uid 唯一性自检。uid 是 Schema v3 承诺「唯一且可追溯」的字段，
    # 06_target_image_generation 直接拿它当输出文件名（outputs/<uid>.png），
    # 撞了就会互相覆盖。这类问题曾在 imgedit 上潜伏到 Phase 4 才被发现
    # （9 个子集里 8 个整个塌成 1 个 uid），所以在源头就报出来。
    n_dup = n_written - len(seen_uids)
    if n_dup:
        print("       [WARN] uid 重复 {0:,} / {1:,} 条 ({2:.1%}) —— 检查该 Parser "
              "的 original_id 构造".format(n_dup, n_written, n_dup / n_written))

    return parser.stats["emitted"]


def run_all(config, out_dir, dataset_root=None, validate=True, strict=False,
            limit=None):
    """批量运行所有 enabled 的数据源，按数据集/子集分目录落盘。

    每条记录落到 `<out_dir>/<source_name>/<source_subset>/`，文件名由 role 决定
    （见 ROLE_FILENAME）。编辑对和源图池是两种东西，下游走完全不同的路 —— 编辑对
    进 03_filter_instruction_rule 过规则，源图池没有指令可筛，直接进
    09_synthesize_instruction 合成指令。

    Args:
        config:       配置列表（list[dict]）
        out_dir:      输出根目录
        dataset_root: 数据集根目录
        validate:     是否校验
        strict:       校验失败时抛异常
        limit:        每个数据源的记录数限制

    Returns:
        总记录数
    """
    writer = ShardedWriter(out_dir)

    total = 0
    enabled = [s for s in config if s.get("enabled", True)]
    print("=" * 80)
    print("开始解析 {0} 个数据源".format(len(enabled)))
    print("=" * 80)

    try:
        for i, src in enumerate(enabled, 1):
            print("\n[{0}/{1}] {2}".format(i, len(enabled), src.get("key")))
            try:
                n = run_source(
                    key=src["key"],
                    path=src["path"],
                    fmt=src.get("fmt", "jsonl"),
                    output=writer,
                    subset=src.get("subset"),
                    options=src.get("options"),
                    dataset_root=dataset_root,
                    validate=validate,
                    strict=strict,
                    limit=limit,
                )
                total += n
            except Exception as e:
                print("[ERROR] {0}: {1}".format(src["key"], e))
                if strict:
                    raise
        leaves = writer.leaves()
    finally:
        writer.close()

    print("\n" + "=" * 80)
    print("✅ 完成！")
    print("   输出根目录: {0}".format(Path(out_dir).absolute()))
    print("   叶子目录 {0} 个:".format(len(leaves)))
    for leaf in leaves:
        print("     - {0}".format(leaf))
    print("   总记录: {0}".format(total))
    print("=" * 80)
    return total
