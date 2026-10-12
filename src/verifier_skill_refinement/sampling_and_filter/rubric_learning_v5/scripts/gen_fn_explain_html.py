"""生成 FN 错误讲解 HTML: 5个漏检case的完整判断链 + 出错点高亮 + 图.
Usage: python3 rubric_learning_v5/scripts/gen_fn_explain_html.py
"""
import json, html
from pathlib import Path
data=json.load(open("/tmp/fn5_review.json"))
OUT=Path("/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning_v5/rounds/round3/fn5_explain.html")
def e(x): return html.escape(str(x)) if x is not None else ""
def img(p,l):
    return f"<figure><img src='file://{e(p)}'><figcaption>{l}</figcaption></figure>" if p else f"<div>{l}:无图</div>"

parts=["""<!DOCTYPE html><html lang=zh><head><meta charset=utf-8><title>漏检case讲解</title><style>
body{font-family:-apple-system,"PingFang SC",sans-serif;margin:0;padding:24px;background:#f4f6fa;color:#1f2933;line-height:1.7;max-width:1100px}
h1{font-size:24px} h2{font-size:19px;margin-top:34px;border-bottom:2px solid #e5e7eb;padding-bottom:6px}
.intro{background:#fff;border-radius:12px;padding:20px;box-shadow:0 1px 3px rgba(0,0,0,.08);margin-bottom:20px}
.pipe{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:14px 0;font-size:13px}
.stn{background:#fff;border-radius:8px;padding:10px 12px;border-top:3px solid #3b82f6;box-shadow:0 1px 3px rgba(0,0,0,.08);min-width:110px}
.stn b{display:block;font-size:14px} .stn span{font-size:12px;color:#6b7280}
.stn.bad{border-top-color:#ef4444;background:#fef2f2}
.arrow{color:#9ca3af;font-size:18px}
.case{background:#fff;border-radius:12px;padding:16px 20px;margin:18px 0;box-shadow:0 1px 4px rgba(0,0,0,.1)}
.hd{font-size:16px;font-weight:bold} .tag{background:#fee2e2;color:#b91c1c;padding:2px 10px;border-radius:20px;font-size:12px;margin-left:8px}
.meta{font-size:13px;color:#555;margin:6px 0}
.imgs{display:flex;gap:12px;margin:12px 0}
figure{margin:0} img{max-width:360px;max-height:280px;border:1px solid #ccc;border-radius:6px}
figcaption{font-size:12px;text-align:center;color:#666}
.chain{border-left:3px solid #f59e0b;padding:10px 14px;background:#fff8e1;border-radius:0 6px 6px 0;margin:10px 0;font-size:13px}
.step{margin:8px 0} .k{color:#888;font-weight:bold}
.err{background:#fee2e2;border-left:4px solid #dc2626;padding:10px 14px;border-radius:0 6px 6px 0;margin:10px 0;font-size:13px}
.roitbl{border-collapse:collapse;width:100%;font-size:12px;margin-top:8px}
.roitbl td,.roitbl th{border:1px solid #ddd;padding:4px 7px} .roitbl th{background:#eee}
.skiprow{background:#ffe0e0} .viorow{background:#fff3cd}
</style></head><body>
<h1>为什么这 5 张图被漏判了(该 fail 判成了 pass)</h1>
<div class=intro>
<p><b>先看这条打分流水线的 4 道工序:</b></p>
<div class=pipe>
  <div class=stn><b>①检测员</b><span>看两张图,圈出"变了的区域"(ROI)</span></div><span class=arrow>→</span>
  <div class=stn><b>②分类员</b><span>给每块贴标签:该改(M)/该留(P)/随意(F)</span></div><span class=arrow>→</span>
  <div class=stn><b>③裁判</b><span>逐块看,判 violation/no_change</span></div><span class=arrow>→</span>
  <div class=stn><b>④路由/汇总</b><span>按标签+裁判结果,算最终分</span></div>
</div>
<p><b>这次错在第②道工序(分类员)+第④道工序(路由)联手:</b></p>
<p>1. <b>分类员</b>把本该"该留(P)"的细节(眼睛/首饰/头发/口袋),因为整张图在做风格化/大改,<b>误贴成了"该改(M)"</b>。</p>
<p>2. <b>裁判</b>其实看出来了——它对这些细节判了 <b>violation(确定变了)</b>。</p>
<p>3. 但 <b>路由</b>有条规则:"一块区域既然标了'该改(M)',那用'该保留(DP4)'的标准去挑毛病就自相矛盾 → <b>跳过不算</b>"。</p>
<p>4. 于是裁判发现的这个真毛病<b>被跳过了</b>,没进最终分 → 整张图漏判成 pass。</p>
<p style="color:#b91c1c"><b>一句话:裁判没瞎(看出问题了),但分类员贴错标签,导致路由把裁判的正确发现扔掉了。</b></p>
</div>
"""]

for i,o in enumerate(data,1):
    skipped=[x for x in o['rois'] if x['routed']=='skipped_mismatch' and x['judge_v']=='violation']
    parts.append(f"""<div class=case>
<div class=hd>{i}. {e(o['uid'])} <span class=tag>漏检 GT=fail→判pass</span></div>
<div class=meta><span class=k>op:</span>{e(o['op'])} &nbsp; <span class=k>最终判:</span>{e(o['final'])}(min={e(o['min'])}) &nbsp; <span class=k>人工causes:</span>{e(o['causes'])}</div>
<div class=meta><span class=k>指令:</span>{e(o['instr'])}</div>
<div class=meta><span class=k>人工note:</span>{e(o['note'])}</div>
<div class=imgs>{img(o['src'],'src原图')}{img(o['tgt'],'tgt编辑后')}</div>""")
    # 出错链
    for x in skipped:
        parts.append(f"""<div class=err>
<b>❌ 出错的关键 ROI:「{e(x['label'])}」</b><br>
<div class=step><span class=k>①检测员</span>圈出了这块,归为 <b>{e(x['dp'])}</b>(未提及区,该保留)</div>
<div class=step><span class=k>②分类员</span>贴标签 = <b style=color:#dc2626>{e(x['mpf'])}(该改)</b> ← <b>错在这!</b> 这块细节应该是 P(该留),因为指令只要整体风格化,没要改这个细节<br>
    <span style=color:#888>分类员理由: {e(x['mpf_reason'])}</span></div>
<div class=step><span class=k>③裁判</span>判定 = <b style=color:#c0392b>violation({e(x['judge_cert'])})</b> ← 裁判是对的,它看出这块变了<br>
    <span style=color:#888>裁判观察: {e(x['judge_obs'])[:160]}</span></div>
<div class=step><span class=k>④路由</span> = <b style=color:#dc2626>{e(x['routed'])}(跳过)</b> ← 因为②标了M,路由认为"M+该保留标准=矛盾,跳过",裁判的正确发现被扔掉<br>
    <span style=color:#888>{e(x['routed_reason'])}</span></div>
</div>""")
    # 全部ROI表(折叠感)
    rows=""
    for x in o['rois']:
        cls='skiprow' if (x['routed']=='skipped_mismatch' and x['judge_v']=='violation') else ('viorow' if x['judge_v']=='violation' else '')
        rows+=f"<tr class='{cls}'><td>{e(x['label'])[:36]}</td><td>{e(x['dp'])}</td><td>{e(x['mpf'])}</td><td>{e(x['judge_v'])}</td><td>{e(x['routed'])}</td></tr>"
    parts.append(f"<details><summary style=font-size:13px;cursor:pointer>展开全部 {len(o['rois'])} 个 ROI</summary><table class=roitbl><tr><th>ROI</th><th>DP</th><th>标签</th><th>裁判</th><th>路由结果</th></tr>{rows}</table></details></div>")

parts.append("</body></html>")
OUT.write_text("".join(parts))
print("生成:", OUT)
