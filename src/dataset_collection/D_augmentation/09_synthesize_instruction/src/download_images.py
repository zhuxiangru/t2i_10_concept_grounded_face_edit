# encoding=utf-8
"""下载/复制抽样源图，支持断点续传。

从 sampled_uids.jsonl 读取记录，处理 src_image_ref 指向的图片：
  - 如果是 URL (http/https)，下载
  - 如果是本地路径，从 source_images_base 复制

支持断点续传：
  - 扫描 output_dir，跳过已处理的 uid
  - 失败的记录写入 failed.jsonl，可单独重试

Usage:
    python3 -m src.download_images \\
        --input ../outputs/ffhq/sampled_uids.jsonl \\
        --output-dir ../outputs/ffhq/images/ \\
        --source-base /path/to/source_image_download/

    # 批量处理三个数据集
    for ds in ffhq sfhq celebamask-hq; do
        python3 -m src.download_images \\
            --input ../outputs/$ds/sampled_uids.jsonl \\
            --output-dir ../outputs/$ds/images/ \\
            --source-base /path/to/source_image_download/
    done
"""

import argparse
import json
import logging
import sys
import time
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from PIL import Image
from io import BytesIO

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# 数据集到下载目录的映射
DATASET_SUBDIRS = {
    "ffhq": "ffhq_download/outputs",
    "sfhq": "sfhq_t2i_download/outputs",
    "celebamask-hq": "celebamaskhq_download/outputs",
}


def download_one(uid, src_ref, output_path, source_base=None, dataset_subdir=None, timeout=30):
    """下载或复制单张图片.

    Args:
        uid: 唯一标识
        src_ref: URL 或本地相对路径
        output_path: 输出路径
        source_base: 本地源图根目录
        dataset_subdir: 数据集子目录（如 "ffhq_download/outputs"）
        timeout: 下载超时

    Returns:
        (uid, status, error_msg)
        status: "ok" | "http_error" | "image_error" | "io_error" | "not_found"
    """
    try:
        # 判断是 URL 还是本地路径
        if src_ref.startswith("http://") or src_ref.startswith("https://"):
            # 从 URL 下载
            resp = requests.get(src_ref, timeout=timeout, stream=True)
            resp.raise_for_status()

            img = Image.open(BytesIO(resp.content))
            img.verify()
            img = Image.open(BytesIO(resp.content))
            img.save(output_path)

        else:
            # 从本地复制
            if not source_base:
                return uid, "io_error", "Local src_ref but no source_base provided"

            # 拼接完整路径：source_base / dataset_subdir / src_ref
            if dataset_subdir:
                source_path = Path(source_base) / dataset_subdir / src_ref
            else:
                source_path = Path(source_base) / src_ref

            if not source_path.exists():
                return uid, "not_found", f"Source file not found: {source_path}"

            # 验证是有效图片
            img = Image.open(source_path)
            img.verify()

            # 复制
            shutil.copy2(source_path, output_path)

        return uid, "ok", None

    except requests.exceptions.RequestException as e:
        return uid, "http_error", str(e)
    except FileNotFoundError as e:
        return uid, "not_found", str(e)
    except Exception as e:
        return uid, "image_error", str(e)


def get_existing_uids(output_dir):
    """扫描 output_dir，返回已下载的 uid 集合."""
    output_dir = Path(output_dir)
    if not output_dir.exists():
        return set()

    existing = set()
    for img_path in output_dir.glob("*"):
        if img_path.suffix.lower() in [".jpg", ".jpeg", ".png"]:
            # uid 是文件名（不含扩展名）
            existing.add(img_path.stem)

    return existing


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    # 自动推断 source_base 路径
    # 从 __file__ 算 parents:
    #   [0] = .../09_synthesize_instruction/src          (script dir)
    #   [1] = .../09_synthesize_instruction
    #   [2] = .../D_augmentation
    #   [3] = .../dataset_collection
    #   [4] = .../t2i_10_concept_grounded_face_edit/src  (NOT repo root)
    #   [5] = .../t2i_10_concept_grounded_face_edit      ← repo root
    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parents[5]
    default_source_base = repo_root / "data/source_image_download"

    ap.add_argument(
        "--input",
        required=True,
        help="sampled_uids.jsonl 路径"
    )
    ap.add_argument(
        "--output-dir",
        required=True,
        help="图片输出目录"
    )
    ap.add_argument(
        "--dataset",
        required=True,
        choices=["ffhq", "sfhq", "celebamask-hq"],
        help="数据集名称（用于推断子目录）"
    )
    ap.add_argument(
        "--source-base",
        default=str(default_source_base),
        help="本地源图根目录（用于复制本地路径的图片）"
    )
    ap.add_argument(
        "--concurrency",
        type=int,
        default=8,
        help="并发下载数"
    )
    ap.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="单张图片下载超时（秒）"
    )

    args = ap.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    source_base = Path(args.source_base) if args.source_base else None
    dataset_subdir = DATASET_SUBDIRS.get(args.dataset)

    failed_path = output_dir.parent / "download_failed.jsonl"

    log.info(f"输入: {input_path}")
    log.info(f"输出: {output_dir}")
    log.info(f"数据集: {args.dataset}")
    log.info(f"源图根目录: {source_base}")
    log.info(f"数据集子目录: {dataset_subdir}")
    log.info(f"并发: {args.concurrency}")
    log.info("")

    # 1. 加载已下载的 uid
    existing_uids = get_existing_uids(output_dir)
    log.info(f"已下载: {len(existing_uids)} 张")

    # 2. 加载待下载记录
    records = []
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec["uid"] not in existing_uids:
                records.append(rec)

    log.info(f"待下载: {len(records)} 张")

    if len(records) == 0:
        log.info("无需下载")
        return 0

    # 3. 并发下载/复制
    log.info(f"\n开始处理...")
    tasks = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        for rec in records:
            uid = rec["uid"]
            src_ref = rec.get("src_image_ref")
            if not src_ref:
                log.warning(f"记录 {uid} 无 src_image_ref，跳过")
                continue

            # 推断扩展名（默认 .jpg）
            ext = ".jpg"
            if src_ref.lower().endswith(".png"):
                ext = ".png"

            output_path = output_dir / f"{uid}{ext}"
            future = executor.submit(download_one, uid, src_ref, output_path, source_base, dataset_subdir, args.timeout)
            tasks.append((future, rec))

        # 4. 收集结果
        ok_count = 0
        failed_records = []

        for i, (future, rec) in enumerate(tasks, 1):
            uid, status, error_msg = future.result()

            if status == "ok":
                ok_count += 1
            else:
                failed_records.append({
                    "uid": uid,
                    "src_ref": rec.get("src_image_ref"),
                    "status": status,
                    "error": error_msg
                })

            if i % 20 == 0 or i == len(tasks):
                log.info(f"  进度 {i}/{len(tasks)} | 成功 {ok_count} | 失败 {len(failed_records)}")

    # 5. 写失败记录
    if failed_records:
        with open(failed_path, "w", encoding="utf-8") as f:
            for rec in failed_records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        log.warning(f"\n失败 {len(failed_records)} 条 → {failed_path}")

    log.info(f"\n完成: 成功 {ok_count} / 失败 {len(failed_records)}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
