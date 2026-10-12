"""Analyze IoU threshold grid search results.

Reads 6 rounds of wrong18 results (IoU=0.3/0.4/0.5/0.6/0.7/0.9) and compares:
- Binary accuracy (TP+TN) / N
- FP (放过坏图), FN (误杀好图)
- ROI 数统计 (mean/median/max)

Usage:
    python3 -m rubric_learning_v6.scripts.analyze_iou_grid
"""
import json
import statistics
from pathlib import Path
from collections import Counter

ARCHIVE = Path(__file__).parent.parent.parent / "rubric_learning_archive"
GT_FILE = ARCHIVE / "rounds/round2/annotations_updated.json"
RESULTS_DIR = Path("/tmp/iou_grid_search")

def load_gt():
    """Load ground truth from annotations_updated.json."""
    gt = {}
    for r in json.load(GT_FILE.open()):
        if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict"):
            gt[r["uid"]] = str(r["manual_verdict"]).lower()
    return gt

def score_one_file(path: Path, gt: dict):
    """Compute binary metrics for one result file."""
    if not path.exists():
        return None

    tp = fp = fn = tn = err = 0
    roi_counts = []

    for line in path.open():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except:
            continue

        uid = r.get("uid")
        g = gt.get(uid)
        if g not in ("pass", "fail"):
            continue

        agg = r.get("aggregated") or {}
        pred = agg.get("verdict")

        # ROI count
        roi_counts.append(len(r.get("per_roi_verdicts") or []))

        # errored 有多种形态: None / "errored" / 顶层 errored 字段 / severity=unscored
        if (pred is None or pred == "errored" or r.get("errored")
                or agg.get("severity") == "unscored"):
            err += 1
            continue

        p = "pass" if str(pred).startswith("pass") else "fail"

        # 正类 = 坏图 (fail). 定义:
        #   TP = GT坏 & 判坏 (正确抓到坏图)
        #   TN = GT好 & 判好 (正确放过好图)
        #   FP = GT好 & 判坏 (误杀好图) —— FP 优先原则要压低这个
        #   FN = GT坏 & 判好 (漏检坏图)
        if g == "fail" and p == "fail": tp += 1
        elif g == "pass" and p == "pass": tn += 1
        elif g == "pass" and p == "fail": fp += 1
        else: fn += 1  # g==fail and p==pass

    tot = tp + fp + fn + tn
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn, "err": err,
        "tot": tot,
        "acc": (tp + tn) / tot if tot else 0,
        # recall (坏图召回率) = TP / (TP+FN) —— 抓到的坏图占所有坏图比例; 1-recall = 漏检率
        "recall": tp / (tp + fn) if (tp + fn) else 0,
        # precision (判坏的准确率) = TP / (TP+FP)
        "precision": tp / (tp + fp) if (tp + fp) else 0,
        "roi_mean": statistics.mean(roi_counts) if roi_counts else 0,
        "roi_median": statistics.median(roi_counts) if roi_counts else 0,
        "roi_max": max(roi_counts) if roi_counts else 0,
    }

def main():
    gt = load_gt()
    print(f"Loaded GT: {len(gt)} UIDs")
    print("正类=坏图(fail). Recall=坏图召回率(1-漏检率), Precision=判坏准确率, FP=误杀好图")
    print()

    thresholds = [0.3, 0.4, 0.5, 0.6, 0.7, 0.9]

    print(f"{'IoU':>5s} {'Acc':>6s} {'Recall':>7s} {'Prec':>6s} {'TP':>3s} {'FP':>3s} {'FN':>3s} {'TN':>3s} {'Err':>3s} {'N':>3s} "
          f"{'ROI_mean':>9s} {'ROI_max':>8s}")
    print("-" * 95)

    results = {}
    for thr in thresholds:
        path = RESULTS_DIR / f"v5_wrong18_iou{thr}.jsonl"
        stats = score_one_file(path, gt)

        if stats is None:
            print(f"{thr:>5.1f}  (文件未生成)")
            continue

        results[thr] = stats
        print(f"{thr:>5.1f} {stats['acc']*100:>5.1f}% {stats['recall']*100:>6.1f}% {stats['precision']*100:>5.1f}% "
              f"{stats['tp']:>3d} {stats['fp']:>3d} {stats['fn']:>3d} {stats['tn']:>3d} "
              f"{stats['err']:>3d} {stats['tot']:>3d} "
              f"{stats['roi_mean']:>9.1f} {stats['roi_max']:>8.0f}")

    print()
    print("=" * 90)
    if results:
        best_thr = max(results.items(), key=lambda x: x[1]['acc'])
        print(f"最高准确率: IoU={best_thr[0]} acc={best_thr[1]['acc']*100:.1f}% "
              f"(FP={best_thr[1]['fp']}, FN={best_thr[1]['fn']})")

        # FP 优先原则: 在准确率接近的情况下(±2%),选 FP 更低的
        top3 = sorted(results.items(), key=lambda x: x[1]['acc'], reverse=True)[:3]
        if len(top3) >= 2:
            best_acc = top3[0][1]['acc']
            fp_candidates = [(t, s) for t, s in top3 if abs(s['acc'] - best_acc) <= 0.02]
            if len(fp_candidates) > 1:
                fp_best = min(fp_candidates, key=lambda x: x[1]['fp'])
                print(f"FP优先推荐: IoU={fp_best[0]} acc={fp_best[1]['acc']*100:.1f}% "
                      f"(FP={fp_best[1]['fp']}, FN={fp_best[1]['fn']})")

if __name__ == "__main__":
    main()
