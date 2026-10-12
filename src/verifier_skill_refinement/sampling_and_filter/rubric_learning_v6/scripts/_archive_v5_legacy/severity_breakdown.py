"""按 severity 档位(clean/borderline/moderate/severe)分层看各版本准确率.
揭示 pipeline 在不同置信档的可靠度. 用权威GT.
Usage: python3 -m rubric_learning_v6.scripts.severity_breakdown <result.jsonl> [label]
或不带参数: 对比 P6.15 vs iou0.3
"""
import json, sys
from pathlib import Path
from collections import defaultdict
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v6.gt_registry.gt_loader import load_authoritative_gt

def analyze(path, gt):
    recs=[json.loads(l) for l in open(path) if l.strip()]
    # severity -> [(gt, pred), ...]
    buckets=defaultdict(list); seen=set()
    for r in recs:
        u=r.get("uid")
        if u in seen: continue
        seen.add(u)
        g=gt.get(u)
        if g not in ("pass","fail"): continue
        agg=r.get("aggregated") or {}
        v=agg.get("verdict"); sev=agg.get("severity")
        if v in (None,"errored") or sev=="unscored": continue
        p="pass" if str(v).startswith("pass") else "fail"
        # 档位: verdict+severity 组合
        if v=="pass" or v=="border-pass":
            tier = "clean_pass" if sev=="clean" else "border_pass"
        else:
            tier = "severe_fail" if sev=="severe" else "moderate_fail"
        buckets[tier].append((g,p))
    return buckets

def report(label, buckets):
    print(f"\n=== {label} ===")
    print(f"{'档位':14s} {'N':>3s} {'该档准确率':>10s} {'GT分布(坏/好)':>14s}")
    order=["clean_pass","border_pass","moderate_fail","severe_fail"]
    for tier in order:
        b=buckets.get(tier,[])
        if not b: continue
        n=len(b)
        # 该档预测都一样(pass档全预测pass, fail档全预测fail), 准确率=预测对的比例
        correct=sum(1 for g,p in b if g==p)
        bad=sum(1 for g,p in b if g=="fail"); good=n-bad
        print(f"{tier:14s} {n:>3d} {correct/n*100:>9.1f}% {f'{bad}/{good}':>14s}")

def main():
    gt=load_authoritative_gt()
    R3=ROOT/"rubric_learning_v6/rounds/round3"
    targets = [
        ("P6.15 (pre_p615b)", R3/"v5_train96.jsonl.pre_p615b"),
        ("P6.19 iou0.3",      Path("/tmp/iou_train96/v5_train96_iou0.3.jsonl")),
        ("P6.19 iou0.6",      Path("/tmp/iou_train96/v5_train96_iou0.6.jsonl")),
    ]
    if len(sys.argv)>1:
        targets=[(sys.argv[2] if len(sys.argv)>2 else sys.argv[1], Path(sys.argv[1]))]
    for label, path in targets:
        if not Path(path).exists():
            print(f"{label}: 文件不存在"); continue
        report(label, analyze(path, gt))
    print("\n注: clean_pass/border_pass 档预测=pass, 准确率=该档里真pass的比例")
    print("    moderate_fail/severe_fail 档预测=fail, 准确率=该档里真fail的比例")

if __name__=="__main__":
    main()
