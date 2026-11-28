#!/usr/bin/env python3
"""Rerun 07 stages 01-04 for the seven Pico instruction mismatches."""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
PROJECT = HERE.parents[3]
MODULE_07 = HERE.parent / "07_generate_tgt_image"
INPUT_06 = HERE / "outputs/04_judge_and_fix_forward"
INPUT_07 = MODULE_07 / "outputs/01_generate_questions"
MISMATCHES = HERE / "manual/compare_0604_vs_0701_instructions/instruction_mismatches.jsonl"
IMAGE_DIR = PROJECT / "data/source_image_download/pico_download/outputs/source_images"
SUBSETS = ("multi-turn", "preference", "sft")
RELATIVE_FILES = {
    subset: Path("pico-banana-400k") / "pico" / subset / "hc_labeled.jsonl"
    for subset in SUBSETS
}


def read_jsonl(path):
    rows = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f"{path}:{line_number}: expected JSON object")
                rows.append(row)
    return rows


def instruction(row):
    return row.get("forward_info", {}).get("summary", {}).get("instruction")


def load_targets():
    mismatches = [json.loads(line) for line in MISMATCHES.read_text(encoding="utf-8").splitlines() if line.strip()]
    pico = [row for row in mismatches if row.get("relative_file", "").startswith("pico-banana-400k/pico/")]
    if len(pico) != 7 or len({row.get("uid") for row in pico}) != 7:
        raise RuntimeError(f"Expected exactly 7 unique Pico mismatches; found {len(pico)} rows")

    targets = {subset: set() for subset in SUBSETS}
    for row in pico:
        relative = Path(row["relative_file"])
        if relative not in RELATIVE_FILES.values():
            raise RuntimeError(f"Unexpected Pico mismatch file: {relative}")
        subset = relative.parts[2]
        if row.get("stage_04_instruction") == row.get("stage_07_instruction"):
            raise RuntimeError(f"Mismatch manifest no longer differs for {row['uid']}")
        targets[subset].add(row["uid"])

    for subset, relative in RELATIVE_FILES.items():
        rows_06 = read_jsonl(INPUT_06 / relative)
        rows_07_list = [row for row in read_jsonl(INPUT_07 / relative) if row.get("uid")]
        rows_07 = {row["uid"]: row for row in rows_07_list}
        rows_06_by_uid = {row.get("uid"): row for row in rows_06 if row.get("uid")}
        if len(rows_06_by_uid) != len([row for row in rows_06 if row.get("uid")]):
            raise RuntimeError(f"Duplicate UID in 06 input: {relative}")
        if len(rows_07) != len(rows_07_list):
            raise RuntimeError(f"Duplicate UID in 07 input: {relative}")
        for uid in targets[subset]:
            if uid not in rows_06_by_uid or uid not in rows_07:
                raise RuntimeError(f"UID missing from one source file: {uid}")
            if not instruction(rows_06_by_uid[uid]):
                raise RuntimeError(f"06/04 instruction missing for {uid}")
            if instruction(rows_06_by_uid[uid]) == instruction(rows_07[uid]):
                raise RuntimeError(f"Instructions now match for {uid}; refusing stale rerun")
    return targets


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def run_stage(stage, args, env):
    command = [sys.executable, "-m", f"src.{stage}", *map(str, args)]
    print("\n$ " + " ".join(command), flush=True)
    subprocess.run(command, cwd=MODULE_07, env=env, check=True)


def read_stage_results(path, expected_uids):
    rows = read_jsonl(path)
    by_uid = {row.get("uid"): row for row in rows if row.get("uid")}
    if len(by_uid) != len([row for row in rows if row.get("uid")]):
        raise RuntimeError(f"Duplicate UID in stage output: {path}")
    if by_uid.keys() != expected_uids:
        raise RuntimeError(f"Unexpected UID set in stage output: {path}")
    return by_uid


def validate_stage(stage, path, expected_uids, args):
    rows = read_stage_results(path, expected_uids)
    for uid, row in rows.items():
        if stage == "01_generate_questions":
            info = row.get("question_generation_info") or {}
            if info.get("status") != "ready" or not info.get("question_infos"):
                raise RuntimeError(f"01 did not produce approved questions for {uid}: {info.get('error')}")
        elif stage == "02_collect_and_generate_candidates":
            candidates = (row.get("target_image_info") or {}).get("candidates") or []
            if len(candidates) < args.num_gen:
                raise RuntimeError(f"02 produced {len(candidates)}/{args.num_gen} candidates for {uid}")
        elif stage == "03_judge_and_select_best":
            info = row.get("select_edited_image_info") or {}
            candidates = (row.get("target_image_info") or {}).get("candidates") or []
            judged = info.get("judged_candidates") or []
            judged_paths = {item.get("image_path") for item in judged if isinstance(item, dict)}
            if len(judged_paths) < len(candidates):
                raise RuntimeError(f"03 did not judge every candidate for {uid}")
        elif stage == "04_loop_generate_until_pass":
            info = row.get("loop_edited_image_info") or {}
            if info.get("final_status") not in ("accepted", "exhausted"):
                raise RuntimeError(f"04 did not finish normally for {uid}: {info.get('error')}")


def stage_outputs(run_dir, subset):
    dataset_dir = run_dir / f"pico-banana-400k/pico/{subset}"
    return {
        "questions": dataset_dir / "01_generate_questions.jsonl",
        "candidates": dataset_dir / "02_collect_and_generate_candidates.jsonl",
        "selected": dataset_dir / "03_judge_and_select_best.jsonl",
        "looped": dataset_dir / "04_loop_generate_until_pass.jsonl",
        "images": run_dir / "image_pool" / subset / "round0/png",
        "loop_images": run_dir / "image_pool" / subset / "loop/png",
        "auxiliary": run_dir / "auxiliary_pool" / subset / "round0/png",
        "loop_auxiliary": run_dir / "auxiliary_pool" / subset / "loop/png",
    }


def run_subset(subset, rows, run_dir, args, env):
    paths = stage_outputs(run_dir, subset)
    expected_uids = {row["uid"] for row in rows}
    input_file = run_dir / "inputs" / f"pico-banana-400k/pico/{subset}/hc_labeled.jsonl"
    write_jsonl(input_file, rows)
    common_filter = [
        "--min_short_side", args.min_short_side,
        "--min_aesthetic_clip", args.min_aesthetic_clip,
        "--min_aesthetic_portrait", args.min_aesthetic_portrait,
    ]
    image_args = ["--input_image_dir", IMAGE_DIR, "--image_key", "real_image_ref"]

    run_stage("01_generate_questions", [
        "--input_file", input_file, *image_args, *common_filter,
        "--question_engine", args.question_engine,
        "--question_review_engine", args.question_review_engine,
        "--max_question_revisions", args.max_question_revisions,
        "--output_file", paths["questions"], "--workers", args.question_workers,
    ], env)
    validate_stage("01_generate_questions", paths["questions"], expected_uids, args)
    run_stage("02_collect_and_generate_candidates", [
        "--input_file", input_file, *image_args,
        "--output_image_dir", paths["images"],
        "--num_gen", args.num_gen, "--models", args.models,
        *common_filter,
        "--output_file", paths["candidates"], "--workers", args.workers,
        "--concurrent_per_worker", args.concurrent_per_worker,
    ], env)
    validate_stage("02_collect_and_generate_candidates", paths["candidates"], expected_uids, args)
    run_stage("03_judge_and_select_best", [
        "--input_file", paths["candidates"], "--questions_file", paths["questions"],
        *image_args, "--auxiliary_root", paths["auxiliary"],
        *common_filter,
        "--judge_engine", args.answer_engine,
        "--answer_review_engine", args.answer_review_engine,
        "--max_answer_revisions", args.max_answer_revisions,
        "--Q_threshold", args.q_threshold, "--C_threshold", args.c_threshold,
        "--photo_format", args.photo_format, "--jpeg_quality", args.jpeg_quality,
        "--output_file", paths["selected"], "--workers", args.answer_workers,
    ], env)
    validate_stage("03_judge_and_select_best", paths["selected"], expected_uids, args)
    run_stage("04_loop_generate_until_pass", [
        "--input_file", paths["selected"], *image_args,
        "--gen_pool_dir", paths["loop_images"],
        "--auxiliary_root", paths["loop_auxiliary"],
        "--models", args.models, "--max_rounds", args.max_loop_rounds,
        "--num_gen_per_round", args.loop_num_gen,
        "--gen_concurrency", args.loop_gen_concurrency,
        *common_filter,
        "--judge_engine", args.answer_engine,
        "--answer_review_engine", args.answer_review_engine,
        "--max_answer_revisions", args.max_answer_revisions,
        "--Q_threshold", args.q_threshold, "--C_threshold", args.c_threshold,
        "--photo_format", args.photo_format, "--jpeg_quality", args.jpeg_quality,
        "--output_file", paths["looped"], "--workers", args.loop_workers,
    ], env)
    validate_stage("04_loop_generate_until_pass", paths["looped"], expected_uids, args)


def merge_outputs(run_dir, targets, stamp):
    replacements = []
    for subset, uids in targets.items():
        relative = RELATIVE_FILES[subset]
        for stage, key in (("01_generate_questions", "questions"),
                           ("02_collect_and_generate_candidates", "candidates"),
                           ("03_judge_and_select_best", "selected"),
                           ("04_loop_generate_until_pass", "looped")):
            source = stage_outputs(run_dir, subset)[key]
            produced = {row.get("uid"): row for row in read_jsonl(source) if row.get("uid")}
            if produced.keys() != uids:
                raise RuntimeError(f"{source}: expected {len(uids)} target UIDs, found {len(produced)}")
            target = MODULE_07 / "outputs" / stage / relative
            current = read_jsonl(target) if target.exists() else []
            current_uids = [row.get("uid") for row in current if row.get("uid")]
            if len(current_uids) != len(set(current_uids)):
                raise RuntimeError(f"Duplicate UID in canonical output: {target}")
            merged = []
            seen = set()
            for row in current:
                uid = row.get("uid")
                if uid in uids:
                    merged.append(produced[uid])
                    seen.add(uid)
                else:
                    merged.append(row)
            merged.extend(produced[uid] for uid in sorted(uids - seen))
            replacements.append((target, merged))

    backups = []
    temporaries = []
    try:
        for target, rows in replacements:
            target.parent.mkdir(parents=True, exist_ok=True)
            backup = target.with_name(f"{target.name}.bak_pico_rerun_{stamp}")
            temp = target.with_name(f"{target.name}.tmp_pico_rerun_{stamp}")
            if target.exists():
                shutil.copy2(target, backup)
                backups.append((target, backup, True))
            else:
                backups.append((target, backup, False))
            write_jsonl(temp, rows)
            temporaries.append((temp, target))
        for temp, target in temporaries:
            os.replace(temp, target)
    except Exception:
        for target, backup, existed in reversed(backups):
            if existed and backup.exists():
                os.replace(backup, target)
            elif not existed and target.exists():
                target.unlink()
        raise

    print("Applied rerun rows to canonical outputs. Backups:")
    for target, backup, existed in backups:
        if existed:
            print(f"  {backup} (from {target})")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="show the selected UIDs and paths only")
    parser.add_argument("--apply", action="store_true", help="after all stages succeed, replace those UIDs in canonical 07 outputs")
    parser.add_argument("--run-dir", type=Path, help="isolated artifact root; defaults to outputs/manual/<timestamp>")
    parser.add_argument("--min-short-side", type=int, default=int(os.getenv("MIN_SHORT_SIDE", "512")))
    parser.add_argument("--min-aesthetic-clip", type=float, default=float(os.getenv("MIN_AESTHETIC_CLIP", "5")))
    parser.add_argument("--min-aesthetic-portrait", type=int, default=int(os.getenv("MIN_AESTHETIC_PORTRAIT", "6")))
    parser.add_argument("--question-engine", default=os.getenv("QUESTION_GEN_ENGINE", os.getenv("QUESTION_ENGINE", "deepseek-v4.1-flash-1017")))
    parser.add_argument("--question-review-engine", default=os.getenv("QUESTION_REVIEW_ENGINE", "MiniMax-M3.1-Flash"))
    parser.add_argument("--answer-engine", default=os.getenv("ANSWER_GEN_ENGINE", os.getenv("JUDGE_ENGINE", "deepseek-v4.1-flash-1017")))
    parser.add_argument("--answer-review-engine", default=os.getenv("ANSWER_REVIEW_ENGINE", "MiniMax-M3.1-Flash"))
    parser.add_argument("--max-question-revisions", type=int, default=int(os.getenv("MAX_QUESTION_REVISIONS", "3")))
    parser.add_argument("--max-answer-revisions", type=int, default=int(os.getenv("MAX_ANSWER_REVISIONS", "3")))
    parser.add_argument("--q-threshold", type=float, default=float(os.getenv("Q_THRESHOLD", "6")))
    parser.add_argument("--c-threshold", type=float, default=float(os.getenv("C_THRESHOLD", "7")))
    parser.add_argument("--photo-format", choices=("jpeg", "png"), default=os.getenv("PHOTO_FORMAT", "jpeg"))
    parser.add_argument("--jpeg-quality", type=int, default=int(os.getenv("JPEG_QUALITY", "90")))
    parser.add_argument("--num-gen", type=int, default=int(os.getenv("NUM_GEN", "6")))
    parser.add_argument("--models", default=os.getenv("EDIT_MODELS", "gemini-nano-banana-2.1,gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,MiniMax-H3-Image"))
    parser.add_argument("--max-loop-rounds", type=int, default=int(os.getenv("MAX_LOOP_ROUNDS", "3")))
    parser.add_argument("--loop-num-gen", type=int, default=int(os.getenv("LOOP_NUM_GEN", "5")))
    parser.add_argument("--loop-gen-concurrency", type=int, default=int(os.getenv("LOOP_GEN_CONCURRENCY", "1")))
    parser.add_argument("--workers", type=int, default=int(os.getenv("WORKERS", "6")))
    parser.add_argument("--question-workers", type=int, default=int(os.getenv("QUESTION_WORKERS", os.getenv("WORKERS", "6"))))
    parser.add_argument("--answer-workers", type=int, default=int(os.getenv("ANSWER_WORKERS", os.getenv("WORKERS", "6"))))
    parser.add_argument("--loop-workers", type=int, default=int(os.getenv("LOOP_WORKERS", "4")))
    parser.add_argument("--concurrent-per-worker", type=int, default=int(os.getenv("CONCURRENT_PER_WORKER", "1")))
    return parser.parse_args()


def main():
    args = parse_args()
    targets = load_targets()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = args.run_dir or (MODULE_07 / "outputs/manual" / f"pico_instruction_rerun_{stamp}")

    print(f"Run directory: {run_dir}")
    for subset in SUBSETS:
        print(f"{subset}: {len(targets[subset])} UIDs: {', '.join(sorted(targets[subset]))}")
    if args.dry_run:
        return

    def load_registry(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.MODEL_REGISTRY

    text_registry = load_registry(
        "pico_rerun_text_registry",
        PROJECT / "src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/src/utils/llm_clients/model_registry.py",
    )
    image_registry = load_registry(
        "pico_rerun_image_registry",
        MODULE_07 / "src/llm_client/model_registry.py",
    )
    unknown_text = sorted({args.question_engine, args.question_review_engine,
                           args.answer_engine, args.answer_review_engine} - set(text_registry))
    unknown_images = sorted({model.strip() for model in args.models.split(",") if model.strip()} - set(image_registry))
    if unknown_text or unknown_images:
        raise RuntimeError(
            f"Unregistered models: text={unknown_text}; image={unknown_images}. "
            "Check the 07 run.sh values against the respective model registries."
        )
    if run_dir.exists() and any(run_dir.iterdir()):
        raise RuntimeError(f"Run directory already contains files: {run_dir}")

    env = os.environ.copy()
    verifier = PROJECT / "src/verifier_skill_refinement/sampling_and_filter"
    env["PYTHONPATH"] = str(verifier) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    for subset in SUBSETS:
        selected = targets[subset]
        if not selected:
            continue
        relative = RELATIVE_FILES[subset]
        by_uid = {row["uid"]: row for row in read_jsonl(INPUT_06 / relative) if row.get("uid") in selected}
        if by_uid.keys() != selected:
            raise RuntimeError(f"Could not extract every target UID from {relative}")
        run_subset(subset, [by_uid[uid] for uid in sorted(selected)], run_dir, args, env)

    if args.apply:
        merge_outputs(run_dir, targets, stamp)
    print(f"Completed isolated rerun: {run_dir}")


if __name__ == "__main__":
    main()
