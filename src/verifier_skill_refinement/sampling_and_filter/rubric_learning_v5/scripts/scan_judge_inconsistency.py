"""Scan P6.5 jsonl for Judge self-inconsistency patterns (Loop 1 targets).

Two patterns detected:

  A. obs_gt_verdict: observation describes systematic/global change,
     but verdict is 'no_change'.
     → Judge saw a change but ruled no_change (under-detects).

  B. verdict_gt_obs: observation describes unchanged/identical,
     but verdict is 'violation' with certainty 'certain'.
     → Judge said "unchanged" but ruled violation (over-detects).

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.scan_judge_inconsistency
"""
from __future__ import annotations

import json
import re
from pathlib import Path


V5_ROOT = Path(__file__).parent.parent
NEW = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"

# Pattern A: obs describes systematic change (global tone / lighting drift etc).
OBS_GLOBAL_PATTERNS = [
    r"整体", r"全图", r"全局", r"整个",
    r"systematic", r"across the roi", r"across the crop", r"throughout",
    r"global\b", r"overall", r"broader tone", r"tone.*drift", r"lighting drift",
    r"broadly", r"redistributed", r"lifted or redistributed",
]

# Pattern B: obs describes unchanged / no visible change.
OBS_UNCHANGED_PATTERNS = [
    r"identical", r"unchanged", r"未见明显", r"基本一致", r"保持一致",
    r"no visible", r"no clear", r"no obvious", r"no significant",
    r"remains? (?:the )?same", r"largely consistent",
]


def _match_any(text: str, patterns) -> list:
    """Return list of matched pattern strings (deduped)."""
    hits = []
    tlow = text.lower()
    for p in patterns:
        if re.search(p, tlow):
            hits.append(p)
    return hits


def scan_row(row):
    """Return list of {pattern, roi_idx, dp, label, verdict, certainty, obs_snip, matched}."""
    findings = []
    for rec in row.get("per_roi_verdicts", []):
        v = rec.get("verdict") or {}
        if not isinstance(v, dict):
            continue
        verdict = v.get("verdict")
        certainty = v.get("certainty")
        obs = v.get("visual_observation") or ""
        reasoning = v.get("reasoning") or ""
        combined = f"{obs}\n{reasoning}"

        # Pattern A: obs says systematic change + verdict no_change
        if verdict == "no_change":
            hits_global = _match_any(combined, OBS_GLOBAL_PATTERNS)
            # Guard: require also mention of a change word to avoid false alarm
            change_hits = _match_any(combined, [
                r"drift", r"shift", r"changed", r"altered", r"repainted",
                r"变化", r"改动", r"漂移", r"色调", r"lighting", r"tone",
            ])
            if hits_global and change_hits:
                findings.append({
                    "pattern": "A_obs_gt_verdict",
                    "roi_idx": rec.get("roi_idx"),
                    "dp": rec.get("dp_category"),
                    "label": (rec.get("label") or "")[:60],
                    "verdict": verdict,
                    "certainty": certainty,
                    "obs_snip": obs[:150],
                    "matched": hits_global + change_hits,
                })

        # Pattern B: obs says unchanged + verdict violation certain
        if verdict == "violation" and certainty == "certain":
            hits_unchanged = _match_any(combined, OBS_UNCHANGED_PATTERNS)
            if hits_unchanged:
                findings.append({
                    "pattern": "B_verdict_gt_obs",
                    "roi_idx": rec.get("roi_idx"),
                    "dp": rec.get("dp_category"),
                    "label": (rec.get("label") or "")[:60],
                    "verdict": verdict,
                    "certainty": certainty,
                    "obs_snip": obs[:150],
                    "matched": hits_unchanged,
                })
    return findings


def main():
    if not NEW.exists():
        print(f"Missing {NEW}")
        return

    total_A = 0
    total_B = 0
    n_cases_with_A = 0
    n_cases_with_B = 0

    per_case_summary = []
    for line in NEW.open():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        uid = row.get("uid", "?")
        agg = row.get("aggregated", {})
        verdict = agg.get("verdict")
        severity = agg.get("severity")
        findings = scan_row(row)
        n_A = sum(1 for f in findings if f["pattern"] == "A_obs_gt_verdict")
        n_B = sum(1 for f in findings if f["pattern"] == "B_verdict_gt_obs")
        total_A += n_A
        total_B += n_B
        if n_A > 0:
            n_cases_with_A += 1
        if n_B > 0:
            n_cases_with_B += 1
        per_case_summary.append({
            "uid": uid, "verdict": verdict, "severity": severity,
            "n_A": n_A, "n_B": n_B, "findings": findings,
        })

    print(f"=== Scan summary (P6.5 wrong18) ===")
    print(f"Cases scanned: {len(per_case_summary)}")
    print(f"Pattern A (obs describes change, verdict=no_change):")
    print(f"  cases with ≥1 hit: {n_cases_with_A}/18")
    print(f"  total ROI hits: {total_A}")
    print(f"Pattern B (obs says unchanged, verdict=violation certain):")
    print(f"  cases with ≥1 hit: {n_cases_with_B}/18")
    print(f"  total ROI hits: {total_B}")
    print()

    print("--- Per-case detail ---")
    print(f"{'uid':<22} {'pred':<20} {'A':<3} {'B':<3}")
    for s in per_case_summary:
        pred = f"{s['verdict']}/{s['severity']}"
        print(f"{s['uid']:<22} {pred:<20} {s['n_A']:<3} {s['n_B']:<3}")

    # Show first 5 findings of each pattern for qualitative feel
    print("\n--- Sample findings (up to 5 per pattern) ---")
    shown_A, shown_B = 0, 0
    for s in per_case_summary:
        for f in s["findings"]:
            if f["pattern"] == "A_obs_gt_verdict" and shown_A < 5:
                shown_A += 1
                print(f"\n[A] {s['uid'][:20]} roi{f['roi_idx']} dp={f['dp']}  {f['verdict']}/{f['certainty']}")
                print(f"    label: {f['label']}")
                print(f"    obs: {f['obs_snip']}")
                print(f"    matched: {f['matched'][:5]}")
            elif f["pattern"] == "B_verdict_gt_obs" and shown_B < 5:
                shown_B += 1
                print(f"\n[B] {s['uid'][:20]} roi{f['roi_idx']} dp={f['dp']}  {f['verdict']}/{f['certainty']}")
                print(f"    label: {f['label']}")
                print(f"    obs: {f['obs_snip']}")
                print(f"    matched: {f['matched'][:5]}")


if __name__ == "__main__":
    main()
