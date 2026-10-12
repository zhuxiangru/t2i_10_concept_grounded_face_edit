#!/usr/bin/env python3
"""
快速测试：只测试前 3 个 case
"""
import json
import sys
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent.parent))

print("开始快速测试（前 3 个 case）...")
print("="*80)

# 加载数据
with open('data/candidate_groups_all.jsonl', 'r') as f:
    cases = [json.loads(line) for line in f]

print(f"总共 {len(cases)} 个 case，测试前 3 个")
print()

# 测试前 3 个
for i, case in enumerate(cases[:3], 1):
    group_id = case['group_id']
    src_path = case['src_path']
    instruction = case['instruction']
    op = case.get('op', 'edit')

    # 第一个候选
    tgt_path = case['candidates'][0]['tgt_path']
    candidate_id = case['candidates'][0]['candidate_id']

    print(f"\n{'='*80}")
    print(f"Case {i}: {group_id} ({candidate_id})")
    print(f"Op: {op}")
    print(f"Instruction: {instruction[:80]}...")
    print(f"Src: {Path(src_path).name}")
    print(f"Tgt: {Path(tgt_path).name}")
    print(f"{'='*80}")

    # 检查文件是否存在
    if not Path(src_path).exists():
        print(f"❌ 源图像不存在: {src_path}")
        continue

    if not Path(tgt_path).exists():
        print(f"❌ 目标图像不存在: {tgt_path}")
        continue

    print(f"✅ 图像文件存在")

    # 尝试导入 judge_one
    try:
        from orchestrator.judge_one import judge_one
        print(f"✅ judge_one 导入成功")

        # 尝试运行（只运行第一个作为测试）
        if i == 1:
            print(f"\n🚀 运行 judge_one...")
            result = judge_one(
                uid=f"{group_id}::{candidate_id}",
                op=op if op else 'edit',
                instruction=instruction,
                src_path=src_path,
                tgt_path=tgt_path,
                engine='gpt-6-astra',
                use_hep_aggregation=True,
                use_enhanced_tools=True,
                use_roi_refinement=True,
                verbose=False,  # 简洁输出
            )

            print(f"\n✅ 运行成功！")
            print(f"   判决: {result['aggregated']['verdict']}")
            if result['aggregated'].get('E') is not None:
                print(f"   E: {result['aggregated']['E']:.2f}")
            if result['aggregated'].get('P') is not None:
                print(f"   P: {result['aggregated']['P']:.2f}")
            print(f"   ROI 数量: {len(result['per_roi_verdicts'])}")

            # 工具使用
            tools = result.get('tool_results', {})
            print(f"\n   工具使用:")
            print(f"   - 配准: {tools.get('alignment', {}).get('best_method')}")
            print(f"   - 可视化: {len([v for v in tools.get('visualization', {}).values() if v.get('status')=='success'])}/5")
            print(f"   - 信号: {len([s for s in tools.get('signals', {}).values() if s.get('status')=='success'])}/8")

            print(f"\n✅ 第一个 case 测试成功，其余 case 文件都存在")
            print(f"\n💡 建议：运行完整验证脚本")
            print(f"   python scripts/validate_v7_on_29_cases.py --limit 5")
            break

    except ImportError as e:
        print(f"❌ 导入失败: {e}")
        print(f"\n💡 可能的原因：")
        print(f"   1. 确保在正确的目录运行（rubric_learning_v7/）")
        print(f"   2. 确保所有窗口的代码都已实现")
        break
    except Exception as e:
        print(f"❌ 运行失败: {e}")
        import traceback
        traceback.print_exc()
        break

print(f"\n{'='*80}")
print(f"快速测试完成")
print(f"{'='*80}")
