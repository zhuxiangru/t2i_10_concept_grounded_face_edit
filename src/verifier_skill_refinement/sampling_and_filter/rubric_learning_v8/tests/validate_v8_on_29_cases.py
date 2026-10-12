#!/usr/bin/env python3
"""
验证 v8 Atomic Check 架构在 29 个 case 上的表现

对每个 case：
1. 选择第一个候选图像（gen1）进行测试
2. 运行 v8 的 judge_one() with use_atomic_checks=True
3. 记录结果和原子检查项使用情况
4. 分析判决的合理性
"""
import json
import sys
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.orchestrator.judge_one import judge_one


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
        # 运行 v8 Atomic Check 架构（纯 v8，不需要参数开关）
        result = judge_one(
            uid=f"{group_id}::{candidate_id}",
            op=op if op else 'edit',
            instruction=instruction,
            src_path=src_path,
            tgt_path=tgt_path,
            detector_engine='gpt-6-astra',
            classifier_engine='gpt-6-astra',
            judge_engine='gpt-6-astra',
            arbiter_engine='gpt-6-astra',
            verifier_engine='gpt-6-astra',
            verbose=verbose,
        )

        # 提取关键信息
        aggregated = result['aggregated']
        verdict = aggregated['verdict']
        H = aggregated.get('H', {})
        E = aggregated.get('E', {})
        P = aggregated.get('P', {})

        # 原子检查项信息
        atomic_checks = result.get('atomic_checks', [])
        atomic_results = result.get('atomic_check_results', [])

        # 统计
        total_checks = len(atomic_checks)
        m_checks = len([c for c in atomic_checks if c.get('requirement_mode') == 'modify'])
        k_checks = len([c for c in atomic_checks if c.get('requirement_mode') == 'keep'])
        f_checks = len([c for c in atomic_checks if c.get('requirement_mode') == 'flexible'])

        h_checks = len([c for c in atomic_checks if 'hard_gate' in c.get('hep_usage', [])])
        e_checks = len([c for c in atomic_checks if 'edit_quality' in c.get('hep_usage', [])])
        p_checks = len([c for c in atomic_checks if 'preserve_quality' in c.get('hep_usage', [])])

        summary = {
            'group_id': group_id,
            'candidate_id': candidate_id,
            'op': op,
            'instruction_preview': instruction[:80] + '...',
            'verdict': verdict,
            'H_qualified': H.get('qualified'),
            'H_failed': len(H.get('failed_checks', [])) if isinstance(H.get('failed_checks'), list) else 0,
            'E_score': E.get('score'),
            'P_score': P.get('score'),
            'atomic_checks': {
                'total': total_checks,
                'by_requirement': {'modify': m_checks, 'keep': k_checks, 'flexible': f_checks},
                'by_hep': {'hard_gate': h_checks, 'edit_quality': e_checks, 'preserve_quality': p_checks},
            },
            'status': 'success',
        }

        # 打印摘要
        print(f"\n✅ 判决: {verdict}")
        print(f"\n📋 原子检查项: {total_checks} 个")
        print(f"   M/K/F: {m_checks}/{k_checks}/{f_checks}")
        print(f"   H/E/P: {h_checks}/{e_checks}/{p_checks}")
        print(f"\n🎯 H/E/P 结果:")
        print(f"   H (Hard Gate): {'✅ PASS' if H.get('qualified') else '❌ FAIL'}")
        if not H.get('qualified'):
            print(f"      失败检查: {H.get('failed_checks', [])}")
        if E.get('score') is not None:
            print(f"   E (Edit Quality): {E['score']:.2f}")
        if P.get('score') is not None:
            print(f"   P (Preserve Quality): {P['score']:.2f}")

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

        # H 通过率
        h_qualified = len([r for r in successful_results if r.get('H_qualified')])
        print(f"\n🚦 H (Hard Gate) 通过率:")
        print(f"   通过: {h_qualified}/{len(successful_results)} ({h_qualified/len(successful_results)*100:.1f}%)")

        # E/P 分数分布
        E_scores = [r['E_score'] for r in successful_results if r.get('E_score') is not None]
        P_scores = [r['P_score'] for r in successful_results if r.get('P_score') is not None]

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

        # 原子检查项统计
        check_counts = [r['atomic_checks']['total'] for r in successful_results]
        if check_counts:
            print(f"\n📋 原子检查项数量:")
            print(f"   平均: {sum(check_counts)/len(check_counts):.1f} 个")
            print(f"   最小: {min(check_counts)} 个")
            print(f"   最大: {max(check_counts)} 个")

        # M/K/F 分布
        total_m = sum(r['atomic_checks']['by_requirement']['modify'] for r in successful_results)
        total_k = sum(r['atomic_checks']['by_requirement']['keep'] for r in successful_results)
        total_f = sum(r['atomic_checks']['by_requirement']['flexible'] for r in successful_results)
        total_mkf = total_m + total_k + total_f

        print(f"\n🔤 M/K/F 分布:")
        print(f"   Modify: {total_m} ({total_m/total_mkf*100:.1f}%)")
        print(f"   Keep: {total_k} ({total_k/total_mkf*100:.1f}%)")
        print(f"   Flexible: {total_f} ({total_f/total_mkf*100:.1f}%)")

        # H/E/P 分布
        total_h = sum(r['atomic_checks']['by_hep']['hard_gate'] for r in successful_results)
        total_e = sum(r['atomic_checks']['by_hep']['edit_quality'] for r in successful_results)
        total_p = sum(r['atomic_checks']['by_hep']['preserve_quality'] for r in successful_results)

        print(f"\n🎯 H/E/P 参与度:")
        print(f"   Hard Gate: {total_h} 个检查项")
        print(f"   Edit Quality: {total_e} 个检查项")
        print(f"   Preserve Quality: {total_p} 个检查项")


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description='验证 v8 Atomic Check 架构')
    parser.add_argument('--jsonl',
                       default='../rubric_learning_v7/data/candidate_groups_all.jsonl',
                       help='候选数据 JSONL 文件')
    parser.add_argument('--limit', type=int, default=None,
                       help='限制测试数量')
    parser.add_argument('--output', default='v8_validation_results.jsonl',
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
    output_path = Path(args.output)
    with open(output_path, 'w') as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(f"\n✅ 结果已保存到: {output_path.absolute()}")

    # 分析结果
    analyze_results(results)

    print(f"\n{'='*80}")
    print("✅ 验证完成！")
    print(f"{'='*80}")


if __name__ == '__main__':
    main()
