"""Render 41-UID annotations review HTML.

For each UID show:
  - src + tgt images (with paths resolved for Mac local mirror)
  - instruction / op / subset
  - all v4.x predictions (v4.9 smoke, v4.8.2, v4.10 train96, v4.10 test264)
  - all audit history (verdict + rationale from each round)
  - current annotations value
  - 4-choice radio: pass / fail / unverifiable / delete
  - notes field for optional rationale

Export saves JSON to Downloads.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.render_annotations_review
"""
from __future__ import annotations
import json
import html
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

INPUT = Path('/tmp/annotations_review_todo_113.json')
OUT = ROOT / "rubric_learning_v5/rounds/round3/annotations_review_113.html"

# Image paths
PICO_SRC_ROOT = Path(
    "/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/"
    "t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images"
)
GIE_SRC_ROOT = Path(
    "/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/"
    "t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico"
)
TGT_ROOT = Path(
    "/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/"
    "t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs"
)


def resolve_paths(uid: str, op: str, source_subset: str) -> tuple[str, str] | tuple[None, None]:
    if uid.startswith("pico_"):
        src = PICO_SRC_ROOT / f"{uid}.jpg"
        if not src.exists():
            return None, None
    else:
        # try candidates
        candidates = []
        if source_subset:
            candidates.append(source_subset.replace("/", "_"))
        candidates.extend(["omniedit_complex", "omniedit_original", "omniedit_rewrite", "omniedit"])
        src = None
        for cand in candidates:
            p = GIE_SRC_ROOT / cand / f"{uid}.jpg"
            if p.exists():
                src = p
                break
        if src is None:
            hits = list(GIE_SRC_ROOT.glob(f"*/{uid}.jpg"))
            if hits:
                src = hits[0]
            else:
                return None, None

    tgt = TGT_ROOT / op / "attempts/generator/gpt-image-2/round0/png" / f"{uid}.png"
    if not tgt.exists():
        return None, None
    return str(src), str(tgt)


def build_card_html(idx: int, entry: dict) -> str:
    uid = entry['uid']
    op = entry.get('op', '?')
    instr = entry.get('instruction', '?')
    subset = entry.get('source_subset', '')
    ann_cur = entry.get('annotations_current', '?')
    ann_orig = entry.get('annotations_original', '?')
    was_flipped = entry.get('was_flipped', False)
    flip_reason = entry.get('flip_reason','')
    flip_badge = ''
    if was_flipped:
        flip_badge = (f'<span class="flip-badge" title="{html.escape(flip_reason)}">'
                      f'已翻转 ({html.escape(str(ann_orig))}→{html.escape(str(ann_cur))})</span>')
    elif ann_cur != ann_orig:
        flip_badge = f'<span class="flip-badge">unknown flip ({ann_orig}→{ann_cur})</span>'
    else:
        flip_badge = '<span class="no-flip-badge">未翻转</span>'

    src_path, tgt_path = resolve_paths(uid, op, subset)
    if not src_path:
        img_block = f'<div class="err">图片路径未找到 (uid={uid}, op={op}, subset={subset})</div>'
    else:
        img_block = f'''
        <div class="images">
          <div><h4>SRC ({Path(src_path).name})</h4><img src="file://{src_path}" loading="lazy"/></div>
          <div><h4>TGT ({Path(tgt_path).name})</h4><img src="file://{tgt_path}" loading="lazy"/></div>
        </div>
        '''

    # Predictions table
    preds = entry.get('predictions', {})
    if preds:
        pred_rows = []
        for ver, p in preds.items():
            if p is None: continue
            pred_rows.append(
                f'<tr><td><b>{html.escape(ver)}</b></td>'
                f'<td>{html.escape(str(p.get("verdict","?")))}</td>'
                f'<td>{p.get("min_score","?")}</td>'
                f'<td>{html.escape(str(p.get("severity","")))}</td></tr>'
            )
        pred_html = (
            '<table class="preds"><thead><tr><th>version</th><th>verdict</th>'
            '<th>min</th><th>severity</th></tr></thead><tbody>'
            + ''.join(pred_rows) + '</tbody></table>'
        )
    else:
        pred_html = '<div class="muted">(no predictions)</div>'

    # Audit history
    audits = entry.get('audit_history', [])
    audit_html_rows = []
    for a in audits:
        rat = html.escape(a.get('rationale', '')).replace('\n', '<br/>')
        audit_html_rows.append(
            f'<div class="audit-row">'
            f'<span class="audit-file">{html.escape(a["file"][-30:])}</span> '
            f'<span class="audit-verdict verdict-{html.escape(a["verdict"] or "unknown")}">'
            f'{html.escape(a["verdict"] or "?")}</span>'
            f'<div class="audit-rat">{rat if rat else "<i>(no rationale)</i>"}</div>'
            f'</div>'
        )
    audit_html = ''.join(audit_html_rows) if audit_html_rows else '<i>(no audit records)</i>'

    # Agent evidence (v4.10 preferred, else latest)
    ev_ver = None
    for cand in ('v4_10_train96', 'v4_10_test264', 'v4_9_smoke5b', 'v4_8_2_train96'):
        if cand in preds and preds[cand]:
            ev_ver = cand; break
    ev_html = ''
    if ev_ver:
        dps = preds[ev_ver].get('dp_scores') or []
        rows = []
        for d in dps:
            if d.get('score', 10) >= 8: continue  # skip clean DPs
            rows.append(f'<tr><td>{html.escape(d.get("dp_id","?"))}</td>'
                        f'<td>{d.get("score","?")}</td>'
                        f'<td>{len(d.get("evidence_items") or [])}</td></tr>')
        if rows:
            ev_html = (f'<details><summary>{ev_ver} 里 score&lt;8 的 DP evidence</summary>'
                       '<table class="evidence"><thead><tr><th>DP</th><th>score</th>'
                       '<th>#evidence</th></tr></thead><tbody>'
                       + ''.join(rows) + '</tbody></table></details>')

    return f'''
    <div class="card" id="card-{idx}" data-uid="{html.escape(uid)}">
      <div class="header">
        <span class="idx">#{idx+1}</span>
        <b>{html.escape(uid)}</b>
        <span class="op">{html.escape(op)}</span>
        <span class="subset">{html.escape(subset)}</span>
        <span class="ann">当前 annotations: <b>{html.escape(ann_cur or "?")}</b>
          {flip_badge}</span>
      </div>
      <div class="instr"><b>指令:</b> {html.escape(instr)}</div>
      {img_block}
      <div class="section">
        <h3>Agent 各版本判决</h3>
        {pred_html}
        {ev_html}
      </div>
      <div class="section">
        <h3>Audit 历史</h3>
        {audit_html}
      </div>
      <div class="section decision-block">
        <h3>你的决定</h3>
        <div class="options">
          <label><input type="radio" name="d{idx}" value="pass" onclick="save({idx})"/> pass</label>
          <label><input type="radio" name="d{idx}" value="fail" onclick="save({idx})"/> fail</label>
          <label><input type="radio" name="d{idx}" value="unverifiable" onclick="save({idx})"/> unverifiable</label>
          <label><input type="radio" name="d{idx}" value="delete" onclick="save({idx})"/> delete</label>
        </div>
        <textarea placeholder="备注 (可选)" oninput="save({idx})" rows="2"></textarea>
      </div>
    </div>
    '''


def main():
    todo = json.load(INPUT.open())
    print(f"loading {len(todo)} UIDs to review")

    cards_html = '\n'.join(build_card_html(i, e) for i, e in enumerate(todo))

    # Ensure key UIDs (audit-explicit v4 flip candidates) are highlighted
    all_uids = json.dumps([e['uid'] for e in todo], ensure_ascii=False)

    style = '''
        body { font-family: -apple-system, sans-serif; max-width: 1200px; margin: 20px auto; padding: 0 20px; }
        .card { border: 1px solid #ccc; margin: 20px 0; padding: 16px; border-radius: 8px; background: #fafafa; }
        .header { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
        .idx { color: #999; font-weight: bold; }
        .op { background: #e3f2fd; padding: 2px 8px; border-radius: 4px; font-size: 0.9em; }
        .subset { color: #666; font-size: 0.85em; }
        .ann { margin-left: auto; color: #333; font-size: 0.9em; }
        .instr { padding: 8px; background: #fff8e1; border-left: 3px solid #ffb300; margin: 8px 0; }
        .images { display: flex; gap: 12px; margin: 12px 0; }
        .images div { flex: 1; }
        .images img { width: 100%; border: 1px solid #ccc; border-radius: 4px; }
        .section { margin: 12px 0; }
        .section h3 { margin: 8px 0; font-size: 1em; }
        table.preds, table.evidence { border-collapse: collapse; width: 100%; font-size: 0.9em; }
        table.preds th, table.preds td, table.evidence th, table.evidence td {
            border: 1px solid #ddd; padding: 4px 8px; text-align: left;
        }
        table.preds th, table.evidence th { background: #f0f0f0; }
        .audit-row { border-left: 2px solid #64b5f6; padding: 6px 10px; margin: 4px 0; background: #fff; font-size: 0.9em; }
        .audit-file { color: #999; font-family: monospace; font-size: 0.85em; }
        .audit-verdict { padding: 1px 6px; border-radius: 3px; font-weight: bold; margin-left: 8px; }
        .verdict-v4 { background: #c8e6c9; }
        .verdict-annotations_stale { background: #c8e6c9; }
        .verdict-v4_verdict_bad_evidence { background: #c8e6c9; }
        .verdict-human { background: #ffcdd2; }
        .verdict-both { background: #fff9c4; }
        .verdict-neither { background: #eceff1; }
        .verdict-delete { background: #bcaaa4; color: white; }
        .verdict-unverifiable { background: #ce93d8; color: white; }
        .audit-rat { margin-top: 4px; color: #333; }
        .decision-block { background: #fff; padding: 12px; border: 2px solid #4caf50; border-radius: 6px; }
        .options label { margin-right: 16px; cursor: pointer; }
        textarea { width: 100%; margin-top: 6px; padding: 6px; }
        .err { color: red; font-style: italic; }
        .muted { color: #999; font-style: italic; }
        .flip-badge { background: #ffc107; color: #000; padding: 2px 8px; border-radius: 4px;
                     font-size: 0.85em; font-weight: bold; margin-left: 8px; cursor: help; }
        .no-flip-badge { background: #eceff1; color: #666; padding: 2px 8px; border-radius: 4px;
                        font-size: 0.85em; margin-left: 8px; }

        #controls { position: sticky; top: 0; background: white; padding: 12px 0;
                    border-bottom: 1px solid #ccc; z-index: 100; }
        #controls button { padding: 8px 16px; margin-right: 8px; cursor: pointer; }
        #status { color: #666; }
        details { margin: 8px 0; }
        summary { cursor: pointer; padding: 4px; background: #eee; border-radius: 4px; }
    '''

    js = '''
        const uids = ''' + all_uids + ''';
        const N = uids.length;
        const KEY = 'annotations_review_113_' + N;

        function loadState() {
            const raw = localStorage.getItem(KEY);
            return raw ? JSON.parse(raw) : {};
        }
        function saveState(state) {
            localStorage.setItem(KEY, JSON.stringify(state));
        }
        function save(idx) {
            const state = loadState();
            const card = document.getElementById('card-' + idx);
            const selected = card.querySelector('input[type=radio]:checked');
            const notes = card.querySelector('textarea').value;
            const uid = card.dataset.uid;
            if (selected || notes) {
                state[uid] = { verdict: selected ? selected.value : null, rationale: notes };
            } else {
                delete state[uid];
            }
            saveState(state);
            updateStatus();
        }
        function updateStatus() {
            const state = loadState();
            const filled = Object.keys(state).length;
            document.getElementById('status').textContent =
                filled + ' / ' + N + ' answered';
        }
        function restore() {
            const state = loadState();
            for (let i = 0; i < N; i++) {
                const uid = uids[i];
                if (!state[uid]) continue;
                const card = document.getElementById('card-' + i);
                if (state[uid].verdict) {
                    const radio = card.querySelector(`input[value="${state[uid].verdict}"]`);
                    if (radio) radio.checked = true;
                }
                if (state[uid].rationale) {
                    card.querySelector('textarea').value = state[uid].rationale;
                }
            }
            updateStatus();
        }
        function exportJSON() {
            const state = loadState();
            const result = [];
            for (let i = 0; i < N; i++) {
                const uid = uids[i];
                if (state[uid]) result.push({ uid, ...state[uid] });
            }
            const blob = new Blob([JSON.stringify(result, null, 2)], {type:'application/json'});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            const ts = Math.floor(Date.now()/1000);
            a.href = url; a.download = 'annotations_review_113_decisions_' + ts + '.json';
            a.click();
            URL.revokeObjectURL(url);
        }
        function reset() {
            if (confirm('Clear all answers?')) {
                localStorage.removeItem(KEY);
                location.reload();
            }
        }
        window.onload = restore;
    '''

    total = len(todo)
    html_out = f'''<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Annotations review (41 UIDs)</title>
<style>{style}</style></head><body>
<div id="controls">
  <h1 style="margin:0">Annotations review — 113 条已 audit 过的 UID 统一标注</h1>
  <p>4 选一 (pass / fail / unverifiable / delete). 你的选择自动存本地. 完成后点 "Export JSON" 下载.
     <b>已翻转</b>徽章表示 annotations 已经被更新过; <b>未翻转</b>表示当前 annotations 是原值.</p>
  <button onclick="exportJSON()">📥 Export JSON</button>
  <button onclick="reset()">🗑 Reset all</button>
  <span id="status">0 / {total} answered</span>
</div>
{cards_html}
<script>{js}</script>
</body></html>'''

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html_out)
    kb = OUT.stat().st_size // 1024
    print(f"wrote {OUT} ({kb} KB, {total} cards)")


if __name__ == "__main__":
    main()
