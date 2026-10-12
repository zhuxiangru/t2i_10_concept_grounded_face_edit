"""错误归因: 对 IoU=0.3 train96 的 FP/FN 错案, 定位是哪一层(Detector/Classifier/Judge)出错.

FP (gt=pass 判 fail): 找 driver ROI (min_score_dp 对应的 violation ROI),
  归因: Judge误判violation / Classifier标签错(该F/M却当P检查) / Detector框了不该框的
FN (gt=fail 判 pass): 没有ROI抓到真缺陷,
  归因: Detector没框出缺陷区(无相关ROI) / 框了但Judge判pass/authorized / Classifier把该查的标成F跳过

Usage: python3 -m rubric_learning_v6.scripts.attribute_errors
"""
import json
from pathlib import Path
from collections import Counter

ARCHIVE = Path(__file__).parent.parent.parent / "rubric_learning_archive"
GT = ARCHIVE / "rounds/round2/annotations_updated.json"
RESULT = Path("/tmp/iou_train96/v5_train96_iou0.3.jsonl")

def load_gt():
    g = {}
    for r in json.load(GT.open()):
        if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict"):
            g[r["uid"]] = str(r["manual_verdict"]).lower()
    # 也带上 manual_causes 帮助 FN 分析
    causes = {}
    for r in json.load(GT.open()):
        if isinstance(r, dict) and r.get("uid"):
            causes[r["uid"]] = r.get("manual_causes")
    return g, causes

def main():
    gt, causes = load_gt()
    recs = {json.loads(l)["uid"]: json.loads(l) for l in RESULT.open() if l.strip()}

    fp_cases = []  # gt=pass, pred=fail
    fn_cases = []  # gt=fail, pred=pass
    for uid, r in recs.items():
        g = gt.get(uid)
        if g not in ("pass", "fail"):
            continue
        agg = r.get("aggregated") or {}
        v = agg.get("verdict")
        if v in (None, "errored") or agg.get("severity") == "unscored":
            continue
        p = "pass" if str(v).startswith("pass") else "fail"
        if g == "pass" and p == "fail":
            fp_cases.append((uid, r))
        elif g == "fail" and p == "pass":
            fn_cases.append((uid, r))

    print(f"=== FP (好图误判坏, {len(fp_cases)}个) — driver ROI 归因 ===")
    fp_attr = Counter()
    for uid, r in fp_cases:
        agg = r.get("aggregated") or {}
        driver_dp = agg.get("min_score_dp")
        # 找 driver DP 下扣分最狠的 violation ROI
        pv = r.get("per_roi_verdicts") or []
        drivers = [x for x in pv if x.get("dp_category") == driver_dp
                   and (x.get("verdict") or {}).get("verdict") == "violation"]
        op = r.get("op")
        if drivers:
            d = drivers[0]
            mpf = d.get("_mpf_label")
            cert = (d.get("verdict") or {}).get("certainty")
            key = f"{driver_dp}/{mpf}"
            fp_attr[key] += 1
            print(f"  {uid[:22]:22s} op={op:20s} driver={driver_dp}/{mpf} cert={cert} label={str(d.get('label'))[:30]}")
        else:
            fp_attr[f"{driver_dp}/?"] += 1
            print(f"  {uid[:22]:22s} op={op:20s} driver={driver_dp} (无明确violation ROI)")
    print(f"\n  FP 归因汇总: {dict(fp_attr)}")

    print(f"\n=== FN (坏图漏判好, {len(fn_cases)}个) — 缺陷是否被框出 ===")
    fn_attr = Counter()
    for uid, r in fn_cases:
        op = r.get("op")
        c = causes.get(uid)
        pv = r.get("per_roi_verdicts") or []
        # 有没有任何 ROI 判了 violation 但被 override/routed 成 pass?
        any_violation = any((x.get("verdict") or {}).get("verdict") == "violation" for x in pv)
        n_roi = len(pv)
        # F 标签跳过的数量
        n_f = sum(1 for x in pv if x.get("_mpf_label") == "F")
        if any_violation:
            key = "Judge抓到violation但被override/routed成pass"
        else:
            key = "无ROI判violation(Detector漏框 或 Judge全判no_change)"
        fn_attr[key] += 1
        print(f"  {uid[:22]:22s} op={op:20s} causes={str(c)[:20]:20s} n_roi={n_roi} n_F={n_f} has_violation={any_violation}")
    print(f"\n  FN 归因汇总: {dict(fn_attr)}")

if __name__ == "__main__":
    main()
