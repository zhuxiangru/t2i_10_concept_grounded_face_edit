"""Quality-tier annotation HTML for wrong18.

4-choice (scheme C, tier-bound-to-pass/fail): clean-pass / border-pass / moderate-fail / severe-fail.
Shows current pass/fail label alongside v5 verdict+severity+driver DP evidence.
"""
from __future__ import annotations
import json
import html
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED = ARCHIVE / "rounds/round2/blinded_input_v4_9_wrong18.jsonl"
ANNS = ARCHIVE / "rounds/round2/annotations_updated.json"
V5 = ROOT / "rubric_learning_v6/rounds/round3/v5_wrong18.jsonl"
OUT = ROOT / "rubric_learning_v6/rounds/round3/quality_tier_wrong18.html"

PICO_SRC_ROOT = Path("/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images")
GIE_SRC_ROOT = Path("/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico")
TGT_ROOT = Path("/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs")


def resolve_paths(uid, op, subset):
    if uid.startswith("pico_"):
        src = PICO_SRC_ROOT / f"{uid}.jpg"
        if not src.exists():
            return None, None
    else:
        candidates = []
        if subset:
            candidates.append(subset.replace("/", "_"))
            candidates.append(subset)
        candidates.extend(["omniedit_complex", "omniedit_original", "omniedit_rewrite", "omniedit"])
        src = None
        for c in candidates:
            p = GIE_SRC_ROOT / c / f"{uid}.jpg"
            if p.exists():
                src = p; break
        if src is None:
            hits = list(GIE_SRC_ROOT.glob(f"*/{uid}.jpg"))
            src = hits[0] if hits else None
        if src is None:
            return None, None
    tgt = TGT_ROOT / op / "attempts/generator/gpt-image-2/round0/png" / f"{uid}.png"
    if not tgt.exists():
        return None, None
    return str(src), str(tgt)


def main():
    wrong18 = [json.loads(l) for l in BLINDED.open() if l.strip()]
    anns = {a['uid']: a for a in json.load(ANNS.open())}
    v5 = {}
    for l in V5.open():
        if not l.strip(): continue
        d = json.loads(l)
        v5[d['uid']] = d

    cards = []
    for i, e in enumerate(wrong18):
        uid = e['uid']; op = e['op']; instr = e['instruction']; subset = e.get('source_subset', '')
        gt = anns.get(uid, {}).get('manual_verdict', '?')
        v5r = v5.get(uid, {})
        agg = v5r.get('aggregated', {})
        verdict = agg.get('verdict', '?')
        severity = agg.get('severity', '?')
        min_score = agg.get('min_score', '?')
        driver = agg.get('min_score_dp', '?')

        src, tgt = resolve_paths(uid, op, subset)
        img_block = (f'<div class="images"><div><h4>SRC</h4><img src="file://{src}" loading="lazy"/></div>'
                     f'<div><h4>TGT</h4><img src="file://{tgt}" loading="lazy"/></div></div>') if src else '<div class="err">img not found</div>'

        # DP evidence (score<10 only)
        dp_scores = agg.get('dp_scores', {})
        dp_evidence = agg.get('dp_evidence', {})
        ev_rows = []
        for dp, info in dp_scores.items():
            sc = info.get('score', 10)
            if sc >= 10: continue
            evs = dp_evidence.get(dp, [])
            ev_txt = '<br/>'.join(
                f'<i>{html.escape(x.get("label","?"))}</i>: {html.escape(x.get("verdict","?"))}/{html.escape(x.get("certainty","?"))} — {html.escape(x.get("observation","")[:180])}'
                for x in evs
            )
            ev_rows.append(f'<tr><td><b>{dp}</b></td><td>{sc}</td><td>{info.get("num_violations",0)}</td><td>{ev_txt}</td></tr>')
        ev_html = ('<table class="ev"><thead><tr><th>DP</th><th>score</th><th>#viol</th><th>evidence</th></tr></thead><tbody>' + ''.join(ev_rows) + '</tbody></table>') if ev_rows else '<i>(no DP<10)</i>'

        gt_badge = f'<span class="gt gt-{gt}">GT: {gt}</span>'
        v5_badge = f'<span class="v5 v5-{verdict}">v5: {verdict}/{severity} min={min_score} ({driver})</span>'

        cards.append(f'''
        <div class="card" id="card-{i}" data-uid="{html.escape(uid)}">
          <div class="header"><span class="idx">#{i+1}</span><b>{html.escape(uid)}</b>
            <span class="op">{html.escape(op)}</span>{gt_badge}{v5_badge}</div>
          <div class="instr"><b>指令:</b> {html.escape(instr)}</div>
          {img_block}
          <div class="section"><h3>v5 DP evidence (score&lt;10)</h3>{ev_html}</div>
          <div class="decision">
            <h3>质量档 (4-choice)</h3>
            <div class="options">
              <label><input type="radio" name="d{i}" value="clean_pass" onclick="save({i})"/> <b>clean-pass</b> 无 preserve 违反 (pass)</label>
              <label><input type="radio" name="d{i}" value="border_pass" onclick="save({i})"/> <b>border-pass</b> 有 subtle 渲染副作用, 宽容解释下 pass</label>
              <label><input type="radio" name="d{i}" value="moderate_fail" onclick="save({i})"/> <b>moderate-fail</b> 有语义级 preserve 违反 (fail)</label>
              <label><input type="radio" name="d{i}" value="severe_fail" onclick="save({i})"/> <b>severe-fail</b> target 没执行 / 整图重生成 (fail)</label>
            </div>
            <textarea placeholder="备注 (可选)" oninput="save({i})" rows="2"></textarea>
          </div>
        </div>
        ''')

    all_uids = json.dumps([e['uid'] for e in wrong18], ensure_ascii=False)
    total = len(wrong18)

    style = '''
        body { font-family: -apple-system, sans-serif; max-width: 1200px; margin: 20px auto; padding: 0 20px; }
        .card { border: 1px solid #ccc; margin: 20px 0; padding: 16px; border-radius: 8px; background: #fafafa; }
        .header { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
        .idx { color: #999; font-weight: bold; }
        .op { background: #e3f2fd; padding: 2px 8px; border-radius: 4px; font-size: 0.9em; }
        .gt { padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 0.9em; margin-left: auto; }
        .gt-pass { background: #c8e6c9; } .gt-fail { background: #ffcdd2; }
        .v5 { padding: 2px 8px; border-radius: 4px; font-size: 0.85em; background: #eceff1; }
        .v5-pass { background: #dcedc8; } .v5-fail, .v5-border-fail { background: #ffe0b2; }
        .instr { padding: 8px; background: #fff8e1; border-left: 3px solid #ffb300; margin: 8px 0; }
        .images { display: flex; gap: 12px; margin: 12px 0; }
        .images div { flex: 1; } .images img { width: 100%; border: 1px solid #ccc; border-radius: 4px; }
        .section h3 { margin: 8px 0; font-size: 1em; }
        table.ev { border-collapse: collapse; width: 100%; font-size: 0.85em; }
        table.ev th, table.ev td { border: 1px solid #ddd; padding: 4px 8px; text-align: left; vertical-align: top; }
        table.ev th { background: #f0f0f0; }
        .decision { background: #fff; padding: 12px; border: 2px solid #4caf50; border-radius: 6px; margin-top: 12px; }
        .options label { display: block; margin: 4px 0; cursor: pointer; }
        textarea { width: 100%; margin-top: 6px; padding: 6px; }
        .err { color: red; font-style: italic; }
        #controls { position: sticky; top: 0; background: white; padding: 12px 0; border-bottom: 1px solid #ccc; z-index: 100; }
        #controls button { padding: 8px 16px; margin-right: 8px; cursor: pointer; }
    '''

    js = '''
        const uids = ''' + all_uids + ''';
        const N = uids.length;
        const KEY = 'quality_tier_wrong18_v2_' + N;
        function loadState() { return JSON.parse(localStorage.getItem(KEY) || '{}'); }
        function saveState(s) { localStorage.setItem(KEY, JSON.stringify(s)); }
        function save(i) {
            const s = loadState();
            const card = document.getElementById('card-' + i);
            const sel = card.querySelector('input[type=radio]:checked');
            const notes = card.querySelector('textarea').value;
            const uid = card.dataset.uid;
            if (sel || notes) s[uid] = { tier: sel ? sel.value : null, rationale: notes };
            else delete s[uid];
            saveState(s); updateStatus();
        }
        function updateStatus() {
            const n = Object.keys(loadState()).length;
            document.getElementById('status').textContent = n + ' / ' + N + ' answered';
        }
        function restore() {
            const s = loadState();
            for (let i = 0; i < N; i++) {
                const u = uids[i]; if (!s[u]) continue;
                const card = document.getElementById('card-' + i);
                if (s[u].tier) { const r = card.querySelector(`input[value="${s[u].tier}"]`); if (r) r.checked = true; }
                if (s[u].rationale) card.querySelector('textarea').value = s[u].rationale;
            }
            updateStatus();
        }
        function exportJSON() {
            const s = loadState();
            const out = [];
            for (let i = 0; i < N; i++) { const u = uids[i]; if (s[u]) out.push({uid: u, ...s[u]}); }
            const blob = new Blob([JSON.stringify(out, null, 2)], {type:'application/json'});
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = 'quality_tier_wrong18_' + Math.floor(Date.now()/1000) + '.json';
            a.click();
        }
        function reset() { if (confirm('Clear all?')) { localStorage.removeItem(KEY); location.reload(); } }
        window.onload = restore;
    '''

    html_out = f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Quality-tier wrong18</title><style>{style}</style></head><body>
<div id="controls">
  <h1 style="margin:0">Quality-tier annotation — wrong18 (18 UIDs)</h1>
  <p>4-tier (scheme C, 每档绑定 pass/fail 一侧): <b>clean-pass</b> / <b>border-pass</b> / <b>moderate-fail</b> / <b>severe-fail</b>. 用于测量 v5 severity 对齐度.</p>
  <button onclick="exportJSON()">📥 Export JSON</button>
  <button onclick="reset()">🗑 Reset</button>
  <span id="status">0 / {total} answered</span>
</div>
{''.join(cards)}
<script>{js}</script></body></html>'''

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html_out)
    print(f"wrote {OUT} ({OUT.stat().st_size//1024} KB, {total} cards)")


if __name__ == "__main__":
    main()
