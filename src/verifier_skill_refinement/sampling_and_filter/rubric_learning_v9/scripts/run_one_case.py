#!/usr/bin/env python3
"""跑单个 case 的真实推理（会调用 LLM），用于验证判断链路。

用法:
    python scripts/run_one_case.py [--case_index 0] [--output out.json]
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.orchestrator.judge_one import judge_one


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='data/test_cases/pico_sft_229964_v0_all_candidates_hep.json')
    ap.add_argument('--case_index', type=int, default=0, help='第几个 candidate')
    ap.add_argument('--output', default='data/validation_results/one_case_run.json')
    ap.add_argument('--engine', default='gpt-5.6-luna')
    args = ap.parse_args()

    data = json.load(open(args.data))
    cand = data['candidates'][args.case_index]

    uid = f"{data['group_id']}::{cand['candidate_id']}"
    print('=' * 70)
    print(f'Case : {uid}')
    print(f'op   : {data.get("op")}')
    print(f'src  : {Path(data["src_path"]).name}')
    print(f'tgt  : {Path(cand["tgt_path"]).name}')
    print(f'instr: {data["instruction"][:100]}...')
    print('=' * 70)
    print()

    t0 = time.time()
    result = judge_one(
        uid=uid,
        op=data.get('op', 'edit'),
        instruction=data['instruction'],
        src_path=data['src_path'],
        tgt_path=cand['tgt_path'],
        detector_engine=args.engine,
        classifier_engine=args.engine,
        judge_engine=args.engine,
        arbiter_engine=args.engine,
        verifier_engine=args.engine,
        Q_threshold=6.0,
        H_threshold=7.0,
        use_enhanced_tools=True,
        use_roi_refinement=True,
        verbose=True,
    )
    elapsed = time.time() - t0

    print()
    print('=' * 70)
    print(f'完成，耗时 {elapsed:.0f}s')
    print('=' * 70)

    # 摘要
    agg = result.get('aggregated', {})
    print(f"\n判决: {agg.get('verdict')}")
    print(f"  Q: {agg.get('Q', {}).get('qualified')}")
    print(f"  H: {agg.get('H', {}).get('qualified')}")
    print(f"  E: {agg.get('E', {}).get('score')}")
    print(f"  P: {agg.get('P', {}).get('score')}")

    print(f"\n原子检查 ({len(result.get('atomic_check_results', []))} 项):")
    for c in result.get('atomic_check_results', []):
        ev = c.get('evidence', {})
        print(f"  [{c.get('quality_score'):>4}] {c.get('check_id')}")
        print(f"        问: {c.get('description', '')[:70]}")
        print(f"        观察: {ev.get('visual_observation', '')[:70]}")
        print(f"        相关ROI: {len(ev.get('relevant_rois', []))} 个")

    # 存盘检查
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, 'w') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    size_mb = out.stat().st_size / 1024 / 1024
    print(f"\n已存: {out}  ({size_mb:.2f} MB)")

    # 验证存盘里没有 numpy 残留
    viz = result.get('tool_results', {}).get('visualization', {})
    has_image = [k for k, v in viz.items() if isinstance(v, dict) and 'image' in v]
    print(f"存盘中的可视化工具: {len(viz)} 个")
    print(f"残留 image 字段: {has_image if has_image else '无 ✓'}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
