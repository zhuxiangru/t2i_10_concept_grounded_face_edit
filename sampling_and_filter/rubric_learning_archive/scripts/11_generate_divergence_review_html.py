#!/usr/bin/env python3
"""Generate a divergence-review HTML page for human arbitration.

Reads a divergences JSONL (produced by 10_compute_agreement.py) and
outputs a self-contained HTML review page: for each divergent sample it
shows source + target images side by side, the instruction, both
verdicts (judge vs human), all target scores, and a question prompt.

Three image-embedding modes:
    --mode=http   (default) Use relative <img> paths served by an HTTP
                  server rooted at --http-root. Small HTML (<200 KB),
                  fast, supports zoom-to-original in browser. Requires
                  the user to start a `python -m http.server` at the
                  root before opening the HTML.
    --mode=inline Base64 data URIs. Self-contained HTML (large: ~4 MB
                  per 6-case, ~40 MB per 60-case). Offline-safe but
                  slower and no zoom-to-original.
    --mode=file   Absolute file:// paths. Zero setup but modern browsers
                  block cross-directory file:// by default (Chrome/
                  Safari); Firefox works with --allow-file-access-from-files.
                  Kept as escape hatch.

Usage
-----
    python3 11_generate_divergence_review_html.py \\
        rounds/round2/divergences_v3.jsonl \\
        rounds/round2/divergence_review_v3.html \\
        --mode=http \\
        --http-root=/Users/zhuxiangru/Documents/workspace/_smoke_mirror

The generated HTML expects images to be reachable at
    http://localhost:8899/home/featurize/work/t2i_10_concept_grounded_face_edit/...
so serve _smoke_mirror as the HTTP root:
    cd /Users/zhuxiangru/Documents/workspace/_smoke_mirror
    python3 -m http.server 8899

Then open the HTML in a browser at any file:// path — it will load
images from localhost:8899.

Design notes:
- Pure code: no LLM call.
- Divergences file is the single source of truth (contains all fields
  needed to render). Annotations.json is NOT re-read here.
- HTML uses relative http paths so it survives being copied to different
  machines (as long as their HTTP server serves the same _smoke_mirror
  structure).
"""
from __future__ import annotations

import argparse
import base64
import html as html_stdlib
import json
import os
import sys
from pathlib import Path

# ------------------------------- path helpers -------------------------------

# Where images live inside _smoke_mirror. This is the layout on the server too.
MIRROR_RELATIVE_ROOT = "home/featurize/work/t2i_10_concept_grounded_face_edit"

# 5 gie subsets (encoded as name/name in source_subset annotations,
# but as name_name on disk).
GIE_SUBSETS = ("omniedit_complex", "omniedit_original", "omniedit_rewrite",
               "hqedit_generate", "ultraedit")


def resolve_src_relpath(uid: str, mirror_root: Path) -> str | None:
    """Return the relative path from mirror_root to source image, or None."""
    if uid.startswith("pico_"):
        rel = f"{MIRROR_RELATIVE_ROOT}/pico_image_download/outputs/oi_all/images/{uid}.jpg"
        if (mirror_root / rel).exists():
            return rel
        return None
    for sub in GIE_SUBSETS:
        rel = f"{MIRROR_RELATIVE_ROOT}/nonpico_image_download/outputs/oi_nonpico/{sub}/{uid}.jpg"
        if (mirror_root / rel).exists():
            return rel
    return None


def resolve_tgt_relpath(uid: str, op: str, mirror_root: Path) -> str | None:
    rel = (f"{MIRROR_RELATIVE_ROOT}/sampling_and_filter/outputs/{op}"
           f"/attempts/generator/gpt-image-2/round0/png/{uid}.png")
    if (mirror_root / rel).exists():
        return rel
    return None


def encode_data_uri(fs_path: Path) -> str:
    ext = fs_path.suffix.lower()
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(fs_path.read_bytes()).decode()}"


def render_image_src(mode: str, mirror_root: Path, relpath: str | None,
                     http_root: str, http_port: int) -> str:
    if relpath is None:
        return ""
    fs = mirror_root / relpath
    if mode == "inline":
        if not fs.exists():
            return ""
        return encode_data_uri(fs)
    if mode == "file":
        return f"file://{fs.absolute()}"
    # http mode (default)
    return f"http://{http_root}:{http_port}/{relpath}"


# ------------------------------- HTML template -------------------------------

CSS = """
body { font-family: -apple-system, "PingFang SC", sans-serif;
       margin: 0; padding: 24px; max-width: 1200px; margin: 0 auto;
       background: #fafafa; color: #222; line-height: 1.55; }
h1 { border-bottom: 2px solid #333; padding-bottom: 6px; }
.summary { background: #eef; padding: 12px; border-radius: 6px;
           margin-bottom: 20px; font-size: 14px; }
.case { background: white; margin: 24px 0; padding: 20px;
        border: 1px solid #ddd; border-radius: 8px; }
.case-header { font-size: 20px; font-weight: bold; }
.uid { color: #888; font-family: monospace; font-size: 13px; }
.badges { margin: 8px 0; }
.badge { display: inline-block; padding: 4px 10px; border-radius: 4px;
         margin-right: 6px; font-size: 12px; font-family: monospace;
         color: white; }
.badge-human { background: #666; }
.badge-judge { background: #06c; }
.badge-border { background: #f80; }
.badge-corrected { background: #6a6; }
.instruction { background: #f4f4f4; padding: 12px; margin: 12px 0;
               border-left: 3px solid #4a90e2; font-size: 14px; }
.human-note { margin-top: 6px; padding: 8px; background: #ffe0e0;
              border-left: 3px solid #c33; font-size: 13px; }
.judge-notes { margin-top: 6px; padding: 8px; background: #e0f0ff;
              border-left: 3px solid #06c; font-size: 13px; }
.images { display: flex; gap: 20px; margin: 16px 0; }
.image-col { flex: 1; }
.image-col img { max-width: 100%; height: auto; border: 1px solid #ccc;
                 border-radius: 4px; cursor: pointer; }
.image-col .label { font-weight: bold; margin-bottom: 6px; font-size: 13px;
                    color: #555; }
table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 14px; }
th, td { border: 1px solid #ddd; padding: 6px 10px; text-align: left;
         vertical-align: top; }
th { background: #f0f0f0; }
td.score { text-align: center; font-weight: bold; font-family: monospace; }
.score-bad { background: #fee; color: #c00; }
.score-mid { background: #ffe; color: #a80; }
.score-good { background: #efe; color: #060; }
.type-mod { color: #06f; font-weight: bold; }
.type-pre { color: #a06; font-weight: bold; }
.tip { margin-top: 12px; padding: 10px; background: #fff8e0;
       border-left: 3px solid #ea0; font-size: 14px; }
"""


def render_score_cell(score: int) -> str:
    if score is None:
        return '<td class="score">?</td>'
    css = "score-bad" if score <= 4 else ("score-mid" if score <= 6 else "score-good")
    return f'<td class="score {css}">{score}</td>'


def render_target_rows(targets: list[dict], typ_label: str) -> str:
    rows = []
    css_cls = "type-mod" if typ_label == "Modify" else "type-pre"
    for t in sorted(targets, key=lambda x: x.get("score", 10)):
        name = html_stdlib.escape(t.get("name", ""))
        why = html_stdlib.escape(t.get("why", ""))
        score = t.get("score")
        rows.append(f'<tr><td class="{css_cls}">{typ_label}</td>'
                    f'<td>{name}</td>{render_score_cell(score)}<td>{why}</td></tr>')
    return "\n".join(rows)


def render_case(d: dict, mode: str, mirror_root: Path,
                http_root: str, http_port: int, idx: int) -> str:
    uid = d["uid"]
    op = d.get("op", "?")
    src_rel = resolve_src_relpath(uid, mirror_root)
    tgt_rel = resolve_tgt_relpath(uid, op, mirror_root)
    src_src = render_image_src(mode, mirror_root, src_rel, http_root, http_port)
    tgt_src = render_image_src(mode, mirror_root, tgt_rel, http_root, http_port)

    src_html = (f'<img src="{src_src}" alt="source">'
                if src_src else '<i>(source image not found)</i>')
    tgt_html = (f'<img src="{tgt_src}" alt="target">'
                if tgt_src else '<i>(target image not found)</i>')

    badges = [
        f'<span class="badge badge-human">human={d["human_verdict"]}</span>',
        f'<span class="badge badge-judge">judge={d["judge_verdict"]}</span>',
    ]
    if d.get("is_border"):
        badges.append('<span class="badge badge-border">border (min ∈ 5-6)</span>')
    if d.get("human_correction_applied"):
        badges.append('<span class="badge badge-corrected">label corrected</span>')

    modify_rows = render_target_rows(d.get("modify_targets", []), "Modify")
    preserve_rows = render_target_rows(d.get("preserve_targets", []), "Preserve")

    human_note = d.get("manual_note", "").strip()
    causes = d.get("manual_causes", []) or []
    causes_line = f'<div><b>manual_causes</b>: {", ".join(causes)}</div>' if causes else ""
    hn_block = (f'<div class="human-note"><b>Human note</b>: '
                f'{html_stdlib.escape(human_note) if human_note else "<i>(empty)</i>"}'
                f'{causes_line}</div>')
    judge_notes = html_stdlib.escape(d.get("notes", ""))
    jn_block = f'<div class="judge-notes"><b>Judge notes</b>: {judge_notes or "<i>(none)</i>"}</div>'

    instruction = html_stdlib.escape(d.get("instruction", ""))
    min_m = d.get("min_modify_score")
    min_p = d.get("min_preserve_score")

    return f'''
<div class="case">
  <div class="case-header">#{idx} {op}: <span class="uid">{uid}</span></div>
  <div class="badges">{"".join(badges)}
    <span class="badge" style="background:#333">min_m={min_m}, min_p={min_p}</span>
  </div>
  <div class="instruction"><b>Instruction</b>: {instruction}</div>
  {hn_block}
  {jn_block}
  <div class="images">
    <div class="image-col"><div class="label">SOURCE</div>{src_html}</div>
    <div class="image-col"><div class="label">TARGET</div>{tgt_html}</div>
  </div>
  <table>
    <tr><th>Type</th><th>Target</th><th>Score</th><th>Why</th></tr>
    {modify_rows}
    {preserve_rows}
  </table>
</div>'''


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("divergences_jsonl", type=Path,
                   help="input divergences JSONL from 10_compute_agreement.py")
    p.add_argument("output_html", type=Path, help="output HTML path")
    p.add_argument("--mode", choices=("http", "inline", "file"), default="http",
                   help="how to embed image src (default: http)")
    p.add_argument("--http-root", default="localhost",
                   help="hostname/IP of HTTP server serving _smoke_mirror (default: localhost)")
    p.add_argument("--http-port", type=int, default=8899,
                   help="port of HTTP server (default: 8899)")
    p.add_argument("--mirror-root", type=Path,
                   default=Path("/Users/zhuxiangru/Documents/workspace/_smoke_mirror"),
                   help="filesystem root of the mirror (default: mac local _smoke_mirror)")
    p.add_argument("--title", default="Divergence Review",
                   help="page title/header")
    args = p.parse_args(argv)

    if not args.divergences_jsonl.exists():
        print(f"error: {args.divergences_jsonl} does not exist", file=sys.stderr)
        return 1
    if not args.mirror_root.exists():
        print(f"error: mirror root {args.mirror_root} does not exist", file=sys.stderr)
        return 1

    divs = []
    with args.divergences_jsonl.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            divs.append(json.loads(line))

    parts = ['<!doctype html><html><head><meta charset="utf-8">']
    parts.append(f'<title>{html_stdlib.escape(args.title)}</title>')
    parts.append(f'<style>{CSS}</style></head><body>')
    parts.append(f'<h1>{html_stdlib.escape(args.title)}</h1>')

    n = len(divs)
    n_border = sum(1 for d in divs if d.get("is_border"))
    n_false_pass = sum(1 for d in divs if d.get("divergence_type") == "false-pass")
    n_false_fail = sum(1 for d in divs if d.get("divergence_type") == "false-fail")
    mode_note = ""
    if args.mode == "http":
        mode_note = (f' Images loaded from <code>http://{args.http_root}:{args.http_port}/</code>. '
                     f'If images do not load, start an HTTP server: '
                     f'<code>cd {args.mirror_root} && python3 -m http.server {args.http_port}</code>')
    elif args.mode == "inline":
        mode_note = " Images are base64-embedded (offline-safe)."
    else:
        mode_note = " Images use file:// paths (modern browsers may block cross-dir access)."

    parts.append(f'<div class="summary">'
                 f'<b>{n} divergences</b> — false-pass: {n_false_pass}, '
                 f'false-fail: {n_false_fail}, border (min ∈ 5-6): {n_border}.<br>'
                 f'Mode: <code>{args.mode}</code>.{mode_note}'
                 f'</div>')
    parts.append('<div class="tip">'
                 'For each case: (1) read the instruction, (2) look at src vs tgt, '
                 '(3) check the target-score table, (4) decide whether the judge or '
                 'the human is correct, or whether both readings are defensible. '
                 'Record your decision alongside notes for downstream calibration.'
                 '</div>')

    for i, d in enumerate(divs, 1):
        parts.append(render_case(d, args.mode, args.mirror_root,
                                 args.http_root, args.http_port, i))

    parts.append('</body></html>')
    args.output_html.parent.mkdir(parents=True, exist_ok=True)
    args.output_html.write_text("\n".join(parts))
    size_kb = args.output_html.stat().st_size / 1024
    print(f"wrote {n} cases to {args.output_html} ({size_kb:.1f} KB, mode={args.mode})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
