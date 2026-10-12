#!/usr/bin/env python3
"""
快速测试单个 case
"""
import sys
sys.path.insert(0, '.')

import json
from pathlib import Path
from src.orchestrator.judge_one import judge_one

print("="*80)
print("🚀 新 DP v7 快速测试")
print("="*80)

# 加载第一个 case
with open('data/candidate_groups_all.jsonl', 'r') as f:
    case = json.loads(f.readline())

group_id = case['group_id']
src_path = case['src_path']
instruction = case['instruction']
op = case.get('op', 'edit')
tgt_path = case['candidates'][0]['tgt_path']
candidate_id = case['candidates'][0]['candidate_id']

print(f"\n📋 Case 信息:")
print(f"  Group ID: {group_id}")
print(f"  Candidate: {candidate_id}")
print(f"  Op: {op if op else '(未标注)'}")
print(f"  Instruction: {instruction[:100]}...")
print(f"  Src: {Path(src_path).name}")
print(f"  Tgt: {Path(tgt_path).name}")

# 如果 op 为空，跳过该样本
if not op:
    print(f"\n❌ Op 为空，跳过该样本")
    result = None
else:
    print(f"\n🚀 运行新 DP v7...")
    print("-"*80)

    try:
        result = judge_one(
            uid=f"{group_id}::{candidate_id}",
            op=op,
            instruction=instruction,
            src_path=src_path,
            tgt_path=tgt_path,
            detector_engine='gpt-5.6-luna',
            classifier_engine='gpt-5.6-luna',
            judge_engine='gpt-5.6-luna',
            arbiter_engine='gpt-5.6-luna',
            verifier_engine='gpt-5.6-luna',
            use_hep_aggregation=True,
            use_enhanced_tools=True,
            use_roi_refinement=True,
        )
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        result = None

# 显示结果
print(f"\n{'='*80}")
print("📊 结果检查")
print(f"{'='*80}")

if result is None:
    print("❌ 测试未完成（Op 为空或运行失败）")
elif not isinstance(result, dict):
    print(f"❌ result 类型错误: {type(result)}")
    print(f"   内容: {result}")
elif 'aggregated' not in result:
    print(f"❌ 错误: 结果中没有 'aggregated' 字段")
    print(f"💡 result 包含的字段: {list(result.keys())}")
    if 'error' in result:
        print(f"   错误信息: {result['error']}")
else:
    print(f"\n✅ 运行成功！")
    print("="*80)
    print("📊 判决结果")
    print("="*80)

    agg = result['aggregated']
    print(f"\n🎯 最终判决: {agg['verdict']}")

    if agg.get('reason'):
        print(f"   原因: {agg['reason']}")

    if agg.get('E') is not None:
        print(f"   编辑质量 (E): {agg['E']:.2f}")

    if agg.get('P') is not None:
        print(f"   保持质量 (P): {agg['P']:.2f}")

    print(f"\n📍 ROI 信息:")
    print(f"   ROI 数量: {len(result['per_roi_verdicts'])}")

    for i, roi_verdict in enumerate(result['per_roi_verdicts'][:3], 1):
        print(f"   ROI {i}: {roi_verdict.get('dp_category', 'N/A')}")

    if len(result['per_roi_verdicts']) > 3:
        print(f"   ... ({len(result['per_roi_verdicts']) - 3} more)")

    print(f"\n🛠️  工具使用:")
    tools = result.get('tool_results', {})

    alignment = tools.get('alignment', {})
    print(f"   配准方法: {alignment.get('best_method', 'N/A')}")

    viz = tools.get('visualization', {})
    viz_success = len([v for v in viz.values() if v.get('status') == 'success'])
    print(f"   可视化: {viz_success}/{len(viz)} 成功")

    signals = tools.get('signals', {})
    signal_success = len([s for s in signals.values() if s.get('status') == 'success'])
    print(f"   客观信号: {signal_success}/{len(signals)} 成功")

    roi_refined = tools.get('roi_refined', {})
    refined_success = len([r for r in roi_refined.values() if r.get('status') == 'success'])
    print(f"   ROI 精配准: {refined_success}/{len(roi_refined)} 成功")

    print("\n" + "="*80)
    print("✅ 测试完成！新 DP v7 运行正常！")
    print("="*80)

    print(f"\n💡 下一步:")
    print(f"   - 运行更多 case: python tests/validate_v7_on_29_cases.py --limit 5")
    print(f"   - 运行全部 29 个: python tests/validate_v7_on_29_cases.py")
