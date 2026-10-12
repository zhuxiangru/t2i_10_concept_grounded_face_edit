"""Compare IoU=0.6 vs 0.3 on train96 (Detector=gpt-5.4).

正类=坏图(fail). 报 accuracy / recall(坏图召回,1-漏检率) / precision / FP / FN / ROI 统计.

Usage:
    python3 -m rubric_learning_v5.scripts.analyze_iou_train96
"""
import json
import statistics
from pathlib import Path

ARCHIVE = Path(__file__).parent.parent.parent / "rubric_learning_archive"
GT_FILE = ARCHIVE / "rounds/round2/annotations_updated.json"
RESULTS_DIR = Path("/tmp/iou_train96")

def load_gt():
    gt = {}
    for r in json.load(GT_FILE.open()):
        if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict"):
            gt[r["uid"]] = str(r["manual_verdict"]).lower()
    return gt

def score_one_file(path, gt):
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
        g = gt.get(r.get("uid"))
        if g not in ("pass", "fail"):
            continue
        agg = r.get("aggregated") or {}
        pred = agg.get("verdict")
        roi_counts.append(len(r.get("per_roi_verdicts") or []))
        if (pred is None or pred == "errored" or r.get("errored")
                or agg.get("severity") == "unscored"):
            err += 1
            continue
        p = "pass" if str(pred).startswith("pass") else "fail"
        if g == "fail" and p == "fail": tp += 1
        elif g == "pass" and p == "pass": tn += 1
        elif g == "pass" and p == "fail": fp += 1
        else: fn += 1
    tot = tp + fp + fn + tn
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn, "err": err, "tot": tot,
        "acc": (tp + tn) / tot if tot else 0,
        "recall": tp / (tp + fn) if (tp + fn) else 0,
        "precision": tp / (tp + fp) if (tp + fp) else 0,
        "roi_mean": statistics.mean(roi_counts) if roi_counts else 0,
        "roi_max": max(roi_counts) if roi_counts else 0,
    }

def main():
    gt = load_gt()
    print(f"Loaded GT: {len(gt)} UIDs")
    print("train96, Detector=gpt-5.4. 正类=坏图(fail). Recall=坏图召回率(1-漏检率), FP=误杀好图")
    print()
    print(f"{'IoU':>5s} {'Acc':>6s} {'Recall':>7s} {'Prec':>6s} {'TP':>3s} {'FP':>3s} {'FN':>3s} {'TN':>3s} {'Err':>3s} {'N':>3s} "
          f"{'ROI_mean':>9s} {'ROI_max':>8s}")
    print("-" * 95)
    for thr in [0.6, 0.3]:
        path = RESULTS_DIR / f"v5_train96_iou{thr}.jsonl"
        s = score_one_file(path, gt)
        if s is None:
            print(f"{thr:>5.1f}  (文件未生成)")
            continue
        print(f"{thr:>5.1f} {s['acc']*100:>5.1f}% {s['recall']*100:>6.1f}% {s['precision']*100:>5.1f}% "
              f"{s['tp']:>3d} {s['fp']:>3d} {s['fn']:>3d} {s['tn']:>3d} {s['err']:>3d} {s['tot']:>3d} "
              f"{s['roi_mean']:>9.1f} {s['roi_max']:>8d}")

if __name__ == "__main__":
    main()
