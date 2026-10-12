"""三方法统一对比 (train96, 权威GT): EditReward / EditScore / rubric pipeline.
baseline连续分→扫阈值取准确率最优; rubric用min门控二分类.
输出 acc/recall/prec/TP/TN/FP/FN. 正类=坏图(fail).
Usage: python3 -m rubric_learning_v6.scripts.compare_three_methods
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v6.gt_registry.gt_loader import load_authoritative_gt

def metrics(tp,fp,fn,tn):
    tot=tp+fp+fn+tn
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,n=tot,
                acc=(tp+tn)/tot if tot else 0,
                recall=tp/(tp+fn) if tp+fn else 0,
                prec=tp/(tp+fp) if tp+fp else 0)

def baseline_best_threshold(scores_gt, criterion="acc"):
    """scores_gt: [(score, gt), ...] gt in pass/fail. 高分=好.
    扫所有阈值(score<thr判fail坏, >=thr判pass好), 取criterion最优.
    返回 (best_metrics, best_thr)."""
    scored=[(s,g) for s,g in scores_gt if s is not None]
    thrs=sorted(set(s for s,_ in scored))
    # 阈值取每两个分数中点 + 边界
    cand=[thrs[0]-1e-6]+[(thrs[i]+thrs[i+1])/2 for i in range(len(thrs)-1)]+[thrs[-1]+1e-6]
    best=None; best_thr=None
    for thr in cand:
        tp=fp=fn=tn=0
        for s,g in scored:
            pred = "pass" if s>=thr else "fail"
            if g=="fail" and pred=="fail": tp+=1
            elif g=="pass" and pred=="pass": tn+=1
            elif g=="pass" and pred=="fail": fp+=1
            else: fn+=1
        m=metrics(tp,fp,fn,tn)
        key = m["acc"] if criterion=="acc" else m["recall"]
        if best is None or key>best[criterion]:
            best=m; best_thr=thr
    return best, best_thr

def rubric_binary(path, gt):
    tp=fp=fn=tn=err=0; seen=set()
    for l in open(path):
        if not l.strip(): continue
        r=json.loads(l); u=r.get("uid")
        if u in seen: continue
        seen.add(u)
        g=gt.get(u)
        if g not in ("pass","fail"): continue
        agg=r.get("aggregated") or {}
        v=agg.get("verdict")
        if v in (None,"errored") or agg.get("severity")=="unscored":
            err+=1; continue
        p="pass" if str(v).startswith("pass") else "fail"
        if g=="fail" and p=="fail": tp+=1
        elif g=="pass" and p=="pass": tn+=1
        elif g=="pass" and p=="fail": fp+=1
        else: fn+=1
    return metrics(tp,fp,fn,tn), err

def main():
    gt=load_authoritative_gt()
    rep=json.load(open(ROOT/"rubric_baselines/gonogo_train96_report.json"))
    cases=rep["cases"]

    print("=== 三方法对比 (train96, 权威GT, 正类=坏图fail) ===")
    print("baseline: 扫阈值取准确率最优 | rubric: min门控二分类\n")
    print(f"{'方法':26s} {'acc':>6s} {'recall':>7s} {'prec':>6s} {'TP':>3s} {'FP':>3s} {'FN':>3s} {'TN':>3s} {'thr/note'}")
    print("-"*95)

    for s,typ in [("EditReward","pairwise"),("EditScore","pointwise")]:
        sg=[(c.get(s), gt.get(c.get('id') or c.get('uid'))) for c in cases]
        sg=[(x,g) for x,g in sg if g in ("pass","fail")]
        m,thr=baseline_best_threshold(sg,"acc")
        print(f"{s+'('+typ+')':26s} {m['acc']*100:>5.1f}% {m['recall']*100:>6.1f}% {m['prec']*100:>5.1f}% "
              f"{m['tp']:>3d} {m['fp']:>3d} {m['fn']:>3d} {m['tn']:>3d} thr={thr:.3f}(最优)")

    R3=ROOT/"rubric_learning_v6/rounds/round3"
    for label,path in [("rubric P6.15",R3/"v5_train96.jsonl.pre_p615b"),
                       ("rubric iou0.3",Path("/tmp/iou_train96/v5_train96_iou0.3.jsonl"))]:
        if not Path(path).exists(): continue
        m,err=rubric_binary(path,gt)
        note=f"min门控{'(err='+str(err)+')' if err else ''}"
        print(f"{label:26s} {m['acc']*100:>5.1f}% {m['recall']*100:>6.1f}% {m['prec']*100:>5.1f}% "
              f"{m['tp']:>3d} {m['fp']:>3d} {m['fn']:>3d} {m['tn']:>3d} {note}")

    print("\n注: baseline给了最优阈值仍是上限; rubric无需手调全局阈值(逐维度语义门控)")

if __name__=="__main__":
    main()
