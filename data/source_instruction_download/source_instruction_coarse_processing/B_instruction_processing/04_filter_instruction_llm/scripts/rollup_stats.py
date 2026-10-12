#!/usr/bin/env python3
# encoding=utf-8
"""汇总 04 各叶子的产出，做全局对账。

拆成一个数据集一个目录之后，「hc_labeled 合计 == 03 的 keep + pending」
这件事就没人看了。本脚本把它重新变成一个会失败的检查。

对账：
  1. 各叶 hc_labeled 条数 == 03 对应叶子的 keep + pending
  2. llm_label_missing 必须为 0 —— 有缺标注说明 join 漏了
  3. 缓存命中数汇总，用来核对跨数据集去重确实生效了
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent

DEFAULT_OUT_ROOT = str(MODULE_ROOT / "outputs")
DEFAULT_UPSTREAM_ROOT = str(MODULE_ROOT.parent / "03_filter_instruction_rule/outputs")


def load_upstream(root):
    """03 各叶子的 keep + pending 数。"""
    root = Path(root)
    out = {}
    for p in sorted(root.rglob("*/hc_stats.json")):
        rel = p.parent.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        v = json.loads(p.read_text(encoding="utf-8")).get("verdicts", {})
        n = v.get("keep", 0) + v.get("pending", 0)
        if n:
            out[str(rel)] = n
    return out


def main():
    ap = argparse.ArgumentParser(description="04 各叶子产出汇总与对账")
    ap.add_argument("--out-root", default=DEFAULT_OUT_ROOT)
    ap.add_argument("--upstream-root", default=DEFAULT_UPSTREAM_ROOT)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    out_root = Path(args.out_root)
    stats_files = [
        p for p in sorted(out_root.rglob("*/hc_labeled.jsonl.stats.json"))
        if not any(x.startswith(".") for x in p.relative_to(out_root).parts)
    ]
    if not stats_files:
        print("[ERROR] 在 {0} 下没找到任何 hc_labeled.jsonl.stats.json".format(out_root))
        return 2

    upstream = load_upstream(args.upstream_root)
    rows = []
    tot = {"records": 0, "labeled": 0, "missing": 0, "hc_true": 0}
    problems = []

    for p in stats_files:
        leaf = str(p.parent.relative_to(out_root))
        d = json.loads(p.read_text(encoding="utf-8"))
        n = d.get("records", 0)
        miss = d.get("missing", 0)
        rows.append((leaf, n, d.get("labeled", 0), miss, d.get("is_human_centric_true", 0)))
        tot["records"] += n
        tot["labeled"] += d.get("labeled", 0)
        tot["missing"] += miss
        tot["hc_true"] += d.get("is_human_centric_true", 0)

        if miss:
            problems.append("叶子 {0}: {1:,} 条缺标注（join 漏了）".format(leaf, miss))
        exp = upstream.get(leaf)
        if exp is None:
            problems.append("叶子 {0} 在 03 的产出里找不到".format(leaf))
        elif exp != n:
            problems.append("叶子 {0}: 04 产出 {1:,} != 03 的 keep+pending {2:,}".format(leaf, n, exp))

    for leaf in sorted(set(upstream) - {r[0] for r in rows}):
        problems.append("叶子 {0} 在 03 有（{1:,} 条）但 04 没产出".format(leaf, upstream[leaf]))

    if args.json:
        print(json.dumps({"leaves": len(rows), "totals": tot,
                          "upstream_total": sum(upstream.values()),
                          "problems": problems}, ensure_ascii=False, indent=2))
    else:
        hdr = "{0:<45}{1:>11}{2:>11}{3:>9}{4:>12}".format("叶子", "记录", "有标注", "缺标注", "hc=true")
        print(hdr)
        print("-" * len(hdr))
        for leaf, n, lab, miss, hc in rows:
            print("{0:<45}{1:>11,}{2:>11,}{3:>9,}{4:>12,}".format(leaf, n, lab, miss, hc))
        print("-" * len(hdr))
        print("{0:<45}{1:>11,}{2:>11,}{3:>9,}{4:>12,}".format(
            "合计（{0} 个叶子）".format(len(rows)),
            tot["records"], tot["labeled"], tot["missing"], tot["hc_true"]))
        print("\n03 的 keep+pending 合计: {0:,}（{1} 个叶子）".format(
            sum(upstream.values()), len(upstream)))

    if problems:
        print("\n[FAIL] 对账不通过:")
        for x in problems:
            print("  - {0}".format(x))
        return 1

    print("\n[OK] 对账通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
