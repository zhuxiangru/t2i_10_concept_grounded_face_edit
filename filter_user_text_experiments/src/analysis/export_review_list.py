# encoding=utf-8
"""Export image download manifests + UID lists for review.

Two outputs per scored file:
  *.review_focus.txt   — UID list (score >= threshold), one per line
  *.image_manifest.tsv — uid \t source_dataset \t src_image_ref \t tgt_image_ref
                          (only for the focus UIDs)

Pico-Banana refs are absolute URLs (downloadable directly).
GPT-Image-Edit refs are relative paths in the original webdataset tarballs;
the manifest just records them — actual download requires the upstream
.tar.gz files.

Usage:
    python -m src.analysis.export_review_list \
        data/v2/scored_all.jsonl \
        --threshold 3 \
        --out_prefix data/v2/review_focus
"""

import argparse
import json
import os
from pathlib import Path

# Pico-Banana CDN base
PICO_CDN = "https://ml-site.cdn-apple.com/datasets/pico-banana-300k/nb"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--threshold", type=int, default=3)
    ap.add_argument("--out_prefix", default=None)
    ap.add_argument("--unified",
                    default="data/input/unified_instructions.jsonl",
                    help="needed to recover src/tgt image paths")
    args = ap.parse_args()

    out_prefix = args.out_prefix or args.input.replace(".jsonl", "")
    Path(os.path.dirname(out_prefix)).mkdir(parents=True, exist_ok=True)

    # 1. Collect focus UIDs
    focus = set()
    n_total = 0
    n_focus = 0
    with open(args.input) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            n_total += 1
            rec = json.loads(line)
            s = rec.get("llm_score") or {}
            if "_error" in s:
                continue
            sc = s.get("overall_score")
            if sc is not None and sc >= args.threshold:
                focus.add(rec["uid"])
                n_focus += 1

    print(f"[INFO] {n_total} scored, {n_focus} with score>={args.threshold}")

    # 2. Lookup src/tgt from unified file
    img_records = []
    with open(args.unified) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec["uid"] not in focus:
                continue
            src = rec.get("src_image_ref")
            tgt = rec.get("tgt_image_ref")
            ds = rec.get("source_dataset")

            # Resolve absolute URLs for pico-banana
            if ds == "pico-banana-400k":
                if tgt and not tgt.startswith("http"):
                    if rec.get("source_subset") == "pico/multi-turn":
                        tgt_abs = None  # multi-turn turn images are nested under sequence id
                    else:
                        tgt_abs = f"{PICO_CDN}/{tgt}"
                    tgt = tgt_abs
                # src is already absolute (Flickr URL)

            img_records.append({
                "uid": rec["uid"],
                "subset": rec.get("source_subset"),
                "dataset": ds,
                "src": src,
                "tgt": tgt,
                "is_multi_turn": rec.get("is_multi_turn", False),
            })

    # 3. Write outputs
    uid_path = f"{out_prefix}_uids.txt"
    with open(uid_path, "w") as f:
        for r in img_records:
            f.write(r["uid"] + "\n")

    manifest_path = f"{out_prefix}_image_manifest.tsv"
    with open(manifest_path, "w") as f:
        f.write("uid\tdataset\tsubset\tis_mt\tsrc_image\ttgt_image\n")
        for r in img_records:
            f.write(f"{r['uid']}\t{r['dataset']}\t{r['subset']}\t{r['is_multi_turn']}\t{r['src'] or ''}\t{r['tgt'] or ''}\n")

    # 4. Pico download list (only directly fetchable URLs)
    pico_urls = []
    for r in img_records:
        if r["dataset"] == "pico-banana-400k":
            if r["src"] and r["src"].startswith("http"):
                pico_urls.append((r["uid"] + "_src", r["src"]))
            if r["tgt"] and r["tgt"].startswith("http"):
                pico_urls.append((r["uid"] + "_tgt", r["tgt"]))

    pico_path = f"{out_prefix}_pico_download.tsv"
    with open(pico_path, "w") as f:
        f.write("filename\turl\n")
        for name, url in pico_urls:
            f.write(f"{name}.jpg\t{url}\n")

    # GIE manifest (just paths inside webdataset, can't download directly)
    gie_paths = [r for r in img_records if r["dataset"] == "gpt-image-edit-1.5m"]

    print(f"\n[OK]")
    print(f"  UID list:           {uid_path}  ({len(img_records)} uids)")
    print(f"  Image manifest:     {manifest_path}")
    print(f"  Pico download URLs: {pico_path}  ({len(pico_urls)} URLs)")
    print(f"  GIE entries:        {len(gie_paths)}  (paths inside upstream webdataset tarballs)")

    print(f"\nQuick download (Pico only):")
    print(f"  mkdir -p data/images_review && cd data/images_review")
    print(f"  awk -F'\\t' 'NR>1 {{print $2 \" -O \" $1}}' ../../{pico_path} | xargs -L 1 wget -q")


if __name__ == "__main__":
    main()
