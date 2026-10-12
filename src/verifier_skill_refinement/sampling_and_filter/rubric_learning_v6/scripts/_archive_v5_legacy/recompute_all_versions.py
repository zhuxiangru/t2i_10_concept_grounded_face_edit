"""全版本指标重算 — 每次 GT 变更后跑, 用当前权威GT重算所有版本结果文件的指标.

自动发现 train96/wrong18 各版本结果文件, 用 gt_authoritative.json 统一重算:
acc / recall / precision / TP / TN / FP / FN, 输出对照表 + 存档到 gt_registry/metrics_snapshots/.

Usage: python3 -m rubric_learning_v6.scripts.recompute_all_versions
"""
import json, glob, os, datetime, statistics
from pathlib import Path
import sys
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v6.gt_registry.gt_loader import load_authoritative_gt, gt_meta

V5 = ROOT / "rubric_learning_v6"

def score(path, gt):
    try:
        recs = [json.loads(l) for l in open(path) if l.strip()]
    except FileNotFoundError:
        return None
    tp=fp=fn=tn=err=0; rois=[]; seen=set()
    for r in recs:
        uid = r.get("uid")
        if uid in seen: continue   # 去重(0.3有重复行)
        seen.add(uid)
        g = gt.get(uid)
        if g not in ("pass","fail"): continue
        agg = r.get("aggregated") or {}
        v = agg.get("verdict")
        rois.append(len(r.get("per_roi_verdicts") or []))
        if v in (None,"errored") or agg.get("severity")=="unscored":
            err+=1; continue
        p = "pass" if str(v).startswith("pass") else "fail"
        if g=="fail" and p=="fail": tp+=1
        elif g=="pass" and p=="pass": tn+=1
        elif g=="pass" and p=="fail": fp+=1
        else: fn+=1
    tot=tp+fp+fn+tn
    if tot==0: return None
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,err=err,n=tot,
                acc=(tp+tn)/tot, recall=tp/(tp+fn) if tp+fn else 0,
                prec=tp/(tp+fp) if tp+fp else 0,
                roi_mean=statistics.mean(rois) if rois else 0)

def discover():
    """发现各版本结果文件. 返回 [(label, path)]."""
    found=[]
    # 当前 round3 的 train96 历史备份
    for p in sorted(glob.glob(str(V5/"rounds/round3/v5_train96.jsonl*"))):
        found.append((os.path.basename(p), p))
    # IoU 网格
    for p in sorted(glob.glob("/tmp/iou_train96/v5_train96_iou*.jsonl")):
        found.append(("iou_"+os.path.basename(p).split("iou")[-1].replace(".jsonl",""), p))
    return found

def main():
    gt = load_authoritative_gt()
    print(f"权威GT: {len(gt)} (binary) | {gt_meta()['description']}")
    print()
    rows=[]
    print(f"{'version/file':48s} {'N':>3s} {'acc':>6s} {'rec':>6s} {'prec':>6s} {'TP':>3s} {'FP':>3s} {'FN':>3s} {'TN':>3s} {'err':>3s}")
    print("-"*105)
    for label, path in discover():
        s = score(path, gt)
        if s is None: continue
        rows.append((label, s))
        print(f"{label[:48]:48s} {s['n']:>3d} {s['acc']*100:>5.1f}% {s['recall']*100:>5.1f}% {s['prec']*100:>5.1f}% "
              f"{s['tp']:>3d} {s['fp']:>3d} {s['fn']:>3d} {s['tn']:>3d} {s['err']:>3d}")

    # 存档
    outdir = V5/"gt_registry/metrics_snapshots"
    outdir.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    snap = {"timestamp": stamp, "gt_meta": gt_meta(),
            "results": {label: s for label, s in rows}}
    outp = outdir / f"metrics_{stamp}.json"
    json.dump(snap, outp.open("w"), ensure_ascii=False, indent=2)
    print(f"\n存档: {outp}")

if __name__ == "__main__":
    main()
