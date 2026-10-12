#!/usr/bin/env python3
"""
验证新 DP v7 在 29 个 case 上的表现

对每个 case：
1. 选择第一个候选图像（gen1）进行测试
2. 运行新 DP v7 的 judge_one()
3. 记录结果和工具使用情况
4. 分析判决的合理性
"""
import json
import sys
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from orchestrator.judge_one import judge_one


def load_candidates(jsonl_path):
    """加载候选数据"""
    candidates = []
    with open(jsonl_path, 'r') as f:
        for line in f:
            candidates.append(json.loads(line))
    return candidates


def validate_one_case(case_data, verbose=False):
    """验证一个 case"""
    group_id = case_data['group_id']
    src_path = case_data['src_path']
    instruction = case_data['instruction']
    op = case_data.get('op', 'edit')

    # 选择第一个候选
    if not case_data['candidates']:
        return None

    tgt_path = case_data['candidates'][0]['tgt_path']
    candidate_id = case_data['candidates'][0]['candidate_id']

    print(f"\n{'='*80}")
    print(f"Case: {group_id} ({candidate_id})")
    print(f"Op: {op}")
    print(f"Instruction: {instruction[:100]}...")
    print(f"{'='*80}")

    try:
        # 运行新 DP v7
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
            verbose=verbose,
        )

        # 提取关键信息
        verdict = result['aggregated']['verdict']
        E = result['aggregated'].get('E')
        P = result['aggregated'].get('P')
        reason = result['aggregated'].get('reason', '')

        # 工具使用情况
        tools = result.get('tool_results', {})
        best_alignment = tools.get('alignment', {}).get('best_method')
        viz_count = len([v for v in tools.get('visualization', {}).values() if v.get('status') == 'success'])
        signal_count = len([s for s in tools.get('signals', {}).values() if s.get('status') == 'success'])
        roi_refined_count = len([r for r in tools.get('roi_refined', {}).values() if r.get('status') == 'success'])

        # ROI 数量
        roi_count = len(result.get('per_roi_verdicts', []))

        summary = {
            'group_id': group_id,
            'candidate_id': candidate_id,
            'op': op,
            'instruction_preview': instruction[:80] + '...',
            'verdict': verdict,
            'E': E,
            'P': P,
            'reason': reason,
            'roi_count': roi_count,
            'tools': {
                'best_alignment': best_alignment,
                'viz_success': viz_count,
                'signal_success': signal_count,
                'roi_refined_success': roi_refined_count,
            },
            'status': 'success',
        }

        # 打印摘要
        print(f"\n✅ 判决: {verdict}")
        if E is not None:
            print(f"   编辑质量 (E): {E:.2f}")
        if P is not None:
            print(f"   保持质量 (P): {P:.2f}")
        if reason:
            print(f"   原因: {reason}")
        print(f"   ROI 数量: {roi_count}")
        print(f"\n🛠️ 工具使用:")
        print(f"   配准方法: {best_alignment}")
        print(f"   可视化: {viz_count}/5 成功")
        print(f"   客观信号: {signal_count}/8 成功")
        print(f"   ROI 精配准: {roi_refined_count}/{roi_count} 成功")

        return summary

    except Exception as e:
        print(f"\n❌ 错误: {str(e)}")
        import traceback
        traceback.print_exc()

        return {
            'group_id': group_id,
            'candidate_id': candidate_id,
            'op': op,
            'verdict': 'error',
            'error': str(e),
            'status': 'error',
        }


def analyze_results(results):
    """分析结果"""
    print(f"\n{'='*80}")
    print("📊 整体分析")
    print(f"{'='*80}")

    # 统计
    total = len(results)
    success = len([r for r in results if r.get('status') == 'success'])
    error = len([r for r in results if r.get('status') == 'error'])

    print(f"\n总数: {total}")
    print(f"成功: {success} ({success/total*100:.1f}%)")
    print(f"失败: {error} ({error/total*100:.1f}%)")

    # 判决分布
    successful_results = [r for r in results if r.get('status') == 'success']
    if successful_results:
        verdicts = {}
        for r in successful_results:
            v = r['verdict']
            verdicts[v] = verdicts.get(v, 0) + 1

        print(f"\n📊 判决分布:")
        for verdict, count in sorted(verdicts.items(), key=lambda x: -x[1]):
            print(f"   {verdict}: {count} ({count/len(successful_results)*100:.1f}%)")

        # E/P 分数分布
        E_scores = [r['E'] for r in successful_results if r.get('E') is not None]
        P_scores = [r['P'] for r in successful_results if r.get('P') is not None]

        if E_scores:
            print(f"\n📈 编辑质量 (E):")
            print(f"   平均: {sum(E_scores)/len(E_scores):.2f}")
            print(f"   最小: {min(E_scores):.2f}")
            print(f"   最大: {max(E_scores):.2f}")

        if P_scores:
            print(f"\n📈 保持质量 (P):")
            print(f"   平均: {sum(P_scores)/len(P_scores):.2f}")
            print(f"   最小: {min(P_scores):.2f}")
            print(f"   最大: {max(P_scores):.2f}")

        # 工具使用统计
        alignment_methods = {}
        for r in successful_results:
            method = r.get('tools', {}).get('best_alignment')
            if method:
                alignment_methods[method] = alignment_methods.get(method, 0) + 1

        if alignment_methods:
            print(f"\n🔧 配准方法分布:")
            for method, count in sorted(alignment_methods.items(), key=lambda x: -x[1]):
                print(f"   {method}: {count} ({count/len(successful_results)*100:.1f}%)")

        # ROI 精配准成功率
        total_rois = sum(r['roi_count'] for r in successful_results)
        total_refined = sum(r.get('tools', {}).get('roi_refined_success', 0) for r in successful_results)
        if total_rois > 0:
            print(f"\n🎯 ROI 精配准:")
            print(f"   总 ROI 数: {total_rois}")
            print(f"   精配准成功: {total_refined} ({total_refined/total_rois*100:.1f}%)")


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description='验证新 DP v7')
    parser.add_argument('--jsonl', default='data/candidate_groups_all.jsonl',
                       help='候选数据 JSONL 文件')
    parser.add_argument('--limit', type=int, default=None,
                       help='限制测试数量')
    parser.add_argument('--output', default='validation_results.jsonl',
                       help='输出结果文件')
    parser.add_argument('--verbose', action='store_true',
                       help='打印详细日志')
    args = parser.parse_args()

    # 加载数据
    print(f"加载候选数据: {args.jsonl}")
    candidates = load_candidates(args.jsonl)
    print(f"总共 {len(candidates)} 个 case")

    if args.limit:
        candidates = candidates[:args.limit]
        print(f"限制测试: {len(candidates)} 个 case")

    # 验证每个 case
    results = []
    for i, case_data in enumerate(candidates, 1):
        print(f"\n\n{'#'*80}")
        print(f"# 进度: {i}/{len(candidates)}")
        print(f"{'#'*80}")

        result = validate_one_case(case_data, verbose=args.verbose)
        if result:
            results.append(result)

    # 保存结果
    with open(args.output, 'w') as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(f"\n✅ 结果已保存到: {args.output}")

    # 分析结果
    analyze_results(results)

    print(f"\n{'='*80}")
    print("✅ 验证完成！")
    print(f"{'='*80}")


if __name__ == '__main__':
    main()
