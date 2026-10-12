"""生成带图片+选择按钮的 GT 冲突确认页面.
每个冲突 case: src/tgt 图对照 + 标注历史 + verdict 选择按钮.
选择存 localStorage, 底部"导出JSON"下载你的裁定结果.
Usage: python3 -m rubric_learning_v6.scripts.gen_gt_review_html
"""
import json, glob, os, datetime, html, sys
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import resolve_paths

BASE = ROOT / "rubric_learning_archive/rounds"
OUT = ROOT / "rubric_learning_v6/rounds/round3/gt_conflict_review.html"

files = []
for pat in ["round0/annotations*.json", "round1/annotations*.json", "round2/annotations*.json"]:
    for f in glob.glob(str(BASE / pat)):
        if "flip_proposals" in f: continue
        try:
            d = json.load(open(f))
            if any(isinstance(r, dict) and r.get("manual_verdict") for r in d): files.append(f)
        except: pass
files = sorted(set(files), key=os.path.getmtime)
def fmt_t(f): return datetime.datetime.fromtimestamp(os.path.getmtime(f)).strftime("%Y-%m-%d %H:%M")

timeline, meta = {}, {}
for f in files:
    t = fmt_t(f); base = os.path.basename(f)
    for r in json.load(open(f)):
        if not (isinstance(r, dict) and r.get("uid") and r.get("manual_verdict")): continue
        uid = r["uid"]
        timeline.setdefault(uid, []).append((t, r["manual_verdict"], r.get("manual_note",""), str(r.get("manual_causes","")), base))
        meta[uid] = (r.get("op"), r.get("source_subset"), r.get("instruction"))

conflict = {u: tl for u, tl in timeline.items() if len({x[1] for x in tl}) > 1}

def esc(x): return html.escape(str(x)) if x is not None else ""

parts = ["""<!DOCTYPE html><html lang=zh><head><meta charset=utf-8><title>GT冲突确认</title><style>
body{font-family:-apple-system,sans-serif;margin:0;padding:20px;background:#f0f2f5}
h1{font-size:19px} .bar{position:sticky;top:0;background:#222;color:#fff;padding:10px 16px;border-radius:6px;z-index:10;display:flex;gap:16px;align-items:center}
.bar button{font-size:14px;padding:6px 16px;border-radius:5px;border:0;background:#27ae60;color:#fff;cursor:pointer}
.bar span{font-size:13px}
.case{background:#fff;border-radius:8px;padding:14px 16px;margin:14px 0;box-shadow:0 1px 4px rgba(0,0,0,.12)}
.uid{font-weight:bold;font-size:14px} .instr{font-size:12px;color:#555;margin:4px 0}
.imgs{display:flex;gap:12px;margin:10px 0}
figure{margin:0} img{max-width:380px;max-height:300px;border:1px solid #ccc;border-radius:4px}
figcaption{font-size:12px;text-align:center;color:#666}
table{border-collapse:collapse;margin:8px 0;font-size:12px} td,th{border:1px solid #ddd;padding:3px 7px} th{background:#eee}
.pass{color:#27ae60;font-weight:bold} .fail{color:#c0392b;font-weight:bold} .delete,.skip{color:#999}
.last{background:#fff8e1}
.choices{margin-top:10px} .choices button{font-size:14px;padding:7px 18px;margin-right:8px;border-radius:5px;border:2px solid #ccc;background:#fafafa;cursor:pointer}
.choices button.sel{border-color:#222;background:#222;color:#fff}
.done{outline:3px solid #27ae60}
</style></head><body>
<div class=bar>
  <button onclick=exportJSON()>导出裁定 JSON</button>
  <span id=prog></span>
  <span style=color:#aaa>点按钮选每个id的最终GT; 选择自动存浏览器; 全选完点导出</span>
</div>
<h1>GT 冲突确认 — """ + str(len(conflict)) + """ 个 id 标注变化过</h1>
"""]

for uid in sorted(conflict):
    tl = conflict[uid]
    op, sub, instr = meta.get(uid, ("", "", ""))
    try:
        src, tgt = resolve_paths(uid, op, sub or "")
    except Exception:
        src = tgt = None
    hist = "".join(
        f"<tr class='{'last' if i==len(tl)-1 else ''}'><td>{esc(t)}</td><td class='{esc(v)}'>{esc(v)}</td><td>{esc(c)}</td><td style=max-width:340px;font-size:11px;color:#777>{esc(n)[:100]}</td><td style=font-size:10px>{esc(sf)}</td></tr>"
        for i,(t,v,n,c,sf) in enumerate(tl))
    opts = sorted({x[1] for x in tl} | {"pass","fail"})
    btns = "".join(f"<button onclick=\"pick('{uid}','{o}',this)\">{o}</button>" for o in ["pass","fail","delete","skip"])
    imgs = ""
    if src: imgs += f"<figure><img src='file://{esc(src)}'><figcaption>src原图</figcaption></figure>"
    if tgt: imgs += f"<figure><img src='file://{esc(tgt)}'><figcaption>tgt编辑后</figcaption></figure>"
    parts.append(f"""<div class=case id='c_{esc(uid)}'>
<div class=uid>{esc(uid)} <span style='color:#888;font-weight:normal'>op={esc(op)}</span></div>
<div class=instr>{esc(instr)}</div>
<div class=imgs>{imgs}</div>
<table><tr><th>标注时间</th><th>verdict</th><th>causes</th><th>note</th><th>文件</th></tr>{hist}</table>
<div class=choices id='ch_{esc(uid)}'>{btns}</div>
</div>""")

parts.append("""<script>
const TOTAL=""" + str(len(conflict)) + """;
const KEY='gt_conflict_choices';
let store=JSON.parse(localStorage.getItem(KEY)||'{}');
function prog(){document.getElementById('prog').textContent=Object.keys(store).length+' / '+TOTAL+' 已选';}
function pick(uid,v,btn){
  store[uid]=v; localStorage.setItem(KEY,JSON.stringify(store));
  const ch=document.getElementById('ch_'+uid);
  [...ch.querySelectorAll('button')].forEach(b=>b.classList.toggle('sel',b.textContent===v));
  document.getElementById('c_'+uid).classList.add('done');
  prog();
}
function exportJSON(){
  const blob=new Blob([JSON.stringify(store,null,2)],{type:'application/json'});
  const a=document.createElement('a'); a.href=URL.createObjectURL(blob);
  a.download='gt_conflict_decisions.json'; a.click();
}
// 恢复已选
window.onload=()=>{for(const uid in store){const ch=document.getElementById('ch_'+uid);if(ch){[...ch.querySelectorAll('button')].forEach(b=>b.classList.toggle('sel',b.textContent===store[uid]));document.getElementById('c_'+uid).classList.add('done');}}prog();};
</script></body></html>""")

OUT.write_text("".join(parts))
print(f"生成: {OUT}")
print(f"冲突 case: {len(conflict)}")
print(f"打开: open '{OUT}'")
