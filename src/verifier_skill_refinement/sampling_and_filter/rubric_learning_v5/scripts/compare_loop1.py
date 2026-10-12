"""Compare v5_wrong18.jsonl (P6.5 base) vs v5_wrong18_loop1.jsonl (real rejudge).

Prints binary/tier/neigh side-by-side + per-case verdict shifts and per-hit
rejudge outcomes (verdict/certainty before → after).

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.compare_loop1
"""
from __future__ import annotations

import json
from pathlib import Path


V5 = Path(__file__).parent.parent
BASE = V5 / "rounds/round3/v5_wrong18.jsonl"
L1 = V5 / "rounds/round3/v5_wrong18_loop1.jsonl"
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


def _neigh(a, b):
    if a is None or b is None:
        return False
    if a == b:
        return True
    return abs(TIER_ORDER.index(a) - TIER_ORDER.index(b)) <= 1


def _binary(row):
    return ((row or {}).get("aggregated") or {}).get("verdict")


def main():
    base = _load(BASE)
    l1 = _load(L1)
    gt_tier = {r["uid"]: r["tier"] for r in json.load(GT_TIER.open())}
    gt_bin = {r["uid"]: str(r["manual_verdict"]).lower()
              for r in json.load(ANN.open())
              if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict")}

    n = len(gt_tier)
    stats = {"base": [0, 0, 0], "loop1": [0, 0, 0]}
    per = []
    total_rej = 0
    rej_verdict_changed = 0

    for uid, gt_t in gt_tier.items():
        gt_b = gt_bin.get(uid) or ("pass" if gt_t in ("clean_pass", "border_pass") else "fail")
        rb, rl = base.get(uid), l1.get(uid)
        tb, tl = _tier(rb), _tier(rl)
        bb, bl = _binary(rb), _binary(rl)
        n_rej = (rl or {}).get("_loop1_n_rejudged", 0)
        total_rej += n_rej

        # Count verdict-actually-flipped rejudges
        for pr in (rl or {}).get("per_roi_verdicts", []):
            if not pr.get("_loop1_rejudged"):
                continue
            orig = pr.get("_loop1_orig_verdict") or {}
            new = pr.get("verdict") or {}
            if orig.get("verdict") != new.get("verdict") or orig.get("certainty") != new.get("certainty"):
                rej_verdict_changed += 1

        for k, (t, b) in (("base", (tb, bb)), ("loop1", (tl, bl))):
            if b == gt_b:
                stats[k][0] += 1
            if t == gt_t:
                stats[k][1] += 1
            if _neigh(t, gt_t):
                stats[k][2] += 1

        per.append({"uid": uid, "gt_bin": gt_b, "gt_t": gt_t,
                    "b_bin": bb, "b_t": tb, "l_bin": bl, "l_t": tl, "rej": n_rej})

    def fmt(x):
        return f"{x}/{n} = {x/n*100:.1f}%"

    print("=== Loop 1 real rejudge — base (P6.5 union) vs +loop1 ===")
    print(f"{'variant':<12} {'binary':<18} {'tier':<18} {'neigh':<18}")
    print(f"{'base':<12} {fmt(stats['base'][0]):<18} {fmt(stats['base'][1]):<18} {fmt(stats['base'][2]):<18}")
    print(f"{'+loop1':<12} {fmt(stats['loop1'][0]):<18} {fmt(stats['loop1'][1]):<18} {fmt(stats['loop1'][2]):<18}")
    print(f"\n{total_rej} rejudge calls total; "
          f"{rej_verdict_changed} actually changed verdict/certainty "
          f"({rej_verdict_changed/max(total_rej,1)*100:.0f}%).")

    print("\n--- Per-case ---")
    print(f"{'uid':<22} {'gt_t':<14} {'base_t':<14} {'l1_t':<14} {'Δbin':<6} {'rej':<4}")
    for p in per:
        b_ok = p["b_bin"] == p["gt_bin"]
        l_ok = p["l_bin"] == p["gt_bin"]
        if b_ok and l_ok:
            delta = "✓✓"
        elif b_ok and not l_ok:
            delta = "✓→✗"
        elif not b_ok and l_ok:
            delta = "✗→✓"
        else:
            delta = "✗✗"
        print(f"{p['uid']:<22} {str(p['gt_t']):<14} {str(p['b_t']):<14} "
              f"{str(p['l_t']):<14} {delta:<6} {p['rej']:<4}")

    # Show per-rejudge verdict shifts
    print("\n--- Per-hit verdict shifts (only where Judge changed its mind) ---")
    for uid, gt_t in gt_tier.items():
        rl = l1.get(uid)
        if not rl:
            continue
        for pr in rl.get("per_roi_verdicts", []):
            if not pr.get("_loop1_rejudged"):
                continue
            orig = pr.get("_loop1_orig_verdict") or {}
            new = pr.get("verdict") or {}
            if orig.get("verdict") == new.get("verdict") and orig.get("certainty") == new.get("certainty"):
                continue
            pat = pr.get("_loop1_pattern")
            dp = pr["dp_category"]
            print(f"  {uid[:20]:<20} pat={pat} dp={dp:<22} "
                  f"{orig.get('verdict')}/{orig.get('certainty'):<10} → "
                  f"{new.get('verdict')}/{new.get('certainty')}")


if __name__ == "__main__":
    main()
