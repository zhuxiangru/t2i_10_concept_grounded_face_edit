#!/usr/bin/env python3
# encoding=utf-8
"""统一解析器 CLI 入口。

产出按数据集/子集分目录：`<out-dir>/<source_name>/<source_subset>/`，
文件名 `unified_train_dev.jsonl`（编辑对）或 `unified_source_pool.jsonl`（源图池）。
执行粒度是 sources_config.SOURCES 的一行 —— 一行一个数据源，可单独重跑。

用法：

    # 列出所有可用数据源和 Parser
    python run_parser.py --list

    # 解析单个数据源（pico_sft 一行 -> outputs/pico-banana-400k/pico/sft/）
    python run_parser.py --source pico_sft --out-dir ../outputs

    # 解析 GIE 的某个子集（同一个 key 有 6 个子集，用 --subset 指定）
    python run_parser.py --source gie --subset hqedit/edit --out-dir ../outputs

    # 只取前 100 条做冒烟测试
    python run_parser.py --source pico_sft --limit 100 --out-dir /tmp/smoke

    # 解析全部数据源（14 行 -> 28 个叶子目录）
    python run_parser.py --all --out-dir ../outputs

    # 多轮数据只要 Turn 级记录（用于训练）
    python run_parser.py --source pico_multiturn --emit turn --out-dir ../outputs
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent  # 02_unified_parser/
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "configs"))

from src import dispatcher, schema  # noqa: E402
from src.parsers import list_parsers  # noqa: E402

import sources_config  # noqa: E402

def find_dataset_root(start):
    """向上搜出项目根的 data/，不写死层数。

    2026-08 这套模块从 `src/dataset_collection/` 搬到
    `data/source_instruction_download/source_instruction_coarse_processing/` 下，
    深度变了。原先写死的 `.parent` × 4 算出 `<项目根>/data/data`，
    `--list` 里 14 个数据源全打 ✗，但不报错 —— 静默跑空最难查。
    改成向上找「含 data/source_instruction_download 的那一层」，再搬也不会坏。
    """
    for d in [start] + list(start.parents):
        if (d / "data" / "source_instruction_download").is_dir():
            return d / "data"
    raise RuntimeError(
        "找不到项目根的 data/：从 {0} 向上搜 data/source_instruction_download 未命中".format(start)
    )


DATASET_ROOT = find_dataset_root(HERE)


def cmd_list():
    """打印已注册 Parser 和配置好的数据源。"""
    print("已注册 Parser ({0} 个):".format(len(list_parsers())))
    for key in list_parsers():
        print("  - {0}".format(key))

    print("\n配置的数据源 ({0} 个):".format(len(sources_config.SOURCES)))
    print("  {0:<3} {1:<17} {2:<24} {3:<16} {4}".format("#", "KEY", "SUBSET", "FMT", "NAME"))
    for i, src in enumerate(sources_config.SOURCES):
        flag = " " if src.get("enabled", True) else "x"
        path = DATASET_ROOT / src["path"]
        exists = "✓" if path.exists() else "✗"
        print(
            "{0} {1:<3} {2:<17} {3:<24} {4:<16} {5} {6}".format(
                flag,
                i,
                src["key"],
                str(src.get("subset") or "(dynamic)"),
                src.get("fmt", "jsonl"),
                exists,
                src.get("name", ""),
            )
        )
    print("\n  ✓/✗ = 数据路径是否存在；行首 x = disabled")


def main():
    ap = argparse.ArgumentParser(
        description="统一解析器：把各数据源解析成 UNIFIED_SCHEMA_V3",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--list", action="store_true", help="列出所有 Parser 和数据源")
    ap.add_argument("--source", help="数据源 key / name / subset / 索引")
    ap.add_argument("--subset", help="子集名（同一 key 有多个子集时用于消歧）")
    ap.add_argument("--input-path", help="覆盖单个数据源的输入路径；可指定一个 parquet，避免重跑其他分片")
    ap.add_argument("--all", action="store_true", help="解析所有 enabled 的数据源")
    ap.add_argument(
        "--out-dir",
        help="输出根目录，落盘为 <out-dir>/<source_name>/<source_subset>/",
    )
    ap.add_argument("--limit", type=int, help="每个数据源最多读取多少条（冒烟测试用）")
    ap.add_argument(
        "--emit",
        choices=["both", "sequence", "turn"],
        help="多轮数据输出粒度（覆盖配置文件）",
    )
    ap.add_argument("--no-validate", action="store_true", help="跳过 schema 校验")
    ap.add_argument("--strict", action="store_true", help="遇到错误立即抛异常")
    ap.add_argument(
        "--dataset-root",
        default=str(DATASET_ROOT),
        help="数据集根目录（默认项目根下的 data/，自动向上搜出来）",
    )
    args = ap.parse_args()

    if args.input_path and args.all:
        ap.error("--input-path 仅用于单个 --source，不能与 --all 一起使用")

    if args.list:
        cmd_list()
        return 0

    if not args.out_dir:
        ap.error("--out-dir is required (或使用 --list)")

    validate = not args.no_validate

    # ---- 批量模式 ----
    if args.all:
        config = list(sources_config.SOURCES)
        if args.emit:
            for src in config:
                opts = dict(src.get("options") or {})
                opts["emit"] = args.emit
                src["options"] = opts
        dispatcher.run_all(
            config,
            args.out_dir,
            dataset_root=args.dataset_root,
            validate=validate,
            strict=args.strict,
            limit=args.limit,
        )
        return 0

    # ---- 单数据源模式 ----
    if not args.source:
        ap.error("需要 --source 或 --all")

    matches = sources_config.find_sources(key=args.source, subset=args.subset)
    if not matches:
        # 退回按 name / subset / 索引查找
        try:
            matches = [sources_config.get_source(args.source)]
        except KeyError:
            ap.error(
                "找不到数据源 {0!r}。可用 key: {1}".format(
                    args.source, ", ".join(list_parsers())
                )
            )

    if len(matches) > 1 and not args.subset:
        print("[INFO] key {0!r} 匹配到 {1} 个子集，将全部解析：".format(args.source, len(matches)))
        for m in matches:
            print("       - {0}".format(m.get("subset") or m.get("name")))

    if args.input_path and len(matches) != 1:
        ap.error("--input-path 要求恰好匹配一个数据源，请用 --subset 消歧")
    if args.input_path and not Path(args.input_path).exists():
        ap.error("--input-path 不存在：{0}".format(args.input_path))

    config = []
    for m in matches:
        m = dict(m)
        m["enabled"] = True  # 显式指定时忽略 enabled 标记
        if args.input_path:
            m["path"] = str(Path(args.input_path).resolve())
        if args.emit:
            opts = dict(m.get("options") or {})
            opts["emit"] = args.emit
            m["options"] = opts
        config.append(m)

    dispatcher.run_all(
        config,
        args.out_dir,
        dataset_root=args.dataset_root,
        validate=validate,
        strict=args.strict,
        limit=args.limit,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
