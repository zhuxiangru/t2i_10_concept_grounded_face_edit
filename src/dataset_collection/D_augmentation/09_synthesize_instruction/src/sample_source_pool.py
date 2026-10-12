# encoding=utf-8
"""从 unified_source_pool.jsonl 抽样源图，支持增量扩展。

从 Phase 02 输出的 source_pool（FFHQ/SFHQ/CelebAMask-HQ）中抽样 N 条，
用于后续的复杂指令合成。

支持断点续跑：
  - 首次运行：抽 100 条
  - 追加运行：--target 1000，读取已有 100 条，只抽新的 900 条

Usage:
    # 首次抽样 100 条
    python3 -m src.sample_source_pool \\
        --dataset ffhq \\
        --target 100 \\
        --output ../outputs/ffhq/sampled_uids.jsonl

    # 追加到 1000 条
    python3 -m src.sample_source_pool \\
        --dataset ffhq \\
        --target 1000 \\
        --output ../outputs/ffhq/sampled_uids.jsonl

    # 批量处理三个数据集
    for ds in ffhq sfhq celebamask-hq; do
        python3 -m src.sample_source_pool --dataset $ds --target 100 \\
            --output ../outputs/$ds/sampled_uids.jsonl
    done
"""

import argparse
import json
import logging
import random
import sys
from pathlib import Path
from collections import Counter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# 数据集名称映射（source_subset 前缀）
DATASET_PREFIXES = {
    "ffhq": "ffhq/",
    "sfhq": "sfhq/",
    "celebamask-hq": "celebamask-hq/",
}


def load_existing_records(output_path):
    """加载已抽样的记录，返回 uid 集合和完整记录列表."""
    if not Path(output_path).exists():
        return set(), []

    existing_uids = set()
    records = []
    with open(output_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            existing_uids.add(rec["uid"])
            records.append(rec)

    return existing_uids, records


def load_source_pool(pool_path, dataset):
    """从 unified_source_pool.jsonl 加载指定数据集的记录."""
    prefix = DATASET_PREFIXES.get(dataset)
    if not prefix:
        raise ValueError(f"Unknown dataset: {dataset}. Valid: {list(DATASET_PREFIXES.keys())}")

    records = []
    with open(pool_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            # 检查 source_subset 是否匹配
            if rec.get("source_subset", "").startswith(prefix):
                records.append(rec)

    return records


def sample_records(pool, existing_uids, target, seed=42):
    """从池中抽样，跳过已有的 uid.

    Args:
        pool: 候选记录池
        existing_uids: 已抽样的 uid 集合
        target: 目标总数
        seed: 随机种子

    Returns:
        新抽样的记录列表
    """
    random.seed(seed)

    # 过滤掉已有的
    available = [r for r in pool if r["uid"] not in existing_uids]

    current_count = len(existing_uids)
    need = target - current_count

    if need <= 0:
        log.info(f"已有 {current_count} 条，达到目标 {target}，无需抽样")
        return []

    if len(available) < need:
        log.warning(f"池中可用 {len(available)} 条，不足目标新增 {need} 条，将全部使用")
        need = len(available)

    sampled = random.sample(available, need)
    log.info(f"已有 {current_count} 条，新抽 {len(sampled)} 条，总计 {current_count + len(sampled)} 条")

    return sampled


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    # 自动推断 source_pool 路径
    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parents[4]  # src/ -> 09_synthesize_instruction/ -> D_augmentation/ -> dataset_collection/ -> src/ -> repo_root
    default_pool = repo_root / "src/dataset_collection/A_ingest_and_format/02_unified_parser/outputs/unified_source_pool.jsonl"

    ap.add_argument(
        "--dataset",
        required=True,
        choices=["ffhq", "sfhq", "celebamask-hq"],
        help="数据集名称"
    )
    ap.add_argument(
        "--target",
        type=int,
        required=True,
        help="目标总数（不是新增数）"
    )
    ap.add_argument(
        "--output",
        required=True,
        help="输出 JSONL 路径（追加模式）"
    )
    ap.add_argument(
        "--source-pool",
        default=str(default_pool),
        help="unified_source_pool.jsonl 路径"
    )
    ap.add_argument(
        "--seed",
        type=int,
        default=42,
        help="随机种子"
    )

    args = ap.parse_args()

    # 检查输入文件
    if not Path(args.source_pool).exists():
        log.error(f"source_pool 文件不存在: {args.source_pool}")
        return 1

    log.info(f"数据集: {args.dataset}")
    log.info(f"目标总数: {args.target}")
    log.info(f"输入: {args.source_pool}")
    log.info(f"输出: {args.output}")
    log.info("")

    # 1. 加载已有记录
    existing_uids, existing_records = load_existing_records(args.output)
    log.info(f"已有记录: {len(existing_records)} 条")

    # 2. 加载源图池
    pool = load_source_pool(args.source_pool, args.dataset)
    log.info(f"池中可用: {len(pool):,} 条（{args.dataset}）")

    if len(pool) == 0:
        log.error(f"源图池中没有 {args.dataset} 的记录")
        return 1

    # 3. 抽样
    log.info("")
    new_samples = sample_records(pool, existing_uids, args.target, args.seed)

    if len(new_samples) == 0:
        log.info("无新增记录")
        return 0

    # 4. 追加写入
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "a", encoding="utf-8") as f:
        for rec in new_samples:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    log.info(f"\n新增 {len(new_samples)} 条 → {output_path}")

    # 5. 统计
    all_records = existing_records + new_samples
    subset_cnt = Counter(r.get("source_subset", "unknown") for r in all_records)

    log.info(f"\n最终统计（共 {len(all_records)} 条）:")
    for subset, cnt in subset_cnt.most_common():
        log.info(f"  {subset:30} {cnt:>5}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
