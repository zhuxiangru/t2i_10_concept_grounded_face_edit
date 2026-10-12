#!/usr/bin/env python3
# encoding=utf-8
"""从 hc_labeled.jsonl 生成 tar 下载所需的 TSV 清单。

为什么需要
----------
下载器 download_hf_tar_window.py 靠 TSV（`uid \\t ref_in_tar`）决定 tar 里哪些
成员要抽出来。旧的 04_need_ids/*.tsv 是上一轮筛选的产物，已不存在，且口径与当前
hc_labeled 不一致。

omniedit 三个子集共用同一批 175 个分卷，所以**合并成一份 TSV**，一趟扫完即可 ——
分子集各跑一次会重复拉 3.5 TB × 3。

ref 的构造
----------
tar 里的成员名是 `<数据集>/<src_image_ref>`，例如：
    hc_labeled: addition/input/task_obj_add_100034.png
    tar member: omniedit/addition/input/task_obj_add_100034.png
实测与旧 manifest 的真实 ref 对得上（omniedit 97%、ultraedit 91.5%，差额是旧清单
要、当前筛选不要的图）。

只列 input 侧。output（GPT-Image-1 重渲的编辑图）以后要下时另加 --with-output。

用法
----
    python3 scripts/make_need_tsv.py --out_dir data/need_ids
"""

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path

HC_BASE = ("/home/featurize/work/t2i_10_concept_grounded_face_edit/data/"
           "source_instruction_download/source_instruction_coarse_processing/"
           "B_instruction_processing/04_filter_instruction_llm/outputs/"
           "gpt-image-edit-1.5m")

# 落盘目录（= tar 里的顶层前缀） -> 该目录下要合并哪些 hc_labeled
GROUPS = {
    "omniedit": ["omniedit/complex", "omniedit/original", "omniedit/rewrite"],
    "ultraedit": ["ultraedit"],
}


def main():
    ap = argparse.ArgumentParser(description="生成 tar 下载用的 need TSV")
    ap.add_argument("--hc_base", default=HC_BASE)
    ap.add_argument("--out_dir", default="data/need_ids")
    ap.add_argument("--with_output", action="store_true",
                    help="同时列 output 侧（tgt_image_ref）—— 一趟同时抓编辑图")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for top, rels in GROUPS.items():
        ref_to_uids = defaultdict(list)
        n_rec = n_hc = 0
        for rel in rels:
            p = Path(args.hc_base) / rel / "hc_labeled.jsonl"
            if not p.exists():
                print(f"  !! 缺输入: {p}")
                continue
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    r = json.loads(line)
                    n_rec += 1
                    if not (r.get("label") or {}).get("is_human_centric"):
                        continue
                    n_hc += 1
                    uid = r.get("uid")
                    src = r.get("src_image_ref")
                    if uid and src:
                        ref_to_uids[f"{top}/{src}"].append(uid)
                    if args.with_output:
                        tgt = (r.get("tgt_image_ref") or [None])[0]
                        if uid and tgt:
                            ref_to_uids[f"{top}/{tgt}"].append(uid)

        tsv = out_dir / f"{top}.tsv"
        n_lines = 0
        with open(tsv, "w", encoding="utf-8") as f:
            for ref in sorted(ref_to_uids):
                for uid in ref_to_uids[ref]:
                    f.write(f"{uid}\t{ref}\n")
                    n_lines += 1
        print(f"{top:12} 记录 {n_rec:>8,}  hc_true {n_hc:>8,}  "
              f"唯一 ref {len(ref_to_uids):>8,}  TSV {n_lines:>8,} 行  -> {tsv}")


if __name__ == "__main__":
    main()
