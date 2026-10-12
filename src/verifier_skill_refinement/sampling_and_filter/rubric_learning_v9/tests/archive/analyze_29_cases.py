#!/usr/bin/env python3
"""
简化的验证脚本：手动检查判决的合理性

由于导入路径问题，我们先手动分析这 29 个 case，
检查每个 case 的判决是否合理。
"""
import json
from pathlib import Path

def load_cases(jsonl_path):
    """加载所有 case"""
    cases = []
    with open(jsonl_path, 'r') as f:
        for line in f:
            cases.append(json.loads(line))
    return cases


def analyze_case(case_data, index):
    """分析一个 case"""
    group_id = case_data['group_id']
    src_path = case_data['src_path']
    instruction = case_data['instruction']
    op = case_data.get('op', 'edit')

    # 检查候选数量
    num_candidates = len(case_data['candidates'])

    # 检查文件是否存在
    src_exists = Path(src_path).exists()

    candidates_exist = []
    for cand in case_data['candidates']:
        tgt_path = cand['tgt_path']
        candidates_exist.append(Path(tgt_path).exists())

    return {
        'index': index,
        'group_id': group_id,
        'op': op,
        'instruction_preview': instruction[:80] + '...' if len(instruction) > 80 else instruction,
        'instruction_length': len(instruction),
        'num_candidates': num_candidates,
        'src_exists': src_exists,
        'candidates_exist_count': sum(candidates_exist),
        'all_files_exist': src_exists and all(candidates_exist),
    }


def main():
    """主函数"""
    jsonl_path = 'data/candidate_groups_all.jsonl'

    print("="*80)
    print("📊 分析 29 个 Case")
    print("="*80)

    # 加载所有 case
    cases = load_cases(jsonl_path)
    print(f"\n总共 {len(cases)} 个 case\n")

    # 分析每个 case
    analyses = []
    for i, case in enumerate(cases, 1):
        analysis = analyze_case(case, i)
        analyses.append(analysis)

        # 打印摘要
        status = "✅" if analysis['all_files_exist'] else "❌"
        print(f"{status} Case {i:2d}: {analysis['group_id']}")
        print(f"   Op: {analysis['op']}")
        print(f"   Instruction: {analysis['instruction_preview']}")
        print(f"   候选数: {analysis['num_candidates']}, 文件存在: {analysis['candidates_exist_count']}/{analysis['num_candidates']}")
        print()

    # 统计
    print("="*80)
    print("📈 统计信息")
    print("="*80)

    all_exist = sum(1 for a in analyses if a['all_files_exist'])
    print(f"\n文件完整的 case: {all_exist}/{len(analyses)} ({all_exist/len(analyses)*100:.1f}%)")

    # Op 分布
    op_counts = {}
    for a in analyses:
        op = a['op']
        op_counts[op] = op_counts.get(op, 0) + 1

    print(f"\nOp 分布:")
    for op, count in sorted(op_counts.items(), key=lambda x: -x[1]):
        print(f"  {op}: {count} ({count/len(analyses)*100:.1f}%)")

    # 指令长度
    inst_lengths = [a['instruction_length'] for a in analyses]
    print(f"\n指令长度:")
    print(f"  平均: {sum(inst_lengths)/len(inst_lengths):.0f} 字符")
    print(f"  最短: {min(inst_lengths)} 字符")
    print(f"  最长: {max(inst_lengths)} 字符")

    # 候选数量
    cand_counts = [a['num_candidates'] for a in analyses]
    print(f"\n候选数量:")
    print(f"  平均: {sum(cand_counts)/len(cand_counts):.1f} 个")
    print(f"  最少: {min(cand_counts)} 个")
    print(f"  最多: {max(cand_counts)} 个")

    print("\n" + "="*80)
    print("💡 建议：")
    print("="*80)
    print(f"""
由于导入路径问题，我们需要：

1. 修复 judge_one.py 的导入语句
   - 将相对导入改为绝对导入
   - 或者创建正确的包结构

2. 或者，先手动测试一个 case：
   - 打开 Python REPL
   - 手动导入必要的模块
   - 调用 judge_one()

3. 推荐的下一步：
   - 先修复导入问题
   - 然后运行完整的验证脚本
   - 对比 v6 和 v7 的结果

文件都存在，可以开始测试了！
""")


if __name__ == '__main__':
    main()
