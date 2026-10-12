"""算 pipeline 各版本的 AUROC(用 min_score 当连续分数), 和 baseline 同口径对比. 用权威GT.

AUROC = P(好图min_score > 坏图min_score). min_score 越高越好(越像好图).
errored/unscored 的 case 无分数, 单独统计不计入 AUROC.
Usage: python3 -m rubric_learning_v6.scripts.pipeline_auroc
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v6.gt_registry.gt_loader import load_authoritative_gt

def auroc(pairs_good, pairs_bad):
    if not pairs_good or not pairs_bad: return None
    cnt=tot=0
    for g in pairs_good:
        for b in pairs_bad:
            tot+=1
            if g>b: cnt+=1
            elif g==b: cnt+=0.5
    return cnt/tot

def pipeline_scores(path, gt):
    """返回 (good_scores, bad_scores, n_errored). 分数=min_score."""
    good=[]; bad=[]; err=0; seen=set()
    for l in open(path):
        if not l.strip(): continue
        r=json.loads(l); u=r.get("uid")
        if u in seen: continue
        seen.add(u)
        g=gt.get(u)
        if g not in ("pass","fail"): continue
        agg=r.get("aggregated") or {}
        ms=agg.get("min_score")
        v=agg.get("verdict")
        if ms is None or v in (None,"errored") or agg.get("severity")=="unscored":
            err+=1; continue
        (good if g=="pass" else bad).append(ms)
    return good, bad, err

def main():
    gt=load_authoritative_gt()
    R3=ROOT/"rubric_learning_v6/rounds/round3"

    print("=== 同口径 AUROC 对比 (train96, 权威GT, 好图分>坏图分的概率) ===\n")

    # baseline: 从报告读分数, 用新GT算
    rep=json.load(open(ROOT/"rubric_learning_v6"/".."/"rubric_baselines/gonogo_train96_report.json")) \
        if (ROOT/"rubric_learning_v6"/".."/"rubric_baselines/gonogo_train96_report.json").exists() else None
    bpath=ROOT/"rubric_baselines/gonogo_train96_report.json"
    if bpath.exists():
        rep=json.load(open(bpath))
        cases=rep["cases"]
        for s in ("EditReward","EditScore"):
            gm=[]; bm=[]
            for c in cases:
                u=c.get("id") or c.get("uid"); sc=c.get(s)
                g=gt.get(u)
                if sc is None or g not in ("pass","fail"): continue
                (gm if g=="pass" else bm).append(sc)
            a=auroc(gm,bm)
            typ="pairwise" if s=="EditReward" else "pointwise(Qwen3-VL)"
            print(f"{s:14s}({typ:20s}) AUROC={a*100:5.1f}%  ({len(gm)}好/{len(bm)}坏)")

    print()
    # pipeline 各版本
    versions=[
        ("P6.15(pre_p615b)", R3/"v5_train96.jsonl.pre_p615b"),
        ("P6.19 iou0.3",     Path("/tmp/iou_train96/v5_train96_iou0.3.jsonl")),
        ("P6.19 iou0.6",     Path("/tmp/iou_train96/v5_train96_iou0.6.jsonl")),
        ("P6.11-pre",        R3/"v5_train96.jsonl.pre_p611"),
        ("P6.12-pre",        R3/"v5_train96.jsonl.pre_p612"),
    ]
    for label, path in versions:
        if not Path(path).exists(): continue
        good,bad,err=pipeline_scores(path, gt)
        a=auroc(good,bad)
        note=f" (err={err}未计)" if err else ""
        print(f"{label:14s}{'(rubric pipeline)':22s} AUROC={a*100:5.1f}%  ({len(good)}好/{len(bad)}坏){note}")

    print("\n注: AUROC=排序能力, 50%=瞎猜. min_score(0-10)当分数, 越高越好.")
    print("    pipeline 的 min_score 只有 0-10 十一档, 大量并列, AUROC 会受并列(算0.5)影响.")

if __name__=="__main__":
    main()
