"""把 /tmp/error_review.json 渲染成 HTML review 页面 (带 src/tgt 图对照 + Judge 证据).
Usage: python3 sampling_and_filter/rubric_learning_v5/scripts/gen_error_review_html.py
"""
import json, html
from pathlib import Path

data = json.load(open("/tmp/error_review.json"))
OUT = Path("/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning_v5/rounds/round3/error_review_iou03.html")

def esc(x): return html.escape(str(x)) if x is not None else ""
def img(path, label):
    if not path: return f"<div class='noimg'>{label}: 无路径</div>"
    return f"<figure><img src='file://{esc(path)}'><figcaption>{label}</figcaption></figure>"

parts = ["""<!DOCTYPE html><html lang=zh><head><meta charset=utf-8>
<title>错误归因 review (IoU=0.3 train96)</title><style>
body{font-family:-apple-system,sans-serif;margin:0;padding:20px;background:#f5f5f5;color:#222}
h1{font-size:20px} h2{font-size:17px;margin-top:30px;border-bottom:2px solid #888;padding-bottom:4px}
.case{background:#fff;border-radius:8px;padding:14px 16px;margin:14px 0;box-shadow:0 1px 4px rgba(0,0,0,.1)}
.hd{font-weight:bold;font-size:15px}
.tag{display:inline-block;padding:1px 7px;border-radius:4px;font-size:12px;margin-left:6px}
.fp{background:#fde8e8;color:#c0392b} .fn{background:#e8f0fe;color:#1a56db}
.imgs{display:flex;gap:12px;margin:10px 0}
figure{margin:0} img{max-width:340px;max-height:260px;border:1px solid #ccc;border-radius:4px}
figcaption{font-size:12px;text-align:center;color:#666}
.meta{font-size:13px;color:#444;line-height:1.6}
.judge{background:#fff8e1;border-left:3px solid #f39c12;padding:8px 10px;margin:8px 0;font-size:13px;border-radius:0 4px 4px 0}
.roilist{font-size:12px;border-collapse:collapse;width:100%;margin-top:6px}
.roilist td,.roilist th{border:1px solid #ddd;padding:3px 6px;text-align:left}
.roilist th{background:#eee}
.vio{color:#c0392b;font-weight:bold} .nochg{color:#27ae60}
.k{color:#888}
</style></head><body>
<h1>错误归因 review — IoU=0.3, train96, Detector/Judge=gpt-5.4</h1>
<p class=meta>你逐个确认: FP=Judge是否真的误判了背景; FN=缺陷是否真的没被任何ROI抓到。</p>
"""]

# ---- FP 组 ----
parts.append(f"<h2>A组 FP — 好图被判坏 ({len(data['fp'])}个): DP4_preserve/P 被 Judge 判 certain violation</h2>")
parts.append("<p class=meta>问: Judge 判的这个背景 violation 是真的吗? 还是 diffusion 轻微重绘被误判?</p>")
for i,c in enumerate(data['fp'],1):
    parts.append(f"""<div class='case'>
<div class='hd'>{i}. {esc(c['uid'])} <span class='tag fp'>FP</span> op={esc(c['op'])} | GT=pass 判=fail (min_score={esc(c['min_score'])})</div>
<div class='meta'><span class=k>指令:</span> {esc(c['instr'])}<br>
<span class=k>人工causes:</span> {esc(c['causes'])} <span class=k>note:</span> {esc(c['note'])}</div>
<div class='imgs'>{img(c['src'],'src原图')}{img(c['tgt'],'tgt编辑后')}</div>
<div class='judge'><b>driver ROI:</b> {esc(c['driver_label'])} (bbox={esc(c['driver_bbox'])})<br>
<b>Judge:</b> {esc(c['judge_verdict'])}/{esc(c['judge_cert'])}<br>
<b>观察:</b> {esc(c['judge_obs'])}<br>
<b>理由:</b> {esc(c['judge_reason'])}</div>
</div>""")

# ---- FN 组 ----
parts.append(f"<h2>B组 FN — 坏图被判好 ({len(data['fn'])}个): 全场无ROI判violation</h2>")
parts.append("<p class=meta>问: 缺陷区被Detector框出了吗? 若框了, Judge为何判no_change? (重点看causes对应的区域)</p>")
for i,c in enumerate(data['fn'],1):
    rows = "".join(
        f"<tr><td>{esc(r['label'])[:40]}</td><td>{esc(r['dp'])}</td><td>{esc(r['mpf'])}</td>"
        f"<td class='{'vio' if r['verdict']=='violation' else 'nochg'}'>{esc(r['verdict'])}</td>"
        f"<td>{esc(r['obs'])[:80]}</td></tr>"
        for r in c['rois'])
    parts.append(f"""<div class='case'>
<div class='hd'>{i}. {esc(c['uid'])} <span class='tag fn'>FN</span> op={esc(c['op'])} | GT=fail 判=pass | {esc(c['n_roi'])} ROIs</div>
<div class='meta'><span class=k>指令:</span> {esc(c['instr'])}<br>
<span class=k>人工causes(真缺陷类型):</span> <b>{esc(c['causes'])}</b> <span class=k>note:</span> {esc(c['note'])}</div>
<div class='imgs'>{img(c['src'],'src原图')}{img(c['tgt'],'tgt编辑后')}</div>
<table class='roilist'><tr><th>ROI label</th><th>DP</th><th>M/P/F</th><th>verdict</th><th>观察</th></tr>{rows}</table>
</div>""")

parts.append("</body></html>")
OUT.write_text("".join(parts))
print(f"生成: {OUT}")
print(f"打开: open '{OUT}'")
