"""Evaluate v5 P6.4b wrong18 run vs GT (binary + 4-tier + Loop 2 fires).

Compares against previous P6.3b and P6.4 backups when present.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.eval_wrong18_p6_4b
"""
from __future__ import annotations

import json
from pathlib import Path


V5_ROOT = Path(__file__).parent.parent
ARCHIVE = V5_ROOT.parent / "rubric_learning_archive"
NEW = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"
GT_TIER = ARCHIVE / "rounds/round3/quality_tier_wrong18.json"
P6_3B = ARCHIVE / "rounds/round3/v5_wrong18_p6_3b_20260717.jsonl"
P6_4 = ARCHIVE / "rounds/round3/v5_wrong18_p6_4_20260717.jsonl"

# GT binary lives in annotations_updated.json (manual_verdict field).
ANN_UPDATED = ARCHIVE / "rounds/round2/annotations_updated.json"


TIER_ORDER = ["clean_pass", "border_pass", "moderate_fail", "severe_fail"]


def _load_jsonl(p):
    if not p.exists():
        return {}
    out = {}
    for line in p.open():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        out[r["uid"]] = r
    return out


def _load_gt_tier(p):
    m = {}
    for row in json.load(p.open()):
        m[row["uid"]] = row["tier"]
    return m


def _load_gt_binary(p):
    """Load GT binary from annotations_updated.json (manual_verdict field)."""
    m = {}
    if not p.exists():
        return m
    for r in json.load(p.open()):
        if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict"):
            m[r["uid"]] = str(r["manual_verdict"]).lower()
    return m


def _tier_from_row(row):
    if not row:
        return None
    agg = row.get("aggregated", {})
    if not agg:
        return None
    verdict = agg.get("verdict")
    sev = agg.get("severity")
    if verdict == "pass":
        return "clean_pass" if sev == "clean" else "border_pass"
    if verdict == "fail":
        if sev == "severe":
            return "severe_fail"
        return "moderate_fail"
    return None


def _binary_from_row(row):
    if not row:
        return None
    agg = row.get("aggregated", {})
    return agg.get("verdict")  # 'pass' or 'fail'


def _neighbor_ok(pred, gt):
    if pred is None or gt is None:
        return False
    if pred == gt:
        return True
    ip, ig = TIER_ORDER.index(pred), TIER_ORDER.index(gt)
    return abs(ip - ig) <= 1


def _count_loop2_fires(row):
    rois = row.get("rois", [])
    return sum(1 for r in rois if r.get("_loop2_appended"))


def _vote_stats(row):
    """Return (full, partial, solo, total_with_support) for non-Loop2 ROIs."""
    if not row:
        return (0, 0, 0, 0)
    rois = row.get("rois", []) or []
    supports = [len(r.get("_vote_support") or []) for r in rois
                if not r.get("_loop2_appended") and r.get("_vote_support")]
    if not supports:
        return (0, 0, 0, 0)
    N = max(supports)
    full = sum(1 for s in supports if s == N)
    solo = sum(1 for s in supports if s == 1) if N > 1 else 0
    partial = len(supports) - full - solo
    return (full, partial, solo, len(supports))


def _vote_stats(row):
    """Count ROI vote-support distribution.

    Returns (n_full, n_partial, n_solo, n_total) — full = supported by all N
    runs (based on max support seen in the row), partial = between 2 and N-1,
    solo = 1. Loop2-appended ROIs excluded (they don't have vote support).
    """
    if not row:
        return 0, 0, 0, 0
    rois = row.get("rois", [])
    if not rois:
        return 0, 0, 0, 0
    supports = [len(r.get("_vote_support") or []) for r in rois if not r.get("_loop2_appended")]
    if not supports:
        return 0, 0, 0, 0
    n_max = max(supports) if supports else 1
    if n_max < 2:
        return 0, 0, len(supports), len(supports)
    full = sum(1 for s in supports if s == n_max)
    solo = sum(1 for s in supports if s == 1)
    partial = len(supports) - full - solo
    return full, partial, solo, len(supports)


def _vote_stats(row):
    """Return (n_full3, n_partial2, n_solo1, n_total) for non-Loop-2 ROIs.

    Only counts ROIs that carry `_vote_support` (produced by v5 P6.5 voting
    detector). Skips Loop-2-appended ROIs so support stats reflect Detector
    behavior, not synthetic gap-check ROIs.
    """
    if not row:
        return 0, 0, 0, 0
    nf = np_ = ns = 0
    for r in row.get("rois", []):
        if r.get("_loop2_appended"):
            continue
        sup = r.get("_vote_support")
        if not isinstance(sup, list):
            continue
        k = len(set(sup))
        if k >= 3:
            nf += 1
        elif k == 2:
            np_ += 1
        elif k == 1:
            ns += 1
    return nf, np_, ns, nf + np_ + ns


def _vote_stats(row):
    """Return (n_full=3-support, n_partial=2-support, n_solo=1-support, n_total).

    Ignores Loop 2 appended ROIs (they have no vote support). Assumes N=3 runs.
    """
    rois = row.get("rois", []) if row else []
    n_full = n_partial = n_solo = n_other = 0
    n_total = 0
    for r in rois:
        if r.get("_loop2_appended"):
            continue
        support = r.get("_vote_support")
        if support is None:
            continue  # legacy run without voting
        n_total += 1
        k = len(support)
        if k >= 3:
            n_full += 1
        elif k == 2:
            n_partial += 1
        elif k == 1:
            n_solo += 1
        else:
            n_other += 1
    return n_full, n_partial, n_solo, n_total


def compute_metrics(rows, gt_tier, gt_binary):
    n = len(gt_tier)
    bin_ok, tier_ok, tolerant_ok = 0, 0, 0
    loop2_fired = 0
    loop2_fired_uids = []
    vote_full = vote_partial = vote_solo = vote_total = 0
    per = {}
    for uid, gt_t in gt_tier.items():
        row = rows.get(uid)
        pred_t = _tier_from_row(row)
        pred_b = _binary_from_row(row)
        gt_b = gt_binary.get(uid) or ("pass" if gt_t in ("clean_pass", "border_pass") else "fail")
        b_match = (pred_b == gt_b)
        t_match = (pred_t == gt_t)
        n_match = _neighbor_ok(pred_t, gt_t)
        fired = _count_loop2_fires(row) if row else 0
        nf, np_, ns, nt = _vote_stats(row)
        vote_full += nf
        vote_partial += np_
        vote_solo += ns
        vote_total += nt
        if b_match:
            bin_ok += 1
        if t_match:
            tier_ok += 1
        if n_match:
            tolerant_ok += 1
        if fired > 0:
            loop2_fired += 1
            loop2_fired_uids.append((uid[:20], fired))
        per[uid] = {
            "gt_bin": gt_b, "gt_tier": gt_t,
            "pred_bin": pred_b, "pred_tier": pred_t,
            "bin_ok": b_match, "tier_ok": t_match, "neigh_ok": n_match,
            "loop2_fires": fired,
            "vote": (nf, np_, ns, nt),
        }
    return {
        "n": n,
        "bin_ok": bin_ok, "tier_ok": tier_ok, "tolerant_ok": tolerant_ok,
        "loop2_fired": loop2_fired,
        "loop2_fired_uids": loop2_fired_uids,
        "vote_full": vote_full, "vote_partial": vote_partial,
        "vote_solo": vote_solo, "vote_total": vote_total,
        "per": per,
    }


def _fmt_pct(a, b):
    return f"{a}/{b} = {a/b*100:.1f}%" if b else "-"


def main():
    gt_tier = _load_gt_tier(GT_TIER)
    gt_binary = _load_gt_binary(ANN_UPDATED)

    runs = {}
    if P6_3B.exists():
        runs["P6.3b"] = _load_jsonl(P6_3B)
    if P6_4.exists():
        runs["P6.4"] = _load_jsonl(P6_4)
    runs["P6.4b (new)"] = _load_jsonl(NEW)

    all_metrics = {}
    for label, rows in runs.items():
        m = compute_metrics(rows, gt_tier, gt_binary)
        all_metrics[label] = m

    print(f"{'run':<20} {'binary':<18} {'tier exact':<18} {'neigh-tolerant':<18} {'loop2 fired':<15}")
    for label, m in all_metrics.items():
        line = (
            f"{label:<20} "
            f"{_fmt_pct(m['bin_ok'], m['n']):<18} "
            f"{_fmt_pct(m['tier_ok'], m['n']):<18} "
            f"{_fmt_pct(m['tolerant_ok'], m['n']):<18} "
            f"{_fmt_pct(m['loop2_fired'], m['n']):<15}"
        )
        print(line)

    new = all_metrics["P6.4b (new)"]
    print("\n--- Loop 2 fired on ---")
    for uid, k in new["loop2_fired_uids"]:
        print(f"  {uid}  ({k} ROI(s))")

    # Vote-support stats (only meaningful for P6.5+ runs)
    new_rows = runs["P6.4b (new)"]
    tot_full = tot_partial = tot_solo = tot_all = 0
    any_vote = False
    for uid in gt_tier:
        row = new_rows.get(uid)
        f, p, s, t = _vote_stats(row)
        if t > 0 and (f or p or s):
            any_vote = True
        tot_full += f; tot_partial += p; tot_solo += s; tot_all += t
    if any_vote and tot_all > 0:
        print("\n--- Vote-support stats (across all ROIs, excludes Loop2-appended) ---")
        print(f"  full  (N/N):    {tot_full}/{tot_all} = {tot_full/tot_all*100:.1f}%")
        print(f"  partial (2..N-1): {tot_partial}/{tot_all} = {tot_partial/tot_all*100:.1f}%")
        print(f"  solo  (1/N):    {tot_solo}/{tot_all} = {tot_solo/tot_all*100:.1f}%")

    # Vote-support summary (P6.4b/P6.5 only; N=3 runs)
    print("\n--- Detector vote-support (P6.4b, non-Loop-2 ROIs only) ---")
    print(f"{'uid':<22} {'full(3)':<8} {'partial(2)':<11} {'solo(1)':<8} {'total':<6} {'stability':<9}")
    agg_full = agg_partial = agg_solo = agg_total = 0
    for uid in gt_tier:
        row = runs["P6.4b (new)"].get(uid)
        nf, np_, ns, nt = _vote_stats(row)
        agg_full += nf
        agg_partial += np_
        agg_solo += ns
        agg_total += nt
        stab = f"{nf/nt*100:.0f}%" if nt else "-"
        print(f"{uid[:22]:<22} {nf:<8} {np_:<11} {ns:<8} {nt:<6} {stab:<9}")
    if agg_total:
        print(f"{'TOTAL':<22} {agg_full:<8} {agg_partial:<11} {agg_solo:<8} {agg_total:<6} "
              f"{agg_full/agg_total*100:.0f}%")

    print("\n--- Per-case comparison (P6.4b) ---")
    header = f"{'uid':<22} {'gt_bin':<6} {'gt_tier':<14} {'pred_bin':<8} {'pred_tier':<14} {'bin':<3} {'tier':<3} {'neigh':<5} {'L2':<3}"
    print(header)
    for uid, p in new["per"].items():
        print(f"{uid:<22} {p['gt_bin']:<6} {str(p['gt_tier']):<14} "
              f"{str(p['pred_bin']):<8} {str(p['pred_tier']):<14} "
              f"{'✓' if p['bin_ok'] else '✗':<3} "
              f"{'✓' if p['tier_ok'] else '✗':<3} "
              f"{'✓' if p['neigh_ok'] else '✗':<5} "
              f"{p['loop2_fires']:<3}")

    # Delta vs P6.4 backup
    if "P6.4" in all_metrics:
        old = all_metrics["P6.4"]
        print("\n--- Delta vs P6.4 (per-case tier changes) ---")
        for uid, p_new in new["per"].items():
            p_old = old["per"].get(uid, {})
            if p_new["pred_tier"] != p_old.get("pred_tier"):
                new_t = p_new["pred_tier"] or "-"
                old_t = p_old.get("pred_tier") or "-"
                print(f"  {uid[:22]:<22}  {old_t:<14} → {new_t:<14}  (gt={p_new['gt_tier']})")


if __name__ == "__main__":
    main()
