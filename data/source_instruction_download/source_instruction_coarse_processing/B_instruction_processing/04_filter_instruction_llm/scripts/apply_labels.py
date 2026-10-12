#!/usr/bin/env python3
# encoding=utf-8
"""把唯一指令的标注映射回全量记录。

按叶子跑（04 自 2026-08-21 起一个数据集一个目录）：
    python3 apply_labels.py \
        --labels  ../outputs/<name>/<subset>/llm_labeled.jsonl \
        --records ../../03_filter_instruction_rule/outputs/<name>/<subset>/hc_pending.jsonl \
                  ../../03_filter_instruction_rule/outputs/<name>/<subset>/hc_keep.jsonl \
        --output  ../outputs/<name>/<subset>/hc_labeled.jsonl

通常由 run_all_leaves.py 统一驱动，不必手工逐个叶子敲。

对账：各叶输出行数之和应等于 03 的 keep + pending（1,180,288）。
"""

import argparse
import collections
import json
import logging
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from extract_unique import instruction_key  # noqa: E402  复用同一套键，避免口径漂移

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def main():
    ap = argparse.ArgumentParser(description="把唯一指令的标注映射回全量记录")
    # 显式给路径。--labels 尤其容易错：首轮和重标后的文件长得一样，
    # 默认值会悄悄用上首轮那份，标注差异要到下游才暴露。
    ap.add_argument("--labels", required=True, help="标注文件（用最新那版）")
    ap.add_argument("--records", required=True, nargs="+",
                    help="03 的产出 jsonl，可给多个（如同一叶子的 hc_pending + hc_keep）")
    ap.add_argument("--output", required=True, help="输出 jsonl")
    ap.add_argument("--stats", default="", help="统计输出路径，默认 <output>.stats.json")
    ap.add_argument(
        "--drop-unlabeled",
        action="store_true",
        help="丢弃没有标注的记录（默认保留并标记 llm_label_missing）",
    )
    args = ap.parse_args()

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    labels = {}
    n_err = 0
    with open(args.labels, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("_error"):
                n_err += 1
                continue
            if rec.get("instruction") and rec.get("label"):
                labels[rec["instruction"]] = rec["label"]

    log.info("载入标注 %s 条（跳过 %s 条错误行）", format(len(labels), ","), format(n_err, ","))

    n_in = n_hit = n_miss = 0
    hc_true = 0
    parts = collections.Counter()
    ops = collections.Counter()

    with open(args.output, "w", encoding="utf-8") as fout:
        for path in args.records:
            if not Path(path).exists():
                log.warning("不存在，跳过: %s", path)
                continue
            with open(path, "r", encoding="utf-8") as fin:
                for line in fin:
                    line = line.strip()
                    if not line:
                        continue
                    n_in += 1
                    rec = json.loads(line)
                    label = labels.get(instruction_key(rec))

                    if label is None:
                        n_miss += 1
                        if args.drop_unlabeled:
                            continue
                        rec["llm_label_missing"] = True
                    else:
                        n_hit += 1
                        # 字段名必须是 label，与 llm_labeled.jsonl 一致。
                        rec["label"] = label
                        if label.get("is_human_centric"):
                            hc_true += 1
                        for edit in label.get("edits") or []:
                            parts[edit.get("part")] += 1
                            ops[edit.get("operation")] += 1

                    fout.write(json.dumps(rec, ensure_ascii=False) + "\n")

                    if n_in % 200000 == 0:
                        log.info("已处理 %s", format(n_in, ","))

    if not n_in:
        log.error("读到 0 条记录 —— 输入路径对不对？空产出比报错难发现，直接退出。")
        return 2

    stats_path = args.stats or (args.output + ".stats.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump({
            "records": n_in,
            "labeled": n_hit,
            "missing": n_miss,
            "is_human_centric_true": hc_true,
            "edits_by_part": dict(parts.most_common()),
            "edits_by_operation": dict(ops.most_common()),
        }, f, ensure_ascii=False, indent=2)

    log.info("=" * 60)
    log.info("读入记录         : %s", format(n_in, ","))
    log.info("  有标注         : %s  (%.1f%%)", format(n_hit, ","),
             100 * n_hit / n_in if n_in else 0)
    log.info("  缺标注         : %s", format(n_miss, ","))
    log.info("  is_human_centric=true : %s  (占有标注的 %.1f%%)",
             format(hc_true, ","), 100 * hc_true / n_hit if n_hit else 0)
    log.info("\nedits 按 part:")
    for k, v in parts.most_common():
        log.info("  %-14s %s", k, format(v, ","))
    log.info("\nedits 按 operation:")
    for k, v in ops.most_common():
        log.info("  %-18s %s", k, format(v, ","))
    log.info("\n输出 -> %s", args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
