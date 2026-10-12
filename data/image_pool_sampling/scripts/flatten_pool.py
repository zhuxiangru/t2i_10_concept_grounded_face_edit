#!/usr/bin/env python3
# encoding=utf-8
"""
将 generated_image_pool/pico-banana-400k/<subset>/<op>/ 层拍平，去掉 <op> 层。

旧结构：
  <subset>/<op>/all.jsonl
  <subset>/<op>/judge.jsonl
  <subset>/<op>/attempts/generator/gpt-image-2/failed_final.jsonl
  <subset>/<op>/attempts/generator/gpt-image-2/round0/{errors,manifest}.jsonl
  <subset>/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png
  <subset>/<op>/attempts/judger/<model>/round0/judge.jsonl

新结构（op 层去掉；png 另外单独 mv 进了 uid 子目录，见下）：
  <subset>/all.jsonl                                              (合并)
  <subset>/judge.jsonl                                           (合并)
  <subset>/attempts/generator/gpt-image-2/failed_final.jsonl     (合并)
  <subset>/attempts/generator/gpt-image-2/round0/errors.jsonl    (合并)
  <subset>/attempts/generator/gpt-image-2/round0/manifest.jsonl  (合并)
  <subset>/attempts/generator/gpt-image-2/round0/png/<uid>/gen1.png  (移动 + uid 子目录)
  <subset>/attempts/judger/<model>/round0/judge.jsonl            (合并)

注意：本脚本只负责去掉 op 层（把 png 从 <op>/png/<uid>.png 移到 <subset>/png/<uid>.png）。
uid 子目录结构（<uid>/gen1.png）是事后单独迁移的，本脚本不处理。

reuse_existing_targets.py 的 build_hash_index 已更新为扫 <uid>/ 子目录取
排序最小的 gen*.png，和这个结构对齐。
"""
import argparse
import json
import os
import shutil
from pathlib import Path

SUBSETS = ("sft", "preference", "multi-turn")
GENERATOR = "gpt-image-2"


def iter_jsonl(path):
    if not path.exists():
        return
    for line in path.open(encoding="utf-8"):
        line = line.strip()
        if line:
            yield json.loads(line)


def append_jsonl(dst, records):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def migrate_subset(subset_dir: Path, dry_run: bool):
    ops = [d for d in subset_dir.iterdir() if d.is_dir()
           and d.name not in ("attempts",)]

    if not ops:
        print(f"  {subset_dir.name}: 没有 op 子目录，跳过")
        return

    print(f"  {subset_dir.name}: {len(ops)} 个 op → 开始合并")

    dst_all       = subset_dir / "all.jsonl"
    dst_judge     = subset_dir / "judge.jsonl"
    dst_failed    = subset_dir / "attempts" / "generator" / GENERATOR / "failed_final.jsonl"
    dst_errors    = subset_dir / "attempts" / "generator" / GENERATOR / "round0" / "errors.jsonl"
    dst_manifest  = subset_dir / "attempts" / "generator" / GENERATOR / "round0" / "manifest.jsonl"
    dst_png_dir   = subset_dir / "attempts" / "generator" / GENERATOR / "round0" / "png"

    if not dry_run:
        dst_png_dir.mkdir(parents=True, exist_ok=True)

    n_png = 0
    judger_records = {}   # model -> [records]

    for op_dir in sorted(ops):
        op = op_dir.name

        # --- all.jsonl ---
        src = op_dir / "all.jsonl"
        records = list(iter_jsonl(src))
        # 确保每条记录带 _operation_type（以备下游按 op 过滤）
        for r in records:
            r.setdefault("_operation_type", op)
        if records and not dry_run:
            append_jsonl(dst_all, records)
        print(f"    {op}/all.jsonl: {len(records)} 条")

        # --- judge.jsonl (op 级别) ---
        src = op_dir / "judge.jsonl"
        records = list(iter_jsonl(src))
        if records and not dry_run:
            append_jsonl(dst_judge, records)

        # --- attempts/generator/gpt-image-2/failed_final.jsonl ---
        src = op_dir / "attempts" / "generator" / GENERATOR / "failed_final.jsonl"
        records = list(iter_jsonl(src))
        if records and not dry_run:
            append_jsonl(dst_failed, records)

        # --- attempts/generator/gpt-image-2/round0/errors.jsonl ---
        src = op_dir / "attempts" / "generator" / GENERATOR / "round0" / "errors.jsonl"
        records = list(iter_jsonl(src))
        if records and not dry_run:
            append_jsonl(dst_errors, records)

        # --- attempts/generator/gpt-image-2/round0/manifest.jsonl ---
        src = op_dir / "attempts" / "generator" / GENERATOR / "round0" / "manifest.jsonl"
        records = list(iter_jsonl(src))
        if records and not dry_run:
            append_jsonl(dst_manifest, records)

        # --- png 文件 ---
        src_png_dir = op_dir / "attempts" / "generator" / GENERATOR / "round0" / "png"
        if src_png_dir.is_dir():
            pngs = list(src_png_dir.glob("*.png"))
            n_png += len(pngs)
            if not dry_run:
                for p in pngs:
                    shutil.move(str(p), dst_png_dir / p.name)

        # --- attempts/judger/<model>/round0/judge.jsonl ---
        judger_base = op_dir / "attempts" / "judger"
        if judger_base.is_dir():
            for model_dir in judger_base.iterdir():
                if not model_dir.is_dir():
                    continue
                for round_dir in model_dir.iterdir():
                    if not round_dir.is_dir():
                        continue
                    src = round_dir / "judge.jsonl"
                    records = list(iter_jsonl(src))
                    key = (model_dir.name, round_dir.name)
                    judger_records.setdefault(key, []).extend(records)

    # 写合并后的 judger jsonl
    if not dry_run:
        for (model, rnd), records in judger_records.items():
            dst = subset_dir / "attempts" / "judger" / model / rnd / "judge.jsonl"
            append_jsonl(dst, records)

    print(f"    → png 共 {n_png} 张移动完毕")

    # --- 删除 op 目录 ---
    if not dry_run:
        for op_dir in ops:
            remaining = list(op_dir.rglob("*"))
            non_empty = [f for f in remaining if f.is_file()]
            if non_empty:
                print(f"    警告：{op_dir.name} 还有 {len(non_empty)} 个文件未迁移，跳过删除")
                for f in non_empty[:5]:
                    print(f"      {f}")
            else:
                shutil.rmtree(op_dir)
                print(f"    删除 {op_dir.name}/")


def main():
    ap = argparse.ArgumentParser(description="拍平 generated_image_pool 的 op 层")
    ap.add_argument("pool_root",
                    help="data/generated_image_pool/pico-banana-400k 的路径")
    ap.add_argument("--dry-run", action="store_true",
                    help="只打印计划，不实际移动文件")
    args = ap.parse_args()

    pool_root = Path(args.pool_root)
    if not pool_root.is_dir():
        print(f"路径不存在：{pool_root}")
        return 1

    print(f"pool_root: {pool_root}")
    print(f"dry_run: {args.dry_run}")
    print()

    for subset in SUBSETS:
        subset_dir = pool_root / subset
        if not subset_dir.is_dir():
            print(f"  {subset}: 目录不存在，跳过")
            continue
        migrate_subset(subset_dir, dry_run=args.dry_run)
        print()

    print("完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
