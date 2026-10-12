"""Evaluate v5 P6.5 train96 run vs GT.

Only binary GT is available for train96 (annotations_updated.json →
manual_verdict). No tier GT file exists for the 96-case set, so this script
reports binary accuracy plus per-op breakdown, Loop 2 fires, and Detector
vote-support stats. A pseudo-tier column is shown for context but not scored.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.eval_train96
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


V5_ROOT = Path(__file__).parent.parent
ARCHIVE = V5_ROOT.parent / "rubric_learning_archive"
NEW = V5_ROOT / "rounds/round3/v5_train96.jsonl"
BLINDED = ARCHIVE / "rounds/round2/blinded_input_v4_10_train96.jsonl"
ANN_UPDATED = ARCHIVE / "rounds/round2/annotations_updated.json"


def _load_jsonl(p):
    out = {}
    if not p.exists():
        return out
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


def _load_input_meta(p):
    meta = {}
    for line in p.open():
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        meta[r["uid"]] = {"op": r["op"], "instruction": r.get("instruction", "")}
    return meta


def _load_gt_binary(p):
    m = {}
    for r in json.load(p.open()):
        if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict"):
            m[r["uid"]] = str(r["manual_verdict"]).lower()
    return m


def _binary_from_row(row):
    if not row:
        return None
    return row.get("aggregated", {}).get("verdict")


def _pseudo_tier(row):
    if not row:
        return None
    agg = row.get("aggregated", {})
    verdict = agg.get("verdict")
    sev = agg.get("severity")
    if verdict == "pass":
        return "clean_pass" if sev == "clean" else "border_pass"
    if verdict == "fail":
        return "severe_fail" if sev == "severe" else "moderate_fail"
    return None


def _count_loop2_fires(row):
    if not row:
        return 0
    return sum(1 for r in row.get("rois", []) if r.get("_loop2_appended"))


def _vote_stats(row):
    """(n_full=3-support, n_partial=2-support, n_solo=1-support, n_total)."""
    if not row:
        return 0, 0, 0, 0
    nf = npart = ns = 0
    for r in row.get("rois", []):
        if r.get("_loop2_appended"):
            continue
        sup = r.get("_vote_support")
        if sup is None:
            continue
        k = len(sup)
        if k >= 3:
            nf += 1
        elif k == 2:
            npart += 1
        elif k == 1:
            ns += 1
    return nf, npart, ns, nf + npart + ns


def _fmt_pct(a, b):
    return f"{a}/{b} = {a/b*100:.1f}%" if b else "-"


def main():
    gt_binary = _load_gt_binary(ANN_UPDATED)
    meta = _load_input_meta(BLINDED)
    rows = _load_jsonl(NEW)

    n_total = len(meta)
    n_done = sum(1 for uid in meta if uid in rows)
    if n_done < n_total:
        print(f"WARN: only {n_done}/{n_total} UIDs present in {NEW.name}")

    # Overall + per-op
    per_op = defaultdict(lambda: {"n": 0, "bin_ok": 0, "missing_gt": 0, "missing_pred": 0})
    fail_cases = []
    loop2_fired = 0
    loop2_fires_by_uid = []
    tot_full = tot_partial = tot_solo = tot_all = 0

    for uid, mi in meta.items():
        op = mi["op"]
        per_op[op]["n"] += 1
        row = rows.get(uid)
        pred_b = _binary_from_row(row)
        gt_b = gt_binary.get(uid)
        if gt_b is None:
            per_op[op]["missing_gt"] += 1
            continue
        if pred_b is None:
            per_op[op]["missing_pred"] += 1
            continue
        if pred_b == gt_b:
            per_op[op]["bin_ok"] += 1
        else:
            fail_cases.append({
                "uid": uid, "op": op,
                "gt": gt_b, "pred": pred_b,
                "pseudo_tier": _pseudo_tier(row),
                "instruction": mi["instruction"],
            })
        fired = _count_loop2_fires(row)
        if fired:
            loop2_fired += 1
            loop2_fires_by_uid.append((uid, fired))
        f, p, s, t = _vote_stats(row)
        tot_full += f
        tot_partial += p
        tot_solo += s
        tot_all += t

    # Overall
    total_scored = sum(v["bin_ok"] for v in per_op.values())
    total_denom = sum(v["n"] - v["missing_gt"] - v["missing_pred"] for v in per_op.values())
    print("=" * 70)
    print(f"v5 P6.5 train96 evaluation  (input: {BLINDED.name})")
    print("=" * 70)
    print(f"n_cases in input: {n_total}")
    print(f"n_predictions:    {n_done}")
    print(f"n_with_gt:        {sum(1 for uid in meta if uid in gt_binary)}")
    print()
    print(f"BINARY OVERALL: {_fmt_pct(total_scored, total_denom)}")

    print("\n--- Per-op binary breakdown ---")
    print(f"{'op':<24} {'binary':<20} {'missing_gt':<11} {'missing_pred':<12}")
    for op in sorted(per_op):
        v = per_op[op]
        denom = v["n"] - v["missing_gt"] - v["missing_pred"]
        line = (
            f"{op:<24} "
            f"{_fmt_pct(v['bin_ok'], denom):<20} "
            f"{v['missing_gt']:<11} "
            f"{v['missing_pred']:<12}"
        )
        print(line)

    # Loop 2 fires
    print(f"\n--- Loop 2 fires ---")
    print(f"cases with Loop2 fires: {_fmt_pct(loop2_fired, n_done)}")
    for uid, k in loop2_fires_by_uid:
        print(f"  {uid[:22]:<22}  {k} ROI(s)")

    # Vote-support stats
    if tot_all > 0:
        print(f"\n--- Detector vote-support (non-Loop-2 ROIs, N=3 runs) ---")
        print(f"  full  (3/3):     {_fmt_pct(tot_full, tot_all)}")
        print(f"  partial (2/3):   {_fmt_pct(tot_partial, tot_all)}")
        print(f"  solo  (1/3):     {_fmt_pct(tot_solo, tot_all)}")

    # Failed cases
    print(f"\n--- Failed binary cases ({len(fail_cases)}) ---")
    print(f"{'uid':<22} {'op':<22} {'gt':<6} {'pred':<6} {'pseudo_tier':<14} instruction")
    for c in fail_cases:
        instr = c["instruction"][:80]
        print(f"{c['uid']:<22} {c['op']:<22} {c['gt']:<6} {c['pred']:<6} {str(c['pseudo_tier']):<14} {instr}")

    # Breakdown of fail direction (false-pass vs false-fail)
    fp = sum(1 for c in fail_cases if c["gt"] == "fail" and c["pred"] == "pass")
    fn = sum(1 for c in fail_cases if c["gt"] == "pass" and c["pred"] == "fail")
    print(f"\nfalse-pass (miss real fail):  {fp}")
    print(f"false-fail (over-strict):     {fn}")


if __name__ == "__main__":
    main()
