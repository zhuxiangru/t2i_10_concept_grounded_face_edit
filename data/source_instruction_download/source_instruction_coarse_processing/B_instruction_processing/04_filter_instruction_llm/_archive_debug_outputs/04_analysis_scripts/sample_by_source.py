#!/usr/bin/env python3
# encoding=utf-8
"""按数据源分层抽样，比较各源的 taxonomy 分布。

回答的问题：某个数据源是不是只是在重复别的源已经有的类目？
如果它的 part/aspect 分布与其他源高度重合，那它带来的是「更多同类样本」而不是
「我们缺的类目」。

用法：
    python3 sample_by_source.py --per-source 300 --output ../outputs/_bysource.jsonl
"""

import argparse
import collections
import json
import logging
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
sys.path.insert(0, str(MODULE_ROOT))

from src import runner  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


def source_of(subset):
    """source_subset -> 数据源名。imgedit 再按「留/丢」分开看。"""
    sub = subset or "?"
    head = sub.split("/")[0]
    if head == "imgedit":
        tail = sub.split("/")[-1]
        drop = {"action", "reference_replace", "reference_extract"}
        return "imgedit(拟丢)" if tail in drop else "imgedit(拟留)"
    return head


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="../outputs/unique_instructions.jsonl")
    ap.add_argument("--output", default="../outputs/_bysource.jsonl")
    ap.add_argument("--per-source", type=int, default=300)
    ap.add_argument("--engine", default="gemini-3.5-flash-lite")
    ap.add_argument("--stride", type=int, default=37, help="跨步采样，避开文件里的聚集")
    args = ap.parse_args()

    picked = collections.defaultdict(list)
    seen = collections.Counter()
    for line in open(args.input, encoding="utf-8"):
        rec = json.loads(line)
        src = source_of(rec.get("source_subset"))
        seen[src] += 1
        if len(picked[src]) < args.per_source and seen[src] % args.stride == 0:
            picked[src].append(rec)

    items = []
    for src, rows in picked.items():
        log.info("%-16s 抽 %d 条（源共 %s 条唯一指令）", src, len(rows), format(seen[src], ","))
        for r in rows:
            r["_src_group"] = src
            items.append(r)

    done = runner.load_done_keys(args.output)
    todo = [it for it in items if it["instruction"] not in done]
    log.info("待标注 %d 条（已完成 %d）", len(todo), len(items) - len(todo))
    if todo:
        runner.run(todo, output_path=args.output, engine=args.engine,
                   batch_size=20, concurrency=8, progress_every=10, log=log.info)

    # ---- 比较 ----
    by_src = collections.defaultdict(collections.Counter)
    hc = collections.defaultdict(lambda: [0, 0])
    key2src = {it["instruction"]: it["_src_group"] for it in items}
    for line in open(args.output, encoding="utf-8"):
        rec = json.loads(line)
        if rec.get("_error"):
            continue
        src = key2src.get(rec.get("instruction"))
        if not src:
            continue
        label = rec["label"]
        hc[src][1] += 1
        if label.get("is_human_centric"):
            hc[src][0] += 1
        for e in label.get("edits") or []:
            part = e.get("part")
            aspect = e.get("aspect")
            by_src[src][part if part in ("non_human", "other_human")
                         else "{0}/{1}".format(part, aspect)] += 1

    cats = sorted({c for counter in by_src.values() for c in counter})
    srcs = sorted(by_src)
    print("\n各源的 taxonomy 分布（占该源全部编辑的百分比）")
    print("=" * (26 + 14 * len(srcs)))
    print("{0:24}".format("类目") + "".join("{0:>14}".format(s) for s in srcs))
    totals = {s: sum(by_src[s].values()) for s in srcs}
    for cat in cats:
        row = "{0:24}".format(cat)
        for s in srcs:
            v = by_src[s][cat]
            row += "{0:>13.1f}%".format(100 * v / totals[s] if totals[s] else 0)
        print(row)
    print("-" * (26 + 14 * len(srcs)))
    print("{0:24}".format("is_human_centric=true")
          + "".join("{0:>13.1f}%".format(100 * hc[s][0] / hc[s][1] if hc[s][1] else 0)
                    for s in srcs))
    print("{0:24}".format("编辑总数")
          + "".join("{0:>14,}".format(totals[s]) for s in srcs))


if __name__ == "__main__":
    main()
