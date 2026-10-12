"""生成 pico_8b68 (subtle smile) 单case讲解 HTML.
高亮: 嘴被框到且判对(authorized), 但躯干/地面被判violation拖成fail.
回答用户: 这些violation是"放大微瑕"还是"明显大变化"?
Usage: python3 rubric_learning_v6/scripts/gen_pico8b68_html.py
"""
import json, html
from pathlib import Path

o = json.load(open("/tmp/pico8b68_case.json"))
OUT = Path(__file__).parent.parent / "rounds/round3/pico8b68_explain.html"


def e(x):
    return html.escape(str(x)) if x is not None else ""


def img(p, l):
    return (f"<figure><img src='file://{e(p)}'><figcaption>{l}</figcaption></figure>"
            if p else f"<div>{l}:无图</div>")


# 分类: 嘴/微笑ROI + violation拖分ROI
mouth = [x for x in o['rois'] if any(k in (x['label'] or '').lower()
         for k in ['mouth', 'smile', 'expression', 'lip'])]
vios = [x for x in o['rois'] if x['judge'] == 'violation']

parts = ["""<!DOCTYPE html><html lang=zh><head><meta charset=utf-8><title>pico_8b68 讲解</title><style>
body{font-family:-apple-system,"PingFang SC",sans-serif;margin:0;padding:24px;background:#f4f6fa;color:#1f2933;line-height:1.7;max-width:1100px}
h1{font-size:23px} h2{font-size:18px;margin-top:30px;border-bottom:2px solid #e5e7eb;padding-bottom:6px}
.box{background:#fff;border-radius:12px;padding:18px 20px;box-shadow:0 1px 3px rgba(0,0,0,.08);margin-bottom:18px}
.meta{font-size:13px;color:#555;margin:5px 0}.k{color:#888;font-weight:bold}
.imgs{display:flex;gap:14px;margin:14px 0}
figure{margin:0}img{max-width:400px;max-height:320px;border:1px solid #ccc;border-radius:6px}
figcaption{font-size:12px;text-align:center;color:#666}
.good{border-left:4px solid #16a34a;background:#f0fdf4;padding:12px 16px;border-radius:0 6px 6px 0;margin:10px 0;font-size:13px}
.bad{border-left:4px solid #dc2626;background:#fef2f2;padding:12px 16px;border-radius:0 6px 6px 0;margin:10px 0;font-size:13px}
.q{background:#fffbeb;border-left:4px solid #f59e0b;padding:12px 16px;border-radius:0 6px 6px 0;margin:10px 0;font-size:14px}
.obs{color:#444;font-size:12px;background:#f9fafb;padding:8px 10px;border-radius:5px;margin-top:6px}
.tag{padding:2px 9px;border-radius:20px;font-size:12px;margin-left:6px}
.tg-fail{background:#fee2e2;color:#b91c1c}.tg-ok{background:#dcfce7;color:#15803d}
table{border-collapse:collapse;width:100%;font-size:12px;margin-top:8px}
td,th{border:1px solid #ddd;padding:4px 7px}th{background:#eee}
.viorow{background:#fff3cd}.mouthrow{background:#dcfce7}
b.hl{color:#dc2626}
</style></head><body>
<h1>pico_8b68 —— 「给这个男人一个自然的微笑」这张为什么被判 fail?</h1>
"""]

parts.append(f"""<div class=box>
<div class=meta><span class=k>指令:</span>{e(o['instr'])}</div>
<div class=meta><span class=k>op:</span>{e(o['op'])} &nbsp;
  <span class=k>人工GT:</span><b style=color:#15803d>pass(好图)</b> &nbsp;
  <span class=k>流水线判:</span><b class=hl>{e(o['final'])}</b>(min={e(o['min'])}, 被 {e(o['driver'])} 拖低)
  <span class="tag tg-fail">误杀 FP</span></div>
<div class=imgs>{img(o['src'], 'src 原图(中性表情)')}{img(o['tgt'], 'tgt 编辑后(应加微笑)')}</div>
</div>""")

# ── 第一问: 嘴被放大看了吗?
parts.append("<h2>问题1:嘴有没有被「放大去看有没有微笑」?</h2>")
parts.append(f"""<div class=good>
<b>✅ 有。检测员框出了 {len(mouth)} 个嘴/表情相关 ROI,裁判也逐个看了:</b>
</div>""")
for x in mouth:
    jc = 'tg-ok' if x['judge'] in ('authorized', 'no_change') else 'tg-fail'
    parts.append(f"""<div class=good>
<b>「{e(x['label'])}」</b> <span class=k>({e(x['dp'])})</span>
  → 裁判判 <span class="tag {jc}">{e(x['judge'])}</span>
<div class=obs>裁判观察: {e((x['obs'] or '')[:220])}</div>
</div>""")
parts.append("""<div class=good>
<b>结论:嘴被框了、被放大看了,主判断「face and mouth region」→ authorized(微笑做到了)。
所以「没放大看嘴」这个担心不成立。</b>(你记忆里那条 pico_8b68「Detector粒度不够看不出嘴」
是旧版本的问题,当前版本已经框到嘴了。)
</div>""")

# ── 第二问: 那为什么还 fail?
parts.append("<h2>问题2:嘴判对了,那为什么整张还 fail?</h2>")
parts.append(f"""<div class=bad>
<b>因为另外 {len([v for v in vios if 'mouth' not in (v['label'] or '').lower() and 'expression' not in (v['label'] or '').lower()])} 个「该保留区」被判了 violation,一票否决拖成 fail:</b>
</div>""")
for x in vios:
    parts.append(f"""<div class=bad>
<b>「{e(x['label'])}」</b> <span class=k>({e(x['dp'])}, {e(x['cert'])})</span>
  → <b class=hl>violation</b> → routed={e(x['routed'])}
<div class=obs><b>裁判观察:</b> {e(x['obs'])}</div>
<div class=obs><b>裁判理由:</b> {e(x['reason'])}</div>
</div>""")

# ── 第三问: 回答用户的直觉
parts.append("<h2>问题3:这些 violation 是「放大后才看出的微瑕」,该放过吗?</h2>")
parts.append(f"""<div class=q>
<b>你的直觉:</b>放大是为了看「该改的细微处改没改到」,不该反过来用放大去挑「该保留区的微小瑕疵」。
如果躯干/地面的 violation 是放大后才看出的微瑕 → 该放过。<br><br>
<b>但看裁判的实际观察(上面),这两个 violation 不是微瑕,是明显大变化:</b>
<ul>
<li><b>躯干 ROI:</b>「腿/脚站姿 <b class=hl>明显不同(visibly different)</b>,鞋的位置变了,阴影形状也变了」
—— 这是<b>身体姿态改变</b>,不是放大才看得见的纹理微差。</li>
<li><b>地面 ROI:</b>「大部分石板表面被<b class=hl>重新渲染成密集得多的纹理</b>,是<b>系统性、跨整个区域</b>的变化,
<b class=hl>not just in a tiny local patch</b>(裁判原话:不是放大看的小块)」。</li>
</ul>
<b>所以在这个 case 上,你的「放大微瑕放过」规则触发不了 —— 因为它们本来就不是微瑕。
裁判判 violation 其实是对的:一个「只改表情」的编辑,不该把腿脚站姿和整个地面纹理都改了。</b>
</div>""")

parts.append("""<div class=q>
<b>那这个 case 到底谁错了?→ 是「什么算 pass」的标准之争,不是 pipeline bug:</b>
<ul>
<li>若标准 = 「只要表情编辑达到,连带的背景/躯干变化可容忍」→ 该 pass,是裁判过严</li>
<li>若标准 = 「未提及区(地面/站姿)大变化 = violation」→ 裁判对,<b>GT 可能该 fail(你标 pass 待复核)</b></li>
</ul>
<b>需要你看上面两张图定夺:地面大面积重绘 + 站姿改变,是「改表情的可接受副产品」,还是「乱改了不该改的」?</b>
</div>""")

# ── 全ROI表
rows = ""
for x in o['rois']:
    lb = (x['label'] or '').lower()
    cls = ('mouthrow' if any(k in lb for k in ['mouth', 'expression', 'smile', 'lip'])
           else ('viorow' if x['judge'] == 'violation' else ''))
    rows += (f"<tr class='{cls}'><td>{e(x['label'])[:42]}</td><td>{e(x['dp'])}</td>"
             f"<td>{e(x['mpf'])}</td><td>{e(x['judge'])}</td><td>{e(x['routed'])}</td></tr>")
parts.append(f"""<h2>全部 {len(o['rois'])} 个 ROI(绿=嘴/表情, 黄=violation)</h2>
<table><tr><th>ROI</th><th>DP</th><th>M/P/F</th><th>裁判</th><th>路由</th></tr>{rows}</table>""")

parts.append("</body></html>")
OUT.write_text("".join(parts))
print("生成:", OUT)
