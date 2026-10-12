#!/usr/bin/env python3
"""Render a train-set review HTML page for user-narrated rationale capture.

Reads:
- --split data_split_v1.json (to pick round2 train UIDs)
- --judge round2 judge output
- --ann round2 annotations
Renders one card per train UID with:
- source + target images (http mode)
- instruction
- human_verdict + manual_note + manual_causes
- judge_verdict + judge modify/preserve target scores + judge notes
- agreement badge (✓ agree / ✗ divergent)
- a rationale slot (blank) for user notes

Usage:
    python3 15_render_train_review_html.py \\
        --split data_split_v1.json \\
        --judge rounds/round2/judge_agentloop_v3.jsonl \\
        --ann rounds/round2/annotations.json \\
        --out rounds/round2/train_review.html
Then:
    cd /Users/zhuxiangru/Documents/workspace/_smoke_mirror
    python3 -m http.server 8899
And open rounds/round2/train_review.html in a browser.
"""
from __future__ import annotations

import argparse
import html as html_stdlib
import json
import sys
from pathlib import Path

MIRROR_RELATIVE_ROOT = "home/featurize/work/t2i_10_concept_grounded_face_edit"
GIE_SUBSETS = ("omniedit_complex", "omniedit_original", "omniedit_rewrite",
               "hqedit_generate", "ultraedit")


def resolve_src(uid: str, mirror_root: Path):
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


def resolve_tgt(uid: str, op: str, mirror_root: Path):
    rel = f"{MIRROR_RELATIVE_ROOT}/sampling_and_filter/outputs/{op}/attempts/generator/gpt-image-2/round0/png/{uid}.png"
    if (mirror_root / rel).exists():
        return rel
    return None


CSS = """
body { font-family: -apple-system, "PingFang SC", sans-serif;
       margin: 0; padding: 20px; max-width: 1400px; margin: 0 auto;
       background: #fafafa; color: #222; line-height: 1.55; }
h1 { border-bottom: 2px solid #333; padding-bottom: 6px; }
.summary { background: #eef; padding: 12px; border-radius: 6px;
           margin-bottom: 20px; font-size: 14px; }
.case { background: white; margin: 18px 0; padding: 18px;
        border: 1px solid #ddd; border-radius: 8px; }
.case.agree { border-left: 6px solid #6a6; }
.case.divergent { border-left: 6px solid #c33; }
.case-header { font-size: 18px; font-weight: bold; margin-bottom: 4px; }
.uid { color: #888; font-family: monospace; font-size: 12px; }
.badges { margin: 6px 0; }
.badge { display: inline-block; padding: 3px 8px; border-radius: 3px;
         margin-right: 5px; font-size: 11px; font-family: monospace;
         color: white; }
.badge-human { background: #666; }
.badge-judge { background: #06c; }
.badge-agree { background: #6a6; }
.badge-diverge { background: #c33; }
.badge-cause { background: #a06; }
.instruction { background: #f4f4f4; padding: 8px 12px; margin: 8px 0;
               border-left: 3px solid #4a90e2; font-size: 13px; }
.human-note { padding: 8px; background: #ffe0e0;
              border-left: 3px solid #c33; font-size: 13px; margin: 6px 0; }
.judge-notes { padding: 8px; background: #e0f0ff;
              border-left: 3px solid #06c; font-size: 13px; margin: 6px 0; }
.rationale-slot { margin-top: 10px; padding: 10px; background: #fff8dc;
                  border-left: 3px solid #ea0; font-size: 14px; }
.rationale-slot label { display: block; font-weight: bold; margin-bottom: 6px;
                        color: #666; font-size: 12px; }
.rationale-input { width: 100%; min-height: 60px; padding: 8px;
                   font-family: -apple-system, "PingFang SC", sans-serif;
                   font-size: 13px; border: 1px solid #ea0; border-radius: 3px;
                   background: white; color: #222; outline: none;
                   white-space: pre-wrap; }
.rationale-input:focus { border-color: #06c; }
.rationale-input:empty::before { content: attr(data-placeholder);
                                  color: #aaa; font-style: italic; }
.floating-controls { position: fixed; top: 12px; right: 12px;
                     background: white; padding: 10px 14px;
                     border: 1px solid #ccc; border-radius: 6px;
                     box-shadow: 0 2px 6px rgba(0,0,0,0.1); z-index: 100;
                     font-size: 13px; }
.floating-controls button { padding: 6px 12px; margin-left: 6px;
                            border: 1px solid #06c; background: #06c;
                            color: white; border-radius: 3px; cursor: pointer;
                            font-size: 13px; }
.floating-controls button:hover { background: #048; }
.floating-controls button.secondary { background: #666; border-color: #666; }
.floating-controls .status { color: #6a6; font-size: 11px; margin-left: 8px; }
.images { display: flex; gap: 16px; margin: 12px 0; }
.image-col { flex: 1; }
.image-col img { max-width: 100%; height: auto; border: 1px solid #ccc;
                 border-radius: 4px; }
.image-col .label { font-weight: bold; margin-bottom: 4px; font-size: 12px;
                    color: #555; }
table { width: 100%; border-collapse: collapse; margin: 8px 0; font-size: 13px; }
th, td { border: 1px solid #ddd; padding: 4px 8px; text-align: left;
         vertical-align: top; }
th { background: #f0f0f0; }
td.score { text-align: center; font-weight: bold; font-family: monospace; }
.score-bad { background: #fee; color: #c00; }
.score-mid { background: #ffe; color: #a80; }
.score-good { background: #efe; color: #060; }
.type-mod { color: #06f; font-weight: bold; }
.type-pre { color: #a06; font-weight: bold; }
.toc { background: white; padding: 12px; border: 1px solid #ddd;
       border-radius: 6px; margin-bottom: 20px; font-size: 13px; }
.toc a { text-decoration: none; color: #06c; }
.toc a:hover { text-decoration: underline; }
"""


def score_cell(score):
    if score is None:
        return '<td class="score">?</td>'
    css = "score-bad" if score <= 4 else ("score-mid" if score <= 6 else "score-good")
    return f'<td class="score {css}">{score}</td>'


def render_target_rows(targets, typ_label):
    css_cls = "type-mod" if typ_label == "Modify" else "type-pre"
    rows = []
    if not isinstance(targets, list):
        return ""
    for t in sorted(targets, key=lambda x: x.get("score", 10) if isinstance(x, dict) else 10):
        if not isinstance(t, dict):
            continue
        name = html_stdlib.escape(str(t.get("name", "")))
        why = html_stdlib.escape(str(t.get("why", "")))
        rows.append(f'<tr><td class="{css_cls}">{typ_label}</td>'
                    f'<td>{name}</td>{score_cell(t.get("score"))}<td>{why}</td></tr>')
    return "\n".join(rows)


def render_case(idx, uid, op, ann, judge_r, mirror_root, http_root, http_port):
    src_rel = resolve_src(uid, mirror_root)
    tgt_rel = resolve_tgt(uid, op, mirror_root)
    src_html = (f'<img src="http://{http_root}:{http_port}/{src_rel}" alt="source">'
                if src_rel else '<i>(source image not found)</i>')
    tgt_html = (f'<img src="http://{http_root}:{http_port}/{tgt_rel}" alt="target">'
                if tgt_rel else '<i>(target image not found)</i>')

    human_v = ann.get("manual_verdict", "?")
    judge_v = judge_r.get("verdict_by_min_target", "?") if judge_r else "?"
    agree = (human_v == judge_v)
    css_class = "agree" if agree else "divergent"

    badges = [
        f'<span class="badge badge-human">human={human_v}</span>',
        f'<span class="badge badge-judge">judge={judge_v}</span>',
    ]
    badges.append(f'<span class="badge badge-{"agree" if agree else "diverge"}">'
                  f'{"AGREE" if agree else "DIVERGE"}</span>')
    for c in ann.get("manual_causes", []) or []:
        badges.append(f'<span class="badge badge-cause">{c}</span>')

    min_m = judge_r.get("min_modify_score") if judge_r else "?"
    min_p = judge_r.get("min_preserve_score") if judge_r else "?"
    badges.append(f'<span class="badge" style="background:#333">'
                  f'min_m={min_m}, min_p={min_p}</span>')

    instruction = html_stdlib.escape(ann.get("instruction", ""))
    human_note = ann.get("manual_note", "").strip()
    hn = html_stdlib.escape(human_note) if human_note else "<i>(none)</i>"
    judge_notes = html_stdlib.escape(judge_r.get("notes", "") if judge_r else "")
    jn = judge_notes if judge_notes else "<i>(none)</i>"

    mod_rows = render_target_rows(judge_r.get("modify_targets", []) if judge_r else [], "Modify")
    pre_rows = render_target_rows(judge_r.get("preserve_targets", []) if judge_r else [], "Preserve")

    return f'''
<div class="case {css_class}" id="case-{idx}">
  <div class="case-header">#{idx} {op}: <span class="uid">{uid}</span></div>
  <div class="badges">{"".join(badges)}</div>
  <div class="instruction"><b>Instruction</b>: {instruction}</div>
  <div class="human-note"><b>Human note</b>: {hn}</div>
  <div class="judge-notes"><b>Judge notes</b>: {jn}</div>
  <div class="images">
    <div class="image-col"><div class="label">SOURCE</div>{src_html}</div>
    <div class="image-col"><div class="label">TARGET</div>{tgt_html}</div>
  </div>
  <table>
    <tr><th>Type</th><th>Target</th><th>Score</th><th>Why</th></tr>
    {mod_rows}
    {pre_rows}
  </table>
  <div class="rationale-slot">
    <label>Your rationale (语音转录后粘贴, 或直接打字):</label>
    <div class="rationale-input" contenteditable="true"
         data-uid="{uid}" data-op="{op}"
         data-placeholder="点击这里输入判分理由... 会自动保存到浏览器 localStorage"></div>
  </div>
</div>'''


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--split", type=Path, required=True)
    p.add_argument("--judge", type=Path, required=True)
    p.add_argument("--ann", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mirror-root", type=Path,
                   default=Path("/Users/zhuxiangru/Documents/workspace/_smoke_mirror"))
    p.add_argument("--http-root", default="localhost")
    p.add_argument("--http-port", type=int, default=8899)
    p.add_argument("--title", default="Round2 train-set review")
    args = p.parse_args(argv)

    manifest = json.loads(args.split.read_text())["manifest"]
    train_uids = [uid for uid, m in manifest.items()
                  if m["split"] == "train" and m["round"] == "round2"]

    judge = {}
    for line in args.judge.read_text().splitlines():
        line = line.strip()
        if line:
            r = json.loads(line)
            judge[r["uid"]] = r
    anns = {a["uid"]: a for a in json.loads(args.ann.read_text())}

    # Order: divergent first, then by op
    def sort_key(uid):
        j = judge.get(uid)
        a = anns.get(uid)
        if not j or not a:
            return (2, "", uid)
        divergent = j.get("verdict_by_min_target") != a.get("manual_verdict")
        return (0 if divergent else 1, a.get("op", ""), uid)
    train_uids.sort(key=sort_key)

    n_div = sum(1 for uid in train_uids
                if judge.get(uid) and anns.get(uid) and
                judge[uid].get("verdict_by_min_target") != anns[uid].get("manual_verdict"))

    parts = ['<!doctype html><html><head><meta charset="utf-8">']
    parts.append(f'<title>{html_stdlib.escape(args.title)}</title>')
    parts.append(f'<style>{CSS}</style></head><body>')
    parts.append(f'<h1>{html_stdlib.escape(args.title)}</h1>')
    parts.append(f'<div class="summary">'
                 f'<b>{len(train_uids)} train samples</b> '
                 f'(divergent {n_div}, agree {len(train_uids)-n_div}). '
                 f'Divergent shown first. '
                 f'Serve mirror: <code>cd {args.mirror_root} && '
                 f'python3 -m http.server {args.http_port}</code>'
                 f'</div>')

    # TOC
    toc_items = []
    for idx, uid in enumerate(train_uids, 1):
        j = judge.get(uid); a = anns.get(uid)
        if not a: continue
        marker = "✗" if (j and j.get("verdict_by_min_target") != a.get("manual_verdict")) else "✓"
        toc_items.append(f'<a href="#case-{idx}">#{idx} {marker} {a.get("op","")} '
                         f'<span class="uid">{uid}</span></a>')
    parts.append(f'<div class="toc">{"<br>".join(toc_items)}</div>')

    for idx, uid in enumerate(train_uids, 1):
        j = judge.get(uid); a = anns.get(uid)
        if not a:
            continue
        parts.append(render_case(idx, uid, a["op"], a, j, args.mirror_root,
                                 args.http_root, args.http_port))

    # Floating controls (top-right)
    parts.append('''
<div class="floating-controls">
  <span id="stat" class="status">0 filled</span>
  <button onclick="exportRationales()">Export JSON</button>
  <button onclick="clearAll()" class="secondary">Clear all</button>
</div>
<script>
const STORAGE_KEY = "train_review_rationales_v1";

function loadStored() {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) return {};
  try { return JSON.parse(raw); } catch(e) { return {}; }
}

function saveStored(data) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  updateStat();
}

function updateStat() {
  const data = loadStored();
  const n = Object.values(data).filter(v => v && v.trim()).length;
  document.getElementById("stat").textContent = n + " filled";
}

function init() {
  const stored = loadStored();
  document.querySelectorAll(".rationale-input").forEach(el => {
    const uid = el.dataset.uid;
    if (stored[uid]) el.textContent = stored[uid];
    el.addEventListener("input", () => {
      const data = loadStored();
      const txt = el.textContent.trim();
      if (txt) data[uid] = txt;
      else delete data[uid];
      saveStored(data);
    });
  });
  updateStat();
}

function exportRationales() {
  const data = loadStored();
  const rows = [];
  document.querySelectorAll(".rationale-input").forEach(el => {
    const uid = el.dataset.uid;
    const op = el.dataset.op;
    const txt = (data[uid] || "").trim();
    if (txt) rows.push({uid, op, rationale: txt});
  });
  if (rows.length === 0) {
    alert("No rationales filled yet.");
    return;
  }
  const blob = new Blob([JSON.stringify(rows, null, 2)], {type: "application/json"});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "train_rationales_" + Date.now() + ".json";
  a.click();
  URL.revokeObjectURL(url);
}

function clearAll() {
  if (!confirm("Clear all rationales? This cannot be undone.")) return;
  localStorage.removeItem(STORAGE_KEY);
  document.querySelectorAll(".rationale-input").forEach(el => el.textContent = "");
  updateStat();
}

init();
</script>
''')
    parts.append('</body></html>')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(parts))
    size_kb = args.out.stat().st_size / 1024
    print(f"wrote {len(train_uids)} train cases to {args.out} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
