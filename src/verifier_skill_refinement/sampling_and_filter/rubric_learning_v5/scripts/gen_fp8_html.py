"""生成 8 个新增FP的看图裁定 HTML: src/tgt + min + 每个violation的观察/理由/alt假设 + GT.
用户逐个裁定: 这些"新增FP"是可容忍连带(pass)还是真违规(fail)。
"""
import json, html
from pathlib import Path
data=json.load(open('/tmp/fp8_data.json'))
OUT=Path('/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning_v5/rounds/round3/fp8_review.html')

def e(x): return html.escape(str(x)) if x is not None else ''
def img(p,l):
    return f"<figure><img src='file://{e(p)}'><figcaption>{l}</figcaption></figure>" if p else f"<div>{l}:无图</div>"

alt_driven={'gie_7294cbbf754d7341','gie_0e5c719fe49cc8f9','gie_cfa0b761352674fb','pico_a9fbecf1338bf290'}

parts=["""<!DOCTYPE html><html lang=zh><head><meta charset=utf-8><title>8个新增FP裁定</title><style>
body{font-family:-apple-system,"PingFang SC",sans-serif;margin:0;padding:24px;background:#f4f6fa;color:#1f2933;line-height:1.7;max-width:1150px}
h1{font-size:23px} h2{font-size:18px}
.intro{background:#fff;border-radius:12px;padding:18px 20px;box-shadow:0 1px 3px rgba(0,0,0,.08);margin-bottom:18px;font-size:14px}
.case{background:#fff;border-radius:12px;padding:16px 20px;margin:18px 0;box-shadow:0 1px 4px rgba(0,0,0,.1)}
.hd{font-size:16px;font-weight:bold}
.tag{padding:2px 10px;border-radius:20px;font-size:12px;margin-left:8px}
.tg-alt{background:#fef3c7;color:#92400e}.tg-min{background:#e0e7ff;color:#3730a3}.tg-gt{background:#dcfce7;color:#15803d}
.meta{font-size:13px;color:#555;margin:5px 0}.k{color:#888;font-weight:bold}
.imgs{display:flex;gap:14px;margin:12px 0}
figure{margin:0}img{max-width:420px;max-height:340px;border:1px solid #ccc;border-radius:6px}
figcaption{font-size:12px;text-align:center;color:#666}
.vio{border-left:4px solid #dc2626;background:#fef2f2;padding:10px 14px;border-radius:0 6px 6px 0;margin:10px 0;font-size:13px}
.obs{color:#333;background:#f9fafb;padding:8px 10px;border-radius:5px;margin-top:6px;font-size:12px}
.alt{color:#92400e;background:#fffbeb;padding:8px 10px;border-radius:5px;margin-top:6px;font-size:12px}
.judge{display:flex;gap:8px;align-items:center;margin-top:14px;padding-top:12px;border-top:1px dashed #ddd}
.btn{padding:6px 16px;border-radius:6px;font-size:13px;font-weight:bold;border:2px solid;cursor:default}
.b-pass{border-color:#16a34a;color:#16a34a}.b-fail{border-color:#dc2626;color:#dc2626}
</style></head><body>
<h1>8 个「新增 FP」看图裁定</h1>
<div class=intro>
<b>背景</b>: altypo(修合并逻辑, 让Judge看全部检测假设)相比P6.22, 这8个case从pass翻成fail(GT=pass → 记为FP)。
<br><b>问题</b>: Judge抓到的改动是<b>真实发生</b>的(见每个violation的观察)。请你裁定:
这些改动算「可容忍的编辑连带」(该pass, 是Judge过敏), 还是「真的preservation违规」(该fail, 是人类GT标松了)?
<br><b>标记</b>: <span class="tag tg-alt">alt驱动</span>=这个violation由多假设合并带出(修合并逻辑的直接效果);
<span class="tag tg-min">min</span>=聚合最低分(6=边界, ≤4=深度扣分)。
</div>
"""]

for i,o in enumerate(data,1):
    ad='alt驱动' if o['uid'] in alt_driven else '非alt(采样)'
    adcls='tg-alt' if o['uid'] in alt_driven else ''
    parts.append(f"""<div class=case>
<div class=hd>{i}. {e(o['uid'])}
  <span class="tag tg-gt">GT=pass</span>
  <span class="tag tg-min">min={e(o['min'])}</span>
  <span class="tag {adcls}">{ad}</span></div>
<div class=meta><span class=k>op:</span>{e(o['op'])} &nbsp; <span class=k>流水线判:</span>{e(o['verdict'])}(driver={e(o['driver'])})</div>
<div class=meta><span class=k>指令:</span>{e(o['instr'])}</div>
<div class=imgs>{img(o['src'],'src 原图')}{img(o['tgt'],'tgt 编辑后')}</div>
<div class=meta><span class=k>拖分的 violation(Judge抓到的改动):</span></div>""")
    for v in o['vios']:
        altblock=''
        if v.get('alt'):
            alts="".join(f"<div>• {e(x)}</div>" for x in v['alt'])
            altblock=f"<div class=alt><b>合并带出的其他假设(以前会被丢弃):</b>{alts}</div>"
        parts.append(f"""<div class=vio>
<b>「{e(v['label'])}」</b> <span class=k>({e(v['dp'])}, {e(v['cert'])}, routed={e(v['routed'])})</span>
<div class=obs><b>Judge观察:</b> {e(v['obs'])}</div>
<div class=obs><b>Judge理由:</b> {e(v['reason'])}</div>
{altblock}
</div>""")
    parts.append("""<div class=judge><span class=k>你的裁定:</span>
<span class="btn b-pass">该 pass (可容忍连带)</span>
<span class="btn b-fail">该 fail (真违规, GT标松)</span></div></div>""")

parts.append("</body></html>")
OUT.write_text("".join(parts))
print("生成:", OUT)
