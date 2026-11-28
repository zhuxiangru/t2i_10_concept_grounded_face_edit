#!/usr/bin/env python3
"""Build a standalone, reproducible review of four active B05 selections."""

import base64
from collections import Counter
import hashlib
import html
import io
import json
from pathlib import Path

from PIL import Image, ImageOps

from match_multiturn_natural_images import read_jsonl, write_jsonl

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"
B05 = ROOT.parents[2] / "data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path/imgedit/imgedit"
DEST = OUTPUTS / "previews/mixed_b05_review"
SUBSETS = ("hybrid", "content_memory", "content_understanding", "version_backtracking")


def rank(row):
    return hashlib.sha256(("mixed-b05-review-v1:" + row["uid"]).encode()).digest()


def select(rows):
    directions = {row.get("multiturn_direction") for row in rows}
    if directions == {"to_initial", "to_final"}:
        # Review the same ten parents in both directions. Include a rare
        # source_images intermediate match when present.
        by_parent = {}
        for row in rows:
            by_parent.setdefault(row["multiturn_parent_uid"], {})[row["multiturn_direction"]] = row
        assert all(set(pair) == directions for pair in by_parent.values())
        parents = sorted(by_parent, key=lambda uid: hashlib.sha256(("mixed-b05-review-v2:" + uid).encode()).digest())
        rare = next((uid for uid in parents if by_parent[uid]["to_initial"]["real_image_ref"].startswith("source_images/")), None)
        selected = ([rare] if rare else []) + [uid for uid in parents if uid != rare][:10 - bool(rare)]
        return [by_parent[uid][direction] for direction in ("to_initial", "to_final") for uid in selected]
    assert directions in ({None}, {"to_final"})
    return sorted(rows, key=rank)[:20]


def candidate_ref(row):
    local = row["local_images"]
    targets = local.get("tgt_image_ref", [])
    if isinstance(targets, str):
        targets = [targets]
    assert len(targets) == 1, row["uid"]
    candidate = row.get("multiturn_candidate_ref", targets[0])
    assert candidate == targets[0] and candidate != row["real_image_ref"], row["uid"]
    return candidate


def figure(ref, label):
    path = OUTPUTS / ref
    escaped = html.escape(str(path))
    if not path.is_file():
        return f'<figure><div class="missing">Missing image</div><figcaption>{label}</figcaption><code>{escaped}</code></figure>', None
    with Image.open(path) as source:
        picture = ImageOps.exif_transpose(source).convert("RGB")
        size = picture.size
        picture.thumbnail((1000, 800), Image.Resampling.LANCZOS)
        stream = io.BytesIO()
        picture.save(stream, "JPEG", quality=85)
    data = base64.b64encode(stream.getvalue()).decode("ascii")
    return (f'<figure><img src="data:image/jpeg;base64,{data}" alt="{label}" loading="lazy">'
            f'<figcaption>{label} · {size[0]} × {size[1]}</figcaption><code>{escaped}</code></figure>'), size


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ImgEdit B05 Review</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f7;color:#202624;font:15px/1.55 system-ui,sans-serif}
header,main{max-width:1500px;margin:auto;padding:20px}header{background:white;border-bottom:1px solid #ccc}
h1{font-size:25px;margin:0 0 12px}h2{font-size:21px}h3{font-size:16px;margin:0 0 8px}
nav{display:flex;gap:16px;flex-wrap:wrap}a{color:#166647}section{scroll-margin-top:12px}
article{background:white;border:1px solid #d4dad7;border-radius:6px;padding:16px;margin:0 0 24px}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}figure{margin:0;min-width:0}
img,.missing{width:100%;height:440px;object-fit:contain;background:#edf0ef;display:block}
figcaption{font-weight:650;margin-top:6px}code{font:12px/1.5 ui-monospace,monospace;overflow-wrap:anywhere}
.uid{display:block;color:#58645d}ol{padding-left:24px}.instruction{white-space:pre-wrap}
@media(max-width:750px){header,main{padding:12px}.pair{grid-template-columns:1fr}img,.missing{height:320px}}
</style><header><h1>ImgEdit · B05 Review · 80 cases</h1><nav>''']
    parts += [f'<a href="#{subset}">{subset}</a>' for subset in SUBSETS]
    parts.append('</nav></header><main>')
    manifest, report = [], {}
    for subset in SUBSETS:
        source = B05 / subset / "hc_labeled.jsonl"
        rows = list(read_jsonl(source))
        sampled = select(rows)
        assert len(sampled) == 20
        report[subset] = {"population": len(rows), "sample": 20,
                          "sample_directions": dict(Counter(row.get("multiturn_direction") or "single" for row in sampled)),
                          "sample_roles": dict(Counter(row["real_image_ref"].split("/")[0] for row in sampled)),
                          "b05_sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
        parts.append(f'<section id="{subset}"><h2>{subset} · 20 cases</h2>')
        for number, row in enumerate(sampled, 1):
            candidate = candidate_ref(row)
            real_ref = row["real_image_ref"]
            real_html, size = figure(real_ref, "real_image_path")
            assert size is not None, row["uid"]
            direction = row.get("multiturn_direction") or "single"
            parent = row.get("multiturn_parent_uid")
            parts.append(f'<article><h3>{number:02d} · {direction}</h3><code class="uid">{html.escape(row["uid"])}</code>')
            if parent:
                parts.append(f'<code class="uid">parent: {html.escape(parent)} · matched state: {row["multiturn_match_state_index"]}</code>')
            parts.append('<h3>Instructions in B05 order</h3><ol>')
            parts.extend(f'<li>{html.escape(text)}</li>' for text in row.get("instructions", []))
            parts.append('</ol><div class="pair">' + real_html)
            markup, other_size = figure(candidate, "candidate_image_path")
            assert other_size is not None, row["uid"]
            parts.append(markup + '</div>')
            parts.append('</article>')
            manifest.append({"subset": subset, "uid": row["uid"], "real_image_ref": real_ref,
                             "real_image_path": str(OUTPUTS / real_ref), "real_image_size": size,
                             "direction": direction, "parent_uid": parent,
                             "matched_state_index": row.get("multiturn_match_state_index"),
                             "candidate_image_ref": candidate,
                             "candidate_image_path": str(OUTPUTS / candidate), "candidate_image_size": other_size,
                             "instructions": row.get("instructions", [])})
        parts.append('</section>')
        print(subset, report[subset], flush=True)
    parts.append('</main></html>')
    (DEST / "index.html").write_text("".join(parts), encoding="utf-8")
    write_jsonl(DEST / "samples.jsonl", manifest)
    (DEST / "report.json").write_text(json.dumps({"sampling": "SHA-256 ranking; two-direction subsets use the same ten parent cases, including rare source-side intermediate match", "subsets": report}, indent=2) + "\n")
    print(DEST / "index.html", flush=True)


if __name__ == "__main__":
    main()
