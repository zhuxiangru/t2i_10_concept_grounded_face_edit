"""Compare v5_wrong18.jsonl (P6.5 base) vs v5_wrong18_judgevote.jsonl (vote-N3)."""
from __future__ import annotations
import json
from pathlib import Path

V5 = Path(__file__).parent.parent
BASE = V5 / "rounds/round3/v5_wrong18.jsonl"
NEW = V5 / "rounds/round3/v5_wrong18_judgevote.jsonl"
GT_TIER = V5.parent / "rubric_learning_archive/rounds/round3/quality_tier_wrong18.json"
ANN = V5.parent / "rubric_learning_archive/rounds/round2/annotations_updated.json"

TIER_ORDER = ["clean_pass", "border_pass", "moderate_fail", "severe_fail"]


def _load(p):
    return {json.loads(x)["uid"]: json.loads(x) for x in p.open() if x.strip()}


def _tier(row):
    a = (row or {}).get("aggregated") or {}
    v, s = a.get("verdict"), a.get("severity")
    if v == "pass":
        return "clean_pass" if s == "clean" else "border_pass"
    if v == "fail":
        return "severe_fail" if s == "severe" else "moderate_fail"
    return None


def _bin(row):
    return ((row or {}).get("aggregated") or {}).get("verdict")


def _neigh(a, b):
    if a is None or b is None:
        return False
    if a == b:
        return True
    return abs(TIER_ORDER.index(a) - TIER_ORDER.index(b)) <= 1


def main():
    base = _load(BASE)
    new = _load(NEW)
    gt_tier = {r["uid"]: r["tier"] for r in json.load(GT_TIER.open())}
    gt_bin = {r["uid"]: str(r["manual_verdict"]).lower()
              for r in json.load(ANN.open())
              if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict")}
    n = len(gt_tier)
    stats = {"base": [0, 0, 0], "vote": [0, 0, 0]}
    per = []
    total_voted = 0
    changed = 0
    for uid, gt_t in gt_tier.items():
        gt_b = gt_bin.get(uid) or (
            "pass" if gt_t in ("clean_pass", "border_pass") else "fail")
        rb, rn = base.get(uid), new.get(uid)
        tb, tn = _tier(rb), _tier(rn)
        bb, bn = _bin(rb), _bin(rn)
        voted = (rn or {}).get("_judgevote_n_voted", 0)
        total_voted += voted
        # count verdict-changed ROIs
        for pr in (rn or {}).get("per_roi_verdicts", []):
            if not pr.get("_judgevote_meta"):
                continue
            orig = pr.get("_judgevote_orig") or {}
            new_v = pr.get("verdict") or {}
            if orig.get("verdict") != new_v.get("verdict"):
                changed += 1
        for k, (t, b) in (("base", (tb, bb)), ("vote", (tn, bn))):
            if b == gt_b:
                stats[k][0] += 1
            if t == gt_t:
                stats[k][1] += 1
            if _neigh(t, gt_t):
                stats[k][2] += 1
        per.append({"uid": uid, "gt_bin": gt_b, "gt_t": gt_t,
                    "b_bin": bb, "b_t": tb, "n_bin": bn, "n_t": tn,
                    "voted": voted})

    def fmt(x):
        return f"{x}/{n} = {x/n*100:.1f}%"

    print("=== Judge vote-N3 (uncertain-only) — base (P6.5) vs +vote ===")
    print(f"{'variant':<12} {'binary':<18} {'tier':<18} {'neigh':<18}")
    print(f"{'base':<12} {fmt(stats['base'][0]):<18} {fmt(stats['base'][1]):<18} {fmt(stats['base'][2]):<18}")
    print(f"{'+vote':<12} {fmt(stats['vote'][0]):<18} {fmt(stats['vote'][1]):<18} {fmt(stats['vote'][2]):<18}")
    print(f"\nTotal ROI voted: {total_voted}   verdict-flipped: {changed} "
          f"({changed/max(total_voted,1)*100:.0f}%)")

    print("\n--- Per-case ---")
    print(f"{'uid':<22} {'gt_t':<14} {'base_t':<14} {'vote_t':<14} {'Δbin':<6} {'voted':<5}")
    for p in per:
        b_ok = p["b_bin"] == p["gt_bin"]
        n_ok = p["n_bin"] == p["gt_bin"]
        if b_ok and n_ok:
            delta = "✓✓"
        elif b_ok and not n_ok:
            delta = "✓→✗"
        elif not b_ok and n_ok:
            delta = "✗→✓"
        else:
            delta = "✗✗"
        print(f"{p['uid']:<22} {str(p['gt_t']):<14} {str(p['b_t']):<14} "
              f"{str(p['n_t']):<14} {delta:<6} {p['voted']:<5}")


if __name__ == "__main__":
    main()
