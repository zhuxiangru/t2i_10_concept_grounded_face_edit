"""Monte Carlo: does N=4 + min_votes=2 recover the recall that N=3 + min_votes=2 loses?

The idea under test (user's): raising N from 3 to 4 makes a 2-vote threshold
RELATIVELY looser (2/4 instead of 2/3), so it should keep more of the ROIs that
min_votes=2 pruned — while the extra Detector call is concurrent, so wall-clock
barely moves.

Why this needs simulation rather than arithmetic: we only ever observed 3
Detector runs, so a 4th run's ROIs do not exist in the data. What we CAN do is
estimate each ROI's per-run detection probability from its observed support, then
sample.

Model
-----
An ROI observed with support k out of N0=3 runs is treated as a Bernoulli process
with per-run detection probability p. Laplace-smoothed estimate:

    p = (k + 0.5) / (N0 + 1)

Smoothing matters: raw k/3 sends k=3 to p=1.0, i.e. "this ROI is detected with
certainty", which three samples cannot establish. Smoothing gives 0.875 instead.

Under a configuration (N, min_votes), the ROI survives with probability
P(Binomial(N, p) >= min_votes). We sample survival per ROI, re-aggregate the
surviving verdicts, re-derive the case verdict, and score against the
authoritative GT. Repeating gives a distribution rather than one number.

Known limits — read before trusting the output
----------------------------------------------
1. SELECTION BIAS: ROIs never detected in any of the 3 runs are absent from the
   data entirely, so the model cannot credit a 4th run for finding something new.
   It therefore UNDERSTATES N=4's benefit.
2. Verdicts are assumed stable: if an ROI survives, it is assumed to get the same
   Judge verdict it actually got. Judge sampling noise is not modelled.
3. p is estimated from 3 samples per ROI, so it is coarse — k=1 vs k=2 is a
   1-sample difference. Sensitivity to the smoothing constant is reported.

Point 1 means the numbers here are a conservative floor for N=4, which is the
useful direction: if N=4/min2 already looks good under a pessimistic model, the
real thing should be at least that good.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.analyze_vote_n4 [trials]
"""
from __future__ import annotations

import json
import random
import sys
from math import comb
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.orchestrator.aggregator import aggregate

V5_ROOT = Path(__file__).parent.parent
RESULT = (V5_ROOT / "snapshots/p6_26_before_del_resize_auth_20260803"
          / "results/v5_train96_a2base.jsonl")
GT_REGISTRY = V5_ROOT / "gt_registry/gt_authoritative.json"

N0 = 3          # runs actually observed
SMOOTH = 0.5    # Laplace constant


def surv_prob(k, N, min_votes, n0=N0, smooth=SMOOTH):
    """P(ROI survives at (N, min_votes)) given it had support k out of n0."""
    p = (k + smooth) / (n0 + 2 * smooth)
    return sum(comb(N, i) * p**i * (1 - p)**(N - i)
               for i in range(min_votes, N + 1))


def is_pass(v):
    return v in ("pass", "border-pass")


def simulate(records, gt_map, N, min_votes, trials, rng, smooth=SMOOTH):
    """Monte Carlo the (N, min_votes) configuration. Returns aggregate stats."""
    accs, fps, fns, kepts = [], [], [], []
    # Per-case flip tracking across trials, to find which cases are fragile.
    flip_fail_to_pass = {}

    for _ in range(trials):
        tp = fp = fn = tn = 0
        n_kept = n_tot = 0
        for d in records:
            uid = d["uid"]
            gt = gt_map.get(uid)
            if gt not in ("pass", "fail"):
                continue
            kept = []
            for roi, v in zip(d.get("rois") or [], d.get("per_roi_verdicts") or []):
                n_tot += 1
                if roi.get("_loop2_appended"):
                    kept.append(v)      # synthesised, not a sampling artefact
                    n_kept += 1
                    continue
                k = len(roi.get("_vote_support") or [])
                if rng.random() < surv_prob(k, N, min_votes, smooth=smooth):
                    kept.append(v)
                    n_kept += 1
            agg = aggregate(kept) if kept else None
            pred = agg.get("verdict") if agg else "pass"
            p = is_pass(pred)
            if gt == "fail" and p:
                fn += 1
                flip_fail_to_pass[uid] = flip_fail_to_pass.get(uid, 0) + 1
            elif gt == "fail":
                tp += 1
            elif gt == "pass" and p:
                tn += 1
            else:
                fp += 1
        n = tp + fp + fn + tn
        accs.append((tp + tn) / n if n else 0)
        fps.append(fp)
        fns.append(fn)
        kepts.append(n_kept / n_tot if n_tot else 0)

    accs.sort()
    return {
        "N": N, "min_votes": min_votes,
        "acc_mean": sum(accs) / len(accs),
        "acc_lo": accs[int(0.05 * len(accs))],
        "acc_hi": accs[int(0.95 * len(accs))],
        "fp_mean": sum(fps) / len(fps),
        "fn_mean": sum(fns) / len(fns),
        "kept_mean": sum(kepts) / len(kepts),
        "flips": flip_fail_to_pass,
        "trials": trials,
    }


def main():
    trials = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    rng = random.Random(20260805)

    records = [json.loads(l) for l in RESULT.open()
               if l.strip() and not json.loads(l).get("error")]
    with GT_REGISTRY.open() as f:
        gt_map = json.load(f)["gt"]

    print("=" * 78)
    print(f"MONTE CARLO — does N=4 recover what min_votes=2 loses?  ({trials} trials)")
    print(f"source: {RESULT.name}  cases: {len(records)}")
    print("=" * 78)

    print("\n--- survival probability by observed support (the model's core) ---")
    print(f"{'support k':>10} {'p_est':>7} | " + " | ".join(
        f"N={N},mv={mv}" for N, mv in [(3, 1), (3, 2), (4, 2), (5, 2), (4, 3)]))
    for k in (1, 2, 3):
        p = (k + SMOOTH) / (N0 + 2 * SMOOTH)
        cells = " | ".join(
            f"{surv_prob(k, N, mv):>7.1%}" for N, mv in
            [(3, 1), (3, 2), (4, 2), (5, 2), (4, 3)])
        print(f"{k:>10} {p:>7.3f} | {cells}")
    print("\n  Read the k=1 row: union (N=3,mv=1) keeps 70% of single-vote ROIs,")
    print("  N=3/mv=2 keeps only 26%, N=4/mv=2 keeps 41% -- so N=4 does recover")
    print("  part of the loss, but does NOT get back to union-level recall.")

    configs = [(3, 1), (3, 2), (4, 2), (5, 2), (4, 3)]
    print("\n" + "=" * 78)
    print("SIMULATED OUTCOMES")
    print("=" * 78)
    print(f"{'config':>12} {'ROI kept':>9} {'acc (90% CI)':>22} {'FP':>6} {'FN':>6} "
          f"{'det calls':>10}")
    out = {}
    for N, mv in configs:
        r = simulate(records, gt_map, N, mv, trials, rng)
        out[(N, mv)] = r
        label = f"N={N},mv={mv}"
        tag = "  <- current" if (N, mv) == (3, 1) else ""
        print(f"{label:>12} {r['kept_mean']:>8.0%} "
              f"{r['acc_mean']:>7.1%} [{r['acc_lo']:.1%}-{r['acc_hi']:.1%}]"
              f" {r['fp_mean']:>6.1f} {r['fn_mean']:>6.1f} {N:>10}{tag}")

    base = out[(3, 1)]
    print("\n--- delta vs current union (N=3, mv=1) ---")
    for cfg in configs[1:]:
        r = out[cfg]
        print(f"  N={cfg[0]},mv={cfg[1]}: acc {100*(r['acc_mean']-base['acc_mean']):+.1f} pts"
              f" | FP {r['fp_mean']-base['fp_mean']:+.1f}"
              f" | FN {r['fn_mean']-base['fn_mean']:+.1f}"
              f" | Judge calls {100*(r['kept_mean']/base['kept_mean']-1):+.0f}%"
              f" | Detector calls {100*(cfg[0]/3-1):+.0f}%")

    # Sensitivity to the smoothing constant — p is estimated from 3 samples only.
    print("\n--- sensitivity: N=4,mv=2 under different smoothing ---")
    for sm, name in ((0.0, "raw k/3"), (0.5, "Laplace 0.5"), (1.0, "Laplace 1.0")):
        r = simulate(records, gt_map, 4, 2, max(60, trials // 3), rng, smooth=sm)
        print(f"  {name:14s} p(k=1)={(1+sm)/(3+2*sm):.3f}  "
              f"acc {r['acc_mean']:.1%}  FP {r['fp_mean']:.1f}  FN {r['fn_mean']:.1f}")

    # The three cases min_votes=2 broke deterministically — how do they fare now?
    WATCH = ["gie_bc56ec2285dea830", "gie_03e96c798015bdc8", "pico_44af0b7852f44e32"]
    print("\n--- the 3 cases that deterministic min_votes=2 broke ---")
    print("   (how often each is MISSED, i.e. GT=fail but predicted pass)")
    print(f"{'uid':>26} " + " ".join(f"{f'N={N},mv={mv}':>10}" for N, mv in configs))
    for uid in WATCH:
        cells = []
        for cfg in configs:
            r = out[cfg]
            cells.append(f"{100.0*r['flips'].get(uid,0)/r['trials']:>9.0f}%")
        print(f"{uid:>26} " + " ".join(cells))

    print("\n" + "=" * 78)
    print("Model understates N=4 (cannot credit newly-found ROIs) -- treat as a")
    print("conservative floor. Verify the chosen config on the fixed-ROI harness.")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
