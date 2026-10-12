#!/usr/bin/env python3
# encoding=utf-8
"""从 03 的产出抽唯一指令，并建「指令文本 -> uid 列表」的反查表。

LLM 判断只依赖指令文本（与图片无关），所以同一段文本只需判一次，结果再映射回
所有用到它的记录。实测 1,180,288 条（hc_pending + hc_keep）去重后剩 895,299 条
唯一指令，省掉 284,989 次调用（24.1%）。

**来源记全部，不是只记第一个。** 旧版用 setdefault 只留第一个碰到的 source_subset，
实测 47,188 条（5.3%）指令的多来源信息被静默丢弃，source_name 更是完全没记 ——
"remove the shadow of the person" 同时出现在 hqedit/edit、hqedit/generate、
interedit/local、interedit/remove 四个子集里，统计时被整条算给其中一个。
现在 sources 是列表，摊回去的统计才归属得对。

反查表（--index）是可选的留档产物；apply_labels.py 不读它，而是复用
instruction_key() 重新算键做 join —— 两边用同一个函数，避免口径漂移。

用法（按叶子跑）：
    python3 extract_unique.py \
        --input ../../03_filter_instruction_rule/outputs/<name>/<subset>/hc_pending.jsonl \
        --output ../outputs/<name>/<subset>/unique_instructions.jsonl
"""

import argparse
import collections
import json
import logging
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def instruction_key(rec):
    """记录的指令键。

    parallel / sequential 序列级记录有多条指令，全都拼进来 —— 与 03 的
    schema_adapter.get_instructions() 口径一致。

    口径不要动：apply_labels.py 靠同一个函数把标注 join 回原记录，
    缓存的 key_sha256 也是算它的哈希。改了就是全库失效。
    """
    parts = [s.strip() for s in (rec.get("instructions") or []) if s.strip()]
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser(description="抽唯一指令 + 建反查表")
    ap.add_argument("--input", required=True, nargs="+",
                    help="03 的产出 jsonl，可给多个（如同一叶子的 hc_pending + hc_keep）")
    ap.add_argument("--output", required=True, help="唯一指令 jsonl")
    ap.add_argument("--index", default=None,
                    help="可选：反查表 jsonl（指令文本 -> uids），仅留档用")
    ap.add_argument("--limit", type=int, default=0, help="只读前 N 条（冒烟用）")
    args = ap.parse_args()

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    uids_by_text = collections.OrderedDict()
    srcs_by_text = collections.defaultdict(set)
    n = 0

    for path in args.input:
        if not Path(path).exists():
            log.warning("不存在，跳过: %s", path)
            continue
        with open(path, "r", encoding="utf-8") as fin:
            for line in fin:
                line = line.strip()
                if not line:
                    continue
                if args.limit and n >= args.limit:
                    break
                n += 1
                rec = json.loads(line)
                key = instruction_key(rec)
                if not key:
                    continue
                uids_by_text.setdefault(key, []).append(rec.get("uid"))
                srcs_by_text[key].add(
                    (rec.get("source_name"), rec.get("source_subset"))
                )

                if n % 200000 == 0:
                    log.info("已读 %s，唯一 %s", format(n, ","), format(len(uids_by_text), ","))

    if not n:
        log.error("读到 0 条记录 —— 输入路径对不对？空产出比报错难发现，直接退出。")
        return 2

    findex = open(args.index, "w", encoding="utf-8") if args.index else None
    try:
        with open(args.output, "w", encoding="utf-8") as fout:
            for text, uids in uids_by_text.items():
                srcs = [
                    {"source_name": a, "source_subset": b}
                    for a, b in sorted(
                        srcs_by_text[text], key=lambda t: (t[0] or "", t[1] or "")
                    )
                ]
                fout.write(json.dumps({
                    "instruction": text,
                    "n_records": len(uids),
                    "sources": srcs,
                }, ensure_ascii=False) + "\n")
                if findex:
                    findex.write(json.dumps({
                        "instruction": text,
                        "uids": uids,
                    }, ensure_ascii=False) + "\n")
    finally:
        if findex:
            findex.close()

    multi = sum(1 for k in srcs_by_text if len(srcs_by_text[k]) > 1)
    log.info("=" * 60)
    log.info("读入记录     : %s", format(n, ","))
    log.info("唯一指令     : %s  (%.1f%%)", format(len(uids_by_text), ","),
             100 * len(uids_by_text) / n if n else 0)
    log.info("省下的调用   : %s", format(n - len(uids_by_text), ","))
    log.info("跨来源指令   : %s（出现在多个 name/subset 下）", format(multi, ","))
    log.info("唯一指令 -> %s", args.output)
    if args.index:
        log.info("反查表   -> %s", args.index)
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
