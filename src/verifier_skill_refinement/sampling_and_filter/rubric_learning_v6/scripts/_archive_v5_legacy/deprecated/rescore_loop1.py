"""Offline Loop 1 rescore: apply Pattern B (obs says unchanged + verdict=violation certain)
certainty downgrade certain → plausible on per-roi verdicts, then re-aggregate.

Compares baseline (no Loop 1) vs with Loop 1 offline, no API cost.

Usage:
    python3 -m rubric_learning_v6.scripts.rescore_loop1
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from rubric_learning_v6.orchestrator.aggregator import aggregate

V5 = Path(__file__).parent.parent
NEW = V5 / "rounds/round3/v5_wrong18.jsonl"
GT_TIER = V5.parent / "rubric_learning_archive/rounds/round3/quality_tier_wrong18.json"
ANN = V5.parent / "rubric_learning_archive/rounds/round2/annotations_updated.json"

# Pattern B keywords: obs describes NO change (per Judge's own words).
UNCHANGED_PATTERNS = [
    r"基本一致", r"保持一致", r"未见明显", r"没有明显",
    r"仍然一致", r"仍保持", r"仍然保持", r"仍然相同",
    r"\bunchanged\b", r"\bidentical\b", r"no visible", r"no clear",
    r"no obvious", r"largely consistent", r"no significant",
    r"未见.*(变化|改动|差异)",
]
_UNCHANGED_RE = re.compile("|".join(UNCHANGED_PATTERNS), re.IGNORECASE)


def _pattern_b_hit(v) -> bool:
    if not isinstance(v, dict):
        return False
    if v.get("verdict") != "violation" or v.get("certainty") != "certain":
        return False
    text = f"{v.get('visual_observation', '')} {v.get('reasoning', '')}"
    return bool(_UNCHANGED_RE.search(text))


def _apply_loop1(row):
    row2 = copy.deepcopy(row)
    hits = 0
    for pr in row2.get("per_roi_verdicts", []):
        v = pr.get("verdict")
        if _pattern_b_hit(v):
            v["certainty"] = "plausible"
            v["_loop1_downgraded"] = True
            hits += 1
    row2["aggregated"] = aggregate(row2["per_roi_verdicts"])
    row2["_loop1_hits"] = hits
    return row2


def _tier(row):
    a = row.get("aggregated") or {}
    verdict, sev = a.get("verdict"), a.get("severity")
    if verdict == "pass":
        return "clean_pass" if sev == "clean" else "border_pass"
    if verdict == "fail":
        return "severe_fail" if sev == "severe" else "moderate_fail"
    return None


TIER_ORDER = ["clean_pass", "border_pass", "moderate_fail", "severe_fail"]


def _neigh(a, b):
    if a is None or b is None:
        return False
    if a == b:
        return True
    return abs(TIER_ORDER.index(a) - TIER_ORDER.index(b)) <= 1


def main():
    rows = [json.loads(x) for x in NEW.open() if x.strip()]
    gt_tier = {r["uid"]: r["tier"] for r in json.load(GT_TIER.open())}
    gt_bin = {r["uid"]: str(r["manual_verdict"]).lower()
              for r in json.load(ANN.open())
              if isinstance(r, dict) and r.get("uid") and r.get("manual_verdict")}

    stats = {"base": [0, 0, 0], "loop1": [0, 0, 0]}
    per_case = []
    total_hits = 0
    for row in rows:
        uid = row["uid"]
        gt_t = gt_tier.get(uid)
        gt_b = gt_bin.get(uid) or (
            "pass" if gt_t in ("clean_pass", "border_pass") else "fail"
        )
        base_t = _tier(row)
        base_b = row["aggregated"].get("verdict") if row.get("aggregated") else None
        row_l1 = _apply_loop1(row)
        l1_t = _tier(row_l1)
        l1_b = row_l1["aggregated"].get("verdict") if row_l1.get("aggregated") else None
        hits = row_l1["_loop1_hits"]
        total_hits += hits

        for tag, (t, b) in (("base", (base_t, base_b)), ("loop1", (l1_t, l1_b))):
            if b == gt_b:
                stats[tag][0] += 1
            if t == gt_t:
                stats[tag][1] += 1
            if _neigh(t, gt_t):
                stats[tag][2] += 1
        per_case.append({
            "uid": uid[:22], "gt_bin": gt_b, "gt_t": gt_t,
            "base_b": base_b, "base_t": base_t,
            "l1_b": l1_b, "l1_t": l1_t, "hits": hits,
        })

    n = len(rows)

    def fmt(x):
        return f"{x}/{n} = {x/n*100:.1f}%"

    print("=== Loop 1 offline rescore (base = P6.5 union, N=3) ===")
    print(f"{'variant':<12} {'binary':<18} {'tier':<18} {'neigh':<18} {'L1 downgrades':<15}")
    print(f"{'base':<12} {fmt(stats['base'][0]):<18} {fmt(stats['base'][1]):<18} "
          f"{fmt(stats['base'][2]):<18} {'0':<15}")
    print(f"{'+loop1':<12} {fmt(stats['loop1'][0]):<18} {fmt(stats['loop1'][1]):<18} "
          f"{fmt(stats['loop1'][2]):<18} {total_hits:<15}")

    print("\n--- Per-case (base → +loop1) ---")
    print(f"{'uid':<22} {'gt_t':<14} {'base_t':<14} {'l1_t':<14} "
          f"{'Δbin':<6} {'hits':<5} {'note':<10}")
    for p in per_case:
        delta = ""
        was_ok = p["base_b"] == p["gt_bin"]
        now_ok = p["l1_b"] == p["gt_bin"]
        if was_ok and not now_ok:
            delta = "✓→✗"
        elif not was_ok and now_ok:
            delta = "✗→✓"
        elif was_ok and now_ok:
            delta = "✓✓"
        else:
            delta = "✗✗"
        note = ""
        if p["base_t"] != p["l1_t"]:
            note = f"{p['base_t'][:4]}→{p['l1_t'][:4]}"
        print(f"{p['uid']:<22} {str(p['gt_t']):<14} {str(p['base_t']):<14} "
              f"{str(p['l1_t']):<14} {delta:<6} {p['hits']:<5} {note:<10}")


if __name__ == "__main__":
    main()
