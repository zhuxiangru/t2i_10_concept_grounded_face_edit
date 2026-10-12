# encoding=utf-8
"""Sample N human-centric records for smoke testing target generation.

适配 00_unified_data_processing Phase 04 的 taxonomy v2 输出。

输入:
  - ../../00_unified_data_processing/03_rule_filter/outputs/hc_keep.jsonl
    规则直通的记录（已有 pico 预标注，需用 map_legacy 转成 v2）
  - ../../00_unified_data_processing/04_llm_filter/outputs/hc_labeled.jsonl
    LLM 标注后映射回全量的记录（taxonomy v2）

筛选条件:
  (1) is_human_centric=true
  (2) 有可下载的 src 图（pico/* 子集 + http URL）

抽样策略:
  按 edits[].part 均匀分层抽样（每个 part 分配相同配额）
  part 见 taxonomy v2: face, hair, body, clothing, accessory, person, non_human, other_human

Usage:
    python3 -m src.sample_v2 \\
        --n 200 \\
        --out ../outputs/smoke_200.jsonl \\
        --seed 42
"""

import argparse
import json
import logging
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

# 添加 04 的 src 到 sys.path，以便 import taxonomy
_repo_root = Path(__file__).resolve().parents[4]
_phase04_src = _repo_root / "src/dataset_collection/00_unified_data_processing/04_llm_filter/src"
if str(_phase04_src) not in sys.path:
    sys.path.insert(0, str(_phase04_src))

from taxonomy import LEGACY_14_TO_V2  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# 可直接下载源图的子集（Flickr URL 或 absolute http）
DOWNLOADABLE_SUBSETS = {"pico/sft", "pico/preference", "pico/multi-turn"}


def _has_url(rec):
    """记录的 src_image_ref 是否为可下载 URL."""
    sub = rec.get("source_subset", "")
    if sub not in DOWNLOADABLE_SUBSETS:
        return False
    s = rec.get("src_image_ref") or ""
    return s.startswith("http")


def map_legacy_to_v2(rec):
    """将 hc_keep 里的旧 pico category 转成 v2 的 edits 结构.

    hc_keep 的记录格式（规则直通）:
      {
        "uid": "...",
        "instructions": [...],
        "label": {
          "is_human_centric": true,
          "category": "face_makeup",  # 旧 14 类
          "person_scope": "single" | "multiple",
          ...
        }
      }

    转换成:
      {
        "uid": "...",
        "instructions": [...],
        "label": {
          "is_human_centric": true,
          "person_count": "single" | "multiple",
          "edits": [{"part": "face", "aspect": "makeup", ...}]
        }
      }
    """
    label = rec.get("label") or {}
    old_cat = label.get("category")
    if not old_cat or old_cat not in LEGACY_14_TO_V2:
        # 没有 category 或无法映射，标记为 person（通用）
        label["edits"] = [{"part": "person", "aspect": None}]
        label["person_count"] = label.get("person_scope") or "single"
        return rec

    v2_map = LEGACY_14_TO_V2[old_cat]
    label["edits"] = [{"part": v2_map["part"], "aspect": v2_map.get("aspect")}]
    label["person_count"] = label.get("person_scope") or "single"
    return rec


def load_hc_records(keep_path, labeled_path):
    """加载所有 human-centric 且有可下载 URL 的记录.

    Returns:
        list of records with taxonomy v2 structure
    """
    records = []

    # 1. 加载 hc_keep（规则直通），转换 legacy category
    if Path(keep_path).exists():
        with open(keep_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if not _has_url(rec):
                    continue
                rec = map_legacy_to_v2(rec)
                records.append(rec)
        log.info(f"hc_keep: {len(records):,} 条（有 URL）")

    # 2. 加载 hc_labeled（LLM 标注后的全量），已是 v2 格式
    if Path(labeled_path).exists():
        n_before = len(records)
        with open(labeled_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                label = rec.get("label") or {}
                if not label.get("is_human_centric"):
                    continue
                if not _has_url(rec):
                    continue
                records.append(rec)
        log.info(f"hc_labeled: +{len(records) - n_before:,} 条（is_human_centric=true 且有 URL）")

    log.info(f"合计: {len(records):,} 条")
    return records


def stratified_sample(records, n, seed=42):
    """按 edits[].part 分层均匀抽样.

    策略: 每个 part 分配相同配额（ceil(n / num_parts)），不足则取全部。
    一条记录可能有多个 edits，只按第一个 edit 的 part 分组。
    """
    random.seed(seed)

    # 按 edits[0].part 分组
    by_part = defaultdict(list)
    for rec in records:
        edits = rec.get("label", {}).get("edits") or []
        if not edits:
            part = "unknown"
        else:
            part = edits[0].get("part") or "unknown"
        by_part[part].append(rec)

    parts = sorted(by_part.keys())
    log.info(f"part 分布:")
    for p in parts:
        log.info(f"  {p:12} {len(by_part[p]):>6,} 条")

    # 计算每个 part 的配额
    quota_per_part = max(1, n // len(parts))
    log.info(f"\n每个 part 配额: {quota_per_part}")

    sampled = []
    for p in parts:
        pool = by_part[p]
        k = min(quota_per_part, len(pool))
        selected = random.sample(pool, k)
        sampled.extend(selected)
        log.info(f"  {p:12} 抽 {k:>3} 条")

    # 如果总数不足 n，从剩余池里补
    if len(sampled) < n:
        remaining = [r for r in records if r not in sampled]
        need = n - len(sampled)
        if remaining:
            extra = random.sample(remaining, min(need, len(remaining)))
            sampled.extend(extra)
            log.info(f"  补充       +{len(extra):>3} 条")

    # 如果超了，随机裁剪到 n
    if len(sampled) > n:
        sampled = random.sample(sampled, n)

    return sampled


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=200, help="抽样数量")
    ap.add_argument("--out", required=True, help="输出 JSONL 路径")
    ap.add_argument("--seed", type=int, default=42, help="随机种子")

    # 自动推断路径
    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parents[3]
    phase00 = repo_root / "src/dataset_collection/00_unified_data_processing"

    ap.add_argument(
        "--keep",
        default=str(phase00 / "03_rule_filter/outputs/hc_keep.jsonl"),
        help="hc_keep.jsonl 路径（规则直通）"
    )
    ap.add_argument(
        "--labeled",
        default=str(phase00 / "04_llm_filter/outputs/hc_labeled.jsonl"),
        help="hc_labeled.jsonl 路径（LLM 标注后的全量）"
    )

    args = ap.parse_args()

    log.info(f"输入:")
    log.info(f"  keep    : {args.keep}")
    log.info(f"  labeled : {args.labeled}")
    log.info(f"抽样: {args.n} 条, seed={args.seed}")
    log.info("")

    # 1. 加载
    records = load_hc_records(args.keep, args.labeled)
    if len(records) == 0:
        log.error("没有符合条件的记录")
        return 1

    # 2. 分层抽样
    log.info("")
    sampled = stratified_sample(records, args.n, seed=args.seed)

    # 3. 写出
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for rec in sampled:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    log.info(f"\n输出: {out_path} ({len(sampled)} 条)")

    # 4. 统计
    part_cnt = Counter()
    for rec in sampled:
        edits = rec.get("label", {}).get("edits") or []
        if edits:
            part_cnt[edits[0].get("part", "unknown")] += 1

    log.info("\n抽样结果 part 分布:")
    for p, cnt in part_cnt.most_common():
        log.info(f"  {p:12} {cnt:>3}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
