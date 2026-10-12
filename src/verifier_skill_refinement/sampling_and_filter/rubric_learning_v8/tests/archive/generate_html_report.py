#!/usr/bin/env python3
"""
生成 HTML 可视化报告，展示 10 张候选图及其判决结果
"""
import sys
sys.path.insert(0, '.')

import json
from pathlib import Path
from src.orchestrator.judge_one import judge_one

# 读取数据
data_path = Path("data/candidate_groups_all.jsonl")
with open(data_path) as f:
    line = f.readline()
    group = json.loads(line)

group_id = group['group_id']
src_path = group['src_path']
instruction = group['instruction']
op = group.get('op', '')
candidates = group['candidates'][:10]  # 取前 10 个

print(f"="*80)
print(f"🎯 批量测试: {group_id}")
print(f"="*80)
print(f"Instruction: {instruction[:100]}...")
print(f"Candidates: {len(candidates)}")
print(f"="*80)

# 运行所有候选
results = []
for i, cand in enumerate(candidates, 1):
    candidate_id = cand['candidate_id']
    tgt_path = cand['tgt_path']

    print(f"\n[{i}/{len(candidates)}] {candidate_id}...")

    if not op:
        print(f"  ❌ Op 为空，跳过")
        results.append({
            'candidate_id': candidate_id,
            'tgt_path': tgt_path,
            'error': 'Op 为空'
        })
        continue

    try:
        result = judge_one(
            uid=f"{group_id}::{candidate_id}",
            op=op,
            instruction=instruction,
            src_path=src_path,
            tgt_path=tgt_path,
            detector_engine='gemini-3.8-flash',
            judge_engine='gemini-3.8-flash',
            arbiter_engine='gemini-3.8-flash',
            use_hep_aggregation=True,
            use_enhanced_tools=True,
            use_roi_refinement=True,
            verbose=False,
        )

        if 'aggregated' in result:
            agg = result['aggregated']
            print(f"  ✅ {agg['verdict']} (E={agg.get('E', 0):.2f}, P={agg.get('P', 0):.2f})")
            results.append({
                'candidate_id': candidate_id,
                'tgt_path': tgt_path,
                'verdict': agg['verdict'],
                'E': agg.get('E', 0),
                'P': agg.get('P', 0),
                'reason': agg.get('reason', ''),
                'n_rois': len(result.get('per_roi_verdicts', [])),
            })
        else:
            print(f"  ❌ 无 aggregated 结果")
            results.append({
                'candidate_id': candidate_id,
                'tgt_path': tgt_path,
                'error': '无 aggregated 结果'
            })
    except Exception as e:
        print(f"  ❌ 错误: {e}")
        results.append({
            'candidate_id': candidate_id,
            'tgt_path': tgt_path,
            'error': str(e)
        })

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
        .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 20px; }}
        .card {{ background: white; border-radius: 8px; padding: 15px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .card img {{ width: 100%; height: 200px; object-fit: cover; border-radius: 4px; }}
        .verdict {{ font-weight: bold; margin: 10px 0; padding: 8px; border-radius: 4px; text-align: center; }}
        .authorized {{ background: #d4edda; color: #155724; }}
        .violation {{ background: #f8d7da; color: #721c24; }}
        .no_change {{ background: #fff3cd; color: #856404; }}
        .error {{ background: #f8d7da; color: #721c24; }}
        .metrics {{ font-size: 0.9em; color: #666; margin: 5px 0; }}
        .reason {{ font-size: 0.85em; color: #666; margin: 10px 0; line-height: 1.4; }}
        .src-image {{ max-width: 400px; margin: 20px 0; }}
        .src-image img {{ width: 100%; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.2); }}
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

    <div class="src-image">
        <h3>📷 Source Image</h3>
        <img src="{src_path}" alt="Source">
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

        html += f"""
        <div class="card">
            <img src="{tgt}" alt="{cid}">
            <h3>{cid}</h3>
            <div class="verdict {verdict_class}">{verdict_emoji} {verdict.upper()}</div>
            <div class="metrics">
                <div>编辑质量 (E): {E:.2f}</div>
                <div>保持质量 (P): {P:.2f}</div>
                <div>ROI 数量: {n_rois}</div>
            </div>
            <p class="reason">{reason[:200]}{'...' if len(reason) > 200 else ''}</p>
        </div>
        """

html += """
    </div>
</body>
</html>
"""

html_path.write_text(html, encoding='utf-8')
print(f"\n{'='*80}")
print(f"✅ HTML 报告已生成: {html_path}")
print(f"{'='*80}")
print(f"\n在浏览器中打开查看: file://{html_path.absolute()}")
