# encoding=utf-8
"""用 Phase 04 的 LLM 标注器验证生成的复杂指令。

检查：
  1. taxonomy 分布（face/hair/body/clothing 占比）
  2. 平均每条指令的 edits 数量（应该 >= 3）
  3. is_human_centric 比例（应该接近 100%）

Usage:
    python3 -m src.validate_with_04 \\
        --input ../outputs/ffhq/generated_instructions.jsonl \\
        --output ../outputs/ffhq/validated.jsonl \\
        --engine gemini-3.6-flash

    # 验证所有三个数据集
    for ds in ffhq sfhq celebamask-hq; do
        python3 -m src.validate_with_04 \\
            --input ../outputs/$ds/generated_instructions.jsonl \\
            --output ../outputs/$ds/validated.jsonl \\
            --engine gemini-3.6-flash
    done
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from collections import Counter

# 复用 04 的标注器
_repo_root = Path(__file__).resolve().parents[5]  # 本文件 -> src/ -> 09_synthesize_instruction/ -> D_augmentation/ -> dataset_collection/ -> src/ -> repo_root
_phase04_src = _repo_root / "src/dataset_collection/B_instruction_processing/04_filter_instruction_llm/src"
if str(_phase04_src) not in sys.path:
    sys.path.insert(0, str(_phase04_src))

# 直接导入需要的模块，避免 runner.py 的相对导入问题
from taxonomy import ALL_PARTS  # noqa: E402
from llm_client.llm_client import call_llm_refine  # noqa: E402
import prompt as prompt_mod  # noqa: E402
import validators  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def process_batch_simple(instructions, engine):
    """简化版 batch 处理，直接调用 04 的底层函数."""
    # 构造批 prompt
    batch_prompt = prompt_mod.build_batch_prompt(instructions)

    # 调用 LLM
    response = call_llm_refine(
        model=engine,
        messages=[{"role": "user", "content": batch_prompt}],
        temperature=0.0,
        max_tokens=8000,
    )

    # 解析 JSON 响应
    import json
    results = json.loads(response)

    # 验证
    results = validators.validate_batch_response(results, len(instructions))

    return results


def load_instructions(input_path):
    """加载生成的指令，跳过失败的."""
    records = []
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            # 跳过生成失败的
            if rec.get("_error") or not rec.get("instruction"):
                continue
            records.append(rec)
    return records


def analyze_labels(labeled_records):
    """分析标注结果，输出统计."""
    total = len(labeled_records)
    hc_true = sum(1 for r in labeled_records if r.get("label", {}).get("is_human_centric"))

    part_counter = Counter()
    edit_counts = []

    for rec in labeled_records:
        label = rec.get("label") or {}
        if not label.get("is_human_centric"):
            continue

        edits = label.get("edits") or []
        edit_counts.append(len(edits))

        for edit in edits:
            part = edit.get("part")
            if part:
                part_counter[part] += 1

    avg_edits = sum(edit_counts) / len(edit_counts) if edit_counts else 0

    log.info("\n" + "=" * 60)
    log.info("标注结果分析")
    log.info("=" * 60)
    log.info(f"总条数: {total}")
    log.info(f"is_human_centric=true: {hc_true} ({100*hc_true/total:.1f}%)")
    log.info(f"平均每条 edits 数: {avg_edits:.2f}")
    log.info("")
    log.info("Part 分布:")

    total_edits = sum(part_counter.values())
    for part in ALL_PARTS:
        cnt = part_counter[part]
        pct = 100 * cnt / total_edits if total_edits else 0
        log.info(f"  {part:15} {cnt:>5} ({pct:>5.1f}%)")

    log.info("")
    log.info("Edits 数量分布:")
    edit_dist = Counter(edit_counts)
    for n in sorted(edit_dist.keys()):
        cnt = edit_dist[n]
        log.info(f"  {n} edits: {cnt:>3} 条 ({100*cnt/len(edit_counts):.1f}%)")

    # 警告：不符合预期的情况
    log.info("")
    if avg_edits < 2.5:
        log.warning(f"⚠️  平均 edits 数 {avg_edits:.2f} < 2.5，指令复杂度不够！")
    if hc_true / total < 0.95:
        log.warning(f"⚠️  is_human_centric=true 比例 {100*hc_true/total:.1f}% < 95%，可能生成了非人物编辑！")


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    ap.add_argument("--input", required=True, help="generated_instructions.jsonl 路径")
    ap.add_argument("--output", required=True, help="输出 JSONL 路径")
    ap.add_argument("--engine", default="gemini-3.6-flash", help="LLM 引擎")
    ap.add_argument("--batch-size", type=int, default=20, help="批大小")
    ap.add_argument("--concurrency", type=int, default=8, help="并发数")

    args = ap.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    log.info(f"输入: {input_path}")
    log.info(f"输出: {output_path}")
    log.info(f"引擎: {args.engine}")
    log.info("")

    # 1. 加载指令
    records = load_instructions(input_path)
    log.info(f"待验证: {len(records)} 条")

    if len(records) == 0:
        log.info("无指令可验证")
        return 0

    # 2. 转换成 04 期望的格式
    items = []
    for rec in records:
        items.append({
            "instruction": rec["instruction"],
            "uid": rec["uid"],  # 保留 uid 用于回溯
            "_meta": rec  # 保留原始记录
        })

    # 3. 调用 04 的批处理器
    log.info("开始标注...\n")

    from runner import run_llm_filter_main  # noqa: E402
    # 直接调用内部逻辑，避免重复写一遍批处理
    # 为了简化，这里手动实现一个简化版

    labeled = []
    batch_size = args.batch_size

    for i in range(0, len(items), batch_size):
        batch = items[i:i+batch_size]
        instructions = [item["instruction"] for item in batch]

        try:
            # 调用简化版 process_batch
            results = process_batch_simple(instructions, args.engine)

            for item, label in zip(batch, results):
                labeled.append({
                    "uid": item["uid"],
                    "instruction": item["instruction"],
                    "source_subset": item["_meta"].get("source_subset"),
                    "src_image_ref": item["_meta"].get("src_image_ref"),
                    "label": label
                })

            log.info(f"  批 {i//batch_size + 1}/{(len(items) + batch_size - 1)//batch_size} 完成")

        except Exception as e:
            log.error(f"批 {i//batch_size + 1} 失败: {e}")
            # 记录失败
            for item in batch:
                labeled.append({
                    "uid": item["uid"],
                    "instruction": item["instruction"],
                    "_error": str(e)
                })

    # 4. 写出
    with open(output_path, "w", encoding="utf-8") as f:
        for rec in labeled:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    log.info(f"\n输出 → {output_path}")

    # 5. 分析
    analyze_labels(labeled)

    return 0


if __name__ == "__main__":
    sys.exit(main())
