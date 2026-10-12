#!/usr/bin/env python3
"""
验证 v9 Q-H-E-P 架构在 29 个 case 上的表现

对每个 case：
1. 选择第一个候选图像（gen1）进行测试
2. 并发运行 3 次 v9 的 judge_one()，对 quality_score 取平均
3. 记录 Q/H/E/P 结果
"""
import json
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict

# 添加路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.orchestrator.judge_one import judge_one
from src.data.loaders import load_test_cases




def judge_one_run(group_id, candidate_id, op, instruction, src_path, tgt_path,
                  Q_threshold, H_threshold, verbose, run_id):
    """单次 judge_one 调用（用于并发）"""
    try:
        result = judge_one(
            uid=f"{group_id}::{candidate_id}::run{run_id}",
            op=op if op else 'edit',
            instruction=instruction,
            src_path=src_path,
            tgt_path=tgt_path,
            detector_engine='gpt-5.6-luna',
            classifier_engine='gpt-5.6-luna',
            judge_engine='gpt-5.6-luna',
            arbiter_engine='gpt-5.6-luna',
            verifier_engine='gpt-5.6-luna',
            Q_threshold=Q_threshold,
            H_threshold=H_threshold,
            use_enhanced_tools=True,
            use_roi_refinement=True,
            verbose=verbose,
        )
        return {'status': 'success', 'result': result, 'run_id': run_id}
    except Exception as e:
        return {'status': 'error', 'error': str(e), 'run_id': run_id}


def average_atomic_checks(results_list):
    """对多次运行的 atomic_check_results 取平均"""
    # 收集所有 check_id 的 quality_score
    check_scores = defaultdict(list)

    for result in results_list:
        for check in result.get('atomic_check_results', []):
            check_id = check['check_id']
            check_scores[check_id].append(check['quality_score'])

    # 计算平均值
    averaged_checks = {}
    for check_id, scores in check_scores.items():
        averaged_checks[check_id] = sum(scores) / len(scores)

    return averaged_checks


def merge_results_with_averaged_scores(base_result, averaged_checks, Q_threshold, H_threshold):
    """用平均后的 quality_score 更新 base_result 并重新聚合 H/E/P"""
    from src.orchestrator.hep_aggregator import aggregate_hep

    # 更新每个 atomic_check 的 quality_score
    for check in base_result['atomic_check_results']:
        check_id = check['check_id']
        if check_id in averaged_checks:
            check['quality_score'] = averaged_checks[check_id]

    # 重新聚合 H/E/P（使用平均后的分数）
    aggregated = aggregate_hep(
        atomic_check_results=base_result['atomic_check_results'],
        Q_threshold=Q_threshold,
        H_threshold=H_threshold,
    )

    base_result['aggregated'] = aggregated
    return base_result


def validate_one_case(case_data, verbose=False, num_runs=3):
    """验证一个 case（并发运行 num_runs 次，取平均）"""
    group_id = case_data['group_id']
    src_path = case_data['src_path']
    instruction = case_data['instruction']
    op = case_data.get('op', 'edit')
    tgt_path = case_data['tgt_path']
    candidate_id = case_data['uid'].split('::')[1] if '::' in case_data['uid'] else 'gen1'
    Q_threshold = 6.0
    H_threshold = 7.0

    print(f"\n{'='*80}")
    print(f"Case: {group_id} ({candidate_id})")
    print(f"Op: {op}")
    print(f"Instruction: {instruction[:100]}...")
    print(f"{'='*80}")
    print(f"🔄 并发运行 {num_runs} 次，取质量分数平均值...")

    try:
        # 并发运行 num_runs 次
        results_list = []
        with ThreadPoolExecutor(max_workers=num_runs) as executor:
            futures = [
                executor.submit(
                    judge_one_run,
                    group_id, candidate_id, op, instruction, src_path, tgt_path,
                    Q_threshold, H_threshold, verbose, run_id=i+1
                )
                for i in range(num_runs)
            ]

            for future in as_completed(futures):
                run_result = future.result()
                if run_result['status'] == 'success':
                    results_list.append(run_result['result'])
                    print(f"   ✓ Run {run_result['run_id']} 完成")
                else:
                    print(f"   ✗ Run {run_result['run_id']} 失败: {run_result['error']}")

        if not results_list:
            raise Exception(f"所有 {num_runs} 次运行都失败")

        print(f"✅ 成功完成 {len(results_list)}/{num_runs} 次运行")

        # 计算 atomic_check 的平均分数
        averaged_checks = average_atomic_checks(results_list)

        # 使用第一次运行的结果作为base，更新为平均分数并重新聚合
        result = merge_results_with_averaged_scores(
            base_result=results_list[0],
            averaged_checks=averaged_checks,
            Q_threshold=Q_threshold,
            H_threshold=H_threshold,
        )

        # 提取关键信息
        aggregated = result['aggregated']
        Q = aggregated.get('Q', {})
        H = aggregated.get('H', {})
        E = aggregated.get('E', {})
        P = aggregated.get('P', {})

        # 计算 verdict: Q和H都通过才算pass
        verdict = 'pass' if (Q.get('qualified') and H.get('qualified')) else 'fail'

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

        # 添加平均分数的统计信息
        avg_scores = list(averaged_checks.values())
        summary = {
            'group_id': group_id,
            'candidate_id': candidate_id,
            'op': op,
            'instruction_preview': instruction[:80] + '...',
            'verdict': verdict,
            'Q_qualified': Q.get('qualified'),
            'Q_failed': len(Q.get('failed_checks', [])) if isinstance(Q.get('failed_checks'), list) else 0,
            'Q_failed_checks': Q.get('failed_checks', []),
            'H_qualified': H.get('qualified'),
            'H_failed': len(H.get('failed_checks', [])) if isinstance(H.get('failed_checks'), list) else 0,
            'H_failed_checks': H.get('failed_checks', []),
            'E_score': E.get('score'),
            'P_score': P.get('score'),
            'atomic_checks': {
                'total': total_checks,
                'by_requirement': {'modify': m_checks, 'keep': k_checks, 'flexible': f_checks},
                'by_hep': {'hard_gate': h_checks, 'edit_quality': e_checks, 'preserve_quality': p_checks},
            },
            'atomic_check_results': atomic_results,  # 添加完整的原子检查结果
            'num_runs': len(results_list),
            'avg_quality_score_mean': sum(avg_scores) / len(avg_scores) if avg_scores else 0,
            'avg_quality_score_min': min(avg_scores) if avg_scores else 0,
            'avg_quality_score_max': max(avg_scores) if avg_scores else 0,
            'status': 'success',
        }

        # 打印摘要
        print(f"\n✅ 判决: {verdict} (基于 {len(results_list)} 次运行的平均分数)")
        print(f"\n📋 原子检查项: {total_checks} 个")
        print(f"   M/K/F: {m_checks}/{k_checks}/{f_checks}")
        print(f"   H/E/P: {h_checks}/{e_checks}/{p_checks}")
        print(f"   平均质量分数: {summary['avg_quality_score_mean']:.2f} (范围: {summary['avg_quality_score_min']:.2f} - {summary['avg_quality_score_max']:.2f})")
        print(f"\n🎯 Q/H/E/P 结果:")
        print(f"   Q (Baseline): {'✅ PASS' if Q.get('qualified') else '❌ FAIL'}")
        if not Q.get('qualified'):
            failed = Q.get('failed_checks', [])
            print(f"      失败检查: {len(failed)} 个")
            for fc in failed[:3]:  # 只显示前3个
                print(f"        - {fc.get('check_id', 'unknown')}: {fc.get('quality_score', 0):.1f}/10")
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
    print("📊 V9 整体分析")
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

        # Q 通过率（v9 新增）
        q_qualified = len([r for r in successful_results if r.get('Q_qualified')])
        print(f"\n🚦 Q (Baseline) 通过率:")
        print(f"   通过: {q_qualified}/{len(successful_results)} ({q_qualified/len(successful_results)*100:.1f}%)")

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


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description='验证 v9 Q-H-E-P 架构')
    parser.add_argument('--input',
                       default=None,
                       help='候选数据 JSONL 文件 (默认使用 v7 数据)')
    parser.add_argument('--limit', type=int, default=None,
                       help='限制测试数量')
    parser.add_argument('--num-runs', type=int, default=3,
                       help='每个case并发运行次数（默认3次，对quality_score取平均）')
    parser.add_argument('--output', default='v9_validation_results.jsonl',
                       help='输出结果文件')
    parser.add_argument('--verbose', action='store_true',
                       help='打印详细日志')
    args = parser.parse_args()

    # 加载数据
    print(f"加载测试用例...")
    try:
        cases = load_test_cases(cases_file=args.input)
    except FileNotFoundError as e:
        print(f"错误: {e}")
        return 1

    print(f"总共 {len(cases)} 个 case")

    if args.limit:
        cases = cases[:args.limit]
        print(f"限制测试: {len(cases)} 个 case")

    # 验证每个 case
    results = []
    for i, case_data in enumerate(cases, 1):
        print(f"\n\n{'#'*80}")
        print(f"# 进度: {i}/{len(cases)}")
        print(f"{'#'*80}")

        result = validate_one_case(case_data, verbose=args.verbose, num_runs=args.num_runs)
        if result:
            results.append(result)

    # 保存结果（处理numpy对象）
    def convert_numpy(obj):
        """递归转换numpy对象为Python原生类型"""
        import numpy as np
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, dict):
            return {k: convert_numpy(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [convert_numpy(item) for item in obj]
        else:
            return obj

    output_path = Path(args.output)
    with open(output_path, 'w') as f:
        for r in results:
            cleaned = convert_numpy(r)
            f.write(json.dumps(cleaned, ensure_ascii=False) + '\n')
    print(f"\n✅ 结果已保存到: {output_path.absolute()}")

    # 分析结果
    analyze_results(results)

    print(f"\n{'='*80}")
    print("✅ 验证完成！")
    print(f"{'='*80}")


if __name__ == '__main__':
    main()
