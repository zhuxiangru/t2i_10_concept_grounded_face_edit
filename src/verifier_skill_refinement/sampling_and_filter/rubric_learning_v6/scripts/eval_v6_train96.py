"""v6 train96 accuracy evaluation script.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.eval_v6_train96 [result_jsonl_path]

If no path is given, uses the default v6_train96_test_1786970303.jsonl.
"""
import json
import sys
from pathlib import Path
from collections import defaultdict

SF = Path(__file__).parent.parent.parent
GT_PATH = SF / 'rubric_learning_v6/gt_registry/gt_authoritative.json'

DEFAULT_RESULT = SF / 'rubric_learning_v6/rounds/v6_train96_test_1786970303.jsonl'


def load_gt(path):
    raw = json.loads(path.read_text())
    # gt_authoritative.json 结构: {"_meta": {...}, "gt": {uid: verdict}}
    if 'gt' in raw:
        return raw['gt']
    # fallback: 直接是 uid->verdict 的平铺结构
    return {k: v for k, v in raw.items() if k != '_meta'}


def load_results(path):
    rows = {}
    for line in path.open():
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        rows[r['uid']] = r  # 后写者覆盖前写者，取最新
    return rows


def compute_metrics(rows, gt):
    correct = fp = fn = skip = 0
    fn_cases = []
    fp_cases = []

    for uid, r in rows.items():
        agg = r.get('aggregated') or {}
        pred = agg.get('verdict', '')
        truth = gt.get(uid, '')

        # skip: GT里没有、GT标skip、或打分失败
        if not truth or truth == 'skip':
            skip += 1
            continue
        if pred in (None, 'errored') or agg.get('severity') == 'unscored':
            skip += 1
            continue

        pred_pass = pred == 'pass'
        truth_pass = truth == 'pass'

        if pred_pass == truth_pass:
            correct += 1
        elif pred_pass and not truth_pass:
            fp += 1
            fp_cases.append({'uid': uid, 'op': r.get('op', '')})
        else:
            fn += 1
            fn_cases.append({
                'uid': uid,
                'op': r.get('op', ''),
                'driver': agg.get('min_score_dp', ''),
                'min_score': agg.get('min_score', ''),
            })

    return correct, fp, fn, skip, fn_cases, fp_cases


def dp_stats(rows):
    dp_total = defaultdict(int)
    dp_fail = defaultdict(int)
    for r in rows.values():
        agg = r.get('aggregated') or {}
        if agg.get('verdict') in (None, 'errored') or agg.get('severity') == 'unscored':
            continue
        for roi in (r.get('per_roi_verdicts') or []):
            dp = roi.get('dp_category', '')
            if dp:
                dp_total[dp] += 1
                if roi.get('verdict') == 'fail':
                    dp_fail[dp] += 1
    return dp_total, dp_fail


def main():
    result_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RESULT
    if not result_path.exists():
        print(f'ERROR: result file not found: {result_path}')
        sys.exit(1)

    gt = load_gt(GT_PATH)
    rows = load_results(result_path)

    print(f'结果文件: {result_path.name}')
    print(f'唯一uid数: {len(rows)}  GT条数: {len(gt)}')

    correct, fp, fn, skip, fn_cases, fp_cases = compute_metrics(rows, gt)
    total = correct + fp + fn

    print(f'\n=== Binary Metrics ===')
    print(f'GT-matched: {total}  skip: {skip}')
    if total:
        print(f'Accuracy:   {correct/total*100:.1f}%  ({correct}/{total})')
        print(f'FP:         {fp}')
        print(f'FN:         {fn}')

    dp_total, dp_fail = dp_stats(rows)
    new_dps = {'DP2_position', 'DP10_perspective', 'DP13_aspect'}
    print(f'\n=== DP触发率 ===')
    for dp in sorted(dp_total.keys()):
        marker = '  *** NEW' if dp in new_dps else ''
        print(f'  {dp:<25} {dp_total[dp]:>4}次  fail={dp_fail[dp]}{marker}')

    print(f'\n=== FN案例 ({len(fn_cases)}个，漏检) ===')
    for c in fn_cases:
        print(f'  {c["uid"]}  op={c["op"]}  driver={c["driver"]}  min_score={c["min_score"]}')

    print(f'\n=== FP案例 ({len(fp_cases)}个，误报) ===')
    for c in fp_cases:
        print(f'  {c["uid"]}  op={c["op"]}')


if __name__ == '__main__':
    main()
