"""Closed loop: gpt-image-2 generate → rubric verifier → retry-on-fail.

Joins the two halves that were never connected:
  target_image_generation/src/generate_targets.py  (gen side, gpt-image-2 edit API)
  rubric_learning_v6/orchestrator/judge_uid.py     (verify side, agentic rubric verifier)

Per case, up to --max_attempts rounds:
  generate → verify → if pass, stop; if fail, record diagnosis and regenerate.

Design rules (from PAPER2_DATA_COLLECTION_DIALOGUE_20260805.md):
  - EVERY attempt is kept, pass or fail. Failures are DPO negatives, not waste.
    Nothing is ever overwritten or deleted; each attempt gets its own file
    <uid>_a<N>.png and its own record line.
  - Failure diagnosis is bucketed preserve-class / edit-class / plausibility so
    the "does mask help?" question can be answered from real data instead of guessed.
  - Fixed budget of --max_attempts (default 3). A pass at any attempt accepts the
    case and stops. Cases still failing after the budget go to a failed pool
    (gen_verify_failed_pool.jsonl) for a later dedicated pass, not discarded.
  - Two manifests record outcomes so the images are usable later:
    gen_verify_passed.jsonl (which file is the accepted one) and the failed pool.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.run_gen_verify_loop \
        --uids pico_b87b1de12d5a5459 --max_attempts 3

    # or a batch from train96 GT=fail cases:
    python3 -m rubric_learning_v6.scripts.run_gen_verify_loop \
        --from_train96_fail 30 --max_attempts 3

Output (append-only, never overwritten):
    rubric_learning_v6/rounds/round3/gen_verify_loop.jsonl   one line per ATTEMPT
    <output_dir>/<uid>_a<N>.png                              one image per attempt
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent  # sampling_and_filter/
sys.path.insert(0, str(ROOT))
REPO = ROOT.parent
sys.path.insert(0, str(REPO / "target_image_generation" / "src"))

from rubric_learning_v6.orchestrator.judge_uid import judge_uid
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import (
    PICO_SRC_ROOT, GIE_SRC_ROOT, resolve_paths,
)
from rubric_learning_v6.scripts.prompt_rewriter import (
    rewrite_instruction, diag_to_plain, preflight_enhance,
)

# Gen side. config.py holds BASE_URL / MODEL / API_KEY (gitignored, has live key).
import config as _gencfg          # target_image_generation/src/config.py
from generate_targets import generate_one

V5_ROOT = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED_INPUT = ARCHIVE / "rounds/round2/blinded_input_v4_10_train96.jsonl"
GT_REGISTRY = V5_ROOT / "gt_registry/gt_authoritative.json"

OUTPUT = V5_ROOT / "rounds/round3/gen_verify_loop.jsonl"
# Two outcome manifests: which files are usable, which cases go to a later pass.
PASSED_MANIFEST = V5_ROOT / "rounds/round3/gen_verify_passed.jsonl"
FAILED_MANIFEST = V5_ROOT / "rounds/round3/gen_verify_failed_pool.jsonl"
DEFAULT_IMG_DIR = REPO / "target_image_generation/outputs/gen_verify_loop"

_write_lock = threading.Lock()
_manifest_lock = threading.Lock()


# ---------------------------------------------------------------- diagnosis

# Failure buckets. The point of this split is to answer "does a mask help?":
# mask-based local repair kills preserve-class failures by construction, but
# does little for edit-class ones.
PRESERVE_CLASS = {"DP3_scope", "DP4_preserve", "DP5_body_skin"}
EDIT_CLASS = {"DP1_execution"}
PLAUSIBILITY_CLASS = {"DP7_world_knowledge", "DP8_stylize", "DP9_local_texture"}


def diagnose(result):
    """Bucket a verifier result's violations. Returns dict with per-bucket counts
    and the violating ROI bboxes (those bboxes are the mask candidates)."""
    agg = result.get("aggregated") or {}
    dp_scores = agg.get("dp_scores") or {}

    buckets = {"preserve": 0, "edit": 0, "plausibility": 0, "other": 0}
    per_dp = {}
    for dp, entry in dp_scores.items():
        if not isinstance(entry, dict):
            continue
        n = entry.get("num_violations", 0) or 0
        if n <= 0:
            continue
        per_dp[dp] = {"num_violations": n, "score": entry.get("score")}
        if dp in PRESERVE_CLASS:
            buckets["preserve"] += n
        elif dp in EDIT_CLASS:
            buckets["edit"] += n
        elif dp in PLAUSIBILITY_CLASS:
            buckets["plausibility"] += n
        else:
            buckets["other"] += n

    # Violating ROI bboxes = the mask candidates for local repair.
    mask_candidates = []
    for roi in result.get("per_roi_verdicts") or []:
        v = roi.get("verdict")
        vd = v.get("verdict") if isinstance(v, dict) else v
        if vd != "violation":
            continue
        mask_candidates.append({
            "dp_category": roi.get("dp_category"),
            "label": roi.get("label"),
            "bbox": roi.get("bbox"),
            "certainty": v.get("certainty") if isinstance(v, dict) else None,
        })

    return {
        "buckets": buckets,
        "per_dp": per_dp,
        "total_violations": sum(buckets.values()),
        "mask_candidates": mask_candidates,
    }


# ---------------------------------------------------------------- loop

def run_case(case, img_dir, args, idx, total):
    uid = case["uid"]
    op = case["op"]
    original_instruction = case["instruction"]   # immutable: the edit intent to keep
    instruction = original_instruction           # mutable: rewritten each failed round
    source_subset = case.get("source_subset", "")
    task_context = case.get("task_context", "precision_edit")

    try:
        src_path, _orig_tgt = resolve_paths(uid, op, source_subset)
    except FileNotFoundError as e:
        print(f"[{idx}/{total}] SKIP {uid}: {e}", flush=True)
        return None

    # --- Pre-flight: sharpen the instruction from the ORIGINAL image before the
    # first generation. Prevents preserve-class failures (the 73% majority) at the
    # source instead of repairing them after an expensive verify. On failure, fall
    # back to the original instruction rather than blocking the case.
    preflight_rec = None
    if args.preflight and not args.verify_existing:
        try:
            pf = preflight_enhance(original_instruction, str(src_path),
                                   engine=args.rewrite_engine or None)
            instruction = pf["instruction"]
            preflight_rec = {"reasoning": pf.get("reasoning"),
                             "enhanced_instruction": instruction}
            print(f"[{idx}/{total}] {uid} preflight -> {pf.get('reasoning','')[:120]}",
                  flush=True)
            write_record({
                "uid": uid, "op": op, "attempt": 0, "stage": "preflight",
                "status": "ok", "reasoning": pf.get("reasoning"),
                "enhanced_instruction": instruction,
                "original_instruction": original_instruction,
            })
        except Exception as e:
            print(f"[{idx}/{total}] {uid} preflight FAILED, using original: "
                  f"{type(e).__name__}: {e}", flush=True)
            write_record({
                "uid": uid, "op": op, "attempt": 0, "stage": "preflight",
                "status": "error", "error": f"{type(e).__name__}: {e}",
                "original_instruction": original_instruction,
            })

    attempts = []
    rewrite_history = []   # accumulated {instruction, plain_notes} for ALL failed rounds
    budget = args.max_attempts
    attempt_no = 0

    while attempt_no < budget:
        attempt_no += 1
        tag = f"{uid}_a{attempt_no}"

        # --- generate (or reuse an existing image) ---
        # --verify_existing re-verifies the image already on disk instead of
        # generating a new one. Useful to re-score past generations, and the only
        # way to exercise the verify half when the image API is down.
        if args.verify_existing:
            tgt_path = Path(_orig_tgt)
            if not tgt_path.exists():
                print(f"[{idx}/{total}] SKIP {uid}: existing tgt not found: {tgt_path}",
                      flush=True)
                return None
            gen_elapsed = 0.0
            print(f"[{idx}/{total}] {uid}: verify_existing -> {tgt_path.name}",
                  flush=True)
        else:
            print(f"[{idx}/{total}] {uid} attempt {attempt_no}/{budget}: generating...",
                  flush=True)
            # generate_one writes <uid>.png; we want per-attempt files so no attempt
            # is ever overwritten. Give it a private dir, then move to <uid>_a<N>.png.
            t_gen = time.time()
            stage = img_dir / f".stage_{tag}"
            stage.mkdir(parents=True, exist_ok=True)
            gen = generate_one(
                {"uid": uid, "src_path": str(src_path), "instruction": instruction},
                stage, args.base_url, args.api_key, args.model,
                args.size, args.timeout, args.gen_retries,
            )
            gen_elapsed = round(time.time() - t_gen, 1)

            if gen.get("status") != "ok":
                print(f"[{idx}/{total}] {uid} attempt {attempt_no}: GEN FAILED "
                      f"{gen.get('status')}: {gen.get('error','')[:200]}", flush=True)
                rec = {
                    "uid": uid, "op": op, "attempt": attempt_no,
                    "stage": "generate", "status": gen.get("status"),
                    "error": gen.get("error"), "instruction": instruction,
                    "src_path": str(src_path), "gen_elapsed_s": gen_elapsed,
                }
                write_record(rec)
                attempts.append(rec)
                break   # gen-side failure: not the verifier's verdict, don't burn budget

            tgt_path = img_dir / f"{tag}.png"
            os.replace(gen["path"], tgt_path)
            try:
                stage.rmdir()
            except OSError:
                pass

        # --- verify ---
        print(f"[{idx}/{total}] {uid} attempt {attempt_no}: verifying "
              f"(gen {gen_elapsed}s)...", flush=True)
        t_ver = time.time()
        try:
            result = judge_uid(
                uid=uid, op=op, instruction=instruction,
                src_path=str(src_path), tgt_path=str(tgt_path),
                task_context=task_context,
                judge_engine=args.judge_engine or None,
                detector_engine=args.detector_engine or None,
                verbose=False,
            )
        except Exception as e:
            print(f"[{idx}/{total}] {uid} attempt {attempt_no}: VERIFY CRASHED "
                  f"{type(e).__name__}: {e}", flush=True)
            rec = {
                "uid": uid, "op": op, "attempt": attempt_no,
                "stage": "verify", "status": "verifier_crash",
                "error": f"{type(e).__name__}: {e}",
                "instruction": instruction,
                "src_path": str(src_path), "tgt_path": str(tgt_path),
                "gen_elapsed_s": gen_elapsed,
            }
            write_record(rec)
            attempts.append(rec)
            break
        ver_elapsed = round(time.time() - t_ver, 1)

        # An errored verifier result must not be scored (信息不完整绝不打分).
        if result.get("error"):
            print(f"[{idx}/{total}] {uid} attempt {attempt_no}: VERIFY ERROR "
                  f"{result['error'][:200]}", flush=True)
            rec = {
                "uid": uid, "op": op, "attempt": attempt_no,
                "stage": "verify", "status": "verifier_error",
                "error": result["error"], "instruction": instruction,
                "src_path": str(src_path), "tgt_path": str(tgt_path),
                "gen_elapsed_s": gen_elapsed, "verify_elapsed_s": ver_elapsed,
                "verifier_result": result,
            }
            write_record(rec)
            attempts.append(rec)
            break

        agg = result.get("aggregated") or {}
        verdict = agg.get("verdict")
        diag = diagnose(result)

        rec = {
            "uid": uid, "op": op, "attempt": attempt_no,
            "stage": "verify", "status": "ok",
            "verdict": verdict,
            "severity": agg.get("severity"),
            "min_score": agg.get("min_score"),
            "min_score_dp": agg.get("min_score_dp"),
            "diagnosis": diag,
            "instruction": instruction,               # instruction used THIS round
            "original_instruction": original_instruction,
            "is_rewritten": instruction != original_instruction,
            "src_path": str(src_path), "tgt_path": str(tgt_path),
            "task_context": task_context,
            "gen_elapsed_s": gen_elapsed, "verify_elapsed_s": ver_elapsed,
            "verifier_result": result,   # full record: process supervision signal
        }
        write_record(rec)
        attempts.append(rec)

        b = diag["buckets"]
        print(f"[{idx}/{total}] {uid} attempt {attempt_no}: {verdict} "
              f"min={agg.get('min_score')} driver={agg.get('min_score_dp')} "
              f"viol={diag['total_violations']} "
              f"(preserve={b['preserve']} edit={b['edit']} plaus={b['plausibility']}) "
              f"[gen {gen_elapsed}s verify {ver_elapsed}s]", flush=True)

        if verdict == "pass":
            break              # a pass at any attempt stops the case (accept it)

        if args.verify_existing:
            break   # nothing to regenerate; one verify pass only

        # Fixed budget of --max_attempts (default 3). No adaptive degradation:
        # since every retry is diagnosis-driven (not a blind re-roll), a case with
        # many violations is not hopeless — it has the most to fix. Cases that
        # still fail after the full budget go to the failed pool for a later pass.
        if attempt_no >= budget:
            break

        # Rewrite the instruction from the failure before the next generation.
        # Blind retry reproduces the same error; the diagnosis steers around it.
        # History accumulates every failed round (unbounded, per user decision).
        if not args.no_rewrite:
            rewrite_history.append({
                "instruction": instruction,
                "plain_notes": diag_to_plain(diag),
            })
            try:
                rw = rewrite_instruction(
                    original_instruction=original_instruction,
                    src_path=str(src_path),
                    last_gen_path=str(tgt_path),   # this round's failed generation
                    history=rewrite_history,
                    engine=args.rewrite_engine or None,
                )
            except Exception as e:
                # Rewriter API exhausted retries: don't score on partial info,
                # record and stop this case (信息不完整绝不打分).
                print(f"[{idx}/{total}] {uid} attempt {attempt_no}: REWRITE FAILED "
                      f"{type(e).__name__}: {e}", flush=True)
                rec = {
                    "uid": uid, "op": op, "attempt": attempt_no,
                    "stage": "rewrite", "status": "rewrite_error",
                    "error": f"{type(e).__name__}: {e}",
                    "instruction": instruction,
                    "original_instruction": original_instruction,
                }
                write_record(rec)
                attempts.append(rec)
                break
            instruction = rw["instruction"]
            print(f"[{idx}/{total}] {uid} attempt {attempt_no}: rewrote instruction "
                  f"-> {rw.get('reasoning','')[:120]}", flush=True)
            write_record({
                "uid": uid, "op": op, "attempt": attempt_no,
                "stage": "rewrite", "status": "ok",
                "reasoning": rw.get("reasoning"),
                "new_instruction": instruction,
                "prev_instruction": rewrite_history[-1]["instruction"],
                "original_instruction": original_instruction,
            })

    # ---- finalize: record which file is the accepted/failed output ----
    # Every generated image is kept on disk already (<uid>_a<N>.png, never
    # overwritten). These two manifests make the outcome usable later: exactly
    # which file is the good one, or the full failed history to re-attempt.
    verify_recs = [a for a in attempts
                   if a.get("stage") == "verify" and a.get("status") == "ok"]
    passing = next((a for a in verify_recs if a.get("verdict") == "pass"), None)

    if passing is not None:
        write_manifest(PASSED_MANIFEST, {
            "uid": uid, "op": op,
            "passed_at_attempt": passing["attempt"],
            "n_attempts": len(verify_recs),
            "accepted_image": passing["tgt_path"],       # <-- the good file
            "accepted_instruction": passing["instruction"],
            "original_instruction": original_instruction,
            "was_rewritten": passing.get("is_rewritten", False),
            "src_path": passing["src_path"],
        })
    else:
        write_manifest(FAILED_MANIFEST, {
            "uid": uid, "op": op,
            "n_attempts": len(verify_recs),
            "src_path": str(src_path),
            "original_instruction": original_instruction,
            "reason": "no pass within budget"
                      if verify_recs else "no successful verify (gen/verify/rewrite error)",
            # full trail so a later pass can pick up where this left off
            "attempts": [{
                "attempt": a["attempt"],
                "image": a.get("tgt_path"),
                "instruction": a.get("instruction"),
                "verdict": a.get("verdict"),
                "min_score": a.get("min_score"),
                "diagnosis_buckets": (a.get("diagnosis") or {}).get("buckets"),
            } for a in verify_recs],
        })

    passed = passing is not None
    print(f"[{idx}/{total}] {uid} FINISHED: {'PASS' if passed else 'FAILED->pool'} "
          f"after {len(verify_recs)} attempt(s)", flush=True)
    return {"uid": uid, "attempts": len(verify_recs), "passed": passed,
            "records": attempts}


def write_record(rec):
    with _write_lock:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        with OUTPUT.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def write_manifest(path, rec):
    with _manifest_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- main

def load_cases(args):
    cases = [json.loads(l) for l in BLINDED_INPUT.open() if l.strip()]
    by_uid = {c["uid"]: c for c in cases}

    if args.uids:
        out = []
        for u in args.uids:
            if u not in by_uid:
                print(f"WARNING: {u} not in train96 input, skipping")
                continue
            out.append(by_uid[u])
        return out

    if args.from_train96_fail:
        with GT_REGISTRY.open() as f:
            gt = json.load(f)["gt"]
        fails = [c for c in cases if gt.get(c["uid"]) == "fail"]
        return fails[: args.from_train96_fail]

    return cases[: args.limit] if args.limit else cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uids", nargs="*", help="specific uids to run")
    ap.add_argument("--from_train96_fail", type=int, default=0,
                    help="take first N train96 GT=fail cases")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max_attempts", type=int, default=3,
                    help="max generate+verify rounds per case (adaptive: cut on collapse)")
    ap.add_argument("--verify_existing", action="store_true",
                    help="skip generation; verify the image already on disk "
                         "(re-score past generations, or exercise the verify half "
                         "when the image API is down)")
    ap.add_argument("--output_dir", default="")
    ap.add_argument("--out_tag", default="",
                    help="suffix for output files+dir, so parallel runs (e.g. A/B "
                         "rewrite vs no_rewrite) don't collide. "
                         "Produces gen_verify_loop_<tag>.jsonl etc.")
    ap.add_argument("--case_workers", type=int,
                    default=int(os.environ.get("CASE_WORKERS", "2")))
    # gen side
    ap.add_argument("--base_url", default=getattr(_gencfg, "BASE_URL", None))
    ap.add_argument("--api_key",
                    default=os.environ.get("OPENAI_API_KEY")
                    or getattr(_gencfg, "API_KEY", None))
    ap.add_argument("--model", default=getattr(_gencfg, "MODEL", "gpt-image-2"))
    ap.add_argument("--size", default="auto")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--gen_retries", type=int, default=3)
    # verify side
    ap.add_argument("--judge_engine", default=os.environ.get("JUDGE_ENGINE", ""))
    ap.add_argument("--detector_engine", default=os.environ.get("DETECTOR_ENGINE", ""))
    # rewrite side
    ap.add_argument("--preflight", action="store_true",
                    help="before the FIRST generation, sharpen the instruction from "
                         "the original image (name preserve boundaries up front). "
                         "Prevents preserve-class failures instead of repairing them.")
    ap.add_argument("--no_rewrite", action="store_true",
                    help="disable diagnosis-driven instruction rewrite AFTER a "
                         "failure; retry the same prompt (blind retry).")
    ap.add_argument("--rewrite_engine",
                    default=os.environ.get("REWRITE_ENGINE", "gpt-5.4"),
                    help="engine for the instruction rewriter (default gpt-5.4)")
    args = ap.parse_args()

    if not args.api_key and not args.verify_existing:
        print("ERROR: no API key (pass --api_key, set OPENAI_API_KEY, or "
              "populate target_image_generation/src/config.py)")
        return 2

    # Rebind output paths for this run so parallel A/B arms don't collide.
    global OUTPUT, PASSED_MANIFEST, FAILED_MANIFEST
    tag = ("_" + args.out_tag) if args.out_tag else ""
    OUTPUT = V5_ROOT / f"rounds/round3/gen_verify_loop{tag}.jsonl"
    PASSED_MANIFEST = V5_ROOT / f"rounds/round3/gen_verify_passed{tag}.jsonl"
    FAILED_MANIFEST = V5_ROOT / f"rounds/round3/gen_verify_failed_pool{tag}.jsonl"

    cases = load_cases(args)
    if not cases:
        print("no cases selected")
        return 1

    img_dir = Path(args.output_dir) if args.output_dir else \
        (DEFAULT_IMG_DIR.parent / f"gen_verify_loop{tag}")
    img_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 64)
    print(f"cases:        {len(cases)}")
    print(f"max_attempts: {args.max_attempts} (fixed; pass stops early)")
    print(f"img dir:      {img_dir}")
    print(f"records:      {OUTPUT}  (append-only)")
    print(f"gen:          {args.model} @ {args.base_url}")
    print(f"verify:       judge={args.judge_engine or 'config'} "
          f"detector={args.detector_engine or 'config'}")
    print(f"preflight:    {'ON ('+args.rewrite_engine+')' if args.preflight else 'OFF'}")
    print(f"rewrite:      {'OFF (blind retry)' if args.no_rewrite else args.rewrite_engine}")
    print(f"case_workers: {args.case_workers}")
    print("=" * 64)

    t0 = time.time()
    results = []
    total = len(cases)
    if args.case_workers <= 1:
        for i, c in enumerate(cases, 1):
            r = run_case(c, img_dir, args, i, total)
            if r:
                results.append(r)
    else:
        with ThreadPoolExecutor(max_workers=args.case_workers) as ex:
            futs = {ex.submit(run_case, c, img_dir, args, i, total): c
                    for i, c in enumerate(cases, 1)}
            for fu in as_completed(futs):
                try:
                    r = fu.result()
                    if r:
                        results.append(r)
                except Exception as e:
                    print(f"case crashed: {type(e).__name__}: {e}", flush=True)

    # ---- summary ----
    n_pass = sum(1 for r in results if r["passed"])
    n_attempts = sum(r["attempts"] for r in results)
    print("\n" + "=" * 64)
    print(f"cases run:        {len(results)}")
    print(f"eventually pass:  {n_pass}/{len(results)}"
          f" ({100.0*n_pass/max(1,len(results)):.1f}%)")
    print(f"total attempts:   {n_attempts}"
          f"  (avg {n_attempts/max(1,len(results)):.2f} per case)")
    print(f"verifier calls:   {n_attempts}   <- the expensive resource")
    print(f"wall clock:       {(time.time()-t0)/60:.1f} min")

    # Aggregate failure buckets — this is the number that decides mask vs no-mask.
    tot = {"preserve": 0, "edit": 0, "plausibility": 0, "other": 0}
    n_failed_attempts = 0
    for r in results:
        for rec in r["records"]:
            if rec.get("status") != "ok" or rec.get("verdict") == "pass":
                continue
            n_failed_attempts += 1
            for k, v in rec["diagnosis"]["buckets"].items():
                tot[k] += v
    grand = sum(tot.values())
    print(f"\nfailed attempts:  {n_failed_attempts}")
    if grand:
        print("violation buckets (decides whether mask-based repair helps):")
        for k in ("preserve", "edit", "plausibility", "other"):
            print(f"  {k:14s} {tot[k]:4d}  ({100.0*tot[k]/grand:.1f}%)")
        top = max(tot, key=lambda k: tot[k])
        if top == "preserve":
            print("  -> preserve-class dominant: mask/bbox local repair is a strong play "
                  "(only-inside-mask changes kill this class by construction)")
        elif top == "edit":
            print("  -> edit-class dominant: mask helps little; the edit itself is wrong")
        elif top == "plausibility":
            print("  -> plausibility-class dominant: neither mask nor retry targets this; "
                  "the model renders implausible content, needs prompt/model work")
        else:
            print(f"  -> '{top}' dominant: uncategorised DPs, extend the bucket map")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
