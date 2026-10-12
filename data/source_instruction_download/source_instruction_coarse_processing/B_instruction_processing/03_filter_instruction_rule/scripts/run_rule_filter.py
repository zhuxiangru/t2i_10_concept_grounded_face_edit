#!/usr/bin/env python3
# encoding=utf-8
"""
Phase 03: Rule-Based Filter — human-centric 规则过滤（Schema v3）

输入: A_ingest_and_format/02_unified_parser/outputs/**/unified_train_dev.jsonl

02 自 2026-08-21 起改成「一个数据集一个目录」，两种 role 用**文件名**区分。
本模块只吃编辑对那份，glob `**/unified_train_dev.jsonl` 就精确拿到，
不必维护「哪些是源图池」的排除名单。源图池没有指令可筛，直接归 09。
下面的 source_pool bypass 规则因此基本不会触发，保留作为安全网。

产出同样按数据集分目录：`<out-dir>/<source_name>/<source_subset>/`
  hc_keep.jsonl         筛选通过 + pico 预标注
  hc_pending.jsonl      筛选通过，待 04 LLM 二判
  hc_bypass.jsonl       **没有筛选**（无输入图 / 中文 / 空指令）—— 留给 09
  hc_drop_samples.jsonl 筛选不通过，每个 reason 抽 N 条留档（人工核查误杀）
  hc_stats.json         该叶子的机读统计（四路全量计数 + 各类分解）

拆开后全局总数没人看了，用 scripts/rollup_stats.py 汇总对账。

规则表和判定逻辑在 src/filters.py，Schema v3 字段读取在 src/schema_adapter.py。
本文件只负责 IO、分流和统计。
"""

import argparse
import json
import logging
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
sys.path.insert(0, str(MODULE_ROOT))

from src import filters  # noqa: E402
from src.filters import BYPASS, DROP, KEEP, PENDING  # noqa: E402
from src.sharded_writer import ShardedWriter  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# 02 的产出根目录。MODULE_ROOT = .../B_instruction_processing/03_filter_instruction_rule
#   .parent          = .../B_instruction_processing
#   .parent.parent   = .../source_instruction_coarse_processing
DEFAULT_INPUT_ROOT = str(
    MODULE_ROOT.parent.parent / "A_ingest_and_format/02_unified_parser/outputs"
)
DEFAULT_OUT_DIR = str(MODULE_ROOT / "outputs")

INPUT_FILENAME = "unified_train_dev.jsonl"

# 路由常量 -> ShardedWriter 的路名
ROUTE_OF_VERDICT = {KEEP: "keep", PENDING: "pending", BYPASS: "bypass", DROP: "drop"}


def find_inputs(input_root, source=None):
    """找出所有编辑对文件。

    一律用 `**` 配文件名，不按固定层数写 —— subset 含 `/` 时会多一层目录，
    各数据集深度不齐（ultraedit/ 两层、hqedit/edit/ 三层）。

    排除点目录：02 的产出里有个
    gpt-image-edit-1.5m/hqedit/edit/.ipynb_checkpoints/unified_train_dev-checkpoint.jsonl，
    文件名带 -checkpoint 后缀躲过了精确匹配，但目录本身仍要显式排掉以防将来出现同名文件。
    """
    root = Path(input_root)
    paths = [
        p
        for p in sorted(root.rglob("*/" + INPUT_FILENAME))
        if not any(part.startswith(".") for part in p.relative_to(root).parts)
    ]
    if source:
        want = source.strip("/")
        paths = [p for p in paths if str(p.parent.relative_to(root)).startswith(want)]
    return paths


def build_parser():
    p = argparse.ArgumentParser(description="Phase 03 Rule Filter (Schema v3)")
    p.add_argument(
        "--input-root",
        default=DEFAULT_INPUT_ROOT,
        help="02 的产出根目录，递归找 **/{0}".format(INPUT_FILENAME),
    )
    p.add_argument(
        "--source",
        default=None,
        help="只跑某个数据集，按 <source_name>[/<source_subset>] 前缀匹配（默认全跑）",
    )
    p.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="输出根目录")
    p.add_argument(
        "--drop-samples-per-reason",
        type=int,
        default=200,
        help="每个叶子每个 drop reason 留档的记录条数（用于人工核查误杀）",
    )
    p.add_argument("--limit", type=int, default=0, help="每个输入文件只处理前 N 条（冒烟用）")
    p.add_argument(
        "--progress-every", type=int, default=200000, help="每处理 N 条打一次进度"
    )
    return p


def main():
    args = build_parser().parse_args()

    # 先确认输入存在再开输出句柄 —— 反过来会在报错前把现有产出截成 0。
    # 2026-08-13 的旧版就是这个顺序，无参跑一次先清空 2.9G 再 FileNotFoundError。
    inputs = find_inputs(args.input_root, args.source)
    if not inputs:
        log.error("在 %s 下没找到任何 %s", args.input_root, INPUT_FILENAME)
        if args.source:
            log.error("（--source %s 可能拼错了）", args.source)
        log.error("空产出比报错更难发现，直接退出。")
        return 2

    out_dir = Path(args.out_dir)
    log.info("输入根目录: %s", args.input_root)
    log.info("命中 %d 个数据集叶子", len(inputs))
    log.info("输出根目录: %s", out_dir.resolve())

    writer = ShardedWriter(out_dir, drop_samples_per_reason=args.drop_samples_per_reason)
    n_in = 0
    n_bad_json = 0
    verdicts = {}

    try:
        for path in inputs:
            leaf = path.parent.relative_to(Path(args.input_root))
            n_leaf = 0
            with open(path, "r", encoding="utf-8") as fin:
                for line in fin:
                    line = line.strip()
                    if not line:
                        continue
                    if args.limit and n_leaf >= args.limit:
                        break
                    n_leaf += 1
                    n_in += 1

                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError as e:
                        n_bad_json += 1
                        log.warning("跳过无效 JSON (%s 行 %d): %s", leaf, n_leaf, e)
                        continue

                    verdict, reason, pair = filters.classify(rec)
                    verdicts[verdict] = verdicts.get(verdict, 0) + 1

                    rec["hc_verdict"] = verdict
                    rec["hc_reason"] = reason

                    category = None
                    if verdict == KEEP:
                        category, operation_type = pair
                        rec["hc_pre_category"] = category
                        rec["hc_pre_operation_type"] = operation_type
                        # 兼容旧字段名（04 已按这个名字对接）
                        rec["hc_pre_reason"] = reason
                    elif verdict == PENDING:
                        rec["hc_pre_reason"] = reason

                    writer.write(
                        rec, ROUTE_OF_VERDICT[verdict], reason=reason, category=category
                    )

                    if args.progress_every and n_in % args.progress_every == 0:
                        log.info("已处理 %s: %s", format(n_in, ","), verdicts)

            log.info("  %-45s %9s 条", str(leaf), format(n_leaf, ","))
        leaves = writer.leaves()
    finally:
        writer.close()

    log.info("=" * 78)
    log.info("完成！读入 %s 条，写出 %d 个叶子", format(n_in, ","), len(leaves))
    log.info("=" * 78)
    for verdict, count in sorted(verdicts.items(), key=lambda x: -x[1]):
        log.info("  %-9s %10s  (%.1f%%)", verdict, format(count, ","), 100 * count / n_in)
    log.info("  %-9s %10s  (对账: 应等于读入数)", "合计", format(sum(verdicts.values()), ","))
    if n_bad_json:
        log.warning("无效 JSON: %s 条", format(n_bad_json, ","))
    if not verdicts.get(KEEP):
        log.warning("keep 为 0 —— 检查 pico 记录的 source_edit_type 是否读到了")

    log.info("\n每叶统计已写入各自的 hc_stats.json；全局对账跑 scripts/rollup_stats.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
