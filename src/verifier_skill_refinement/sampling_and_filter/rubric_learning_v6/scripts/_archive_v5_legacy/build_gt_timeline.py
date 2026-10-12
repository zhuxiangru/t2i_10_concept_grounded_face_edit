"""构建每个 uid 的 GT 标注历史时间线, 取最后确认, 冲突输出 HTML.

数据源: 所有含 manual_verdict 的 annotations 快照 (按 mtime 升序).
对每个 uid: 记录它的 verdict 在时间线上的变化序列.
- 无变化(所有快照一致) → 直接采纳, 无冲突.
- 有变化 → 冲突, 输出每个值 + 首次出现时间, 让用户确认.
最后确认 = 时间线上最新快照里的值 (但冲突case需人工裁定).
"""
import json, glob, os, datetime, html
from pathlib import Path

BASE = Path("/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning_archive/rounds")
OUT_HTML = Path("/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning_v6/rounds/round3/gt_conflict_review.html")

# 收集所有含 manual_verdict 的快照, 按 mtime 升序
files = []
for pat in ["round0/annotations*.json", "round1/annotations*.json", "round2/annotations*.json"]:
    for f in glob.glob(str(BASE / pat)):
        if "flip_proposals" in f: continue
        try:
            d = json.load(open(f))
            if any(isinstance(r, dict) and r.get("manual_verdict") for r in d):
                files.append(f)
        except: pass
files = sorted(set(files), key=os.path.getmtime)

def fmt_t(f): return datetime.datetime.fromtimestamp(os.path.getmtime(f)).strftime("%Y-%m-%d %H:%M")

# 每个 uid 的时间线: [(time, verdict, note, causes, src_file), ...]
timeline = {}
meta = {}  # uid -> (op, instruction, src/tgt via later)
for f in files:
    t = fmt_t(f); base = os.path.basename(f)
    for r in json.load(open(f)):
        if not (isinstance(r, dict) and r.get("uid") and r.get("manual_verdict")): continue
        uid = r["uid"]
        timeline.setdefault(uid, []).append((t, r["manual_verdict"], r.get("manual_note",""), str(r.get("manual_causes","")), base))
        meta[uid] = (r.get("op"), r.get("instruction"))

# 分类: 无冲突(所有verdict相同) vs 冲突(出现过不同verdict)
no_conflict = {}   # uid -> verdict (最后确认)
conflict = {}      # uid -> timeline
for uid, tl in timeline.items():
    verdicts = [x[1] for x in tl]
    last = verdicts[-1]
    if len(set(verdicts)) == 1:
        no_conflict[uid] = last
    else:
        conflict[uid] = tl

print(f"总 uid: {len(timeline)}")
print(f"无冲突(历史一致): {len(no_conflict)}")
print(f"有冲突(标注变化过): {len(conflict)}")

# 输出无冲突的权威GT (先存, 冲突的等用户确认后再合并)
auth = dict(no_conflict)
Path("/tmp/gt_no_conflict.json").write_text(json.dumps(auth, ensure_ascii=False, indent=2))

# 冲突 HTML
def esc(x): return html.escape(str(x)) if x is not None else ""
parts = ["""<!DOCTYPE html><html lang=zh><head><meta charset=utf-8><title>GT冲突确认</title>
<style>body{font-family:-apple-system,sans-serif;margin:0;padding:20px;background:#f5f5f5}
h1{font-size:19px} .case{background:#fff;border-radius:8px;padding:12px 16px;margin:12px 0;box-shadow:0 1px 4px rgba(0,0,0,.1)}
.uid{font-weight:bold;font-size:14px} .instr{font-size:12px;color:#555;margin:4px 0}
table{border-collapse:collapse;width:100%;margin-top:8px;font-size:13px}
td,th{border:1px solid #ddd;padding:4px 8px;text-align:left} th{background:#eee}
.pass{color:#27ae60;font-weight:bold} .fail{color:#c0392b;font-weight:bold} .delete{color:#888} .skip{color:#888}
.last{background:#fff8e1} .note{font-size:11px;color:#777;max-width:400px}
</style></head><body>
<h1>GT 冲突确认 — 同一 id 在不同时间标注了不同结果</h1>
<p style=font-size:13px>每个 case 列出标注历史(时间升序)。最后一行=最新快照的值(黄色)。请确认每个 id 你认可的最终 GT。</p>
"""]
for uid in sorted(conflict):
    tl = conflict[uid]
    op, instr = meta.get(uid, ("", ""))
    rows = []
    for i, (t, v, note, causes, src) in enumerate(tl):
        cls = "last" if i == len(tl)-1 else ""
        rows.append(f"<tr class='{cls}'><td>{esc(t)}</td><td class='{esc(v)}'>{esc(v)}</td><td>{esc(causes)}</td><td class=note>{esc(note)[:120]}</td><td style=font-size:11px>{esc(src)}</td></tr>")
    parts.append(f"""<div class=case>
<div class=uid>{esc(uid)} <span style='color:#888;font-weight:normal'>op={esc(op)}</span></div>
<div class=instr>{esc(instr)}</div>
<table><tr><th>标注时间</th><th>verdict</th><th>causes</th><th>note</th><th>来源文件</th></tr>{''.join(rows)}</table>
</div>""")
parts.append("</body></html>")
OUT_HTML.write_text("".join(parts))
print(f"\n冲突 HTML: {OUT_HTML}")
print(f"无冲突GT暂存: /tmp/gt_no_conflict.json ({len(auth)}个)")
