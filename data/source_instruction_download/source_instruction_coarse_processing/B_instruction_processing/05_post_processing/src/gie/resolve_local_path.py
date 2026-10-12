# encoding=utf-8
"""把 gpt-image-edit-1.5m 记录里的 src_image_ref 解析成本地图片路径。

pico 那套用 Flickr URL → Open Images CSV → ImageID 中转。这里不需要：
src_image_ref 是 tar 里的相对路径（如 "others/input/00256227.png"），
盘上文件名就是 basename + .jpg（如 "00256227.jpg"），直接拼。

输出：原记录保留，多一个 real_image_ref 字段（值是 "<id>.jpg"）。
盘上不存在的图跳过并计数。

    python3 -m src.gie.resolve_local_path \\
        --input_file   .../gpt-image-edit-1.5m/ultraedit/hc_labeled.jsonl \\
        --input_image_dir  .../gpt_image_1_5m_download/outputs/source_images/ultraedit \\
        --output_file  outputs/00_resolve_local_path/gpt-image-edit-1.5m/ultraedit/hc_labeled.jsonl
"""

import argparse
import json
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)


def main():
    ap = argparse.ArgumentParser(description="gpt-image-edit-1.5m src_image_ref → 本地路径")
    ap.add_argument("--input_file", required=True, help="hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录，文件名为 <id>.jpg（src_image_ref 的 basename）")
    ap.add_argument("--output_file", required=True)
    args = ap.parse_args()

    records = [json.loads(l) for l in open(args.input_file, encoding="utf-8") if l.strip()]
    log.info("读入 %d 条", len(records))

    images_dir = Path(args.input_image_dir)
    out_path = Path(args.output_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    n = skip_hc = skip_missing = 0
    with open(out_path, "w", encoding="utf-8") as fout:
        for r in records:
            if not (r.get("label") or {}).get("is_human_centric"):
                skip_hc += 1
                continue

            src = r.get("src_image_ref") or ""
            image_id = Path(src).stem          # "others/input/00256227.png" → "00256227"
            path = images_dir / f"{image_id}.jpg"

            if not path.exists():
                skip_missing += 1
                continue

            r["real_image_ref"] = f"{image_id}.jpg"
            fout.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1

    log.info("→ %s  写出 %d 条  跳过(非人物 %d, 图缺失 %d)",
             out_path, n, skip_hc, skip_missing)


if __name__ == "__main__":
    main()
