#!/usr/bin/env python3
# encoding=utf-8
"""批量检查所有数据源的字段结构，产出逐源 JSON + 一份汇总 HTML。

数据源清单直接复用 02_unified_parser/configs/sources_config.py 的 SOURCES ——
01 曾自己维护一份平行列表，两边漂移过（01 那份还留着 2026-08-11 已剔除的
SEED / FFHQ-Makeup / FFE-Bench）。清单只留一份，01 只做格式名的映射。

产出 `outputs/<source_name>/<source_subset>/fields.json`，与 02 同一套路径规则。
但 01 是**每源一个目录（14 个）**，不像 02 那样展开到 subset（28 个）：01 看的是
字段结构，而 `imgedit/add` 和 `imgedit/remove` 的字段结构完全一样；何况 subset
是 parser 在 02 里才推出来的，01 运行时还不知道。所以动态源（interedit /
imgedit / sfhq）只有 source_name 一层。

Usage:
    python run_inspect_all.py --output reports/all_sources_report.html
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent                       # 01_inspect_sources/
PARSER_ROOT = PROJECT_ROOT.parent / "02_unified_parser"


def find_dataset_root(start):
    """向上搜出项目根的 data/，不写死层数。理由同 02 的 run_parser.py。

    2026-08 这套模块搬到了 data/source_instruction_download/ 下，
    原先写死的 `.parent` × 4 会算出 `<项目根>/data/data` —— 所有数据源静默变 ✗。
    """
    for d in [start] + list(start.parents):
        if (d / "data" / "source_instruction_download").is_dir():
            return d / "data"
    raise RuntimeError(
        "找不到项目根的 data/：从 {0} 向上搜 data/source_instruction_download 未命中".format(start)
    )


DATASET_ROOT = find_dataset_root(HERE)

sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PARSER_ROOT))
sys.path.insert(0, str(PARSER_ROOT / "configs"))

from inspect_source import SourceInspector, generate_html_report  # noqa: E402
from src.parsers import registry  # noqa: E402

import sources_config  # noqa: E402


def resolve_target(source):
    """把一条 SOURCES 配置解析成 (source_name, 待检查路径, loader 格式名)。"""
    source_name = registry.get_parser_class(source["key"]).source_name
    path = DATASET_ROOT / source["path"]
    fmt = source.get("fmt", "jsonl")

    # jsonl_dir 是 02 的批量读法（interedit 的 275 个分片）。检查字段结构只需
    # 一个分片 —— 275 个的 schema 相同，全读一遍纯属浪费。
    if fmt == "jsonl_dir" and path.is_dir():
        shards = sorted(path.glob("*.jsonl.gz")) or sorted(path.glob("*.jsonl"))
        if shards:
            return source_name, shards[0], "jsonl"

    return source_name, path, fmt


def load_into(inspector, path, fmt):
    """按格式名调用对应 loader。"""
    path = str(path)
    if fmt in ("jsonl", "jsonl.gz"):
        inspector.load_jsonl(path)
    elif fmt == "csv":
        inspector.load_csv(path)
    elif fmt == "parquet":
        inspector.load_parquet(path)
    elif fmt == "parquet_dir":
        inspector.load_parquet_dir(path)
    elif fmt == "image_dir":
        inspector.load_image_directory(path)
    else:
        inspector.load_json(path)


def main():
    parser = argparse.ArgumentParser(description="批量检查所有数据源")
    parser.add_argument('--output', default='reports/all_sources_report.html', help='HTML 报告输出路径')
    parser.add_argument('--sample_size', type=int, default=100, help='每个数据源的采样数量')
    parser.add_argument('--force', action='store_true', help='即使文件不存在也继续')
    parser.add_argument('--source', help='只检查指定数据源 key，例如 imgedit')
    args = parser.parse_args()

    sources = [s for s in sources_config.SOURCES if s.get("enabled", True)]
    if args.source:
        sources = [s for s in sources if s["key"] == args.source]
        if not sources:
            parser.error("未知或未启用的数据源: " + args.source)
    reports = []

    print("=" * 80)
    print("开始检查 {0} 个数据源".format(len(sources)))
    print("=" * 80)

    for i, source in enumerate(sources, 1):
        source_name, path, fmt = resolve_target(source)
        label = source.get("name", source["key"])

        if not path.exists():
            print("\n[{0}/{1}] ⚠️  跳过: {2}".format(i, len(sources), label))
            print("  路径不存在: {0}".format(path))
            if not args.force:
                continue

        print("\n[{0}/{1}] 🔍 检查: {2}".format(i, len(sources), label))
        print("  路径: {0}".format(path))

        try:
            inspector = SourceInspector(label, args.sample_size)
            load_into(inspector, path, fmt)
            inspector.analyze()
            report = inspector.generate_report()
            report["source_name"] = source_name
            report["source_subset"] = source.get("subset")
            reports.append(report)

            # outputs/<source_name>/<source_subset>/fields.json
            # 两段都是字段原值，与 02 同一套规则；subset 为 None（动态源）时只有一层
            leaf = PROJECT_ROOT / "outputs" / source_name
            if source.get("subset"):
                leaf = leaf.joinpath(*source["subset"].split("/"))
            leaf.mkdir(parents=True, exist_ok=True)
            json_path = leaf / "fields.json"
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)

            print("  ✅ 完成: {0} 条记录, {1} 个字段".format(
                report['total_records'], report['total_fields']))
            print("  💾 JSON: {0}".format(json_path.relative_to(PROJECT_ROOT)))

        except Exception as e:
            print("  ❌ 错误: {0}".format(e))
            if not args.force:
                raise

    if not reports:
        print("\n❌ 没有生成任何报告")
        return

    print("\n" + "=" * 80)
    print("生成 HTML 报告: {0}".format(args.output))
    print("=" * 80)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    generate_html_report(reports, str(output_path))

    print("\n✅ 报告生成完成！")
    print("   文件: {0}".format(output_path.absolute()))
    print("   数据源: {0} 个".format(len(reports)))
    print("   总记录: {0} 条".format(sum(r['total_records'] for r in reports)))

    print("\n📊 统计摘要:")
    for report in reports:
        print("  - {0}: {1} 条记录, {2} 个字段".format(
            report['name'], report['total_records'], report['total_fields']))


if __name__ == '__main__':
    main()
