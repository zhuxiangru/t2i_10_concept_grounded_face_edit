#!/usr/bin/env python3
"""
批量验证一个组的所有候选图片
用法: python batch_validate_one_group.py pico_sft_229964_v0
"""
import json
import sys
from pathlib import Path

# Add parent directory to path
script_dir = Path(__file__).parent
v9_root = script_dir.parent
sys.path.insert(0, str(v9_root))

from src.orchestrator.judge_one import judge_one


def validate_group(group_id):
    """验证指定组的所有候选"""
    # 读取候选数据
    with open('../rubric_learning_v7/data/candidate_groups_all.jsonl', 'r') as f:
        for line in f:
            data = json.loads(line)
            if data['group_id'] == group_id:
                group_data = data
                break
        else:
            print(f"❌ 未找到组: {group_id}")
            return

    print(f"{'='*80}")
    print(f"验证组: {group_id}")
    print(f"指令: {group_data['instruction'][:100]}...")
    print(f"候选数量: {len(group_data['candidates'])}")
    print(f"{'='*80}\n")

    results = []

    for i, cand in enumerate(group_data['candidates'], 1):
        candidate_id = cand['candidate_id']
        tgt_path = cand['tgt_path']

        print(f"\n[{i}/{len(group_data['candidates'])}] 测试 {candidate_id}...")

        try:
            result = judge_one(
                uid=f"{group_id}::{candidate_id}",
                op=group_data.get('op', 'edit'),
                instruction=group_data['instruction'],
                src_path=group_data['src_path'],
                tgt_path=tgt_path,
                detector_engine='gpt-5.6-luna',
                classifier_engine='gpt-5.6-luna',
                judge_engine='gpt-5.6-luna',
                arbiter_engine='gpt-5.6-luna',
                verifier_engine='gpt-5.6-luna',
                Q_threshold=6.0,  # v9 新增
                H_threshold=7.0,
                use_enhanced_tools=True,
                use_roi_refinement=True,
                verbose=True,
            )

            agg = result['aggregated']
            q_qualified = agg.get('Q', {}).get('qualified')
            q_failed = len(agg.get('Q', {}).get('failed_checks', []))
            h_qualified = agg['H']['qualified']
            h_failed = len(agg['H'].get('failed_checks', []))
            e_score = agg['E']['score']
            p_score = agg['P']['score']

            result_summary = {
                'index': i,
                'candidate_id': candidate_id,
                'tgt_path': tgt_path,
                'verdict': agg['verdict'],
                'Q': {
                    'qualified': q_qualified,
                    'failed_count': q_failed,
                },
                'H': {
                    'qualified': h_qualified,
                    'failed_count': h_failed,
                },
                'E': e_score,
                'P': p_score,
                'atomic_checks': result.get('atomic_checks', []),
                'atomic_check_results': result.get('atomic_check_results', []),
            }

            results.append(result_summary)

            q_status = "✓" if q_qualified else f"✗ ({q_failed} failed)"
            h_status = "✓" if h_qualified else f"✗ ({h_failed} failed)"
            e_str = f"{e_score:.2f}" if e_score is not None else "N/A"
            p_str = f"{p_score:.2f}" if p_score is not None else "N/A"

            print(f"  判决: {agg['verdict'].upper()}")
            print(f"  Q: {q_status} | H: {h_status} | E: {e_str} | P: {p_str}")

        except Exception as e:
            print(f"  ❌ 错误: {str(e)}")
            results.append({
                'index': i,
                'candidate_id': candidate_id,
                'tgt_path': tgt_path,
                'verdict': 'error',
                'error': str(e),
            })

    # 保存结果
    output_path = Path(f'{group_id}_all_candidates_hep.json')
    with open(output_path, 'w') as f:
        json.dump({
            'group_id': group_id,
            'instruction': group_data['instruction'],
            'src_path': group_data['src_path'],
            'op': group_data.get('op', 'edit'),
            'candidates': results,
        }, f, ensure_ascii=False, indent=2)

    # 打印汇总
    print(f"\n{'='*80}")
    print(f"汇总结果")
    print(f"{'='*80}")
    print(f"{'候选ID':<12} {'判决':<8} {'Q':<6} {'H':<6} {'E':<6} {'P':<6}")
    print(f"{'-'*80}")

    for r in results:
        if 'Q' in r and isinstance(r['Q'], dict) and 'H' in r and isinstance(r['H'], dict):
            q_str = "✓" if r['Q']['qualified'] else "✗"
            h_str = "✓" if r['H']['qualified'] else "✗"
            e_str = f"{r['E']:.2f}" if r['E'] is not None else "N/A"
            p_str = f"{r['P']:.2f}" if r['P'] is not None else "N/A"
            print(f"{r['candidate_id']:<12} {r['verdict']:<8} {q_str:<6} {h_str:<6} {e_str:<6} {p_str:<6}")
        else:
            print(f"{r['candidate_id']:<12} ERROR")

    # P分数排序
    valid_results = [r for r in results if 'P' in r and r['P'] is not None]
    if valid_results:
        sorted_by_p = sorted(valid_results, key=lambda x: x['P'], reverse=True)
        print(f"\n按P分数排序 (降序):")
        for r in sorted_by_p:
            print(f"  {r['candidate_id']}: P={r['P']:.2f}")

    print(f"\n✅ 结果已保存到: {output_path.absolute()}")
    return results


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("用法: python batch_validate_one_group.py <group_id>")
        print("示例: python batch_validate_one_group.py pico_sft_229964_v0")
        sys.exit(1)

    group_id = sys.argv[1]
    validate_group(group_id)
