"""授权仲裁器 全量后置应用 (零风险, 不碰主流程).

对 iou0.3 全量结果里所有"当前判fail"case的拖分violation ROI跑仲裁器,
按 A/B 两套判准把 authorize 的 violation 翻成 authorized, 重算 verdict,
输出 baseline / A / B 三套全 train96 二分类指标。

复用 /tmp/arbiter_probe.jsonl 已跑结果 (按 uid+roi_label 缓存)。
新结果追加进 /tmp/arbiter_full.jsonl。
Usage: cd sampling_and_filter && python3 -m rubric_learning_v5.scripts.arbiter_full_apply
"""
from __future__ import annotations
import json, sys, copy
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v5.gt_registry.gt_loader import load_authoritative_gt
from rubric_learning_v5.orchestrator.aggregator import aggregate
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths
from rubric_learning_v5.scripts.arbiter_probe import arbitrate  # 复用仲裁调用

IOU03 = "/tmp/iou_train96/v5_train96_iou0.3.jsonl"
CACHE = "/tmp/arbiter_probe.jsonl"       # 已跑的探针结果
FULL = Path("/tmp/arbiter_full.jsonl")   # 本次全量仲裁结果


def is_driving_vio(x):
    v = x.get("verdict") or {}
    return (v.get("verdict") == "violation" and v.get("certainty") == "certain"
            and x.get("_routed_outcome") == "fail")


def rule_A(a):
    return a["authorize"]


def rule_B(a):
    return a["causally_necessary"] or ((not a["identity_harmed"])
                                       and a["change_magnitude"] in ("negligible", "moderate"))


def main():
    gt = load_authoritative_gt()
    ann = {r["uid"]: r for r in json.load(
        open(ROOT / "rubric_learning_archive/rounds/round2/annotations_updated.json"))
        if isinstance(r, dict) and r.get("uid")}
    recs = {json.loads(l)["uid"]: json.loads(l) for l in open(IOU03) if l.strip()}

    # 缓存: (uid, roi_label) -> arb dict
    cache = {}
    for src in (CACHE, str(FULL)):
        if Path(src).exists():
            for l in open(src):
                if not l.strip():
                    continue
                d = json.loads(l)
                if d.get("arb"):
                    cache[(d["uid"], d.get("roi_label"))] = d["arb"]

    # 收集需要仲裁的 (uid, roi) — 当前判fail的case的拖分violation
    work = []
    for u, r in recs.items():
        if gt.get(u) not in ("pass", "fail"):
            continue
        agg = r.get("aggregated") or {}
        v = agg.get("verdict")
        if v in (None, "errored") or agg.get("severity") == "unscored":
            continue
        if str(v).startswith("pass"):
            continue
        for x in (r.get("per_roi_verdicts") or []):
            if is_driving_vio(x) and (u, x.get("label")) not in cache:
                work.append((u, x))

    print(f"需新仲裁 ROI={len(work)} (其余命中缓存)", flush=True)

    def run(it):
        u, roi = it
        a = ann.get(u, {})
        try:
            src, tgt = resolve_paths(u, a["op"], a.get("source_subset", ""))
            res = arbitrate(u, a["op"], a.get("instruction", ""), roi, src, tgt)
            return u, roi.get("label"), res, None
        except Exception as e:
            return u, roi.get("label"), None, f"{type(e).__name__}: {e}"

    done = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        for u, lb, res, err in ex.map(run, work):
            done += 1
            with FULL.open("a") as f:
                f.write(json.dumps({"uid": u, "roi_label": lb, "arb": res, "err": err},
                                   ensure_ascii=False) + "\n")
            if res:
                cache[(u, lb)] = res
            if done % 10 == 0 or done == len(work):
                print(f"  仲裁 {done}/{len(work)}", flush=True)

    # 重算: baseline / A / B
    def recompute(rule_fn):
        tp = fp = fn = tn = 0
        for u, r in recs.items():
            g = gt.get(u)
            if g not in ("pass", "fail"):
                continue
            agg = r.get("aggregated") or {}
            v0 = agg.get("verdict")
            if v0 in (None, "errored") or agg.get("severity") == "unscored":
                continue
            rois = copy.deepcopy(r.get("per_roi_verdicts") or [])
            if rule_fn is not None and not str(v0).startswith("pass"):
                for x in rois:
                    if is_driving_vio(x):
                        a = cache.get((u, x.get("label")))
                        if a and rule_fn(a):
                            x["verdict"]["verdict"] = "authorized"  # 翻牌: 授权免扣
                newagg = aggregate(rois)
                v = newagg.get("verdict")
            else:
                v = v0
            p = "pass" if str(v).startswith("pass") else "fail"
            if g == "fail" and p == "fail": tp += 1
            elif g == "pass" and p == "pass": tn += 1
            elif g == "pass" and p == "fail": fp += 1
            else: fn += 1
        n = tp + fp + fn + tn
        return dict(acc=(tp + tn) / n, rec=tp / (tp + fn) if tp + fn else 0,
                    prec=tp / (tp + fp) if tp + fp else 0, tp=tp, fp=fp, fn=fn, tn=tn, n=n)

    print("\n=== 全 train96 二分类 (权威GT, 正类=坏图fail) ===")
    print(f"{'方法':22s} {'acc':>6s} {'rec':>6s} {'prec':>6s} {'FP':>3s} {'FN':>3s}")
    for label, fn_rule in [("baseline(无仲裁)", None), ("A 严(因果必然)", rule_A), ("B 松", rule_B)]:
        m = recompute(fn_rule)
        print(f"{label:22s} {m['acc']*100:>5.1f}% {m['rec']*100:>5.1f}% {m['prec']*100:>5.1f}% "
              f"{m['fp']:>3d} {m['fn']:>3d}   (TP{m['tp']} TN{m['tn']})")


if __name__ == "__main__":
    main()
