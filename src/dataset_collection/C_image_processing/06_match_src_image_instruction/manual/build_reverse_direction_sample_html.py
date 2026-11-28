#!/usr/bin/env python3
"""Build a reproducible SRC/TGT review page for target-side 06/04 cases."""
import hashlib
import html
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT.parents[3] / "data/source_image_download"
OUT = ROOT / "outputs/manual/reverse_direction_sample"
sys.path.insert(0, str(ROOT.parent))
from image_paths import resolve_image_path

GROUPS = (
    ("omniedit_original", "original", "addition"),
    ("omniedit_original", "original", "swap"),
    ("omniedit_original", "complex", "swap"),
    ("omniedit_original", "rewrite", "addition"),
    ("omniedit_original", "rewrite", "swap"),
    ("imgedit", "add", "add"),
)


def candidates(dataset, subset, task):
    path = ROOT / "outputs/manual/reverse_target_inputs" / dataset / subset / "hc_labeled.jsonl"
    chosen = []
    count = 0
    with path.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            row = json.loads(line)
            if dataset == "omniedit_original" and Path(row["real_image_ref"]).parent.name != task:
                continue
            count += 1
            # Stable, uniform sample without depending on JSONL order.
            score = hashlib.sha256(row["uid"].encode("utf-8")).digest()
            chosen.append((score, row))
            if len(chosen) > 10:
                chosen.sort(key=lambda item: item[0])
                chosen.pop()
    if len(chosen) != 10:
        raise ValueError(f"{dataset}/{subset}/{task}: only {len(chosen)} candidates")
    return count, [row for _, row in sorted(chosen, key=lambda item: item[0])]


def paired_path(dataset, row):
    real = row["real_image_ref"]
    if dataset == "imgedit":
        root = DATA_ROOT / "imgedit_download/outputs"
        source = root / "source_images" / row["src_image_ref"]
        return source, resolve_image_path(root, real)
    root = DATA_ROOT / "omniedit_original_download"
    target = resolve_image_path(root, real)
    source_dir = root / Path(real.replace("target_images/", "source_images/", 1)).parent
    stem = Path(real).stem
    matches = sorted(source_dir.glob(stem + ".*"))
    if len(matches) != 1:
        raise FileNotFoundError(f"Expected one SRC match for {real}: {matches}")
    return matches[0], target


def thumbnail(path, name):
    if not path.is_file():
        raise FileNotFoundError(path)
    target = OUT / "assets" / name
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
        image.thumbnail((880, 880), Image.Resampling.LANCZOS)
        image.save(target, "JPEG", quality=83, optimize=True)
    return "assets/" + name


def render_card(index, group, row):
    dataset = group[0]
    source, target = paired_path(dataset, row)
    key = hashlib.sha256(row["uid"].encode("utf-8")).hexdigest()[:18]
    src_image = thumbnail(source, key + "-src.jpg")
    tgt_image = thumbnail(target, key + "-tgt.jpg")
    instruction = " ".join(row.get("instructions") or [])
    return f"""<article>
      <div class="case-head"><span class="number">{index:02d}</span><code>{html.escape(row['uid'])}</code></div>
      <p class="instruction">{html.escape(instruction)}</p>
      <div class="pair">
        <figure><figcaption>发布版 SRC</figcaption><img src="{src_image}" alt="Published source image" loading="lazy"></figure>
        <figure><figcaption>当前 real_image_ref (TGT)</figcaption><img src="{tgt_image}" alt="Selected real image, published target" loading="lazy"></figure>
      </div>
      <details><summary>图片地址</summary><pre>SRC: {html.escape(str(source))}\nTGT: {html.escape(str(target))}</pre></details>
    </article>"""


def main():
    (OUT / "assets").mkdir(parents=True, exist_ok=True)
    sections = []
    totals = {}
    for dataset, subset, task in GROUPS:
        count, rows = candidates(dataset, subset, task)
        label = f"{dataset} / {subset} / {task}"
        totals[label] = count
        cards = "\n".join(render_card(i, (dataset, subset, task), row) for i, row in enumerate(rows, 1))
        sections.append(f'<section id="group-{len(sections)+1}"><h2>{html.escape(label)} <small>{count:,} 条中抽 10 条</small></h2>{cards}</section>')
        print(f"{label}: {count} candidates, 10 pairs rendered", flush=True)
    nav = "".join(f'<a href="#group-{i}">{html.escape(label)}</a>' for i, label in enumerate(totals, 1))
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>06/04 目标侧指令方向抽查</title>
<style>
:root{{--ink:#20252b;--muted:#626b73;--line:#d9dfe3;--accent:#146e74;--paper:#f8faf9}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 system-ui,sans-serif}}
header{{padding:28px max(20px,calc((100vw - 1280px)/2));background:#fff;border-bottom:1px solid var(--line)}}
h1{{font-size:25px;margin:0 0 8px}}header p{{margin:0;color:var(--muted)}}
nav{{display:flex;flex-wrap:wrap;gap:6px;margin-top:18px}}nav a{{color:var(--accent);padding:5px 8px;border:1px solid var(--line);text-decoration:none;border-radius:4px}}
main{{max-width:1280px;margin:auto;padding:20px}}section{{margin:24px 0 44px}}h2{{font-size:20px;border-bottom:2px solid var(--accent);padding-bottom:8px}}small{{font-size:13px;color:var(--muted);font-weight:400}}
article{{background:#fff;border:1px solid var(--line);border-radius:6px;margin:14px 0;padding:16px}}
.case-head{{display:flex;gap:12px;align-items:center;flex-wrap:wrap}}.number{{color:var(--accent);font-weight:700}}code,pre{{font:12px/1.4 ui-monospace,monospace;overflow-wrap:anywhere}}
.instruction{{font-size:16px;margin:12px 0 16px}}.pair{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}}
figure{{margin:0;min-width:0}}figcaption{{font-weight:600;margin-bottom:7px}}img{{width:100%;height:360px;object-fit:contain;background:#eef1f2;border:1px solid var(--line)}}
details{{margin-top:10px;color:var(--muted)}}pre{{white-space:pre-wrap}}@media(max-width:700px){{.pair{{grid-template-columns:1fr}}img{{height:320px}}}}
</style></head><body><header><h1>06/04 目标侧指令方向抽查</h1>
<p>左图为发布版 SRC，右图为当前选用的 real_image_ref (发布版 TGT)。指令为原始 instructions；每组按 UID 哈希固定抽样 10 条。</p>
<nav>{nav}</nav></header><main>{''.join(sections)}</main></body></html>"""
    (OUT / "index.html").write_text(page, encoding="utf-8")
    print(json.dumps({"html": str(OUT / "index.html"), "groups": totals, "pairs": 60}, ensure_ascii=False))


if __name__ == "__main__":
    main()
