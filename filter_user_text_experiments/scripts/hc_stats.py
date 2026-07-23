#!/usr/bin/env python3
"""hc_stats.py — 统一统计 hc_mini_labeled.jsonl 的字段分布。

设计：所有要统计的字段集中在 DEFAULT_FIELDS（点路径），
新加字段只需在列表里加一行；嵌套字段自动支持。

用法（在项目根目录执行）：
  python3 scripts/hc_stats.py
  python3 scripts/hc_stats.py --input data/output/03_llm_filter/hc_mini_labeled.jsonl --top 15
  python3 scripts/hc_stats.py --field hc_llm.category --field hc_pre_reason
  python3 scripts/hc_stats.py --no-cross         # 关掉 true/false 分组

cd .../filter_user_text_experiments
  python3 scripts/hc_stats.py                       # 默认全字段
  python3 scripts/hc_stats.py --top 30              # 每个字段多展开
  python3 scripts/hc_stats.py --field hc_llm.category --field hc_pre_reason
  python3 scripts/hc_stats.py --no-cross            # 关掉 hit/miss 子集分组
  python3 scripts/hc_stats.py --input data/v2/xxx.jsonl

"""
import argparse
import collections
import json
import sys
from pathlib import Path

DEFAULT_FIELDS = [
    "source_dataset",
    "source_subset",
    "is_multi_turn",
    "hc_pre_reason",
    "hc_mode",
    "hc_llm.is_human_centric",
    "hc_llm.operation_type",
    "hc_llm.category",
    "hc_llm.person_scope",
    "hc_llm.demographic_hints.gender",
    "hc_llm.demographic_hints.age_band",
    "hc_llm.demographic_hints.ethnicity_hint",
]

# 这些字段才在 true/false 子集里做交叉（top-level 元数据交叉意义不大）
CROSS_PREFIXES = ("hc_llm.",)


def get(rec, path):
    cur = rec
    for k in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(k)
        else:
            return None
    return cur


def fmt(v):
    if v is None:
        return "(null)"
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)[:80]
    return str(v)


def print_counter(name, c, top=None):
    total = sum(c.values())
    items = c.most_common(top)
    print(f"\n=== {name}  (total={total}, distinct={len(c)}) ===")
    if total == 0:
        print("  (empty)")
        return
    for v, n in items:
        print(f"  {n:>7}  {n/total:>7.2%}  {fmt(v)[:120]}")
    if top and len(c) > top:
        print(f"  ... ({len(c)-top} more values, use --top to expand)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/output/03_llm_filter/hc_mini_labeled.jsonl")
    ap.add_argument("--field", action="append", default=None,
                    help="dotted path; 可多次。默认见脚本顶部 DEFAULT_FIELDS")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--reject-top", type=int, default=15)
    ap.add_argument("--no-cross", dest="cross", action="store_false",
                    default=True, help="关掉 hit/miss 子集分组")
    args = ap.parse_args()

    fields = args.field or DEFAULT_FIELDS
    p = Path(args.input)
    if not p.exists():
        print(f"[error] input not found: {p}", file=sys.stderr)
        sys.exit(1)

    overall = {f: collections.Counter() for f in fields}
    cross_t = {f: collections.Counter() for f in fields}
    cross_f = {f: collections.Counter() for f in fields}
    reject = collections.Counter()
    n_rows = n_bad = 0

    with p.open() as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                n_bad += 1
                continue
            n_rows += 1
            ihc = get(rec, "hc_llm.is_human_centric")
            for f in fields:
                v = get(rec, f)
                overall[f][v] += 1
                if ihc is True:
                    cross_t[f][v] += 1
                elif ihc is False:
                    cross_f[f][v] += 1
            r = get(rec, "hc_llm.reject_reason")
            if r:
                reject[r] += 1

    # 顶部摘要
    ihc_c = overall.get("hc_llm.is_human_centric", collections.Counter())
    hit = ihc_c.get(True, 0)
    miss = ihc_c.get(False, 0)
    other = n_rows - hit - miss
    print(f"[file] {p}")
    print(f"[rows] parsed={n_rows}  json_errors={n_bad}")
    print(f"[hc]   hit={hit} ({hit/n_rows:.2%})  "
          f"miss={miss} ({miss/n_rows:.2%})  "
          f"other={other} ({other/n_rows:.2%})")

    print("\n\n##### Overall distribution #####")
    for f in fields:
        print_counter(f, overall[f], top=args.top)

    if args.cross:
        print("\n\n##### Subset: hc_llm.is_human_centric == true #####")
        for f in fields:
            if f == "hc_llm.is_human_centric":
                continue
            if not f.startswith(CROSS_PREFIXES):
                continue
            print_counter(f"[T] {f}", cross_t[f], top=args.top)

        print("\n\n##### Subset: hc_llm.is_human_centric == false #####")
        for f in fields:
            if f == "hc_llm.is_human_centric":
                continue
            if not f.startswith(CROSS_PREFIXES):
                continue
            print_counter(f"[F] {f}", cross_f[f], top=args.top)

    print_counter("hc_llm.reject_reason (free text, miss only)",
                  reject, top=args.reject_top)


if __name__ == "__main__":
    main()
