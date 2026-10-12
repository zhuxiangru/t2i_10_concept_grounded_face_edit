#!/usr/bin/env python3
"""
从 JSON 结果生成 HTML 可视化报告
"""
import json
from pathlib import Path

# 读取结果
input_path = Path("test_results_10_cases.json")
if not input_path.exists():
    print(f"❌ 找不到结果文件: {input_path}")
    print(f"请先运行: python tests/run_10_cases.py")
    exit(1)

with open(input_path, encoding='utf-8') as f:
    data = json.load(f)

group_id = data['group_id']
src_path = data['src_path']
instruction = data['instruction']
op = data['op']
results = data['results']

# 生成 HTML
html_path = Path("test_results_10_cases.html")

html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>DP v7 测试结果 - {group_id}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
        h1 {{ color: #333; }}
        .meta {{ background: white; padding: 15px; margin: 20px 0; border-radius: 5px; }}
        .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 20px; }}
        .card {{ background: white; border-radius: 8px; padding: 15px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .card img {{ width: 100%; height: 250px; object-fit: contain; border-radius: 4px; background: #f9f9f9; }}
        .verdict {{ font-weight: bold; margin: 10px 0; padding: 10px; border-radius: 4px; text-align: center; font-size: 1.1em; }}
        .authorized {{ background: #d4edda; color: #155724; }}
        .violation {{ background: #f8d7da; color: #721c24; }}
        .no_change {{ background: #fff3cd; color: #856404; }}
        .error {{ background: #f8d7da; color: #721c24; }}
        .metrics {{ font-size: 0.95em; color: #333; margin: 10px 0; background: #f8f9fa; padding: 10px; border-radius: 4px; }}
        .metrics div {{ margin: 5px 0; }}
        .reason {{ font-size: 0.9em; color: #666; margin: 10px 0; line-height: 1.5; border-left: 3px solid #ddd; padding-left: 10px; }}
        .src-section {{ background: white; padding: 20px; margin: 20px 0; border-radius: 8px; }}
        .src-image {{ max-width: 500px; margin: 0 auto; }}
        .src-image img {{ width: 100%; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.2); }}
        .roi-list {{ font-size: 0.85em; color: #888; margin-top: 8px; max-height: 80px; overflow-y: auto; }}
        .roi-item {{ margin: 3px 0; }}
    </style>
</head>
<body>
    <h1>🎯 DP v7 测试结果</h1>

    <div class="meta">
        <p><strong>Group ID:</strong> {group_id}</p>
        <p><strong>Op:</strong> {op or '(未标注)'}</p>
        <p><strong>Instruction:</strong> {instruction}</p>
        <p><strong>测试数量:</strong> {len(results)} 个候选</p>
    </div>

    <div class="src-section">
        <h3>📷 Source Image</h3>
        <div class="src-image">
            <img src="{src_path}" alt="Source">
        </div>
    </div>

    <h2>📊 候选结果</h2>
    <div class="grid">
"""

for r in results:
    cid = r['candidate_id']
    tgt = r['tgt_path']

    if 'error' in r:
        html += f"""
        <div class="card">
            <img src="{tgt}" alt="{cid}">
            <h3>{cid}</h3>
            <div class="verdict error">❌ 错误</div>
            <p class="reason">{r['error']}</p>
        </div>
        """
    else:
        verdict = r['verdict']
        verdict_class = verdict.replace('_', '')
        E = r['E']
        P = r['P']
        reason = r['reason']
        n_rois = r['n_rois']

        verdict_emoji = {
            'authorized': '✅',
            'violation': '❌',
            'no_change': '⚠️'
        }.get(verdict, '?')

        # ROI 统计
        roi_verdicts = r.get('per_roi_verdicts', [])
        roi_summary = {}
        for rv in roi_verdicts:
            v = rv.get('verdict', 'unknown')
            roi_summary[v] = roi_summary.get(v, 0) + 1

        roi_text = ", ".join([f"{v}: {cnt}" for v, cnt in roi_summary.items()])

        html += f"""
        <div class="card">
            <img src="{tgt}" alt="{cid}">
            <h3>{cid}</h3>
            <div class="verdict {verdict_class}">{verdict_emoji} {verdict.upper()}</div>
            <div class="metrics">
                <div><strong>编辑质量 (E):</strong> {E:.2f}</div>
                <div><strong>保持质量 (P):</strong> {P:.2f}</div>
                <div><strong>ROI 数量:</strong> {n_rois}</div>
                {f'<div class="roi-list">ROI 判决: {roi_text}</div>' if roi_text else ''}
            </div>
            <p class="reason"><strong>原因:</strong> {reason[:300]}{'...' if len(reason) > 300 else ''}</p>
        </div>
        """

html += """
    </div>

    <div style="margin-top: 40px; padding: 20px; background: white; border-radius: 8px;">
        <h3>📝 人工标注区</h3>
        <p>请为每个候选图标注你的判断：</p>
        <ol>
            <li>是否正确执行了编辑指令？</li>
            <li>是否保持了其他区域不变？</li>
            <li>你的最终判决是什么？(authorized/violation/no_change)</li>
        </ol>
        <p><em>将你的标注结果记录下来，与上面的自动判决对比。</em></p>
    </div>
</body>
</html>
"""

html_path.write_text(html, encoding='utf-8')
print(f"✅ HTML 报告已生成: {html_path}")
print(f"\n在浏览器中打开: file://{html_path.absolute()}")
