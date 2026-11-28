#!/usr/bin/env python3
"""Compare Hybrid sources with trusted reference files and build a pair review."""

from collections import Counter, defaultdict
import hashlib
import html
import json
import os
from pathlib import Path

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"
PREVIEWS = OUTPUTS / "previews"
THUMBS = PREVIEWS / "hybrid_source_review_thumbs"
GROUPS = ("add_only", "other_only", "both", "unmatched")
SAMPLES_PER_PART = {"add_only": 8, "other_only": 8, "both": 8, "unmatched": 24}


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.digest()


def physical_path(ref):
    path = Path(ref)
    if len(path.parts) == 2 and path.parts[0] in ("source_images", "target_images"):
        path = Path(path.parts[0]) / "action" / path.parts[1]
    return OUTPUTS / path


def reference_index():
    references = defaultdict(set)
    for records in sorted((OUTPUTS / "records").glob("*.jsonl")):
        for row in read_jsonl(records):
            subset = row["source_subset"].rsplit("/", 1)[-1]
            if subset == "hybrid":
                continue
            local = row["local_images"]
            ref = local["tgt_image_ref"][0] if subset == "add" else local["src_image_ref"]
            path = physical_path(ref)
            if path.is_file():
                references[path].add(subset)
    by_size = defaultdict(list)
    for path, subsets in references.items():
        by_size[path.stat().st_size].append((path, subsets))
    return by_size, len(references)


def classify(subsets):
    if not subsets:
        return "unmatched"
    if subsets == {"add"}:
        return "add_only"
    if "add" not in subsets:
        return "other_only"
    return "both"


def image_thumb(path, destination):
    if not destination.is_file():
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((960, 960), Image.Resampling.LANCZOS)
            image.convert("RGB").save(destination, "JPEG", quality=88, optimize=True)
    with Image.open(path) as image:
        return image.size


def url(path):
    return html.escape(os.path.relpath(path, PREVIEWS), quote=True)


def render(rows, totals, candidate_count):
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    THUMBS.mkdir(parents=True, exist_ok=True)
    selected = []
    for part in ("part0", "part2", "part6"):
        for group in GROUPS:
            eligible = (row for row in rows if row["part"] == part and row["group"] == group)
            ranked = sorted(eligible, key=lambda row: hashlib.sha256(row["uid"].encode()).digest())
            selected.extend(ranked[:SAMPLES_PER_PART[group]])

    styles = """*{box-sizing:border-box}body{font:15px/1.5 system-ui,sans-serif;margin:0;background:#f4f6f7;color:#20252a}
header,main{max-width:1540px;margin:auto;padding:20px 24px}header{border-bottom:1px solid #d9dee1}h1{font-size:25px;margin:0 0 8px}h2{font-size:17px;margin:0 0 10px}
.summary{color:#48535b;margin:0 0 12px}.controls{display:flex;gap:16px;flex-wrap:wrap;margin:14px 0 4px}.control{display:flex;gap:4px;align-items:center}
button{font:inherit;border:1px solid #bfc8cb;background:#fff;padding:6px 12px;cursor:pointer;border-radius:4px}button[aria-pressed=true]{background:#234f59;color:#fff;border-color:#234f59}
.count{color:#465158;margin:0 0 16px}.item{background:#fff;border:1px solid #d7dee1;border-radius:6px;padding:15px;margin:0 0 16px}
.item-head{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}.badge{font-size:12px;font-weight:650;background:#e8f1ee;color:#245943;padding:3px 7px;border-radius:3px}
.badge.unmatched{background:#fff0d8;color:#805315}.uid,.path{font:12px/1.4 ui-monospace,monospace;color:#516068;overflow-wrap:anywhere}
.instruction{margin:8px 0 12px}.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}figure{min-width:0;margin:0}
figure img{display:block;width:100%;height:440px;object-fit:contain;background:#edf0f1}figcaption{font-weight:650;margin:5px 0 2px}
.ref{font-size:13px;color:#42524e;margin-top:8px;overflow-wrap:anywhere}.ref a{color:#155e73}
@media(max-width:760px){header,main{padding:16px}.pair{grid-template-columns:1fr}figure img{height:310px}}"""
    labels = {"add_only": "仅匹配 Add 目标图", "other_only": "仅匹配其他类别源图",
              "both": "同时匹配 Add 目标图和其他类别源图", "unmatched": "尚未找到相同文件"}
    parts = [f'<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ImgEdit Hybrid 源图核对</title><style>{styles}</style></head><body>',
             '<header><h1>ImgEdit Hybrid 源图核对</h1>',
             f'<p class="summary">完整图片对 {totals["usable_pairs"]:,}；源图匹配 {totals["matched_any"]:,}；未匹配 {totals["unmatched"]:,}。',
             f'参考文件 {candidate_count:,} 个。本页展示 {len(selected)} 组分层抽样，左侧原图，右侧目标图。点击图片查看原文件。',
             '文件完全相同只证明图像字节一致，不单独证明图片的自然来源。</p>',
             '<div class="controls"><div class="control" id="status"><button type="button" data-status="all" aria-pressed="true">全部</button><button type="button" data-status="matched" aria-pressed="false">已匹配</button><button type="button" data-status="unmatched" aria-pressed="false">待人工核对</button></div>',
             '<div class="control" id="parts"><button type="button" data-part="all" aria-pressed="true">全部分片</button><button type="button" data-part="part0" aria-pressed="false">part0</button><button type="button" data-part="part2" aria-pressed="false">part2</button><button type="button" data-part="part6" aria-pressed="false">part6</button></div></div></header>',
             '<main><p class="count" id="visible-count"></p>']
    for row in selected:
        token = hashlib.sha256(row["uid"].encode()).hexdigest()[:16]
        src = OUTPUTS / row["src_image_ref"]
        tgt = OUTPUTS / row["tgt_image_ref"]
        thumbs = [THUMBS / f"{token}_src.jpg", THUMBS / f"{token}_tgt.jpg"]
        sizes = [image_thumb(src, thumbs[0]), image_thumb(tgt, thumbs[1])]
        group = row["group"]
        status = "unmatched" if group == "unmatched" else "matched"
        parts.append(f'<article class="item" data-status="{status}" data-part="{row["part"]}">')
        parts.append(f'<div class="item-head"><h2>{html.escape(row["part"])}</h2><span class="badge {"unmatched" if status == "unmatched" else ""}">{labels[group]}</span></div>')
        parts.append(f'<div class="uid">{html.escape(row["uid"])}</div>')
        parts.append(f'<p class="instruction">{html.escape(" / ".join(row["instructions"]))}</p><div class="pair">')
        for label, path, thumbnail, size in zip(("原图", "目标图"), (src, tgt), thumbs, sizes):
            parts.append(f'<figure><a href="{url(path)}" target="_blank"><img loading="lazy" src="{url(thumbnail)}" alt="{label}: {html.escape(row["uid"], quote=True)}"></a>')
            parts.append(f'<figcaption>{label} · {size[0]} × {size[1]}</figcaption><div class="path">{html.escape(str(path))}</div></figure>')
        parts.append('</div>')
        if row["matched_reference"]:
            path = Path(row["matched_reference"])
            parts.append(f'<div class="ref">相同参考图（{html.escape(", ".join(row["matched_subsets"]))}）：<a href="{url(path)}" target="_blank">{html.escape(str(path))}</a></div>')
        parts.append('</article>')
    parts.append('''</main><script>
let status='all', part='all';
function update(){let n=0;for(const item of document.querySelectorAll('.item')){const show=(status==='all'||item.dataset.status===status)&&(part==='all'||item.dataset.part===part);item.hidden=!show;if(show)n++;}document.getElementById('visible-count').textContent=`当前显示 ${n} 组`;}
for(const key of ['status','part']){document.querySelectorAll(`[data-${key}]`).forEach(button=>button.addEventListener('click',()=>{if(key==='status')status=button.dataset.status;else part=button.dataset.part;for(const peer of button.parentElement.querySelectorAll('button'))peer.setAttribute('aria-pressed',peer===button?'true':'false');update();}));}
update();
</script></body></html>''')
    destination = PREVIEWS / "imgedit_hybrid_source_review.html"
    destination.write_text("".join(parts), encoding="utf-8")
    return destination, len(selected)


def main():
    by_size, candidate_count = reference_index()
    print(f"Indexed {candidate_count:,} reference files", flush=True)
    candidate_digests = {}
    totals = Counter()
    rows = []
    plan = json.loads((ROOT / "data/image_pair_download_plan.json").read_text())
    groups = sorted((group for group in plan["groups"] if group["name"].startswith("results_hybrid_part")),
                    key=lambda group: group["name"])
    for group in groups:
        part = group["name"].rsplit("part", 1)[-1]
        for record in read_jsonl(group["records_file"]):
            src_ref = record["local_images"]["src_image_ref"]
            tgt_ref = record["local_images"]["tgt_image_ref"][0]
            src, tgt = physical_path(src_ref), physical_path(tgt_ref)
            if not (src.is_file() and tgt.is_file()):
                totals["incomplete_pairs"] += 1
                continue
            totals["usable_pairs"] += 1
            matches = []
            candidates = by_size.get(src.stat().st_size, ())
            if candidates:
                source_digest = sha256(src)
                for candidate, subsets in candidates:
                    if candidate not in candidate_digests:
                        candidate_digests[candidate] = sha256(candidate)
                    if candidate_digests[candidate] == source_digest:
                        matches.append((candidate, subsets))
            matched_subsets = set().union(*(subsets for _, subsets in matches)) if matches else set()
            category = classify(matched_subsets)
            totals[category] += 1
            if matched_subsets:
                totals["matched_any"] += 1
            reference = min((path for path, _ in matches), key=str) if matches else None
            rows.append({"uid": record["uid"], "part": "part" + part,
                         "group": category, "src_image_ref": str(src.relative_to(OUTPUTS)),
                         "tgt_image_ref": str(tgt.relative_to(OUTPUTS)),
                         "instructions": record["instructions"],
                         "matched_subsets": sorted(matched_subsets),
                         "matched_reference": str(reference) if reference else None})
        print(f"Checked {group['name']}: {dict(totals)}", flush=True)
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    manifest = PREVIEWS / "imgedit_hybrid_source_review.json"
    manifest.write_text(json.dumps({"counts": dict(totals), "candidate_files": candidate_count,
                                    "records": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    destination, sampled = render(rows, totals, candidate_count)
    print(f"Wrote {sampled} sampled pairs to {destination} and all {len(rows)} records to {manifest}")


if __name__ == "__main__":
    main()
