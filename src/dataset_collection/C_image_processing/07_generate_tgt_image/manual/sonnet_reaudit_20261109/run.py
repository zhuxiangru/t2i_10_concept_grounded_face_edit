#!/usr/bin/env python3
"""One-off 07/01-03 runner for 463 changed, passing 06/04 instructions."""
import argparse
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from collections import Counter, defaultdict

HERE = Path(__file__).resolve().parent
STAGE = HERE.parents[1]
C_ROOT = STAGE.parent
PROJECT = C_ROOT.parents[2]
IMAGE_ROOT = PROJECT / "data/source_image_download/imgedit_download/outputs"
MODULES = {
    "01": "01_generate_questions",
    "02": "02_collect_and_generate_candidates",
    "03": "03_judge_and_select_best",
}
STALE_FIELDS = (
    "question_generation_info", "target_image_info", "select_edited_image_info",
    "reverse_info", "reuse_info",
)
MODELS = "gpt-image-2,gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.5-sunburst"


def read(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".new")
    with temporary.open("w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    temporary.replace(path)


def write_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def encode_rows(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def prepare(root):
    manifest = read(HERE / "manifest.jsonl")
    if len(manifest) != 463 or len({r["uid"] for r in manifest}) != 463:
        raise ValueError("Expected exactly 463 distinct manifest UIDs")
    wanted = defaultdict(dict)
    for item in manifest:
        source = (C_ROOT / item["source_file"]).resolve()
        source.relative_to(C_ROOT / "06_match_src_image_instruction/outputs/04_judge_and_fix_forward")
        wanted[source][item["uid"]] = item
    groups = {}
    for source, expected in sorted(wanted.items()):
        subset = source.parent.name
        if subset not in {"action", "add", "adjust_canny"}:
            raise ValueError(f"Unexpected subset: {subset}")
        records = {}
        with source.open(encoding="utf-8") as f:
            for line in f:
                record = json.loads(line)
                uid = record.get("uid")
                if uid not in expected:
                    continue
                if uid in records:
                    raise ValueError(f"Duplicate source UID: {uid}")
                summary = record["forward_info"]["summary"]
                if summary["forward_verdict"] != "pass" or summary["instruction"] != expected[uid]["instruction"]:
                    raise ValueError(f"06/04 instruction/verdict changed since manifest: {uid}")
                image = IMAGE_ROOT / record["real_image_ref"]
                if not image.is_file():
                    raise FileNotFoundError(image)
                clean = copy.deepcopy(record)
                for key in STALE_FIELDS:
                    clean.pop(key, None)
                records[uid] = clean
        if records.keys() != expected.keys():
            raise ValueError(f"Missing UIDs in {source}: {expected.keys() - records.keys()}")
        groups[subset] = [records[uid] for uid in sorted(records)]
    state = {"records": 463, "manifest_sha256": digest((HERE / "manifest.jsonl").read_text()), "inputs": {}}
    for subset, records in groups.items():
        text = encode_rows(records)
        relative = f"inputs/{subset}/hc_labeled.jsonl"
        state["inputs"][relative] = {"records": len(records), "sha256": digest(text)}
    state_path = root / "input_state.json"
    if state_path.exists() and json.loads(state_path.read_text()) != state:
        raise ValueError("Inputs changed; use a new --work-dir to avoid stale progress")
    for subset, records in groups.items():
        path = root / "inputs" / subset / "hc_labeled.jsonl"
        text = encode_rows(records)
        if path.exists():
            if path.read_text() != text:
                raise ValueError(f"Frozen input differs: {path}")
        else:
            atomic_write(path, text)
    write_json(state_path, state)
    return groups


def commands(args, subset):
    root = args.work_dir
    paths = {stage: root / MODULES[stage] / subset / "hc_labeled.jsonl" for stage in MODULES}
    source = root / "inputs" / subset / "hc_labeled.jsonl"
    common = ["--input_image_dir", str(IMAGE_ROOT), "--image_key", "real_image_ref",
              "--min_short_side", "512", "--min_aesthetic_clip", "5.5",
              "--min_aesthetic_portrait", "6", "--workers", str(args.workers)]
    question = ["--question_engine", "gemini-3.8-flash", "--question_review_engine", "gemini-4-argon",
                "--max_question_revisions", "3"]
    options = {
        "01": ["--input_file", str(source), *question],
        "02": ["--input_file", str(source), "--output_image_dir", str(root / "generated_images" / subset),
               "--num_gen", "6", "--models", MODELS, "--concurrent_per_worker", "1"],
        "03": ["--input_file", str(paths["02"]), "--questions_file", str(paths["01"]), *question,
               "--judge_engine", "gemini-3.8-flash", "--answer_review_engine", "gemini-4-argon",
               "--max_answer_revisions", "3", "--Q_threshold", "6", "--C_threshold", "7",
               "--photo_format", "jpeg", "--jpeg_quality", "90",
               "--auxiliary_root", str(root / "auxiliary" / subset)],
    }
    return {stage: [args.python, "-m", f"src.{MODULES[stage]}", *common, *options[stage],
                    "--output_file", str(paths[stage])] for stage in MODULES}, paths


def environment():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT / "src/verifier_skill_refinement/sampling_and_filter") + os.pathsep + env.get("PYTHONPATH", "")
    return env


def preflight(args):
    failures = []
    for stage in args.stages:
        log = args.work_dir / "logs" / f"check_{stage}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("w") as f:
            result = subprocess.run([args.python, "-m", f"src.{MODULES[stage]}", "--help"],
                                    cwd=STAGE, env=environment(), stdout=f, stderr=subprocess.STDOUT)
        if result.returncode:
            failures.append(str(log))
    if failures:
        raise RuntimeError("Environment/import check failed; see " + ", ".join(failures))


def summarize(paths, expected):
    result = {}
    for stage, path in paths.items():
        if not path.exists():
            continue
        rows = read(path)
        if len(rows) != len(expected) or {r["uid"] for r in rows} != set(expected):
            raise ValueError(f"Output UID coverage mismatch: {path}")
        for row in rows:
            if row["forward_info"]["summary"]["instruction"] != expected[row["uid"]]:
                raise ValueError(f"Stale output instruction: {row['uid']}")
        counts = Counter()
        for row in rows:
            if stage == "01":
                info = row.get("question_generation_info") or {}
                counts[info.get("status", "missing")] += 1
            elif stage == "02":
                candidates = (row.get("target_image_info") or {}).get("candidates") or []
                counts["at_least_6" if len(candidates) >= 6 else "fewer_than_6"] += 1
            else:
                info = row.get("select_edited_image_info") or {}
                counts[info.get("status", "missing")] += 1
        result[stage] = {"records": len(rows), "status_counts": dict(counts), "output": str(path)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "check", "run"), nargs="?", default="prepare")
    parser.add_argument("--work-dir", type=Path, default=HERE / "work")
    parser.add_argument("--python", default=sys.executable, help="Python interpreter with 07 dependencies")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--stages", nargs="+", choices=tuple(MODULES), default=list(MODULES))
    parser.add_argument("--subset", choices=("action", "add", "adjust_canny"))
    args = parser.parse_args()
    if args.workers < 1 or args.stages != sorted(set(args.stages)):
        parser.error("workers must be positive; stages must be distinct and in 01,02,03 order")
    args.work_dir = args.work_dir.resolve()
    # All generated content must live in the one-off area, never production outputs.
    args.work_dir.relative_to(HERE)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    with (args.work_dir / "runner.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        groups = prepare(args.work_dir)
        plan = {subset: commands(args, subset)[0] for subset in groups if not args.subset or subset == args.subset}
        write_json(args.work_dir / "commands.json", plan)
        print(json.dumps({"records": 463, "subsets": {k: len(v) for k, v in groups.items()},
                          "mode": args.mode, "work_dir": str(args.work_dir)}, ensure_ascii=False), flush=True)
        if args.mode == "prepare":
            return
        preflight(args)
        if args.mode == "check":
            print("Environment checks passed; no model calls made.")
            return
        report = {}
        for subset, stage_commands in plan.items():
            paths = commands(args, subset)[1]
            expected = {r["uid"]: r["forward_info"]["summary"]["instruction"] for r in groups[subset]}
            for stage in args.stages:
                if stage == "03" and not all(paths[s].is_file() for s in ("01", "02")):
                    raise FileNotFoundError("03 requires this run's 01 and 02 outputs")
                command = stage_commands[stage]
                log = args.work_dir / "logs" / f"{subset}_{stage}.log"
                print(f"Starting {subset}/{stage}; log: {log}", flush=True)
                with log.open("a", encoding="utf-8") as f:
                    f.write("\n" + shlex.join(command) + "\n")
                    f.flush()
                    subprocess.run(command, cwd=STAGE, env=environment(), stdout=f,
                                   stderr=subprocess.STDOUT, check=True)
                report[subset] = summarize(paths, expected)
                write_json(args.work_dir / "summary.json", report)
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
