"""Naive judge baseline: ONE frontier-MLLM call per case, src+tgt full images.

This is the contrast the whole Paper 2 headline rests on:

    "prove this complex verifier beats naive judge reward — because naive judge
     is blind to fine-grained defects"

Until now that claim had no experiment behind it. The existing
`rubric_baselines/gonogo_train96_report.json` only covers TRAINED scorers
(EditReward AUROC 0.616, EditScore 0.518) — a reviewer's first objection is
"those are old 448px models, just ask a frontier MLLM in one call". This script
is that objection, run as an experiment.

Design — deliberately naive, but NOT strawman:
  - ONE call per case. Full src + full tgt images (no ROI crops, no bbox).
  - It gets the SAME DP taxonomy and the SAME verdict thresholds as the rubric
    pipeline. The only thing withheld is the mechanism under test: agentic ROI
    decomposition + per-ROI zoomed crops. If we also withheld the taxonomy we'd
    be beating a strawman and the result would prove nothing.
  - Same authoritative GT, same train96 cases, same FP/FN accounting as
    scripts/eval_train96.py, so the numbers are directly comparable.

Per PAPER1_SCOPE_AND_GONOGO_PLAN.md §3.5: the headline number is NOT aggregate
accuracy. Easy cases dilute the hard ones. The number that matters is the
per-DP-class miss rate, especially preserve-class micro-defects. So the report
breaks miss rate down by which DP class the rubric found the violation in.

Usage:
    cd sampling_and_filter
    # single engine
    python3 -m rubric_learning_v5.scripts.run_naive_judge_baseline \
        --engine gpt-5.6-sol-max --limit 5

    # full train96, both engines
    python3 -m rubric_learning_v5.scripts.run_naive_judge_baseline \
        --engine gpt-5.6-sol-max --case_workers 4
    python3 -m rubric_learning_v5.scripts.run_naive_judge_baseline \
        --engine fable-5 --case_workers 4

    # report only (no new calls)
    python3 -m rubric_learning_v5.scripts.run_naive_judge_baseline --report_only

Output (append-only, one line per case):
    rubric_learning_v5/rounds/round3/naive_judge_<engine>.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent  # sampling_and_filter/
sys.path.insert(0, str(ROOT))

from rubric_learning_v5.tools.llm_client.llm_client import call_mllm_refine
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths
from rubric_learning_v5.orchestrator.aggregator import derive_verdict

V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_10_train96.jsonl"
GT_REGISTRY = V5_ROOT / "gt_registry/gt_authoritative.json"

# Rubric pipeline's own result on the same 92 cases, for the per-DP-class
# breakdown (which DP class did the rubric catch the defect in?).
RUBRIC_RESULT = (V5_ROOT / "snapshots/p6_26_before_del_resize_auth_20260803"
                 / "results/v5_train96_a2base.jsonl")

_write_lock = threading.Lock()


# The same 8 DP categories the rubric pipeline scores on. Handing these to the
# naive judge is intentional: we are testing the ROI-decomposition mechanism,
# not whether the model can guess our taxonomy.
_PROMPT = """You are judging whether an image edit was performed correctly.

INSTRUCTION GIVEN TO THE EDITOR:
{instruction}

You are shown TWO images:
  IMAGE 1 = the SOURCE (before the edit)
  IMAGE 2 = the TARGET (after the edit)

Score the edit on these 8 dimensions. For each, give an integer score 0-10
(10 = no problem at all, 0 = severe failure) and list any violations you see.

  DP1_execution      Was the instructed edit actually carried out, correctly and
                     completely? (Not doing it is a FAILURE.)
  DP3_scope          Did the edit stay within the instructed scope? Were other
                     instances/objects that should be untouched also changed?
  DP4_preserve       Was every region NOT mentioned by the instruction preserved?
                     Any semantic change (colour/texture/shape/position shift, or
                     a new object appearing) in an unmentioned region is a
                     violation. Regeneration noise alone is NOT a violation.
  DP5_body_skin      Were the subject's body, skin tone and identity preserved
                     where the instruction did not authorise changing them?
  DP6_spatial        Are subject size, framing and spatial layout preserved?
  DP7_world_knowledge Is the result physically/anatomically plausible? (finger
                     count, how objects contact and support each other, etc.)
  DP8_stylize        If a style change was requested, was it applied to the right
                     extent and only where authorised? If none was requested, did
                     the style stay unchanged?
  DP9_local_texture  Are local textures and fine detail intact (no smearing,
                     ghosting, melted detail, or leftover remnants)?

Look carefully at fine detail, not just the obvious main change. A subtle,
localised defect in a region the instruction never mentioned is still a
violation and must lower that dimension's score.

Return ONLY this JSON:
{{
  "dp_scores": {{
    "DP1_execution":      {{"score": <0-10>, "violations": ["<short description>", ...]}},
    "DP3_scope":          {{"score": <0-10>, "violations": [...]}},
    "DP4_preserve":       {{"score": <0-10>, "violations": [...]}},
    "DP5_body_skin":      {{"score": <0-10>, "violations": [...]}},
    "DP6_spatial":        {{"score": <0-10>, "violations": [...]}},
    "DP7_world_knowledge":{{"score": <0-10>, "violations": [...]}},
    "DP8_stylize":        {{"score": <0-10>, "violations": [...]}},
    "DP9_local_texture":  {{"score": <0-10>, "violations": [...]}}
  }},
  "has_certain_violation": <true if you are CERTAIN of at least one violation>,
  "summary": "<one sentence>"
}}"""

DP_KEYS = [
    "DP1_execution", "DP3_scope", "DP4_preserve", "DP5_body_skin",
    "DP6_spatial", "DP7_world_knowledge", "DP8_stylize", "DP9_local_texture",
]


def _validate(json_obj=None, **_kwargs):
    obj = json_obj
    if not isinstance(obj, dict):
        return False, None, "not a dict"
    dps = obj.get("dp_scores")
    if not isinstance(dps, dict):
        return False, None, "missing dp_scores"
    for k in DP_KEYS:
        if k not in dps:
            return False, None, f"missing dimension {k}"
        e = dps[k]
        if not isinstance(e, dict) or not isinstance(e.get("score"), int):
            return False, None, f"{k}: score must be an int"
        if not 0 <= e["score"] <= 10:
            return False, None, f"{k}: score out of range"
    return True, obj, ""


def judge_naive(instruction, src_path, tgt_path, engine):
    """One call, full images, DP scores out. Raises on API failure."""
    return call_mllm_refine(
        prompt=_PROMPT.format(instruction=instruction),
        image_paths=[str(src_path), str(tgt_path)],
        engine=engine,
        post_verification_func=_validate,
        response_format={"type": "json_object"},
        max_parse_retries=3,
    )


def to_verdict(parsed):
    """Same aggregation the rubric uses: min DP score + certain flag + count.

    Reusing derive_verdict is deliberate — if the two sides used different
    thresholds, any gap could be an artefact of the threshold, not the mechanism.
    """
    dps = parsed["dp_scores"]
    scores = {k: dps[k]["score"] for k in DP_KEYS}
    min_dp = min(scores, key=lambda k: scores[k])
    min_score = scores[min_dp]
    n_viol = sum(len(dps[k].get("violations") or []) for k in DP_KEYS)
    has_certain = bool(parsed.get("has_certain_violation"))
    verdict, severity = derive_verdict(min_score, has_certain, n_viol)
    return {
        "verdict": verdict, "severity": severity,
        "min_score": min_score, "min_score_dp": min_dp,
        "dp_scores": scores, "num_violations": n_viol,
        "has_certain_violation": has_certain,
    }


# ---------------------------------------------------------------- run

def run_case(case, args, out_path, idx, total):
    uid = case["uid"]
    try:
        src_path, tgt_path = resolve_paths(uid, case["op"],
                                           case.get("source_subset", ""))
    except FileNotFoundError as e:
        print(f"[{idx}/{total}] SKIP {uid}: {e}", flush=True)
        return None

    t0 = time.time()
    try:
        parsed = judge_naive(case["instruction"], src_path, tgt_path, args.engine)
    except Exception as e:
        # Per 信息不完整绝不打分: an API failure is recorded as an error, never
        # silently scored as a pass.
        print(f"[{idx}/{total}] ERROR {uid}: {type(e).__name__}: {e}", flush=True)
        rec = {"uid": uid, "op": case["op"], "engine": args.engine,
               "status": "error", "error": f"{type(e).__name__}: {e}",
               "elapsed_s": round(time.time() - t0, 1)}
        write(out_path, rec)
        return rec
    elapsed = round(time.time() - t0, 1)

    agg = to_verdict(parsed)
    rec = {
        "uid": uid, "op": case["op"], "engine": args.engine, "status": "ok",
        "instruction": case["instruction"],
        "src_path": str(src_path), "tgt_path": str(tgt_path),
        "elapsed_s": elapsed,
        **agg,
        "raw": parsed,
    }
    write(out_path, rec)
    print(f"[{idx}/{total}] {uid} -> {agg['verdict']}/{agg['severity']} "
          f"min={agg['min_score']} driver={agg['min_score_dp']} "
          f"viol={agg['num_violations']} [{elapsed}s]", flush=True)
    return rec


def write(path, rec):
    with _write_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- report

def load_rubric_dp_class():
    """uid -> which DP class the rubric pipeline found violations in.

    Used to break the naive judge's miss rate down by defect class: the whole
    claim is that it misses PRESERVE-class micro-defects specifically, and an
    aggregate number would hide exactly that.
    """
    PRESERVE = {"DP3_scope", "DP4_preserve", "DP5_body_skin"}
    EDIT = {"DP1_execution"}
    out = {}
    if not RUBRIC_RESULT.exists():
        return out
    for line in RUBRIC_RESULT.open():
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        agg = d.get("aggregated") or {}
        dp_scores = agg.get("dp_scores") or {}
        cls = set()
        for dp, e in dp_scores.items():
            if isinstance(e, dict) and (e.get("num_violations") or 0) > 0:
                if dp in PRESERVE:
                    cls.add("preserve")
                elif dp in EDIT:
                    cls.add("edit")
                else:
                    cls.add("plausibility")
        out[d["uid"]] = {
            "classes": cls,
            "rubric_verdict": agg.get("verdict"),
            "rubric_min_dp": agg.get("min_score_dp"),
        }
    return out


def report(out_path, engine):
    if not out_path.exists():
        print(f"no results at {out_path}")
        return
    with GT_REGISTRY.open() as f:
        gt_map = json.load(f)["gt"]

    # Last record wins per uid (re-runs append).
    recs = {}
    for line in out_path.open():
        line = line.strip()
        if line:
            d = json.loads(line)
            recs[d["uid"]] = d

    ok = {u: r for u, r in recs.items() if r.get("status") == "ok"}
    errs = {u: r for u, r in recs.items() if r.get("status") != "ok"}

    # border-pass counts as pass, matching the rubric's own eval convention.
    def is_pass(v):
        return v in ("pass", "border-pass")

    tp = fp = fn = tn = 0
    missed, false_rejected = [], []
    for uid, r in ok.items():
        gt = gt_map.get(uid)
        if gt not in ("pass", "fail"):
            continue
        pred_pass = is_pass(r["verdict"])
        if gt == "fail" and pred_pass:
            fn += 1                      # MISS: bad edit waved through
            missed.append(uid)
        elif gt == "fail" and not pred_pass:
            tp += 1
        elif gt == "pass" and pred_pass:
            tn += 1
        else:
            fp += 1                      # good edit wrongly rejected
            false_rejected.append(uid)

    n = tp + fp + fn + tn
    print("\n" + "=" * 66)
    print(f"NAIVE JUDGE BASELINE — engine={engine}")
    print(f"one call per case, full src+tgt images, no ROI crops")
    print("=" * 66)
    if errs:
        print(f"⚠️  {len(errs)} case(s) errored and are EXCLUDED (not scored):")
        for u, r in list(errs.items())[:5]:
            print(f"     {u}: {str(r.get('error'))[:90]}")
    if not n:
        print("no scorable cases")
        return

    lat = [r["elapsed_s"] for r in ok.values() if r.get("elapsed_s")]
    print(f"\nscored:      {n} cases")
    print(f"accuracy:    {100.0*(tp+tn)/n:.1f}%   ({tp+tn}/{n})")
    print(f"  TP {tp:3d}  (bad caught)      FN {fn:3d}  (bad MISSED)")
    print(f"  TN {tn:3d}  (good passed)     FP {fp:3d}  (good rejected)")
    n_bad = tp + fn
    n_good = tn + fp
    if n_bad:
        print(f"\n★ miss rate:        {100.0*fn/n_bad:.1f}%  ({fn}/{n_bad} bad edits waved through)")
    if n_good:
        print(f"  false reject rate: {100.0*fp/n_good:.1f}%  ({fp}/{n_good})")
    if lat:
        print(f"\nlatency: mean {sum(lat)/len(lat):.1f}s  min {min(lat):.1f}s  max {max(lat):.1f}s")
        print(f"         (rubric pipeline: ~386s per case, 45 LLM calls)")

    # ---- the headline breakdown: miss rate by defect class ----
    rub = load_rubric_dp_class()
    if rub:
        print("\n" + "-" * 66)
        print("MISS RATE BY DEFECT CLASS  (§3.5: aggregate accuracy hides this)")
        print("class = which DP class the rubric pipeline found the defect in")
        print("-" * 66)
        by_cls = defaultdict(lambda: {"bad": 0, "missed": 0})
        for uid, r in ok.items():
            if gt_map.get(uid) != "fail":
                continue
            info = rub.get(uid)
            if not info or not info["classes"]:
                continue
            for c in info["classes"]:
                by_cls[c]["bad"] += 1
                if is_pass(r["verdict"]):
                    by_cls[c]["missed"] += 1
        for c in ("preserve", "edit", "plausibility"):
            d = by_cls.get(c)
            if not d or not d["bad"]:
                continue
            print(f"  {c:14s} {d['missed']:3d}/{d['bad']:3d} missed "
                  f"= {100.0*d['missed']/d['bad']:5.1f}%")
        print("\n  preserve-class miss rate is the number that matters: those are")
        print("  the micro-defects the ROI-crop mechanism exists to catch.")

    # ---- head-to-head vs the rubric on the same cases ----
    if rub:
        both = [u for u in ok if u in rub and gt_map.get(u) in ("pass", "fail")
                and rub[u]["rubric_verdict"]]
        if both:
            n_r = n_v = 0
            for u in both:
                gt = gt_map[u]
                r_ok = is_pass(rub[u]["rubric_verdict"]) == (gt == "pass")
                v_ok = is_pass(ok[u]["verdict"]) == (gt == "pass")
                n_r += r_ok
                n_v += v_ok
            print("\n" + "-" * 66)
            print(f"HEAD-TO-HEAD on the same {len(both)} cases")
            print(f"  rubric pipeline: {100.0*n_r/len(both):5.1f}%  ({n_r}/{len(both)})")
            print(f"  naive judge:     {100.0*n_v/len(both):5.1f}%  ({n_v}/{len(both)})")
            delta = 100.0*(n_r-n_v)/len(both)
            print(f"  delta:           {delta:+.1f} pts")
            if delta > 0:
                print("  -> rubric ahead: the ROI-crop mechanism is buying accuracy")
            elif delta < 0:
                print("  -> NAIVE AHEAD: the rubric's complexity is not paying for itself")
            else:
                print("  -> tie on aggregate; read the per-class breakdown above")
    print("=" * 66)
    if missed:
        print(f"\nmissed uids (first 15): {missed[:15]}")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="gpt-5.6-sol-max")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--uids", nargs="*")
    ap.add_argument("--case_workers", type=int,
                    default=int(os.environ.get("CASE_WORKERS", "3")))
    ap.add_argument("--report_only", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    out_path = (Path(args.out) if args.out else
                V5_ROOT / f"rounds/round3/naive_judge_{args.engine}.jsonl")

    if args.report_only:
        report(out_path, args.engine)
        return 0

    cases = [json.loads(l) for l in BLINDED_INPUT.open() if l.strip()]
    if args.uids:
        cases = [c for c in cases if c["uid"] in set(args.uids)]
    if args.limit:
        cases = cases[: args.limit]

    # Resume: skip uids already scored ok.
    done = set()
    if out_path.exists():
        for line in out_path.open():
            line = line.strip()
            if line:
                d = json.loads(line)
                if d.get("status") == "ok":
                    done.add(d["uid"])
    todo = [c for c in cases if c["uid"] not in done]

    print("=" * 66)
    print(f"engine:       {args.engine}")
    print(f"cases:        {len(todo)} to run ({len(done)} already done)")
    print(f"out:          {out_path}")
    print(f"case_workers: {args.case_workers}")
    print("=" * 66)

    if todo:
        t0 = time.time()
        total = len(todo)
        if args.case_workers <= 1:
            for i, c in enumerate(todo, 1):
                run_case(c, args, out_path, i, total)
        else:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            with ThreadPoolExecutor(max_workers=args.case_workers) as ex:
                futs = [ex.submit(run_case, c, args, out_path, i, total)
                        for i, c in enumerate(todo, 1)]
                for f in as_completed(futs):
                    try:
                        f.result()
                    except Exception as e:
                        print(f"case crashed: {type(e).__name__}: {e}", flush=True)
        print(f"\nwall clock: {(time.time()-t0)/60:.1f} min")

    report(out_path, args.engine)
    return 0


if __name__ == "__main__":
    sys.exit(main())
