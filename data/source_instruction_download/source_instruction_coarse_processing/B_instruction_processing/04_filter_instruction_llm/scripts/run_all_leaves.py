#!/usr/bin/env python3
# encoding=utf-8
"""按叶子驱动 04 的三步：抽唯一指令 -> 查缓存/标注 -> 摊回全量。

04 改成一个数据集一个目录后，每个叶子都要跑一遍这三步。逐个手敲 21 次容易漏，
所以统一由本脚本驱动。**代码只有一份，按数据集参数化，不按数据集切目录。**

跨数据集去重靠共享缓存（outputs/_cache/labels.db）：跑每个叶子前先查，
只把 miss 送 LLM，标完写回，下一个叶子遇到同一句直接命中。
所以叶子**必须串行跑** —— 并行的话两个叶子会同时把同一句送出去，
省下的 47,238 次调用又花回去了。

用法：
    # 全部叶子
    python3 run_all_leaves.py --engine gemini-3.5-flash-lite

    # 只跑一个数据集
    python3 run_all_leaves.py --source imgedit --engine gemini-3.5-flash-lite

    # 先看会跑哪些叶子、各多少条，不实际调用
    python3 run_all_leaves.py --dry-run
"""

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
sys.path.insert(0, str(MODULE_ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

DEFAULT_INPUT_ROOT = str(MODULE_ROOT.parent / "03_filter_instruction_rule/outputs")
DEFAULT_OUT_ROOT = str(MODULE_ROOT / "outputs")
DEFAULT_CACHE = str(MODULE_ROOT / "outputs/_cache/labels.db")

# 2026-08-17 那批存量标注的 engine 值，见 import_legacy_cache.py。
LEGACY_ENGINE = "gemini-3.5-flash-lite + gemini-3.6-flash"

# 04 吃 03 的 keep + pending 两路。bypass 是「没有筛选」那批，归 09；
# drop_samples 是留档抽样，都不进 LLM。
SOURCE_ROUTES = ["hc_pending.jsonl", "hc_keep.jsonl"]


def find_leaves(input_root, source=None):
    """找出所有有 pending 或 keep 的叶子。

    一律用 `**` 配文件名，不按固定层数写 —— subset 含 `/` 时深度不齐。
    """
    root = Path(input_root)
    leaves = set()
    for fname in SOURCE_ROUTES:
        for p in root.rglob("*/" + fname):
            rel = p.parent.relative_to(root)
            if any(part.startswith(".") for part in rel.parts):
                continue
            leaves.add(str(rel))
    out = sorted(leaves)
    if source:
        want = source.strip("/")
        out = [x for x in out if x.startswith(want)]
    return out


def run(cmd):
    log.info("$ %s", " ".join(str(c) for c in cmd))
    r = subprocess.run([str(c) for c in cmd])
    if r.returncode != 0:
        raise RuntimeError("命令失败（exit {0}）: {1}".format(r.returncode, " ".join(str(c) for c in cmd)))


def main():
    ap = argparse.ArgumentParser(description="按叶子驱动 04 全流程")
    ap.add_argument("--input-root", default=DEFAULT_INPUT_ROOT, help="03 的产出根目录")
    ap.add_argument("--out-root", default=DEFAULT_OUT_ROOT, help="04 的产出根目录")
    ap.add_argument("--source", default=None,
                    help="只跑某个数据集，按 <source_name>[/<source_subset>] 前缀匹配")
    ap.add_argument("--engine", default="gemini-3.5-flash-lite")
    ap.add_argument("--cache", default=DEFAULT_CACHE, help="共享缓存路径；传空字符串禁用")
    ap.add_argument("--cache-accept-engine", action="append", default=[],
                    help="额外接受哪个 engine 的存量标注（可多次给）。复用 2026-08-17 "
                         "那批要写 {0!r}".format(LEGACY_ENGINE))
    ap.add_argument("--batch-size", type=int, default=20)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="每叶只标前 N 条唯一指令（冒烟用）")
    ap.add_argument("--dry-run", action="store_true", help="只列出叶子和条数，不实际跑")
    args = ap.parse_args()

    in_root = Path(args.input_root)
    out_root = Path(args.out_root)

    leaves = find_leaves(in_root, args.source)
    if not leaves:
        log.error("在 %s 下没找到任何叶子（%s）", in_root, " / ".join(SOURCE_ROUTES))
        if args.source:
            log.error("（--source %s 可能拼错了）", args.source)
        log.error("空产出比报错更难发现，直接退出。")
        return 2

    log.info("命中 %d 个叶子", len(leaves))
    if args.dry_run:
        total = 0
        for leaf in leaves:
            n = 0
            for fname in SOURCE_ROUTES:
                p = in_root / leaf / fname
                if p.exists():
                    n += sum(1 for line in p.open(encoding="utf-8") if line.strip())
            total += n
            log.info("  %-45s %9s 条", leaf, format(n, ","))
        log.info("合计 %s 条", format(total, ","))
        return 0

    for i, leaf in enumerate(leaves, 1):
        log.info("=" * 78)
        log.info("[%d/%d] %s", i, len(leaves), leaf)
        log.info("=" * 78)

        records = [in_root / leaf / f for f in SOURCE_ROUTES if (in_root / leaf / f).exists()]
        out_dir = out_root / leaf
        out_dir.mkdir(parents=True, exist_ok=True)
        unique = out_dir / "unique_instructions.jsonl"
        labeled = out_dir / "llm_labeled.jsonl"
        final = out_dir / "hc_labeled.jsonl"

        run([sys.executable, HERE / "extract_unique.py",
             "--input", *records, "--output", unique])

        cmd = [sys.executable, HERE / "run_llm_filter.py",
               "--input", unique, "--output", labeled,
               "--engine", args.engine,
               "--batch-size", args.batch_size,
               "--concurrency", args.concurrency]
        if args.cache:
            cmd += ["--cache", args.cache]
            for e in args.cache_accept_engine:
                cmd += ["--cache-accept-engine", e]
        else:
            cmd += ["--cache", ""]
        if args.limit:
            cmd += ["--limit", args.limit]
        run(cmd)

        run([sys.executable, HERE / "apply_labels.py",
             "--labels", labeled, "--records", *records, "--output", final])

    log.info("=" * 78)
    log.info("全部 %d 个叶子跑完。对账跑 scripts/rollup_stats.py", len(leaves))
    return 0


if __name__ == "__main__":
    sys.exit(main())
