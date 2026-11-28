#!/usr/bin/env python3
"""Paired spot audit for the 06/04 forward reviewer and 07/03 QA scorer."""
import importlib
import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
PROJECT = ROOT.parents[3]
RUBRIC_ROOT = PROJECT / "src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10"
sys.path.insert(0, str(ROOT))
stage06 = importlib.import_module("src.04_judge_and_fix_forward")
import src
src.__path__.append(str(RUBRIC_ROOT / "src"))
answers_module = importlib.import_module("src.orchestrator.atomic_answers_generator")
logger_module = importlib.import_module("src.utils.llm_clients.interaction_logger")
FullAtomicAnswersGenerator = answers_module.FullAtomicAnswersGenerator
InteractionLogger = logger_module.InteractionLogger

AUDIT06 = ROOT / "outputs/manual/sonnet_minimax_reaudit_20261109/audit_canonical.jsonl"
INPUT07 = ROOT / "../07_generate_tgt_image/outputs/archive/20261029T133409Z/02_judge_and_select_best"
OUTPUT = BASE / "results.jsonl"
MANIFEST = BASE / "sample_manifest.json"
MODELS06 = ["claude-opus-5", "claude-sonnet-5-5", "gemini-4-argon"]
MODELS07 = ["MiniMax-M3", "claude-opus-5", "gemini-3.8-flash", "gemini-4-argon"]


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def read_existing():
    if not OUTPUT.exists():
        return {}
    return {(row["task"], row["case_id"], row["model"]): row
            for row in read_jsonl(OUTPUT) if row.get("status") == "ok"}


def choose_samples():
    rng = random.Random(20261109)
    rows06 = [row for row in read_jsonl(AUDIT06) if row.get("status") == "ok"]
    samples06 = []
    for verdict in ("pass", "fail"):
        cohort = [row for row in rows06 if row["judge"]["verdict"] == verdict
                  and Path(row["image_path"]).is_file()]
        samples06.extend(rng.sample(cohort, min(12, len(cohort))))

    candidates07 = []
    for path in sorted(INPUT07.glob("**/hc_labeled.jsonl")):
        for record in read_jsonl(path):
            info = record.get("select_edited_image_info") or {}
            questions = info.get("question_infos") or []
            if not questions:
                continue
            instruction = ((record.get("forward_info") or {}).get("summary") or {}).get("instruction")
            for index, result in enumerate(info.get("results") or []):
                answers = result.get("results") or []
                image_paths = result.get("image_paths") or {}
                if not instruction or not answers or not any(
                    isinstance(answer.get("quality_score"), (int, float))
                    and answer["quality_score"] == 10 for answer in answers
                ):
                    continue
                if not all(Path(value).is_file() for value in image_paths.values()
                           if isinstance(value, str)):
                    continue
                high = [answer for answer in answers if answer.get("quality_score") == 10]
                other = [answer for answer in answers if answer.get("quality_score") != 10]
                if not other:
                    continue
                qmap = {q["question_index"]: q for q in questions}
                selected_answers = high[:2] + other[:2]
                selected_questions = [qmap[a["question_index"]] for a in selected_answers
                                      if a.get("question_index") in qmap]
                if len(selected_questions) < 2:
                    continue
                candidates07.append({
                    "uid": record["uid"], "case_id": f"{record['uid']}:{index}",
                    "instruction": instruction, "image_paths": image_paths,
                    "question_infos": selected_questions,
                    "historical_model": (info.get("evaluation_config") or {}).get("judge_engine"),
                    "historical_reviewer": (info.get("evaluation_config") or {}).get("answer_review_engine"),
                    "historical_scores": [a["quality_score"] for a in selected_answers],
                    "baseline_answers": selected_answers,
                    "historical_review_passed": result.get("answer_review", {}).get("passed"),
                    "historical_review_reason": result.get("answer_review", {}).get("reason"),
                    "selected_question_indices": [a["question_index"] for a in selected_answers],
                    "candidate_index": index,
                    "source_file": str(path),
                    "ten_count": len(high), "question_count": len(answers),
                })

    samples07 = []
    for review_status in (False, True):
        pool = [row for row in candidates07
                if row["historical_review_passed"] is review_status]
        pool.sort(key=lambda row: (-row["ten_count"] / max(row["question_count"], 1),
                                  row["uid"], row["candidate_index"]))
        used = set()
        selected = []
        for row in pool:
            if row["uid"] not in used:
                selected.append(row)
                used.add(row["uid"])
            if len(selected) == 2:
                break
        samples07.extend(selected)

    return samples06, samples07


def run06(row, model):
    result = {
        "task": "06_04_forward_review", "case_id": row["uid"],
        "uid": row["uid"], "model": model,
        "minimax_verdict": row["judge"]["verdict"],
        "instruction": row["final_instruction"],
        "image_path": row["image_path"], "categories": row["categories"],
    }
    try:
        judged = stage06.judge_single_model(
            [row["final_instruction"]], row["categories"], Path(row["image_path"]), model)
        result.update(status="ok", verdict=judged["verdict"], judge=judged)
    except Exception as exc:
        result.update(status="error", error_type=type(exc).__name__, error=str(exc)[:1000])
    return result


def run07(row, model):
    scorer = FullAtomicAnswersGenerator(
        generator_engine=model, reviewer_engine=model,
        max_revision_count=0, interaction_logger=InteractionLogger())
    result = {
        "task": "07_03_qa_score_and_review", "case_id": row["case_id"],
        "uid": row["uid"], "candidate_index": row["candidate_index"],
        "model": model, "historical_model": row["historical_model"],
        "historical_reviewer": row["historical_reviewer"],
        "historical_scores": row["historical_scores"],
        "historical_review_passed": row["historical_review_passed"],
        "selected_question_indices": row["selected_question_indices"],
        "image_paths": row["image_paths"],
    }
    try:
        answers, passed, reason = scorer.generate_answers(
            row["instruction"], row["image_paths"], row["question_infos"])
        result.update(status="ok", reviewer_passed=passed, reviewer_reason=reason,
                      scores=[a["quality_score"] for a in answers], answers=answers)
    except Exception as exc:
        result.update(status="error", error_type=type(exc).__name__, error=str(exc)[:1000])
    return result


def run07_baseline_review(row, model):
    reviewer = FullAtomicAnswersGenerator(
        generator_engine=row["historical_model"] or "gpt-6-luna",
        reviewer_engine=model, max_revision_count=0,
        interaction_logger=InteractionLogger())
    result = {
        "task": "07_03_blind_review_baseline", "case_id": row["case_id"],
        "uid": row["uid"], "candidate_index": row["candidate_index"],
        "model": model, "baseline_model": row["historical_model"],
        "selected_question_indices": row["selected_question_indices"],
        "baseline_scores": row["historical_scores"],
        "image_paths": row["image_paths"],
    }
    try:
        questions = {q["question_index"]: q for q in row["question_infos"]}
        pending = {a["question_index"]: a for a in row["baseline_answers"]}
        ordered_paths = reviewer._validate_image_paths(row["image_paths"])
        reviews = reviewer._review_answers(
            row["instruction"], ordered_paths, questions, pending, {}, [])
        result.update(status="ok", reviews=reviews,
                      pass_count=sum(r["status"] == "pass" for r in reviews),
                      fail_count=sum(r["status"] == "fail" for r in reviews))
    except Exception as exc:
        result.update(status="error", error_type=type(exc).__name__, error=str(exc)[:1000])
    return result


def main():
    samples06, samples07 = choose_samples()
    manifest = {
        "method": "06/04: deterministic 12 pass + 12 fail MiniMax audit sample; Opus, Sonnet, and Gemini-4 rejudge same items. "
                  "07/03: four high-score candidate cases, two prior QA-review pass and two fail; each model scores "
                  "the same two 10-point and two non-10 questions and performs one review pass, no revisions.",
        "samples_06_04": [{k: row[k] for k in ("uid", "judge", "final_instruction", "image_path", "categories")}
                          for row in samples06],
        "samples_07_03": samples07,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    existing = read_existing()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("a", encoding="utf-8") as out:
        for row in samples06:
            for model in MODELS06:
                key = ("06_04_forward_review", row["uid"], model)
                if key in existing:
                    continue
                result = run06(row, model)
                out.write(json.dumps(result, ensure_ascii=False) + "\n")
                out.flush()
                print(result["task"], result["uid"], model, result["status"],
                      result.get("verdict", result.get("error_type")), flush=True)
    jobs = [(row, model) for row in samples07 for model in MODELS07
            if ("07_03_qa_score_and_review", row["case_id"], model) not in existing]
    write_lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(run07, row, model): (row, model) for row, model in jobs}
        for future in as_completed(futures):
            row, model = futures[future]
            result = future.result()
            with write_lock, OUTPUT.open("a", encoding="utf-8") as out:
                out.write(json.dumps(result, ensure_ascii=False) + "\n")
                out.flush()
            print(result["task"], result["case_id"], model, result["status"],
                  result.get("reviewer_passed", result.get("error_type")), flush=True)
    existing = read_existing()
    review_jobs = [(row, model) for row in samples07 for model in MODELS07
                   if ("07_03_blind_review_baseline", row["case_id"], model) not in existing]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(run07_baseline_review, row, model): (row, model)
                   for row, model in review_jobs}
        for future in as_completed(futures):
            row, model = futures[future]
            result = future.result()
            with write_lock, OUTPUT.open("a", encoding="utf-8") as out:
                out.write(json.dumps(result, ensure_ascii=False) + "\n")
                out.flush()
            print(result["task"], result["case_id"], model, result["status"],
                  result.get("pass_count", result.get("error_type")), flush=True)


if __name__ == "__main__":
    main()
