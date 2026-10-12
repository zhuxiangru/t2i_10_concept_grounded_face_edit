# encoding=utf-8
"""把记录里的 Flickr URL 解析成本地图片路径。

哪个字段存 URL 由 `--image_key` 指定（默认 `src_image_ref`），盘上文件名是
`<ImageID>.jpg`，两者对不上，靠 Open Images 官方 CSV 中转：
OriginalURL → ImageID → <input_image_dir>/<ImageID>.jpg

输出到 `--output_file`：原记录原样保留，多一个 real_image_ref 字段。
盘上没有的图（下载失败过）跳过。

    python3 -m src.pico.resolve_local_path \\
        --input_file          .../pico/sft/hc_labeled.jsonl \\
        --image_key           src_image_ref \\
        --url_to_imageid_csv  .../data/train-images-boxable-with-rotation.csv \\
        --input_image_dir     .../pico_download/outputs/source_images \\
        --output_file         outputs/00_resolve_local_path/pico-banana-400k/pico/sft/hc_labeled.jsonl
"""

import argparse
import csv
import json
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)


def main():
    ap = argparse.ArgumentParser(description="记录里的图片 URL → 本地图片路径")
    ap.add_argument("--input_file", required=True, help="带 src_image_ref 的 jsonl")
    ap.add_argument("--url_to_imageid_csv", required=True,
                    help="train-images-boxable-with-rotation.csv (Open Images)")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录，文件名为 <ImageID>.jpg")
    ap.add_argument("--image_key", default="src_image_ref", help="哪个字段是自然摄影图")
    ap.add_argument("--output_file", required=True)
    args = ap.parse_args()

    records = [json.loads(l) for l in open(args.input_file, encoding="utf-8") if l.strip()]
    urls = {r[args.image_key] for r in records if (r.get(args.image_key) or "").startswith("http")}
    log.info("读入 %d 条 → 唯一 URL %d 个", len(records), len(urls))

    # CSV 609MB，扫一遍约 30 秒。只留用得上的 URL。
    log.info("扫 CSV 建 URL → ImageID 映射 ...")
    with open(args.url_to_imageid_csv, newline="", encoding="utf-8") as f:
        url_to_id = {row["OriginalURL"]: row["ImageID"]
                     for row in csv.DictReader(f) if row["OriginalURL"] in urls}
    log.info("映射到 ImageID %d 个", len(url_to_id))

    images_dir = Path(args.input_image_dir)
    out_path = Path(args.output_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    n = 0
    with open(out_path, "w", encoding="utf-8") as fout:
        for r in records:
            # 只看与人相关的case
            if r["label"]["is_human_centric"] is False:
                continue
                
            image_url = r[args.image_key]
            image_id = url_to_id[image_url]
            if not image_id:
                raise Exception("imageid not exist:", image_id)

            path = images_dir / (image_id + ".jpg")
            # print (path)
            # exit(0)
            if not path.exists():
                raise Exception("path not exist:", path)

            r["real_image_ref"] = str(image_id + ".jpg")
            fout.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1

    log.info("→ %s  写出 %d 条 / 读入 %d 条", out_path, n, len(records))


if __name__ == "__main__":
    main()
