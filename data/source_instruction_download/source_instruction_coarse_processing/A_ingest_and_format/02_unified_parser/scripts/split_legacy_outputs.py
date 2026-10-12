#!/usr/bin/env python3
# encoding=utf-8
"""一次性脚本：把 2026-08-16 那次全量跑出的两个大文件切成按数据集/子集分的目录。

重跑 02 要几个小时，顺序扫一遍 5.6G 只要几分钟，且切分结果与重跑等价 ——
分片键就是记录自带的 source_name / source_subset 字段，不重新解析。

    python3 split_legacy_outputs.py --out-dir ../outputs
    python3 split_legacy_outputs.py --out-dir /tmp/check --dry-run

跑完自行核对总数：编辑对 4,291,950 + 源图池 137,726 = 4,429,676。
切分完成、下游确认无误后本脚本即可删除。
"""

import argparse
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.dispatcher import ShardedWriter  # noqa: E402

LEGACY_FILES = ["unified_train_dev.jsonl", "unified_source_pool.jsonl"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", required=True, help="输出根目录")
    ap.add_argument(
        "--legacy-dir",
        default=str(PROJECT_ROOT / "outputs"),
        help="存放两个大文件的目录（默认 02_unified_parser/outputs）",
    )
    ap.add_argument("--dry-run", action="store_true", help="只统计分布，不写文件")
    args = ap.parse_args()

    legacy_dir = Path(args.legacy_dir)
    writer = None if args.dry_run else ShardedWriter(args.out_dir)
    dist = collections.Counter()
    n_bad = 0

    try:
        for fname in LEGACY_FILES:
            path = legacy_dir / fname
            if not path.exists():
                print("[WARN] 不存在，跳过: {0}".format(path))
                continue
            print("[INFO] 扫描 {0}".format(path))
            with open(path, "r", encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        n_bad += 1
                        continue
                    dist[(rec.get("source_name"), rec.get("source_subset"))] += 1
                    if writer is not None:
                        writer.write(rec)
                    if i % 500000 == 0:
                        print("       {0:,} 条...".format(i))
            print("       完成，累计 {0:,} 条".format(sum(dist.values())))
    finally:
        if writer is not None:
            writer.close()

    print("\n分布（{0} 个叶子）:".format(len(dist)))
    for (name, subset), n in sorted(dist.items(), key=lambda x: (x[0][0], x[0][1])):
        print("  {0:>9,}  {1}/{2}".format(n, name, subset))
    print("\n总计: {0:,}".format(sum(dist.values())))
    if n_bad:
        print("[WARN] 无法解析的行: {0:,}".format(n_bad))
    return 0


if __name__ == "__main__":
    sys.exit(main())
