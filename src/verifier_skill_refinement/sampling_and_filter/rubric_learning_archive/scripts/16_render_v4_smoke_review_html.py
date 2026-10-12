#!/usr/bin/env python3
"""Render v4 smoke test divergence-review HTML for human arbitration.

Reads:
- --judge v4 judge output JSONL
- --ann round2 annotations.json (source of human ground truth)
Renders one case per row with:
- src + tgt images (http mode)
- instruction
- human_verdict + manual_note
- v4 verdict + severity + min_score
- Each triggered DP's score + score_band + evidence + triggered_rule
- 8 radio buttons per case (v4.9+):
    v4 / human / v4_verdict_bad_evidence / annotations_stale /
    sop_gap / both / neither / delete / unverifiable
- Free-text rationale slot (recommended for v4.9 SOP delta)
- Export JSON button

Usage:
    python3 16_render_v4_smoke_review_html.py \\
        --judge rounds/round2/judge_agentloop_v4_smoke5b.jsonl \\
        --ann rounds/round2/annotations.json \\
        --out rounds/round2/v4_smoke5b_review.html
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


def resolve_src(uid, mirror_root):
    if uid.startswith("pico_"):
        rel = f"{MIRROR_RELATIVE_ROOT}/pico_image_download/outputs/oi_all/images/{uid}.jpg"
        return rel if (mirror_root / rel).exists() else None
    for sub in GIE_SUBSETS:
        rel = f"{MIRROR_RELATIVE_ROOT}/nonpico_image_download/outputs/oi_nonpico/{sub}/{uid}.jpg"
        if (mirror_root / rel).exists():
            return rel
    return None


def resolve_tgt(uid, op, mirror_root):
    rel = f"{MIRROR_RELATIVE_ROOT}/sampling_and_filter/outputs/{op}/attempts/generator/gpt-image-2/round0/png/{uid}.png"
    return rel if (mirror_root / rel).exists() else None


CSS = """
body { font-family: -apple-system, "PingFang SC", sans-serif;
       margin: 0; padding: 20px; max-width: 1400px; margin: 0 auto;
       background: #fafafa; color: #222; line-height: 1.55; }
h1 { border-bottom: 2px solid #333; padding-bottom: 6px; }
.summary { background: #eef; padding: 12px; border-radius: 6px;
           margin-bottom: 20px; font-size: 14px; }
.case { background: white; margin: 20px 0; padding: 20px;
        border: 1px solid #ddd; border-radius: 8px; }
.case.divergent { border-left: 6px solid #c33; }
.case-header { font-size: 20px; font-weight: bold; margin-bottom: 4px; }
.uid { color: #888; font-family: monospace; font-size: 12px; }
.badges { margin: 8px 0; }
.badge { display: inline-block; padding: 3px 8px; border-radius: 3px;
         margin-right: 5px; font-size: 11px; font-family: monospace;
         color: white; }
.badge-human { background: #666; }
.badge-judge { background: #06c; }
.badge-sev-severe { background: #c00; }
.badge-sev-moderate { background: #e80; }
.badge-sev-borderline { background: #a80; }
.badge-sev-clean { background: #060; }
.instruction { background: #f4f4f4; padding: 10px 12px; margin: 8px 0;
               border-left: 3px solid #4a90e2; font-size: 13px; }
.human-note { padding: 8px; background: #ffe0e0;
              border-left: 3px solid #c33; font-size: 13px; margin: 6px 0; }
.judge-notes { padding: 8px; background: #e0f0ff;
              border-left: 3px solid #06c; font-size: 13px; margin: 6px 0; }
.images { display: flex; gap: 16px; margin: 12px 0; }
.image-col { flex: 1; }
.image-col img { max-width: 100%; height: auto; border: 1px solid #ccc;
                 border-radius: 4px; }
.image-col .label { font-weight: bold; margin-bottom: 4px; font-size: 12px;
                    color: #555; }
.dp-table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }
.dp-table th, .dp-table td { border: 1px solid #ddd; padding: 6px 10px;
                             text-align: left; vertical-align: top; }
.dp-table th { background: #f0f0f0; }
.dp-table td.score { text-align: center; font-weight: bold; font-family: monospace; }
.score-bad { background: #fee; color: #c00; }
.score-mid { background: #ffe; color: #a80; }
.score-good { background: #efe; color: #060; }
.decision-box { margin-top: 16px; padding: 12px; background: #fff8dc;
                border-left: 3px solid #ea0; }
.decision-box label { display: inline-block; margin-right: 20px; cursor: pointer;
                      font-size: 14px; }
.decision-box input[type="radio"] { margin-right: 5px; }
.rationale-input { width: 100%; min-height: 60px; padding: 8px; margin-top: 8px;
                   font-family: -apple-system, "PingFang SC", sans-serif;
                   font-size: 13px; border: 1px solid #ea0; border-radius: 3px;
                   background: white; outline: none; white-space: pre-wrap; }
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
.floating-controls button.secondary { background: #666; border-color: #666; }
.toc { background: white; padding: 12px; border: 1px solid #ddd;
       border-radius: 6px; margin-bottom: 20px; font-size: 13px; }
.toc a { text-decoration: none; color: #06c; }
"""


def score_cell(score):
    if score is None:
        return '<td class="score">?</td>'
    css = "score-bad" if score <= 4 else ("score-mid" if score <= 6 else "score-good")
    return f'<td class="score {css}">{score}</td>'


def render_dp_rows(dp_scores):
    rows = []
    for dp in sorted(dp_scores, key=lambda x: x.get('score', 10)):
        dp_id = html_stdlib.escape(dp.get('dp_id', ''))
        score = dp.get('score')
        band = dp.get('score_band', ['?', '?'])
        evidence = html_stdlib.escape(str(dp.get('evidence', '')))
        rule = html_stdlib.escape(str(dp.get('triggered_rule', '')))
        rows.append(f'<tr><td>{dp_id}</td>{score_cell(score)}'
                    f'<td>[{band[0]}, {band[1]}]</td>'
                    f'<td>{evidence}</td><td>{rule}</td></tr>')
    return "\n".join(rows)


def render_case(idx, r, ann, mirror_root, http_root, http_port):
    uid = r['uid']
    op = r.get('op', '?')
    src_rel = resolve_src(uid, mirror_root)
    tgt_rel = resolve_tgt(uid, op, mirror_root)
    src_html = (f'<img src="http://{http_root}:{http_port}/{src_rel}" alt="src">'
                if src_rel else '<i>(src missing)</i>')
    tgt_html = (f'<img src="http://{http_root}:{http_port}/{tgt_rel}" alt="tgt">'
                if tgt_rel else '<i>(tgt missing)</i>')

    human_v = ann.get('manual_verdict', '?')
    judge_v = r.get('verdict_by_min_target', '?')
    sev = r.get('severity', '?')
    min_score = r.get('min_score', '?')
    min_band = r.get('min_score_band', ['?', '?'])

    badges = [
        f'<span class="badge badge-human">human={human_v}</span>',
        f'<span class="badge badge-judge">v4={judge_v}</span>',
        f'<span class="badge badge-sev-{sev}">sev={sev}</span>',
        f'<span class="badge" style="background:#333">min={min_score} band=[{min_band[0]},{min_band[1]}]</span>',
    ]
    for c in ann.get('manual_causes', []) or []:
        badges.append(f'<span class="badge" style="background:#a06">{c}</span>')

    instruction = html_stdlib.escape(ann.get('instruction', ''))
    human_note = html_stdlib.escape(ann.get('manual_note', '').strip()) or '<i>(empty)</i>'
    v4_notes = html_stdlib.escape(r.get('notes', '')) or '<i>(none)</i>'

    dp_rows = render_dp_rows(r.get('dp_scores', []))

    return f'''
<div class="case divergent" id="case-{idx}">
  <div class="case-header">#{idx} {op}: <span class="uid">{uid}</span></div>
  <div class="badges">{"".join(badges)}</div>
  <div class="instruction"><b>Instruction</b>: {instruction}</div>
  <div class="human-note"><b>Human note</b>: {human_note}</div>
  <div class="judge-notes"><b>V4 notes</b>: {v4_notes}</div>
  <div class="images">
    <div class="image-col"><div class="label">SOURCE</div>{src_html}</div>
    <div class="image-col"><div class="label">TARGET</div>{tgt_html}</div>
  </div>
  <table class="dp-table">
    <tr><th>DP</th><th>Score</th><th>Band</th><th>Evidence</th><th>Rule</th></tr>
    {dp_rows}
  </table>
  <div class="decision-box">
    <b>你的判断</b> (谁对? — 选一个最贴切的):
    <br><br>
    <label><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="v4">
      <b>agent 对</b> (verdict + 主要 evidence 都对, annotations 该更新)</label><br>
    <label><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="human">
      <b>人工 (annotations) 对</b> (agent 判错, 找到不该找的问题)</label><br>
    <label><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="v4_verdict_bad_evidence">
      <b>agent verdict 对, evidence 差</b> (verdict 巧合对, 理由是幻觉/无关)</label><br>
    <label><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="annotations_stale">
      <b>annotations 老了</b> (我改主意了 — 看到 agent 找的新问题后想改判)</label><br>
    <label><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="sop_gap">
      <b>SOP 缺规则</b> (agent 按现规则走, 但规则本身该改; 明确 v4.9 待办)</label><br>
    <label><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="both">
      <b>都对 (边界)</b> (分数在 5-7 之间, 两侧都能接受)</label><br>
    <label><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="neither">
      <b>都不对</b> (真值在别处)</label><br>
    <label style="color: #c00;"><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="delete">
      <b>删除</b> (这个例子本身很差 — 图/指令歧义/annotations 明显错等, 该从数据集去掉)</label><br>
    <label style="color: #b06000;"><input type="radio" name="verdict-{idx}" data-uid="{uid}" value="unverifiable">
      <b>无法判断</b> (⚠️ 慎用: 只有仔细看过每处 evidence 都还是无法确认是幻觉还是真变化时才用; 不能用来偷懒跳过)</label>
    <div class="rationale-input" contenteditable="true"
         data-uid="{uid}"
         data-placeholder="Rationale (强烈建议写, 帮我定位 v4.9 该改哪里; delete/unverifiable 时写为什么)..."></div>
  </div>
</div>'''


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--judge", type=Path, required=True)
    p.add_argument("--ann", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mirror-root", type=Path,
                   default=Path("/Users/zhuxiangru/Documents/workspace/_smoke_mirror"))
    p.add_argument("--http-root", default="localhost")
    p.add_argument("--http-port", type=int, default=8899)
    p.add_argument("--title", default="V4 smoke2 divergence review")
    args = p.parse_args(argv)

    rows = [json.loads(l) for l in args.judge.read_text().splitlines() if l.strip()]
    anns = {a['uid']: a for a in json.loads(args.ann.read_text())}

    parts = ['<!doctype html><html><head><meta charset="utf-8">']
    parts.append(f'<title>{html_stdlib.escape(args.title)}</title>')
    parts.append(f'<style>{CSS}</style></head><body>')
    parts.append(f'<h1>{html_stdlib.escape(args.title)}</h1>')
    parts.append(f'<div class="summary">'
                 f'<b>{len(rows)} cases</b>. '
                 f'Serve mirror: <code>cd {args.mirror_root} && '
                 f'python3 -m http.server {args.http_port}</code>'
                 f'</div>')

    toc = []
    for idx, r in enumerate(rows, 1):
        toc.append(f'<a href="#case-{idx}">#{idx} {r.get("op","?")} '
                   f'<span class="uid">{r["uid"]}</span></a>')
    parts.append(f'<div class="toc">{"<br>".join(toc)}</div>')

    for idx, r in enumerate(rows, 1):
        ann = anns.get(r['uid'], {})
        parts.append(render_case(idx, r, ann, args.mirror_root, args.http_root, args.http_port))

    parts.append('''
<div class="floating-controls">
  <span id="stat">0 / 0 decided</span>
  <button onclick="exportDecisions()">Export JSON</button>
  <button onclick="clearAll()" class="secondary">Clear</button>
</div>
<script>
const STORAGE_KEY = "v4_smoke_decisions_" + (window.location.pathname.split('/').pop() || 'default');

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
  const uids = new Set();
  Object.keys(data).forEach(k => {
    if (data[k] && data[k].verdict) uids.add(k);
  });
  const total = document.querySelectorAll('.case').length;
  document.getElementById("stat").textContent = uids.size + " / " + total + " decided";
}

function init() {
  const stored = loadStored();
  document.querySelectorAll('input[type="radio"]').forEach(radio => {
    const uid = radio.dataset.uid;
    if (stored[uid] && stored[uid].verdict === radio.value) radio.checked = true;
    radio.addEventListener("change", () => {
      const data = loadStored();
      if (!data[uid]) data[uid] = {};
      data[uid].verdict = radio.value;
      saveStored(data);
    });
  });
  document.querySelectorAll('.rationale-input').forEach(el => {
    const uid = el.dataset.uid;
    if (stored[uid] && stored[uid].rationale) el.textContent = stored[uid].rationale;
    el.addEventListener("input", () => {
      const data = loadStored();
      if (!data[uid]) data[uid] = {};
      data[uid].rationale = el.textContent.trim();
      saveStored(data);
    });
  });
  updateStat();
}

function exportDecisions() {
  const data = loadStored();
  const rows = [];
  document.querySelectorAll('.case').forEach(c => {
    const uid = c.querySelector('input[type="radio"]').dataset.uid;
    const d = data[uid] || {};
    if (d.verdict || d.rationale) rows.push({uid, ...d});
  });
  if (rows.length === 0) { alert("Nothing decided yet."); return; }
  const blob = new Blob([JSON.stringify(rows, null, 2)], {type: "application/json"});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = "v4_smoke_decisions_" + Date.now() + ".json";
  a.click();
  URL.revokeObjectURL(url);
}

function clearAll() {
  if (!confirm("Clear all decisions?")) return;
  localStorage.removeItem(STORAGE_KEY);
  document.querySelectorAll('input[type="radio"]').forEach(r => r.checked = false);
  document.querySelectorAll('.rationale-input').forEach(el => el.textContent = "");
  updateStat();
}

init();
</script>
</body></html>
''')

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(parts))
    print(f"wrote {len(rows)} cases to {args.out} ({args.out.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
