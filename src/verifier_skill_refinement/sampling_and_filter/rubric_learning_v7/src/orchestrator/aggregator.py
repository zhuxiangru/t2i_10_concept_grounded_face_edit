"""Phase D: Aggregate per-ROI Judge verdicts → DP scores → final verdict.

Pure text/number logic. No image reading, no MLLM calls.

Scoring model:
  Each DP category starts at 10.
  For each ROI belonging to that DP, apply a deduction:
    verdict=violation, certainty=certain    → -4
    verdict=violation, certainty=plausible  → -2
    verdict=violation, certainty=speculative → -1
    verdict=authorized                       → 0 (but for DP1: 0 == ok)
    verdict=no_change                        → 0
    verdict=unverifiable                     → -1 caveat only

  Special rule for DP1_execution:
    - "no_change" here means instruction was NOT executed → -6 (severe)
    - "authorized" means executed correctly → 0

  Special rule for DP3_scope:
    - "violation" per extra affected instance → additional -1 per ROI beyond first

  Final DP score = clamp(10 - sum(deductions), 0, 10)

  Min-of-DP score → verdict:
    min >= 8: pass + clean
    min == 7: pass + borderline
    min in [5, 6]: border-pass (positive-leaning borderline)
    min == 5 with any certain violation: border-fail
    min in [3, 4]: fail + moderate
    min <= 2: fail + severe
"""
from __future__ import annotations
from typing import Dict, List, Tuple
from collections import defaultdict


# Deduction by verdict × certainty
DEDUCTIONS = {
    ("violation", "certain"): 4,
    ("violation", "plausible"): 2,
    ("violation", "speculative"): 1,
    ("no_change", "certain"): 0,
    ("no_change", "plausible"): 0,
    ("no_change", "speculative"): 0,
    ("authorized", "certain"): 0,
    ("authorized", "plausible"): 0,
    ("authorized", "speculative"): 0,
    ("unverifiable", "certain"): 1,   # caveat
    ("unverifiable", "plausible"): 1,
    ("unverifiable", "speculative"): 0,
}


def _deduction_for(verdict: str, certainty: str, dp_category: str, is_first_in_dp: bool) -> int:
    """Return deduction for a single ROI verdict.

    Args:
      is_first_in_dp: True for the first violation in this DP category
                     (subsequent violations in DP3 pile on for scope)
    """
    # DP1_execution special: no_change is BAD (instruction not executed)
    if dp_category == "DP1_execution":
        if verdict == "no_change":
            return 6  # major deduction
        if verdict == "violation":
            base = DEDUCTIONS.get((verdict, certainty), 3)
            return base + 2  # violation of instruction execution is severe
        if verdict == "authorized":
            return 0
        if verdict == "unverifiable":
            return 2

    # DP3_scope pile-on: each extra violation adds -1
    if dp_category == "DP3_scope" and verdict == "violation" and not is_first_in_dp:
        base = DEDUCTIONS.get((verdict, certainty), 2)
        return base + 1

    # DP5_body_skin subject-adjacent: severe for certain skin/身体 violations
    if dp_category == "DP5_body_skin" and verdict == "violation":
        base = DEDUCTIONS.get((verdict, certainty), 2)
        return base + 1  # subject-adjacent 加严 (肤色/身体几何 violation 更严重)

    # DP7_world_knowledge: certain violation is severe (5 fingers, hedgehog on shoulder)
    if dp_category == "DP7_world_knowledge" and verdict == "violation":
        base = DEDUCTIONS.get((verdict, certainty), 2)
        return base + 2 if certainty == "certain" else base

    return DEDUCTIONS.get((verdict, certainty), 0)


def _clamp(v: int, lo: int = 0, hi: int = 10) -> int:
    return max(lo, min(hi, v))


def _dp15_score(verdict: Dict) -> int:
    """Return the DP15 1-10 minimal-edit score.

    DP15 may provide an explicit score so candidate ranking can distinguish
    equally-correct edits (for example 10 vs 8).  Older/weak model responses
    may omit it; the fallback follows the mini-SOP's severity bands and keeps
    the field deterministic.
    """
    explicit = verdict.get("minimal_edit_score")
    if isinstance(explicit, int) and not isinstance(explicit, bool) and 1 <= explicit <= 10:
        return explicit

    verdict_type = verdict.get("verdict")
    if verdict_type == "no_change":
        return 10
    if verdict_type == "authorized":
        return 9
    if verdict_type == "unverifiable":
        return 6

    severity = verdict.get("severity_hint")
    by_severity = {"clean": 8, "borderline": 8, "moderate": 6, "severe": 4}
    if severity in by_severity:
        return by_severity[severity]

    # The analysis fields give a useful conservative fallback when a model
    # omitted severity_hint but did follow the DP15 schema.
    concentration = verdict.get("heatmap_concentration")
    if concentration == "subject_only":
        return 8
    if concentration == "mixed":
        return 8
    if concentration == "background_spread":
        return 6
    return 6


def aggregate_per_dp(per_roi_verdicts: List[Dict]) -> Dict[str, Dict]:
    """Group ROI verdicts by dp_category, compute score per DP.

    Args:
      per_roi_verdicts: list of dicts with fields:
        {roi_idx, dp_category, bbox, label, hypothesis, verdict: {verdict, certainty, ...}, ...}

    Returns:
      Dict[dp_category, {score: int, num_rois: int, num_violations: int,
                         num_unverifiable: int, caveat: str,
                         evidence: List[{label, hypothesis, verdict_detail}]}]
    """
    by_dp: Dict[str, List[Dict]] = defaultdict(list)
    for r in per_roi_verdicts:
        if r.get("verdict") is None or r.get("skipped") or r.get("error"):
            continue
        dp = r["dp_category"]
        if dp == "no_change":
            # Detector's fallback "no changes anywhere" — skip aggregation
            continue
        by_dp[dp].append(r)

    result: Dict[str, Dict] = {}
    for dp, rois in by_dp.items():
        deductions = 0
        dp15_scores = []
        num_violations = 0
        num_unverifiable = 0
        evidence = []
        first_violation_seen = False

        for roi in rois:
            v = roi["verdict"]
            verdict_type = v["verdict"]
            certainty = v["certainty"]

            is_first = verdict_type == "violation" and not first_violation_seen
            if verdict_type == "violation":
                first_violation_seen = True
                num_violations += 1
            if verdict_type == "unverifiable":
                num_unverifiable += 1

            if dp == "DP15_minimal_edit":
                # DP15 is a calibrated 1-10 quality dimension rather than a
                # binary violation count.  Keep the exact value for ranking;
                # if multiple records ever appear, the strictest one wins.
                dp15_score = _dp15_score(v)
                dp15_scores.append(dp15_score)
                d = 10 - dp15_score
            else:
                d = _deduction_for(verdict_type, certainty, dp, is_first)
            deductions += d
            evidence.append({
                "label": roi["label"],
                "hypothesis": roi["hypothesis"],
                "verdict": verdict_type,
                "certainty": certainty,
                "deduction": d,
                "score": _dp15_score(v) if dp == "DP15_minimal_edit" else None,
                "observation": v.get("visual_observation", "")[:200],
            })

        score = min(dp15_scores) if dp == "DP15_minimal_edit" and dp15_scores else _clamp(10 - deductions)
        caveat = ""
        if num_unverifiable > 0 and score >= 7:
            caveat = f"{num_unverifiable} unverifiable ROI(s) — score is upper bound"

        result[dp] = {
            "score": score,
            "num_rois": len(rois),
            "num_violations": num_violations,
            "num_unverifiable": num_unverifiable,
            "caveat": caveat,
            "evidence": evidence,
        }
    return result


def derive_verdict(
    min_score: int, has_certain_violation: bool, num_violations_total: int = 0
) -> Tuple[str, str]:
    """min_score + certain-violation flag + total-violation count → (verdict, severity).

    Rules updated (2026-07-16 v5 P6.3):
      - min in [5,6] + certain violation → fail/moderate (was border-fail borderline)
        Rationale: certain violation means real issue, deserves moderate not "borderline"
      - min in [5,6] + no certain → border-pass borderline (only plausible/speculative vio)
      - min <= 2 + 单 violation → fail/moderate (was severe)
        Rationale: severe should be reserved for multi-violation catastrophic fails
      - min <= 2 + >=2 violations → fail/severe (unchanged)
    """
    if min_score >= 8:
        return "pass", "clean"
    if min_score == 7:
        return "pass", "borderline"
    if min_score in (5, 6):
        if has_certain_violation:
            return "fail", "moderate"
        return "border-pass", "borderline"
    if min_score in (3, 4):
        return "fail", "moderate"
    # min <= 2
    if num_violations_total >= 2:
        return "fail", "severe"
    return "fail", "moderate"


def aggregate(per_roi_verdicts: List[Dict]) -> Dict:
    """Full aggregation. Returns final verdict record."""
    per_dp = aggregate_per_dp(per_roi_verdicts)

    if not per_dp:
        # No usable per-ROI verdicts (all skipped/failed/no_change)
        return {
            "dp_scores": {},
            "min_score": 10,
            "min_score_dp": None,
            "verdict": "pass",
            "severity": "clean",
            "notes": "no aggregatable ROI verdicts",
        }

    # min-of-DP
    min_dp = min(per_dp.items(), key=lambda x: x[1]["score"])
    min_dp_name = min_dp[0]
    min_score = min_dp[1]["score"]

    # certain-violation flag
    has_certain = any(
        any(e["verdict"] == "violation" and e["certainty"] == "certain" for e in dp["evidence"])
        for dp in per_dp.values()
    )

    # total violation count across all DPs (for severe threshold in derive_verdict)
    num_violations_total = sum(dp["num_violations"] for dp in per_dp.values())

    verdict, severity = derive_verdict(min_score, has_certain, num_violations_total)

    return {
        "dp_scores": {dp: {"score": v["score"], "num_violations": v["num_violations"],
                            "num_unverifiable": v["num_unverifiable"], "caveat": v["caveat"]}
                      for dp, v in per_dp.items()},
        "dp_evidence": {dp: v["evidence"] for dp, v in per_dp.items()},
        "min_score": min_score,
        "min_score_dp": min_dp_name,
        "verdict": verdict,
        "severity": severity,
        "notes": f"driver: {min_dp_name} (score={min_score}, {min_dp[1]['num_violations']} violation ROIs)",
    }


if __name__ == "__main__":
    # smoke tests
    verdicts = [
        {"dp_category": "DP1_execution", "label": "hat", "hypothesis": "...",
         "verdict": {"verdict": "authorized", "certainty": "certain",
                     "visual_observation": "hat changed", "reasoning": "..."}},
        {"dp_category": "DP4_preserve", "label": "face", "hypothesis": "...",
         "verdict": {"verdict": "no_change", "certainty": "plausible",
                     "visual_observation": "face same", "reasoning": "..."}},
        {"dp_category": "DP4_preserve", "label": "car interior", "hypothesis": "...",
         "verdict": {"verdict": "no_change", "certainty": "plausible",
                     "visual_observation": "roof same", "reasoning": "..."}},
    ]
    r = aggregate(verdicts)
    assert r["verdict"] == "pass" and r["severity"] == "clean", r
    print(f"smoke 1 (all clean): {r['verdict']} {r['severity']} min={r['min_score']}")

    # 1 certain violation on DP4
    verdicts_2 = list(verdicts) + [
        {"dp_category": "DP4_preserve", "label": "eye", "hypothesis": "pupil darker",
         "verdict": {"verdict": "violation", "certainty": "certain",
                     "visual_observation": "pupil dark", "reasoning": "..."}},
    ]
    r = aggregate(verdicts_2)
    print(f"smoke 2 (1 DP4 violation): {r['verdict']} {r['severity']} min={r['min_score']} (dp={r['min_score_dp']})")
    assert r["min_score"] == 6, r  # 10 - 4 = 6

    # DP1 no_change (instruction not executed)
    verdicts_3 = [
        {"dp_category": "DP1_execution", "label": "hat", "hypothesis": "...",
         "verdict": {"verdict": "no_change", "certainty": "certain",
                     "visual_observation": "hat not changed", "reasoning": "..."}},
    ]
    r = aggregate(verdicts_3)
    print(f"smoke 3 (DP1 no_change = under-executed): {r['verdict']} {r['severity']} min={r['min_score']}")
    assert r["verdict"] == "fail", r  # 10 - 6 = 4 → moderate fail

    # DP3 scope pile-on
    verdicts_4 = [
        {"dp_category": "DP1_execution", "label": "target", "hypothesis": "...",
         "verdict": {"verdict": "authorized", "certainty": "certain",
                     "visual_observation": "ok", "reasoning": "..."}},
        {"dp_category": "DP3_scope", "label": "other1", "hypothesis": "...",
         "verdict": {"verdict": "violation", "certainty": "certain",
                     "visual_observation": "changed", "reasoning": "..."}},
        {"dp_category": "DP3_scope", "label": "other2", "hypothesis": "...",
         "verdict": {"verdict": "violation", "certainty": "certain",
                     "visual_observation": "changed", "reasoning": "..."}},
    ]
    r = aggregate(verdicts_4)
    print(f"smoke 4 (2 DP3 violations): {r['verdict']} {r['severity']} min={r['min_score']}")
    # 10 - 4 (first) - (4+1) (second) = 1 → severe fail
    assert r["min_score"] <= 2, r

    print("aggregator smoke OK")
