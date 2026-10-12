#!/usr/bin/env python3
# encoding=utf-8
"""把 CelebAMask-HQ 的 parquet 分片解包成磁盘上的图片文件。

下载本身用 `hf download`（见 download_celebamaskhq.sh），这里只做 CLI 干不了的解包：
parquet 里图片是内嵌的，而 06_target_image_generation 需要磁盘上的图片文件。

实测的列结构（HTTP range 只读 footer 验证）：
    image : struct<bytes, path>  ->  1024×1024 RGB JPEG  (~157KB/张)
    label : struct<bytes, path>  ->  512×512 单通道 PNG   (~5KB/张)

输出：
    outputs/images/<idx>.jpg     idx = 分片号 × 5000 + 行号
    outputs/masks/<idx>.png

用法：
    python3 extract_parquet.py --out-dir ../outputs --shards 0
"""

import argparse
import io
import os
import sys

N_SHARDS = 6
SHARD_ROWS = 5000  # 实测：每片 5,000 行，共 30,000 条
HERE = os.path.dirname(os.path.abspath(__file__))


def build_parser():
    p = argparse.ArgumentParser(description="解包 CelebAMask-HQ parquet 分片")
    p.add_argument(
        "--out-dir",
        default=os.path.join(HERE, "..", "outputs"),
        help="输出目录（parquet 在 <out-dir>/data/ 下）",
    )
    p.add_argument(
        "--shards",
        nargs="+",
        type=int,
        default=list(range(N_SHARDS)),
        choices=list(range(N_SHARDS)),
        help="要解包的分片编号 0-5",
    )
    return p


def main():
    args = build_parser().parse_args()

    try:
        import pyarrow.parquet as pq
        from PIL import Image
    except ImportError:
        sys.exit("缺少依赖，先执行:  pip install pyarrow pillow")

    out_dir = os.path.abspath(args.out_dir)
    img_dir = os.path.join(out_dir, "images")
    mask_dir = os.path.join(out_dir, "masks")
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(mask_dir, exist_ok=True)

    def cell_bytes(cell):
        # 列类型是 struct<bytes: binary, path: string>
        return cell.get("bytes") if isinstance(cell, dict) else cell

    n_written = 0
    n_skipped = 0

    for shard in args.shards:
        path = os.path.join(
            out_dir, "data", "train-{0:05d}-of-{1:05d}.parquet".format(shard, N_SHARDS)
        )
        if not os.path.exists(path):
            print("  跳过（没下载）: {0}".format(path))
            continue

        pf = pq.ParquetFile(path)
        print("  分片 {0}: {1} 行 / {2} row groups".format(
            shard, pf.metadata.num_rows, pf.metadata.num_row_groups))

        offset = shard * SHARD_ROWS
        has_label = "label" in pf.schema_arrow.names
        columns = ["image", "label"] if has_label else ["image"]
        row_index = 0

        # 按 row group 流式处理 —— 整表 to_pylist() 会把 5,000 张 × 157KB
        # ≈ 800MB 全读进内存
        for rg in range(pf.metadata.num_row_groups):
            table = pf.read_row_group(rg, columns=columns)
            images = table.column("image").to_pylist()
            labels = table.column("label").to_pylist() if has_label else None

            for i in range(table.num_rows):
                idx = offset + row_index
                row_index += 1
                img_path = os.path.join(img_dir, "{0:05d}.jpg".format(idx))
                mask_path = os.path.join(mask_dir, "{0:05d}.png".format(idx))

                if os.path.exists(img_path):
                    n_skipped += 1
                    continue

                Image.open(io.BytesIO(cell_bytes(images[i]))).save(img_path, quality=95)

                if labels:
                    data = cell_bytes(labels[i])
                    if data:
                        Image.open(io.BytesIO(data)).save(mask_path)

                n_written += 1
                if n_written % 500 == 0:
                    print("    已写 {0} 张".format(n_written))

    print("解包完成：新写 {0} 张，跳过已存在 {1} 张".format(n_written, n_skipped))
    print("  图片 -> {0}".format(img_dir))
    print("  mask -> {0}".format(mask_dir))


if __name__ == "__main__":
    main()
