"""全版本指标总表 — 用当前权威GT重算 train96 + wrong18 各版本, 按版本时间线排序.

结果文件散落在 rounds/round3 的历史备份(文件名带版本标记) + 快照 results + IoU网格.
本脚本统一用 gt_authoritative.json 重算, 输出对照表 + 存档.

Usage: python3 -m rubric_learning_v5.scripts.version_metrics_table
"""
import json, glob, os, datetime, statistics
from pathlib import Path
import sys
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v5.gt_registry.gt_loader import load_authoritative_gt, gt_meta

V5 = ROOT / "rubric_learning_v5"
R3 = V5 / "rounds/round3"

def score(path, gt):
    try:
        recs = [json.loads(l) for l in open(path) if l.strip()]
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    tp=fp=fn=tn=err=0; rois=[]; seen=set()
    for r in recs:
        uid=r.get("uid")
        if uid in seen: continue
        seen.add(uid)
        g=gt.get(uid)
        if g not in ("pass","fail"): continue
        agg=r.get("aggregated") or {}
        v=agg.get("verdict")
        rois.append(len(r.get("per_roi_verdicts") or []))
        if v in (None,"errored") or agg.get("severity")=="unscored":
            err+=1; continue
        p="pass" if str(v).startswith("pass") else "fail"
        if g=="fail" and p=="fail": tp+=1
        elif g=="pass" and p=="pass": tn+=1
        elif g=="pass" and p=="fail": fp+=1
        else: fn+=1
    tot=tp+fp+fn+tn
    if tot==0: return None
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,err=err,n=tot,
                acc=(tp+tn)/tot, recall=tp/(tp+fn) if tp+fn else 0,
                prec=tp/(tp+fp) if tp+fp else 0,
                roi=statistics.mean(rois) if rois else 0)

# train96 各版本: (版本标签, 文件路径) —— 按大致时间线排
TRAIN96 = [
    ("P6.5",         R3/"v5_train96.jsonl.p6_5.bak"),
    ("P6.7-pre",     R3/"v5_train96.jsonl.pre_p67_fixes"),
    ("P6.9-pre",     R3/"v5_train96.jsonl.pre_p69loose"),
    ("P6.11-pre",    R3/"v5_train96.jsonl.pre_p611"),
    ("P6.12-pre",    R3/"v5_train96.jsonl.pre_p612"),
    ("P6.12-snap",   R3/"v5_train96.jsonl.p6_12_active_snapshot_20260724"),
    ("P6.12-bak0725",R3/"v5_train96.jsonl.backup_20260725_230027"),
    ("P6.15-pre(615b)",R3/"v5_train96.jsonl.pre_p615b"),
    ("P6.19 iou0.3", Path("/tmp/iou_train96/v5_train96_iou0.3.jsonl")),
    ("P6.19 iou0.6", Path("/tmp/iou_train96/v5_train96_iou0.6.jsonl")),
]

# wrong18 各版本
WRONG18 = [
    ("P6.2",         R3/"v5_wrong18.jsonl.p6_2.bak"),
    ("P6.4",         R3/"v5_wrong18.jsonl.p6_4.bak"),
    ("P6.4b",        R3/"v5_wrong18.jsonl.p6_4b_full"),
    ("P6.6-pre",     R3/"v5_wrong18.jsonl.pre_p6_6.bak"),
    ("P6.6-subroi",  R3/"v5_wrong18.jsonl.p6_6_clean_subroi_on"),
    ("P6.7-pre",     R3/"v5_wrong18.jsonl.pre_p67_final"),
    ("P6.8-pre",     R3/"v5_wrong18.jsonl.pre_p68"),
    ("P6.10-pre",    R3/"v5_wrong18.jsonl.pre_p610_subtask"),
    ("P6.11-pre",    R3/"v5_wrong18.jsonl.pre_p611"),
    ("P6.11-check",  R3/"v5_wrong18.jsonl.p6_11_check_before"),
    ("P6.12-pre",    R3/"v5_wrong18.jsonl.pre_p612"),
    ("P6.12",        R3/"v5_wrong18.jsonl.p6_12"),
    ("P6.13-snap",   R3/"v5_wrong18.jsonl.p6_13_active_snapshot_20260724"),
    ("P6.17(gpt54)", R3/"v5_wrong18_p617_gpt54_021500.jsonl"),
    ("dpaware",      R3/"v5_wrong18_dpaware.jsonl"),
]

def dump(title, items, gt):
    print(f"\n{'='*100}\n{title}  (正类=坏图fail; N=有效; err=未打分)\n{'='*100}")
    print(f"{'版本':20s} {'N':>3s} {'acc':>6s} {'recall':>7s} {'prec':>6s} {'TP':>3s} {'FP':>3s} {'FN':>3s} {'TN':>3s} {'err':>3s} {'ROI':>5s}")
    print("-"*100)
    rows={}
    for label, path in items:
        s=score(path, gt)
        if s is None:
            print(f"{label:20s} (无结果/{os.path.basename(str(path))})"); continue
        rows[label]=s
        print(f"{label:20s} {s['n']:>3d} {s['acc']*100:>5.1f}% {s['recall']*100:>6.1f}% {s['prec']*100:>5.1f}% "
              f"{s['tp']:>3d} {s['fp']:>3d} {s['fn']:>3d} {s['tn']:>3d} {s['err']:>3d} {s['roi']:>5.1f}")
    return rows

def main():
    gt=load_authoritative_gt()
    print(f"权威GT: {len(gt)} binary | {gt_meta().get('created')}")
    t=dump("TRAIN96 各版本 (N=92 有效)", TRAIN96, gt)
    w=dump("WRONG18 各版本 (N=18, curated小样本,噪声大)", WRONG18, gt)
    outdir=V5/"gt_registry/metrics_snapshots"; outdir.mkdir(exist_ok=True)
    stamp=datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    json.dump({"timestamp":stamp,"gt_created":gt_meta().get("created"),
               "train96":t,"wrong18":w},
              (outdir/f"version_table_{stamp}.json").open("w"), ensure_ascii=False, indent=2)
    print(f"\n存档: gt_registry/metrics_snapshots/version_table_{stamp}.json")

if __name__=="__main__":
    main()
