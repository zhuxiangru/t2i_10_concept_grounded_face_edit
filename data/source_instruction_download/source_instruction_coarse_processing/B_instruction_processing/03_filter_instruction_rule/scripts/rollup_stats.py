#!/usr/bin/env python3
# encoding=utf-8
"""汇总各叶子的 hc_stats.json，做全局对账。

拆成一个数据集一个目录之后，「四路合计 == 02 的编辑对总数」这件事就没人看了 ——
以前是一次跑完自然对上的。本脚本把它重新变成一个会失败的检查。

对账两层：
  1. 四路合计 == 各叶 total_records 之和
  2. 每个叶子的 total_records == 02 对应叶子 stats.json 的 records

对不上就非零退出。
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent

DEFAULT_STATS_ROOT = str(MODULE_ROOT / "outputs")
DEFAULT_UPSTREAM_ROOT = str(
    MODULE_ROOT.parent.parent / "A_ingest_and_format/02_unified_parser/outputs"
)

ROUTES = ["keep", "pending", "bypass", "drop"]


def load_leaf_stats(root):
    """收集所有叶子的 hc_stats.json，排除点目录。"""
    root = Path(root)
    out = {}
    for p in sorted(root.rglob("*/hc_stats.json")):
        rel = p.parent.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        out[str(rel)] = json.loads(p.read_text(encoding="utf-8"))
    return out


def load_upstream(root):
    """02 各叶子的 records 数，只取编辑对（role=train_dev）。"""
    root = Path(root)
    out = {}
    for p in sorted(root.rglob("*/stats.json")):
        rel = p.parent.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("role") == "train_dev":
            out[str(rel)] = d.get("records", 0)
    return out


def main():
    ap = argparse.ArgumentParser(description="03 各叶子统计汇总与对账")
    ap.add_argument("--stats-root", default=DEFAULT_STATS_ROOT, help="03 的产出根目录")
    ap.add_argument(
        "--upstream-root",
        default=DEFAULT_UPSTREAM_ROOT,
        help="02 的产出根目录，用于逐叶对账（传空字符串跳过）",
    )
    ap.add_argument("--json", action="store_true", help="输出机读 JSON 而非表格")
    args = ap.parse_args()

    leaves = load_leaf_stats(args.stats_root)
    if not leaves:
        print("[ERROR] 在 {0} 下没找到任何 hc_stats.json".format(args.stats_root))
        return 2

    totals = {r: 0 for r in ROUTES}
    grand = 0
    rows = []
    for name, st in sorted(leaves.items()):
        v = st.get("verdicts", {})
        counts = {r: v.get(r, 0) for r in ROUTES}
        n = st.get("total_records", sum(counts.values()))
        grand += n
        for r in ROUTES:
            totals[r] += counts[r]
        rows.append((name, counts, n))

    problems = []

    # 对账 1：四路合计 == 各叶 total_records 之和
    if sum(totals.values()) != grand:
        problems.append(
            "四路合计 {0:,} != 各叶 total_records 之和 {1:,}".format(
                sum(totals.values()), grand
            )
        )

    # 对账 2：逐叶与 02 比对
    upstream = {}
    if args.upstream_root:
        upstream = load_upstream(args.upstream_root)
        if upstream:
            for name, _, n in rows:
                exp = upstream.get(name)
                if exp is None:
                    problems.append("叶子 {0} 在 02 的产出里找不到".format(name))
                elif exp != n:
                    problems.append(
                        "叶子 {0}: 03 读入 {1:,} != 02 产出 {2:,}".format(name, n, exp)
                    )
            missing = set(upstream) - set(leaves)
            for name in sorted(missing):
                problems.append(
                    "叶子 {0} 在 02 有（{1:,} 条）但 03 没产出".format(name, upstream[name])
                )

    if args.json:
        print(
            json.dumps(
                {
                    "leaves": len(rows),
                    "by_route": totals,
                    "total": grand,
                    "upstream_total": sum(upstream.values()) if upstream else None,
                    "problems": problems,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        hdr = "{0:<45}{1:>9}{2:>11}{3:>11}{4:>11}{5:>12}".format(
            "叶子", "keep", "pending", "bypass", "drop", "合计"
        )
        print(hdr)
        print("-" * len(hdr))
        for name, c, n in rows:
            print(
                "{0:<45}{1:>9,}{2:>11,}{3:>11,}{4:>11,}{5:>12,}".format(
                    name, c["keep"], c["pending"], c["bypass"], c["drop"], n
                )
            )
        print("-" * len(hdr))
        print(
            "{0:<45}{1:>9,}{2:>11,}{3:>11,}{4:>11,}{5:>12,}".format(
                "合计（{0} 个叶子）".format(len(rows)),
                totals["keep"],
                totals["pending"],
                totals["bypass"],
                totals["drop"],
                grand,
            )
        )
        if upstream:
            print("\n02 编辑对总数: {0:,}（{1} 个叶子）".format(sum(upstream.values()), len(upstream)))

    if problems:
        print("\n[FAIL] 对账不通过:")
        for p in problems:
            print("  - {0}".format(p))
        return 1

    print("\n[OK] 对账通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
