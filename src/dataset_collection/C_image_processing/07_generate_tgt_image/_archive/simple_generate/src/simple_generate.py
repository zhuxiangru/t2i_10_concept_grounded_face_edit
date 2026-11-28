#!/usr/bin/env python3
# encoding=utf-8
"""临时脚本：从 pico 文件夹采样或 top50，生成最多 10 张图片，不使用 rubric 判断。

与现有流程的区别：
- 复用现有图片池（edited_ref、source_hash、gen1/gen2/gen3），但不使用 judge 判定
- 只要图片存在就接受，不检查质量
- 从不同来源采样，如果某个来源图片不足就继续生成
- 检查现有图片个数，达到 10 张就停止

阶梯顺序（与 run.sh 一致）：
  1. edited_ref    数据集自带那张下载图（nano-banana）
  2. source_hash   我们以前用 gpt-image-2 生成过的那张
  3. gen1..genN    现在调 gpt-image-2 生成（默认最多 3 次）

用法：
    python -m src.simple_generate \\
        --input_file .../hc_labeled.jsonl \\
        --input_image_dir .../source_images \\
        --output_dir outputs/simple_gen \\
        --tgt_pool_dir .../target_images/.../png \\
        --gen_pool_root .../generated_image_pool/pico-banana-400k \\
        --hash_manifest .../src_manifest.jsonl \\
        --gen_pool_dir .../png \\
        --max_images 10 \\
        --sample_mode top50
"""

import argparse
import hashlib
import json
import logging
import os
import random
import sys
from pathlib import Path
from collections import defaultdict

from .generate_targets import (DEFAULT_API_KEY, DEFAULT_BASE_URL, DEFAULT_MODEL,
                               DEFAULT_TIMEOUT, append_jsonl, generate_one)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

POOL_SLOTS = ("edited_ref", "source_hash")


def _dig(rec, dotted):
    """按点号路径取值：_dig(r, "fix_info.instruction")。取不到返回 None。"""
    cur = rec
    for k in dotted.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def load_records(input_file, image_key, image_dir, instruction_key, sample_mode, max_images):
    """读取输入记录并采样。

    sample_mode:
        - "top50": 取前 50 条
        - "random": 随机采样
        - "all": 全部
    """
    records = []
    for i, line in enumerate(open(input_file, encoding="utf-8"), 1):
        if not line.strip():
            continue
        rec = json.loads(line)
        uid = rec.get("uid")
        name = rec.get(image_key)
        instruction = _dig(rec, instruction_key)
        tgt_ref = rec.get("tgt_image_ref")  # 数据集自带的目标图引用

        # source_hash 池子需要用原始指令（instructions[0]）来匹配
        instructions = rec.get("instructions", [])
        original_instruction = instructions[0] if instructions else ""

        if not uid or not name or not str(instruction or "").strip():
            log.warning("跳过第 %d 行：缺 uid / %s / %s", i, image_key, instruction_key)
            continue

        src_path = Path(image_dir) / name
        if not src_path.exists():
            log.warning("跳过 %s：源图不存在 %s", uid, src_path)
            continue

        # tgt_image_ref 可能是列表，取第一个
        if isinstance(tgt_ref, list) and tgt_ref:
            tgt_ref = tgt_ref[0]

        records.append({
            "uid": uid,
            "src_path": str(src_path),
            "instruction": instruction,  # 用于生成的指令（fix_info.instruction）
            "original_instruction": original_instruction,  # 用于池子匹配的原始指令
            "source_subset": rec.get("source_subset", "unknown"),
            "tgt_image_ref": tgt_ref,  # 用于 edited_ref 池子
        })

    log.info("读入 %d 条有效记录 ← %s", len(records), input_file)

    # 采样策略
    if sample_mode == "top50":
        sampled = records[:min(50, len(records))]
        log.info("采样模式: top50，取前 %d 条", len(sampled))
    elif sample_mode == "random":
        # 随机采样，最多取 max_images * 3 条作为候选池
        n = min(len(records), max_images * 3)
        sampled = random.sample(records, n)
        log.info("采样模式: random，随机取 %d 条", len(sampled))
    else:  # all
        sampled = records
        log.info("采样模式: all，使用全部 %d 条", len(sampled))

    return sampled


def build_hash_map(hash_manifest):
    """构建 ImageID → uid 列表的映射。

    manifest 每行: {"image_id": "...", "uid": "pico_<hash>", "status": "ok"}
    一个 ImageID 会对上多个 uid（同一张 Open Images 照片可能有多个 Flickr URL）
    """
    if not hash_manifest or not Path(hash_manifest).exists():
        log.warning("hash manifest 不存在: %s", hash_manifest)
        return {}

    mapping = {}
    for line in open(hash_manifest, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            if r.get("status") == "ok" and r.get("image_id"):
                mapping.setdefault(r["image_id"], []).append(r["uid"])

    log.info("加载 hash manifest: %d 个 ImageID → %d 个 pico_<hash>",
             len(mapping), sum(len(v) for v in mapping.values()))
    return mapping


def find_in_gen_pool(uid, src_filename, instruction, gen_pool_root, hash_map):
    """在 gen_pool_root 下查找之前生成过的图。

    查找逻辑（复制自 01_reuse_existing_targets.py source_hash 模式）：
    1. 从 src_filename 提取 image_id
    2. 查 hash_map 得到 uid 列表（pico_<hash>）
    3. 在 gen_pool_root 下递归找 all.jsonl
    4. 匹配 uid + instruction 一字不差的记录
    5. 返回图片路径（如果存在）
    """
    if not gen_pool_root or not Path(gen_pool_root).exists():
        return None

    # 提取 image_id（文件名去后缀）
    image_id = Path(src_filename).stem
    hash_uids = hash_map.get(image_id, [])
    if not hash_uids:
        return None

    # 归一化指令（压掉空白差异）
    want_instruction = " ".join(instruction.split())

    # 递归查找 all.jsonl
    gen_pool_root = Path(gen_pool_root)
    for all_jsonl in gen_pool_root.rglob("all.jsonl"):
        for line in open(all_jsonl, encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)

            # 匹配条件：uid 在列表中 + instruction 一字不差
            rec_uid = r.get("uid")
            if rec_uid not in hash_uids:
                continue

            rec_instruction = " ".join(str(r.get("instruction", "")).split())
            if rec_instruction != want_instruction:
                continue

            # 跳过 multi-turn 生成的图（那批图是错的）
            if r.get("is_multi_turn"):
                continue

            # 找到了，检查图片是否存在
            # 图片在 all.jsonl 同级的 attempts/generator/<gen>/round0/png/<uid>/gen*.png
            png_dir = all_jsonl.parent / "attempts" / "generator" / "gpt-image-2" / "round0" / "png" / rec_uid
            if png_dir.exists():
                # 取第一个 gen*.png
                gens = sorted(png_dir.glob("gen*.png"))
                if gens:
                    return str(gens[0])

    return None


def find_pool_candidates(records, tgt_pool_dir, gen_pool_root, hash_manifest):
    """为每条记录查找池子里的候选图片。

    返回: {uid: {"edited_ref": path, "source_hash": path}}
    """
    candidates = {}
    hash_map = build_hash_map(hash_manifest)

    # 1. edited_ref 池子（数据集自带的图）
    # 优化：只查找需要的图片，而不是扫描全部 80 万张
    if tgt_pool_dir and Path(tgt_pool_dir).exists():
        found_count = 0
        tgt_pool_path = Path(tgt_pool_dir)

        for rec in records:
            tgt_ref = rec.get("tgt_image_ref")
            if not tgt_ref:
                continue

            # tgt_image_ref 格式: "images/positive-edit/277330.png" 或 "images/multi-turn/xxx.png"
            rel = str(tgt_ref)
            if rel.startswith("images/"):
                rel = rel[len("images/"):]

            # 提取子目录和文件名
            parts = Path(rel).parts
            if len(parts) >= 2:
                subdir = parts[0]  # positive-edit 或 multi-turn
                filename = parts[-1]

                # 直接构造路径，避免递归扫描
                img_path = tgt_pool_path / subdir / filename
                if img_path.exists():
                    candidates.setdefault(rec["uid"], {})["edited_ref"] = str(img_path)
                    found_count += 1

        log.info("池子 edited_ref: 找到 %d 张图", found_count)
    else:
        log.warning("tgt_pool_dir 不存在: %s", tgt_pool_dir)

    # 2. source_hash 池子（之前生成过的图）
    if gen_pool_root and Path(gen_pool_root).exists():
        found_count = 0
        for rec in records:
            src_filename = Path(rec["src_path"]).name
            # 使用原始指令（instructions[0]）来匹配池子里的图
            img_path = find_in_gen_pool(
                rec["uid"],
                src_filename,
                rec.get("original_instruction", ""),
                gen_pool_root,
                hash_map
            )
            if img_path:
                candidates.setdefault(rec["uid"], {})["source_hash"] = img_path
                found_count += 1
        log.info("池子 source_hash: 找到 %d 张图", found_count)
    else:
        log.warning("gen_pool_root 不存在: %s", gen_pool_root)

    return candidates


def load_existing_results(selected_file):
    """加载已生成的结果。"""
    if not Path(selected_file).exists():
        return {}

    results = {}
    for line in open(selected_file, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            results[r["uid"]] = r

    log.info("已有 %d 条生成结果", len(results))
    return results


def try_pool_image(uid, pool_path, slot, selected_file):
    """尝试使用池子里的图片（不判定，只检查文件是否存在）。"""
    if not pool_path:
        return False

    img_path = Path(pool_path)
    if not img_path.exists():
        log.warning("池子图片不存在: %s", pool_path)
        return False

    # 图片存在，直接接受（无判定）
    entry = {
        "uid": uid,
        "pool_path": str(pool_path),
        "accepted_from": slot,
    }
    append_jsonl(selected_file, entry)
    log.info("✓ 接受池子图片 [%s]: %s", slot, pool_path)
    return True


def try_existing_gen(uid, gen_pool_dir, max_gen, selected_file):
    """检查是否已有生成的图片（gen1/gen2/gen3）。"""
    uid_dir = Path(gen_pool_dir) / uid
    if not uid_dir.exists():
        return False

    # 按 gen1, gen2, gen3 顺序检查
    for i in range(1, max_gen + 1):
        gen_path = uid_dir / f"gen{i}.png"
        if gen_path.exists():
            entry = {
                "uid": uid,
                "pool_path": str(gen_path),
                "accepted_from": f"gen{i}",
            }
            append_jsonl(selected_file, entry)
            log.info("✓ 接受已有生成图 [gen%d]: %s", i, gen_path)
            return True

    return False


def generate_images(records, candidates, output_dir, selected_file, gen_pool_dir,
                   max_images, max_gen, base_url, api_key, model, size, timeout, max_retries):
    """按阶梯查找/生成图片，直到达到 max_images 张。

    阶梯顺序：
      1. edited_ref    数据集自带的图
      2. source_hash   之前生成过的图
      3. gen1..genN    已经生成的图（检查盘上是否存在）
      4. 新生成        调用 API 生成新图
    """

    # 确保输出目录存在
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    Path(gen_pool_dir).mkdir(parents=True, exist_ok=True)

    # 加载已有结果
    existing = load_existing_results(selected_file)
    log.info("当前已有 %d 张图片", len(existing))

    if len(existing) >= max_images:
        log.info("已达到目标数量 %d 张，无需继续生成", max_images)
        return

    # 过滤掉已选中的记录
    todo = [r for r in records if r["uid"] not in existing]
    log.info("待处理 %d 条记录", len(todo))

    # 打乱顺序以获得不同来源的多样性
    random.shuffle(todo)

    # 逐条处理
    success_count = len(existing)
    for idx, rec in enumerate(todo, 1):
        if success_count >= max_images:
            log.info("已达到目标数量 %d 张，停止", max_images)
            break

        uid = rec["uid"]
        log.info("[%d/%d] 处理 %s (来源: %s)",
                 idx, len(todo), uid, rec.get("source_subset", "unknown"))

        # 阶梯 1: 尝试 edited_ref 池子
        pool_cands = candidates.get(uid, {})
        if "edited_ref" in pool_cands:
            if try_pool_image(uid, pool_cands["edited_ref"], "edited_ref", selected_file):
                success_count += 1
                log.info("进度: %d / %d 张", success_count, max_images)
                continue

        # 阶梯 2: 尝试 source_hash 池子
        if "source_hash" in pool_cands:
            if try_pool_image(uid, pool_cands["source_hash"], "source_hash", selected_file):
                success_count += 1
                log.info("进度: %d / %d 张", success_count, max_images)
                continue

        # 阶梯 3: 检查是否已有生成的图（gen1/gen2/gen3）
        if try_existing_gen(uid, gen_pool_dir, max_gen, selected_file):
            success_count += 1
            log.info("进度: %d / %d 张", success_count, max_images)
            continue

        # 阶梯 4: 调用 API 生成新图
        log.info("池子和现有图都没有，开始生成新图...")
        gen_idx = 1
        uid_dir = Path(gen_pool_dir) / uid
        uid_dir.mkdir(parents=True, exist_ok=True)
        out_path = uid_dir / f"gen{gen_idx}.png"

        # 找下一个可用的编号（防止覆盖）
        while out_path.exists():
            gen_idx += 1
            out_path = uid_dir / f"gen{gen_idx}.png"

        # 调用生成
        result = generate_one(
            rec=rec,
            out_path=str(out_path),
            base_url=base_url,
            api_key=api_key,
            model=model,
            size=size,
            timeout=timeout,
            max_retries=max_retries,
        )

        if result.get("status") == "success":
            log.info("✓ 生成成功: %s", out_path)

            # 记录到 selected_images.jsonl
            entry = {
                "uid": uid,
                "pool_path": str(out_path),
                "accepted_from": f"gen{gen_idx}",
            }
            append_jsonl(selected_file, entry)

            success_count += 1
            log.info("进度: %d / %d 张", success_count, max_images)
        else:
            log.warning("✗ 生成失败 %s: %s", uid, result.get("error", "unknown"))

    log.info("完成！总共收集 %d 张图片", success_count)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)

    # 输入
    parser.add_argument("--input_file", required=True, help="输入 jsonl 文件（06 的产物）")
    parser.add_argument("--input_image_dir", required=True, help="源图目录")
    parser.add_argument("--image_key", default="real_image_ref", help="记录里存图片文件名的字段")
    parser.add_argument("--instruction_key", default="fix_info.instruction",
                       help="生成指令的字段路径")

    # 池子配置（复用现有图片）
    parser.add_argument("--tgt_pool_dir", help="edited_ref 池子目录（nano-banana 生成的图）")
    parser.add_argument("--gen_pool_root", help="source_hash 池子根目录（之前生成过的图）")
    parser.add_argument("--hash_manifest", help="源图 hash manifest 文件")

    # 输出
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument("--gen_pool_dir", required=True, help="生成图片池目录")

    # 采样
    parser.add_argument("--sample_mode", default="top50",
                       choices=["top50", "random", "all"],
                       help="采样模式")
    parser.add_argument("--max_images", type=int, default=10, help="最多收集多少张图片")
    parser.add_argument("--max_gen", type=int, default=3, help="每条记录最多生成几次")
    parser.add_argument("--seed", type=int, default=42, help="随机种子")

    # API 配置
    parser.add_argument("--base_url", default=DEFAULT_BASE_URL)
    parser.add_argument("--api_key", default=DEFAULT_API_KEY)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--size", default="1024x1024")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--max_retries", type=int, default=3)

    args = parser.parse_args()

    # 设置随机种子
    random.seed(args.seed)

    # 输出文件
    selected_file = Path(args.output_dir) / "selected_images.jsonl"

    # 检查输入文件
    if not Path(args.input_file).exists():
        log.error("输入文件不存在: %s", args.input_file)
        return 1

    if not Path(args.input_image_dir).exists():
        log.error("源图目录不存在: %s", args.input_image_dir)
        return 1

    # 加载记录
    records = load_records(
        args.input_file,
        args.image_key,
        args.input_image_dir,
        args.instruction_key,
        args.sample_mode,
        args.max_images,
    )

    if not records:
        log.error("没有有效记录")
        return 1

    # 查找池子里的候选图片
    candidates = find_pool_candidates(
        records,
        args.tgt_pool_dir,
        args.gen_pool_root,
        args.hash_manifest,
    )

    # 按阶梯查找/生成图片
    generate_images(
        records=records,
        candidates=candidates,
        output_dir=args.output_dir,
        selected_file=str(selected_file),
        gen_pool_dir=args.gen_pool_dir,
        max_images=args.max_images,
        max_gen=args.max_gen,
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
        size=args.size,
        timeout=args.timeout,
        max_retries=args.max_retries,
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
