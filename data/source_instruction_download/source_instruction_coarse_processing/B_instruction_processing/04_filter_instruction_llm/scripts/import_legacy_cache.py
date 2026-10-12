#!/usr/bin/env python3
# encoding=utf-8
"""把存量 llm_labeled.jsonl 导入 SQLite 缓存。一次性脚本。

**存量的 engine 为什么写两个模型名。** outputs/llm_labeled.jsonl 每行只有
instruction / n_records / source_subset / label，**不记录 prompt 和模型**。
而这批实际混了两个模型（archive 的 stats: gemini-3.5-flash-lite 首轮 +
gemini-3.6-flash 重标补漏），逐条区分不出来。

所以 engine 写成 "gemini-3.5-flash-lite + gemini-3.6-flash" —— 分不清是哪条用了哪个，
但至少能看出是哪两个模型混的。不要图省事写成 legacy-mixed 之类的占位词：
那等于把 archive stats 里本来就有的信息亲手扔掉，比不严谨更糟。

**prompt_version 是事后补记的。** 用今天的代码算出指纹填进去。局限要说清楚：
这只能证明它与*今天的* prompt/taxonomy 一致，不能证明 2026-08-17 跑的时候用的
就是这份。这个不确定性花钱也消除不掉 —— 抽样重调 LLM 比对是无效验证，
temperature=0 也不保证逐字复现（批处理、浮点累加顺序、服务端漂移都会让输出变），
不一致既可能是 prompt 变了也可能只是 LLM 抖动，两者分不开。
接受它、圈在存量里，从今往后每批都有真指纹。
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
sys.path.insert(0, str(MODULE_ROOT))
sys.path.insert(0, str(HERE))

from src.label_cache import LabelCache, prompt_fingerprint  # noqa: E402

DEFAULT_LABELS = str(MODULE_ROOT / "outputs/llm_labeled.jsonl")
DEFAULT_DB = str(MODULE_ROOT / "outputs/_cache/labels.db")
LEGACY_ENGINE = "gemini-3.5-flash-lite + gemini-3.6-flash"


def main():
    ap = argparse.ArgumentParser(description="导入存量标注到缓存")
    ap.add_argument("--labels", default=DEFAULT_LABELS, help="存量 llm_labeled.jsonl")
    ap.add_argument("--db", default=DEFAULT_DB, help="缓存 SQLite 路径")
    ap.add_argument(
        "--engine",
        default=LEGACY_ENGINE,
        help="标成哪个 engine（默认写全两个模型名，因为存量混了两个、逐条分不出来）",
    )
    ap.add_argument("--batch", type=int, default=20000)
    ap.add_argument("--dry-run", action="store_true", help="只统计不写库")
    args = ap.parse_args()

    src = Path(args.labels)
    if not src.exists():
        print("[ERROR] 存量标注不存在: {0}".format(src))
        return 2

    fp = prompt_fingerprint()
    print("prompt_version : {0}（今天的代码算出，事后补记）".format(fp))
    print("engine         : {0}".format(args.engine))
    print("输入           : {0}".format(src))
    print("缓存           : {0}".format(args.db))
    if args.dry_run:
        print("[DRY-RUN] 不写库")

    cache = None if args.dry_run else LabelCache(args.db, prompt_version=fp, engine=args.engine)
    n_in = n_err = n_skip = n_put = 0
    buf = []
    try:
        with open(src, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                n_in += 1
                rec = json.loads(line)
                if rec.get("_error"):
                    n_err += 1
                    continue
                key, label = rec.get("instruction"), rec.get("label")
                if not key or not label:
                    n_skip += 1
                    continue
                buf.append((key, label))
                if len(buf) >= args.batch:
                    if cache:
                        n_put += cache.put_many(buf)
                    buf = []
                    print("  已导入 {0:,}...".format(n_in), end="\r")
        if buf and cache:
            n_put += cache.put_many(buf)

        print("\n读入 {0:,} 行".format(n_in))
        if n_err:
            print("  _error 跳过 : {0:,}".format(n_err))
        if n_skip:
            print("  缺字段跳过  : {0:,}".format(n_skip))
        if cache:
            print("  写入        : {0:,}".format(n_put))
            print("\n库内分布:")
            for pv, e, n in cache.engines():
                print("  {0}  {1:<16} {2:>10,}".format(pv, e, n))
    finally:
        if cache:
            cache.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
