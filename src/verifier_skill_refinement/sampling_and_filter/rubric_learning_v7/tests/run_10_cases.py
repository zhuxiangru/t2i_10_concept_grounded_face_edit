#!/usr/bin/env python3
"""
运行 10 个 case，保存结果到 JSON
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
            classifier_engine='gemini-3.8-flash',
            judge_engine='gemini-3.8-flash',
            arbiter_engine='gemini-3.8-flash',
            verifier_engine='gemini-3.8-flash',
            use_hep_aggregation=True,
            use_enhanced_tools=True,
            use_roi_refinement=True,
            verbose=True,
        )

        if 'aggregated' in result:
            agg = result['aggregated']
            E_val = agg.get('E') or 0
            P_val = agg.get('P') or 0
            print(f"  ✅ {agg['verdict']} (E={E_val:.2f}, P={P_val:.2f})")
            results.append({
                'candidate_id': candidate_id,
                'tgt_path': tgt_path,
                'verdict': agg['verdict'],
                'E': E_val,
                'P': P_val,
                'reason': agg.get('reason', ''),
                'n_rois': len(result.get('per_roi_verdicts', [])),
                'per_roi_verdicts': result.get('per_roi_verdicts', []),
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
        import traceback
        traceback.print_exc()
        results.append({
            'candidate_id': candidate_id,
            'tgt_path': tgt_path,
            'error': str(e)
        })

# 保存结果
output = {
    'group_id': group_id,
    'src_path': src_path,
    'instruction': instruction,
    'op': op,
    'results': results
}

output_path = Path("test_results_10_cases.json")
with open(output_path, 'w', encoding='utf-8') as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"\n{'='*80}")
print(f"✅ 结果已保存: {output_path}")
print(f"{'='*80}")
print(f"\n运行 'python tests/generate_html_from_json.py' 生成 HTML 报告")
