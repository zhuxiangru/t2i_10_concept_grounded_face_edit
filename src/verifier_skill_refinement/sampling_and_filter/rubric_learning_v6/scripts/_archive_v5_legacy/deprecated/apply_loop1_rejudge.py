"""Loop 1 real rejudge: rescan Judge output for obs/verdict tension, then
re-invoke Judge on candidates with a reflection prompt. NO OFFLINE FIELD
HACKING — Judge itself decides whether to keep or revise.

Reads:   rounds/round3/v5_wrong18.jsonl (P6.5 vote-N3 base)
Writes:  rounds/round3/v5_wrong18_loop1.jsonl (rejudged + re-aggregated)

Only the flagged ROIs are re-called. Other ROIs and Detector output are
preserved bit-for-bit.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.apply_loop1_rejudge [uid_prefix]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from rubric_learning_v6.tools.mllm_crop_judge import rejudge_reflection
from rubric_learning_v6.tools.cv2_crop import crop_by_bbox_1000
from rubric_learning_v6.orchestrator.aggregator import aggregate
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import resolve_paths


V5_ROOT = Path(__file__).parent.parent
INPUT = V5_ROOT / "rounds/round3/v5_wrong18.jsonl"
OUTPUT = V5_ROOT / "rounds/round3/v5_wrong18_loop1.jsonl"

# Pattern A: obs describes systematic change, verdict = no_change.
# Require BOTH a systematic-scope hint AND a clear change verb.
SCOPE_KWS = ("整体", "全图", "全局", "整个", "systematic", "throughout",
             "across the", "in the entire", "全部")
CHANGE_VERBS = ("被改", "改成", "变了", "变成", "新增", "重绘", "被替换",
                "变得更", "更鲜艳", "更明亮", "更深", "色调提升", "变窄",
                "变宽", "变亮", "变暗", "shifted", "changed to", "no longer",
                "replaced", "modified to", "instead of", "become brighter",
                "become darker", "增亮", "被重画", "被重新绘制")

# Pattern B: obs claims unchanged, verdict = violation/certain.
UNCHANGED_KWS = ("基本一致", "保持一致", "整体一致", "unchanged", "identical",
                 "未见明显", "no visible change", "no clear change",
                 "no obvious change", "no significant change",
                 "no meaningful change", "largely the same",
                 "essentially the same")


def _detect_tension(v: dict):
    """Return (pattern, tension_note) or (None, None) if no tension."""
    verdict = v.get("verdict")
    certainty = v.get("certainty")
    obs = v.get("visual_observation") or ""
    if not obs:
        return None, None

    if verdict == "no_change":
        has_scope = any(k in obs for k in SCOPE_KWS)
        has_change = any(k in obs for k in CHANGE_VERBS)
        if has_scope and has_change:
            hit_scope = next(k for k in SCOPE_KWS if k in obs)
            hit_verb = next(k for k in CHANGE_VERBS if k in obs)
            note = (
                f"Your visual_observation contains both a systematic-scope "
                f"phrase ('{hit_scope}') and a change verb ('{hit_verb}'), "
                f"which usually indicate a real change across this ROI, but "
                f"your verdict is 'no_change'. This looks internally "
                f"inconsistent; re-check whether the change is actually "
                f"authorized (target of instruction) or a preserve/scope "
                f"violation."
            )
            return "A", note

    if verdict == "violation" and certainty == "certain":
        for kw in UNCHANGED_KWS:
            if kw in obs:
                note = (
                    f"Your visual_observation contains a phrase ('{kw}') "
                    f"typically indicating the region is preserved, but you "
                    f"ruled 'violation' with 'certain' certainty. Re-check "
                    f"whether the change is truly a violation or whether "
                    f"the observation supports 'no_change' / lower certainty."
                )
                return "B", note

    return None, None


def _process_case(case: dict) -> dict:
    uid = case["uid"]
    op = case["op"]
    instruction = case["instruction"]
    src_path = case["src_path"]
    tgt_path = case["tgt_path"]
    per_roi = case.get("per_roi_verdicts", [])

    n_rejudged = 0
    for rec in per_roi:
        v = rec.get("verdict")
        if not v or not isinstance(v, dict):
            continue
        pattern, note = _detect_tension(v)
        if not pattern:
            continue

        dp = rec["dp_category"]
        bbox = rec["bbox"]
        label = rec["label"]
        hypothesis = rec["hypothesis"]
        cv2_stats = rec.get("cv2_stats", {})

        try:
            src_crop = crop_by_bbox_1000(src_path, bbox, pad_ratio=0.30)
            tgt_crop = crop_by_bbox_1000(tgt_path, bbox, pad_ratio=0.30)
        except Exception as e:
            print(f"    [roi{rec['roi_idx']}] crop failed: {e}")
            continue

        t0 = time.time()
        try:
            new_v = rejudge_reflection(
                src_crop=src_crop, tgt_crop=tgt_crop,
                dp_category=dp, hypothesis=hypothesis, label=label,
                instruction=instruction, cv2_stats=cv2_stats,
                prior_verdict=v, tension_note=note,
            )
        except Exception as e:
            print(f"    [roi{rec['roi_idx']}] rejudge failed: {type(e).__name__}: {e}")
            continue

        dt = time.time() - t0
        print(f"    [roi{rec['roi_idx']}] pat={pattern} dp={dp:<22} "
              f"{v['verdict']}/{v['certainty']} → "
              f"{new_v['verdict']}/{new_v['certainty']}  ({dt:.1f}s)")

        rec["_loop1_orig_verdict"] = v
        rec["_loop1_pattern"] = pattern
        rec["_loop1_tension_note"] = note
        rec["verdict"] = new_v
        rec["_loop1_rejudged"] = True
        n_rejudged += 1

    # Re-aggregate with (possibly) modified verdicts
    case["aggregated"] = aggregate(per_roi)
    case["_loop1_n_rejudged"] = n_rejudged
    return case


def main():
    uid_prefix = sys.argv[1] if len(sys.argv) > 1 else None
    cases = []
    with INPUT.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))
    if uid_prefix:
        cases = [c for c in cases if c["uid"].startswith(uid_prefix)]
        print(f"Filtered to {len(cases)} case(s) matching {uid_prefix!r}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    # Truncate
    OUTPUT.write_text("")

    total_rejudged = 0
    for i, case in enumerate(cases, 1):
        uid = case["uid"]
        print(f"\n{'='*70}\n[{i}/{len(cases)}] {uid}\n{'='*70}")
        t0 = time.time()
        case = _process_case(case)
        with OUTPUT.open("a") as f:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
        total_rejudged += case.get("_loop1_n_rejudged", 0)
        agg = case["aggregated"]
        print(f"  → {agg.get('verdict')}/{agg.get('severity')} "
              f"(min={agg.get('min_score')} driver={agg.get('min_score_dp')}) "
              f"rejudged={case['_loop1_n_rejudged']} [{time.time()-t0:.1f}s]")

    print(f"\ndone. total rejudged={total_rejudged}")
    print(f"output → {OUTPUT}")


if __name__ == "__main__":
    main()
