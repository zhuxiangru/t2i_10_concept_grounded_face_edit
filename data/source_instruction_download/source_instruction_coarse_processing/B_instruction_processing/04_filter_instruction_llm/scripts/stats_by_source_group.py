#!/usr/bin/env python3
# encoding=utf-8
"""按数据源分组统计 taxonomy 各类别的数量。

分组：
  gpt_pico  : GPT-Image-Edit (hqedit/omniedit/ultraedit) + Pico (sft/preference/multi-turn)
  imgedit   : ImgEdit 全部子集
  interedit : Inter-Edit 全部子集

用途：决定某个类别要不要用某个数据源的数据。例如某类别 90% 来自 imgedit
且 imgedit 的指令高度同质，就该考虑降采样或换源。

**统计口径：以 hc_labeled.jsonl 为准，不是 llm_labeled.jsonl。**
唯一指令是跨数据集共享的（同一句在多个数据集出现只标一次），按它统计等于
把一句话记给某一个数据集 —— 实测 47,188 条（5.3%）指令横跨多个子集，
归属会失真。hc_labeled 是摊回全量记录后的结果，每条记录自带
source_name / source_subset，归属才是准的。

Usage:
    python3 stats_by_source_group.py
    python3 stats_by_source_group.py --output ../outputs/stats_by_source.tsv
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

GROUPS = ("gpt_pico", "imgedit", "interedit", "other")


def source_group(subset):
    """source_subset -> 分组名。"""
    s = subset or ""
    head = s.split("/")[0]
    if head in ("hqedit", "omniedit", "ultraedit", "pico"):
        return "gpt_pico"
    if head == "imgedit":
        return "imgedit"
    if head == "interedit":
        return "interedit"
    return "other"


def find_labeled(root):
    """各叶子的 hc_labeled.jsonl，排除点目录。"""
    root = Path(root)
    return [
        p for p in sorted(root.rglob("*/hc_labeled.jsonl"))
        if not any(x.startswith(".") for x in p.relative_to(root).parts)
    ]


def main():
    here = Path(__file__).resolve().parent
    outputs = here.parent / "outputs"

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-root", default=str(outputs),
                    help="04 的产出根目录，递归找 **/hc_labeled.jsonl")
    ap.add_argument("--output", default="", help="可选：把总表另存为 TSV")
    args = ap.parse_args()

    paths = find_labeled(args.out_root)
    if not paths:
        print("[ERROR] 在 {0} 下没找到任何 hc_labeled.jsonl".format(args.out_root))
        return 2

    # 三级计数：条目级（is_human_centric）与编辑级（part / part+aspect / 三元组）
    hc_by_group = defaultdict(Counter)          # group -> {True/False: n}
    part_by_group = defaultdict(Counter)        # part -> {group: n}
    aspect_by_group = defaultdict(Counter)      # (part, aspect) -> {group: n}
    triple_by_group = defaultdict(Counter)      # (part, aspect, operation) -> {group: n}
    n_records = Counter()                       # group -> 记录数
    n_edits = Counter()                         # group -> 编辑条数

    # hc=true 的指令中，纯人物编辑（不含 non_human）vs 混合编辑的数量
    hc_pure_human = Counter()                   # group -> 纯人物编辑记录数
    hc_mixed = Counter()                        # group -> 含 non_human 的记录数

    for path in paths:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if rec.get("_error") or rec.get("llm_label_missing"):
                    continue

                g = source_group(rec.get("source_subset"))
                n_records[g] += 1

                label = rec.get("label") or {}
                hc = bool(label.get("is_human_centric"))
                hc_by_group[g][hc] += 1
                if not hc:
                    continue

                edits = label.get("edits") or []
                has_nonhuman = any(e.get("part") == "non_human" for e in edits)
                if has_nonhuman:
                    hc_mixed[g] += 1
                else:
                    hc_pure_human[g] += 1

                for e in edits:
                    part = e.get("part")
                    aspect = e.get("aspect")
                    op = e.get("operation")
                    n_edits[g] += 1
                    part_by_group[part][g] += 1
                    aspect_by_group[(part, aspect)][g] += 1
                    triple_by_group[(part, aspect, op)][g] += 1

    def row(label, counter, width=42):
        total = sum(counter[g] for g in GROUPS)
        cells = "".join("{0:>12,}".format(counter[g]) for g in GROUPS)
        pct = "".join("{0:>7.1f}%".format(100 * counter[g] / total if total else 0)
                      for g in GROUPS)
        return "{0:<{1}}{2}{3:>12,}   |{4}".format(label, width, cells, total, pct)

    header = ("{0:<42}{1:>12}{2:>12}{3:>12}{4:>12}{5:>12}   |{6:>8}{7:>8}{8:>8}{9:>8}"
              .format("类别", "gpt_pico", "imgedit", "interedit", "other", "合计",
                      "gpt%", "img%", "inter%", "oth%"))
    lines = []

    def emit(s=""):
        lines.append(s)
        print(s)

    emit("=" * len(header))
    emit("指令条数 / 编辑条数（按分组）")
    emit("=" * len(header))
    emit(header)
    emit("-" * len(header))
    emit(row("记录条数（摊回全量后）", n_records))
    emit(row("编辑条数（hc=true 展开后）", n_edits))
    emit("")

    emit("=" * len(header))
    emit("一级：is_human_centric")
    emit("=" * len(header))
    emit(header)
    emit("-" * len(header))
    for flag in (True, False):
        c = Counter({g: hc_by_group[g][flag] for g in GROUPS})
        emit(row("is_human_centric = {0}".format(flag), c))
    emit("")
    emit("hc=true 细分（按是否含 non_human 编辑）：")
    emit(row("  纯人物编辑（不含 non_human）", hc_pure_human))
    emit(row("  混合编辑（含 non_human）", hc_mixed))
    emit("")

    emit("=" * len(header))
    emit("二级：part")
    emit("=" * len(header))
    emit(header)
    emit("-" * len(header))
    for part in sorted(part_by_group,
                       key=lambda p: -sum(part_by_group[p].values())):
        emit(row(str(part), part_by_group[part]))
    emit("")

    emit("=" * len(header))
    emit("三级：part / aspect")
    emit("=" * len(header))
    emit(header)
    emit("-" * len(header))
    for key in sorted(aspect_by_group,
                      key=lambda k: (k[0] or "", -sum(aspect_by_group[k].values()))):
        part, aspect = key
        emit(row("{0} / {1}".format(part, aspect), aspect_by_group[key]))
    emit("")

    emit("=" * len(header))
    emit("四级：part / aspect / operation（只列 >=500 条的）")
    emit("=" * len(header))
    emit(header)
    emit("-" * len(header))
    for key in sorted(triple_by_group,
                      key=lambda k: -sum(triple_by_group[k].values())):
        total = sum(triple_by_group[key].values())
        if total < 500:
            continue
        part, aspect, op = key
        emit(row("{0} / {1} / {2}".format(part, aspect, op), triple_by_group[key]))

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print("\n已另存 -> {0}".format(args.output))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
