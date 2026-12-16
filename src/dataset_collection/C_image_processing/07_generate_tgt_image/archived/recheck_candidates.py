#!/usr/bin/env python3
"""Re-score old-score-eligible 07 candidates in isolated shards.

score/merge handle stage 04 and sync matching scores into stage 03. The
score03/merge03 commands handle stage 03 images not covered by stage 04;
their shards and backups are independent of the normal stage 04 workflow.
"""
from __future__ import annotations

import argparse
import copy
import fcntl
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
MODULE = HERE.parents[1]
PROJECT = MODULE.parents[3]
sys.path.insert(0, str(PROJECT / "src" / "verifier_skill_refinement" / "sampling_and_filter" / "rubric_learning_v10"))
sys.path.insert(0, str(MODULE))
sys.path.insert(0, str(MODULE.parents[0]))

from image_paths import resolve_image_path
from src.orchestrator.judge_one_pair import FullJudgeOnePair
from src.orchestrator.dataset_selector import select_candidates
from src.orchestrator.rubric_aggregator import RubricAggregator

DATASET_ROOT = MODULE / "outputs"
SCORE_ROOT = MODULE / "outputs" / "manual" / "gpt6sol_recheck_20261201"
# Initial old-score gate is intentionally weaker than final selection.
OLD_SCORE_GATE = {"C": 6.0, "E": 7.0, "P": 7.0}
# These are the repository's normal selection thresholds. Single-candidate
# selection uses uniform thresholds for one or multiple candidates.
SELECTION_THRESHOLDS = {"Q_threshold": 5.0, "C_threshold": 6.0,
                        "E_threshold": 6.0, "P_threshold": 6.0}


def model_config(args):
    return {"judge_engine": args.gen_model, "answer_review_engine": args.review_model,
            "mode": "full", "max_answer_revisions": args.max_answer_revisions,
            **SELECTION_THRESHOLDS}


def dataset_paths(mode: str, subset: str):
    if mode == "imgedit":
        source_name, rel = "imgedit", Path("imgedit") / subset
        # real_image_ref includes a source_images/ prefix for imgedit.
        image_dir = PROJECT / "data/source_image_download/imgedit_download/outputs"
    elif mode == "pico":
        source_name, rel = "pico-banana-400k", Path("pico") / subset
        image_dir = PROJECT / "data/source_image_download/pico_download/outputs/source_images"
    elif mode == "gie":
        source_name, rel = "gpt-image-edit-1.5m", Path(subset)
        image_dir = PROJECT / "data/source_image_download/gpt_image_1_5m_download/outputs/source_images" / subset
    elif mode == "omniedit_original":
        source_name, rel = "omniedit_original", Path(subset)
        image_dir = PROJECT / "data/source_image_download/omniedit_original_download"
    else:
        raise ValueError(f"unsupported dataset mode: {mode}")
    return (DATASET_ROOT / "04_loop_generate_until_pass" / source_name / rel / "hc_labeled.jsonl",
            DATASET_ROOT / "03_judge_and_select_best" / source_name / rel / "hc_labeled.jsonl",
            image_dir)


def iter_jsonl(path: Path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def iter_candidate_journal(path: Path):
    """Read journal rows; skip malformed lines so their candidate is retried."""
    with path.open("rb") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                # Never use an incomplete/ambiguous score. Missing task IDs will
                # be rescored after the input shard is scanned.
                print(f"WARNING: skipping malformed checkpoint line {line_number} in {path}; "
                      "its candidate will be retried", flush=True)


def iter_jsonl_partition(path: Path, shard_index: int, shard_count: int, progress_callback=None):
    """Read one byte-range partition of JSONL without parsing other shards' rows.

    Each shard may consume at most one boundary line owned by its neighbor, but
    only parses records whose first byte falls inside its own range.
    """
    if shard_count < 1 or not 0 <= shard_index < shard_count:
        raise ValueError("invalid shard index/count")
    size = path.stat().st_size
    start = size * shard_index // shard_count
    end = size * (shard_index + 1) // shard_count
    next_progress = start + min(64 * 1024 * 1024, max(1, end - start))
    with path.open("rb") as stream:
        if start:
            stream.seek(start)
            stream.readline()  # discard a possible partial record
        while stream.tell() < end:
            line = stream.readline()
            if not line:
                break
            if line.strip():
                yield json.loads(line)
            position = stream.tell()
            if progress_callback and position >= next_progress:
                progress_callback(min(position, end) - start, end - start)
                next_progress += 64 * 1024 * 1024
    if progress_callback:
        progress_callback(end - start, end - start)


def atom_rows(result):
    return result.get("results") if isinstance(result, dict) else None


def eligible(result):
    rows = atom_rows(result)
    if not rows:
        return False
    c = [x.get("quality_score") for x in rows if (x.get("cep_usage") or {}).get("correctness")]
    e = [x.get("quality_score") for x in rows if (x.get("cep_usage") or {}).get("edit_visual_quality")]
    p = [x.get("quality_score") for x in rows if (x.get("cep_usage") or {}).get("preserve_quality")]
    return bool(c and e and p and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                      and x >= OLD_SCORE_GATE["C"] for x in c)
                and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                        and x >= OLD_SCORE_GATE["E"] for x in e)
                and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                        and x >= OLD_SCORE_GATE["P"] for x in p))


def candidate_index(record):
    info = record.get("select_edited_image_info") or {}
    candidates = ((record.get("target_image_info") or {}).get("candidates") or [])
    results = info.get("results") or []
    results_by_path = {}
    for entry in results:
        path = ((entry.get("image_paths") or {}).get("target")
                if isinstance(entry, dict) else None)
        if path:
            key = str(Path(path))
            if key in results_by_path:
                raise ValueError(f"duplicate result target path for uid={record.get('uid')}: {key}")
            results_by_path[key] = entry
    out = []
    for i, candidate in enumerate(candidates):
        path = candidate.get("image_path")
        old_result = results_by_path.get(str(Path(path))) if path else None
        if not path or old_result is None or not eligible(old_result):
            continue
        out.append({"uid": record.get("uid"), "candidate_index": i,
                    "image_id": candidate.get("image_id"), "image_path": str(Path(path))})
    return out


def load_question_info(record):
    q = record.get("question_generation_info")
    if isinstance(q, dict) and q.get("question_infos"):
        return q["question_infos"]
    s = record.get("select_edited_image_info") or {}
    return s.get("question_infos")


def task_id(uid, path):
    return hashlib.sha256((str(uid) + "\0" + str(Path(path))).encode()).hexdigest()


def stage04_candidate_keys(path):
    """Candidate identities already present in stage 04 output."""
    keys = set()
    if not path.is_file():
        return keys
    for record in iter_jsonl(path):
        uid = record.get("uid")
        if not uid:
            continue
        for candidate in ((record.get("target_image_info") or {}).get("candidates") or []):
            target = candidate.get("image_path") if isinstance(candidate, dict) else None
            if target:
                keys.add((uid, str(Path(target))))
    return keys


def score_source(args):
    input04, input03, image_dir = dataset_paths(args.mode, args.subset)
    if args.command == "score03":
        # Stage 03 may be ahead of stage 04. Score only images absent from 04,
        # leaving all existing stage 04 shards and their task IDs untouched.
        return input03, image_dir, stage04_candidate_keys(input04), SCORE_ROOT / "03_only"
    return input04, image_dir, set(), SCORE_ROOT


def score(args):
    source_file, image_dir, excluded, result_root = score_source(args)
    out_dir = result_root / args.mode / args.subset / f"shard_{args.shard_index:04d}_of_{args.shard_count:04d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "results.jsonl"
    journal_path = out_dir / "candidate_results.jsonl"
    if out_path.exists() and not args.resume:
        raise SystemExit(f"Shard file already exists; use --resume or choose a new shard: {out_path}")
    lock_stream = (out_dir / "shard.lock").open("w")
    try:
        fcntl.flock(lock_stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log_path = out_dir.parent / "logs" / f"{out_dir.name}.log"
        raise SystemExit(f"This shard is already running: {out_dir}\n"
                         f"Watch its progress with: tail -f {log_path}\n"
                         "Wait for that process to finish before starting the same shard again.")
    completed = {}
    prior_configs = {}
    if args.resume and journal_path.exists():
        for uid_row in iter_candidate_journal(journal_path):
            if not uid_row.get("success") or not uid_row.get("task_id"):
                continue
            config = uid_row.get("evaluation_config") or {}
            completed[uid_row["task_id"]] = uid_row
            if config != model_config(args):
                label = (config.get("judge_engine"), config.get("answer_review_engine"),
                         config.get("max_answer_revisions"))
                prior_configs.setdefault(label, set()).add(uid_row.get("task_id"))
    if args.resume:
        print(f"Resume checkpoint: {len(completed)} saved successful images will be reused; "
              "new model settings apply only to unfinished images.", flush=True)
        for (old_gen, old_review, old_revisions), task_ids in sorted(
                prior_configs.items(), key=lambda pair: str(pair[0])):
            print(f"Previous config: {len(task_ids)} successful images used "
                  f"gen={old_gen}, review={old_review}, max_answer_revisions={old_revisions}; "
                  "their scores remain available for resume.", flush=True)
    journal_path.touch(exist_ok=True)
    aux_root = result_root / "auxiliary" / args.mode / args.subset
    if not source_file.is_file():
        raise FileNotFoundError(source_file)
    candidates = []
    uid_records = {}
    scan_started = time.monotonic()
    def scan_progress(done_bytes, total_bytes):
        percent = 100.0 if total_bytes == 0 else done_bytes * 100.0 / total_bytes
        print(f"scan progress: {done_bytes / (1024 ** 2):.0f}/"
              f"{total_bytes / (1024 ** 2):.0f} MiB ({percent:.1f}%)", flush=True)

    print(f"Scanning shard {args.shard_index}/{args.shard_count} of {source_file} "
          f"({source_file.stat().st_size / (1024 ** 3):.2f} GiB input); "
          f"excluded stage-04 images={len(excluded)}...", flush=True)
    scanned = 0
    for scanned, record in enumerate(iter_jsonl_partition(
            source_file, args.shard_index, args.shard_count, progress_callback=scan_progress), 1):
        qs = load_question_info(record)
        if not qs or not (record.get("uid")):
            continue
        uid_records[record["uid"]] = ({"uid": record["uid"],
                                        "real_image_ref": record.get("real_image_ref"),
                                        "forward_info": record.get("forward_info")}, qs)
        for item in candidate_index(record):
            if (item["uid"], item["image_path"]) in excluded:
                continue
            key = task_id(item["uid"], item["image_path"])
            # A source JSONL row (and therefore all candidates for its UID) is
            # wholly owned by this byte-range shard.
            candidates.append((key, item, qs))
    print(f"Finished input scan: records={scanned}, "
          f"eligible_candidates={len(candidates)}, elapsed={time.monotonic()-scan_started:.0f}s",
          flush=True)
    candidates.sort(key=lambda x: x[0])
    todo = [(key, item, qs) for key, item, qs in candidates if key not in completed]
    print(f"{args.mode}/{args.subset}: gen_model={args.gen_model}, review_model={args.review_model}, "
          f"full_review=enabled, eligible images in shard={len(candidates)}, "
          f"already done={len(candidates)-len(todo)}, pending={len(todo)}", flush=True)
    if not todo:
        print("All images in this shard already have saved successful scores; "
              "no model calls will be made.", flush=True)
    if todo:
        from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
        def one(task):
            key, item, qs = task
            record, _ = uid_records[item["uid"]]
            instruction = ((record.get("forward_info") or {}).get("summary") or {}).get("instruction")
            src = resolve_image_path(image_dir, record.get("real_image_ref"))
            from src.utils.llm_clients.interaction_logger import InteractionLogger
            logger = InteractionLogger()
            judge = FullJudgeOnePair(
                judge_engine=args.gen_model, answer_review_engine=args.review_model,
                max_answer_revisions=args.max_answer_revisions,
                interaction_logger=logger,
            )
            result_entry, success, reason = judge.judge_one_pair(
                instruction=instruction, src_path=str(src), tgt_path=item["image_path"],
                auxiliary_image_dir=str(aux_root / item["uid"] / item["image_id"]),
                Q_threshold=SELECTION_THRESHOLDS["Q_threshold"],
                C_threshold=SELECTION_THRESHOLDS["C_threshold"],
                E_threshold=SELECTION_THRESHOLDS["E_threshold"],
                P_threshold=SELECTION_THRESHOLDS["P_threshold"],
                photo_format="jpeg", jpeg_quality=90, question_infos=qs,
                auxiliary_tools=["chroma_change", "overlay_brightness", "canny_overlay",
                                 "overlay_color", "diff_heatmap", "canny_black"],
            )
            return {"task_id": key, "uid": item["uid"], "candidate_index": item["candidate_index"],
                    "image_id": item["image_id"], "image_path": item["image_path"],
                    "success": bool(success and result_entry and not result_entry.get("error")),
                    "reason": reason, "result": result_entry,
                    "interactions": logger.get_all_records(),
                    "evaluation_config": model_config(args)}

        total = len(todo)
        print(f"Starting score tasks: 0/{total} complete; workers={min(args.workers, total)}",
              flush=True)
        with journal_path.open("a", encoding="utf-8") as out:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                pending = {pool.submit(one, task) for task in todo}
                n = 0
                last_heartbeat = time.monotonic()
                while pending:
                    done, pending = wait(pending, timeout=30, return_when=FIRST_COMPLETED)
                    if not done:
                        elapsed = time.monotonic() - last_heartbeat
                        print(f"score progress {n}/{total} complete; "
                              f"{len(pending)} tasks in flight; no call finished in {elapsed:.0f}s",
                              flush=True)
                        last_heartbeat = time.monotonic()
                        continue
                    for future in done:
                        row = future.result()
                        out.write(json.dumps(row, ensure_ascii=False) + "\n")
                        out.flush()
                        os.fsync(out.fileno())
                        n += 1
                        percent = n * 100.0 / total
                        width = 24
                        filled = int(width * n / total)
                        bar = "#" * filled + "." * (width - filled)
                        print(f"score [{bar}] {n}/{total} ({percent:.1f}%); "
                              f"{len(pending)} tasks still in flight", flush=True)
                    last_heartbeat = time.monotonic()

    # Durable per-image journal supports resume; the published shard file is
    # one record per UID with a candidate array, so same-UID results are never
    # represented by competing JSONL rows.
    latest = {}
    for row in iter_candidate_journal(journal_path):
        task = row.get("task_id")
        if task and (row.get("success") or not (latest.get(task) or {}).get("success")):
            latest[task] = row
    grouped = {}
    for row in latest.values():
        uid = row["uid"]
        grouped.setdefault(uid, []).append({key: row.get(key) for key in (
            "task_id", "candidate_index", "image_id", "image_path", "success",
            "reason", "result", "interactions", "evaluation_config")})
    temp = out_path.with_suffix(out_path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as out:
        for uid in sorted(grouped):
            entries = sorted(grouped[uid], key=lambda item: item["candidate_index"])
            out.write(json.dumps({"uid": uid, "candidates": entries}, ensure_ascii=False) + "\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, out_path)


def merge(args):
    input04, input03, _ = dataset_paths(args.mode, args.subset)
    stage03_only = args.command == "merge03"
    source_file = input03 if stage03_only else input04
    excluded = stage04_candidate_keys(input04) if stage03_only else set()
    shard_root = (SCORE_ROOT / "03_only" if stage03_only else SCORE_ROOT) / args.mode / args.subset
    shard_files = sorted(shard_root.glob("shard_*/results.jsonl"))
    if not shard_files:
        journals = sorted(shard_root.glob("shard_*/candidate_results.jsonl"))
        if journals:
            raise SystemExit(f"Score shards under {shard_root} have checkpoint journals but no "
                             "finished results.jsonl. Wait for scoring to finish, then merge. "
                             "Interrupted shards can be resumed with the same score command.")
        raise SystemExit(f"No shard results found under {shard_root}")
    expected_shards = {f"shard_{i:04d}_of_{args.shard_count:04d}" for i in range(args.shard_count)}
    actual_shards = {path.parent.name for path in shard_files}
    if actual_shards != expected_shards:
        raise SystemExit(f"Expected {args.shard_count} shard files; found {len(actual_shards)}. "
                         f"Missing={sorted(expected_shards - actual_shards)}")
    scored = {}
    errors = []
    seen_uids = set()
    seen_tasks = set()
    for shard_path in shard_files:
        for uid_row in iter_jsonl(shard_path):
            uid = uid_row.get("uid")
            if not uid or uid in seen_uids:
                raise SystemExit(f"Duplicate/missing UID shard record in {shard_path}: {uid}")
            seen_uids.add(uid)
            entries = uid_row.get("candidates")
            if not isinstance(entries, list):
                raise SystemExit(f"Malformed UID shard record in {shard_path}: {uid}")
            local_paths = set()
            for row in entries:
                path = str(Path(row.get("image_path", "")))
                task = row.get("task_id")
                key = (uid, path)
                if not path or not task or path in local_paths or task in seen_tasks or key in scored:
                    raise SystemExit(f"Duplicate/malformed candidate score in {shard_path}: {uid} {path}")
                local_paths.add(path)
                seen_tasks.add(task)
                if not row.get("success") or not isinstance(row.get("result"), dict):
                    errors.append((shard_path, uid, path, row.get("reason")))
                    continue
                scored[key] = row
    # Rebuild expected identities from the same source and exclusion set used
    # during scoring; never infer completion from shard file presence alone.
    expected = set()
    for record in iter_jsonl(source_file):
        if not load_question_info(record):
            continue
        for item in candidate_index(record):
            key = (item["uid"], item["image_path"])
            if key in excluded:
                continue
            if key in expected:
                raise SystemExit(f"Duplicate eligible candidate in {source_file}: {key}")
            expected.add(key)
    missing = expected - scored.keys()
    extra = scored.keys() - expected
    if errors or missing or extra:
        raise SystemExit(f"Merge refused: expected={len(expected)} scored={len(scored)} missing={len(missing)} "
                         f"extra={len(extra)} failed={len(errors)}. Fix/re-run score shards first.")
    if stage03_only:
        if not expected:
            print(f"No stage-03-only candidates require rechecking in {args.mode}/{args.subset}.")
            return
        update_stage03(input03, scored, backup_tag=".pre_gpt6sol_recheck_03only.bak")
        return
    if not input03.is_file():
        raise FileNotFoundError(input03)
    backup03 = input03.with_suffix(input03.suffix + ".pre_gpt6sol_recheck.bak")
    if backup03.exists():
        raise SystemExit(f"Refusing to overwrite existing safety backup: {backup03}")
    if not input04.is_file():
        raise FileNotFoundError(input04)
    backup = input04.with_suffix(input04.suffix + ".pre_gpt6sol_recheck.bak")
    if backup.exists():
        raise SystemExit(f"Refusing to overwrite existing safety backup: {backup}")
    temp = input04.with_suffix(input04.suffix + ".gpt6sol_recheck.tmp")
    changed = 0
    with temp.open("w", encoding="utf-8") as out:
        for record in iter_jsonl(input04):
            changed += merge_record(record, scored)
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
        out.flush(); os.fsync(out.fileno())
    shutil.copy2(input04, backup)
    os.replace(temp, input04)
    update_stage03(input03, scored)
    print(f"updated {input04} ({changed} records); backup: {backup}")


def update_stage03(input03: Path, scored, backup_tag=".pre_gpt6sol_recheck.bak"):
    """Mirror only qualifying rechecked candidate scores and chats into stage 03."""
    if not input03.is_file():
        raise FileNotFoundError(input03)
    backup = input03.with_suffix(input03.suffix + backup_tag)
    if backup.exists():
        raise SystemExit(f"Refusing to overwrite existing safety backup: {backup}")
    temp = input03.with_suffix(input03.suffix + backup_tag + ".tmp")
    changed = 0
    with temp.open("w", encoding="utf-8") as out:
        for record in iter_jsonl(input03):
            # Reuse the same path-scoped merge: candidates outside the original
            # eligibility gate are left byte-for-byte equivalent in their score entries.
            changed += merge_record(record, scored)
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
        out.flush(); os.fsync(out.fileno())
    shutil.copy2(input03, backup)
    os.replace(temp, input03)
    print(f"updated {input03} ({changed} UID records; qualifying candidates only); backup: {backup}")


def merge_record(record, scored):
    uid = record.get("uid")
    candidates = ((record.get("target_image_info") or {}).get("candidates") or [])
    info = record.get("select_edited_image_info")
    if not uid or not isinstance(info, dict):
        return 0
    old_results = info.get("results") or []
    original_config = info.get("evaluation_config") or {}
    original_candidate_config = {**original_config, "mode": original_config.get("mode", info.get("mode"))}
    results_by_path = {}
    for index, entry in enumerate(old_results):
        path = ((entry.get("image_paths") or {}).get("target")
                if isinstance(entry, dict) else None)
        if path:
            key = str(Path(path))
            if key in results_by_path:
                raise ValueError(f"duplicate existing result path for uid={uid}: {key}")
            results_by_path[key] = entry
    results = []
    used_configs = []
    updated = 0
    new_interactions = []
    verified_indices = {}
    incomplete_candidates = False
    for i, candidate in enumerate(candidates):
        path = candidate.get("image_path")
        path_key = str(Path(path)) if path else None
        old_result = results_by_path.get(path_key)
        row = scored.get((uid, path_key)) if path_key else None
        if old_result is None and row is None:
            # Stage 03 can contain partial scoring. Preserve that unfinished
            # candidate as an error so ordinary stage 03 can retry it later.
            old_result = {"image_paths": {"target": path_key}, "results": [],
                          "score": None, "error": "candidate has not been scored"}
            incomplete_candidates = True
        elif old_result is None:
            raise ValueError(f"recheck score has no corresponding old result for uid={uid}: {path}")
        result = copy.deepcopy(row["result"] if row else old_result)
        if row:
            # Keep the Q/C/E/P summary for compatibility. Candidate ordering is
            # recomputed from atomic answers through rating(), independently of
            # the weaker old-score gate used to decide rechecks.
            candidate_thresholds = dict(SELECTION_THRESHOLDS)
            aggregator = RubricAggregator(**candidate_thresholds)
            atoms = result.get("results") or []
            result["score"] = aggregator.score(aggregator.cep_aggregate(atoms))
            result["rating"] = aggregator.rating(atoms)
            result["gpt-6-sol-verified"] = True
            result["recheck_config"] = copy.deepcopy(row.get("evaluation_config") or {})
            result["candidate_model_config"] = copy.deepcopy(row.get("evaluation_config") or {})
            result["recheck_interactions"] = copy.deepcopy(row.get("interactions") or [])
            result["recheck_image_path"] = path_key
            new_interactions.extend(row.get("interactions") or [])
            used_configs.append(row.get("evaluation_config") or {})
            updated += 1
        else:
            result.setdefault("gpt-6-sol-verified", False)
            result.setdefault("candidate_model_config",
                              copy.deepcopy(result.get("recheck_config") or original_candidate_config))
        if result.get("gpt-6-sol-verified"):
            verified_indices[i] = result
        results.append(result)
    if not updated:
        return 0

    selection_thresholds = dict(SELECTION_THRESHOLDS)
    # 所有成功评分共用同一选择过程；verified 标记仅表示评分来源。
    aggregator = RubricAggregator(**selection_thresholds)
    for result in results:
        if result.get("results") and not result.get("error"):
            result["score"] = aggregator.score(aggregator.cep_aggregate(result["results"]))
            result["rating"] = aggregator.rating(result["results"])
    complete_selection = select_candidates(dict(enumerate(results)), **selection_thresholds)
    from src.orchestrator.preference import SELECTION_VERSION
    info["selection_version"] = SELECTION_VERSION
    info["results"] = results
    info.update(selection_thresholds)
    if new_interactions:
        info["interactions"] = (info.get("interactions") or []) + new_interactions
    info["best"] = complete_selection["best"]
    info["best_qualified"] = complete_selection["best_qualified"]
    info["tgt_paths"] = [candidate.get("image_path") for candidate in candidates]
    candidate_configs = [result.get("candidate_model_config") or result.get("recheck_config")
                         or original_candidate_config for result in results]
    unique_configs = {json.dumps(config, sort_keys=True) for config in candidate_configs}
    config_fields = {}
    for field in ("judge_engine", "answer_review_engine", "max_answer_revisions"):
        values = {config.get(field) for config in candidate_configs if config.get(field) is not None}
        config_fields[field] = next(iter(values)) if len(values) == 1 else ("mixed" if values else None)
    info["evaluation_config"] = {
        **(info.get("evaluation_config") or {}), **config_fields,
        **selection_thresholds,
        "recheck_mode": "full", "candidate_configs": sorted(unique_configs),
    }
    # The pipeline also duplicates these values at the select-info top level.
    for field, value in config_fields.items():
        info[field] = value
    info["mode"] = "full" if all(config.get("mode") == "full" for config in candidate_configs) else "mixed"
    info["recheck_summary"] = {
        "mode": "full", "updated_candidate_count": updated,
        "gen_models": sorted({config.get("judge_engine") for config in used_configs if config.get("judge_engine")}),
        "review_models": sorted({config.get("answer_review_engine") for config in used_configs if config.get("answer_review_engine")}),
        "max_answer_revisions": sorted({config.get("max_answer_revisions") for config in used_configs
                                         if config.get("max_answer_revisions") is not None}),
    }
    judged = []
    for i, candidate in enumerate(candidates):
        if i < len(results):
            judged.append({"image_id": candidate.get("image_id"), "image_path": candidate.get("image_path"),
                           "candidate_index": i, "score": results[i].get("score"),
                           "gpt-6-sol-verified": bool(results[i].get("gpt-6-sol-verified")),
                           **({"error": results[i]["error"]} if results[i].get("error") else {})})
    info["judged_candidates"] = judged
    chosen = info["best_qualified"][0] if info["best_qualified"] else None
    info["selected"] = judged[chosen] if chosen is not None and chosen < len(judged) else None
    info["best_tgt_index"] = chosen if info["selected"] else None
    info["best_tgt_path"] = info["selected"]["image_path"] if info["selected"] else None
    if "loop_edited_image_info" in record and isinstance(record["loop_edited_image_info"], dict):
        loop = record["loop_edited_image_info"]
        # A scoring refresh must not erase an unrelated unfinished generation
        # error when no candidate was selected. A newly selected image resolves
        # that pending work because the loop no longer needs more candidates.
        keep_loop_error = chosen is None and loop.get("final_status") == "error"
        status = "accepted" if chosen is not None else ("error" if keep_loop_error else "exhausted")
        loop["final_status"] = status
        rounds = loop.get("rounds", [])
        if rounds and isinstance(rounds[-1], dict):
            rounds[-1]["status"] = status
            rounds[-1]["selected"] = copy.deepcopy(info["selected"])
        if chosen is not None:
            loop.pop("error", None)
            loop.pop("pending_image_ids", None)
            record.pop("pipeline_drop", None)
        elif keep_loop_error:
            info["error"] = loop.get("error") or info.get("error") or "generation loop was incomplete"
        else:
            loop.pop("error", None)
        if chosen is None:
            loop.pop("selected", None)
        else:
            loop["selected"] = copy.deepcopy(info["selected"])
        info["status"] = status
    else:
        if incomplete_candidates:
            info["status"] = "error"
            info["error"] = "some stage 03 candidates have not been scored"
        else:
            info["status"] = "accepted" if chosen is not None else "exhausted"
            info.pop("error", None)
    return 1


def parser():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("score", "score03"):
        s = sub.add_parser(name)
        s.add_argument("mode", choices=("imgedit", "pico", "gie", "omniedit_original"))
        s.add_argument("subset")
        s.add_argument("shard_index", type=int)
        s.add_argument("shard_count", type=int)
        s.add_argument("--workers", type=int, default=8)
        s.add_argument("--max-answer-revisions", type=int, default=3)
        s.add_argument("--gen-model", default="gpt-6-sol", help="答案生成模型")
        s.add_argument("--review-model", default="gpt-6-sol", help="答案审查模型；full 模式始终启用审查")
        s.add_argument("--resume", action="store_true")
        s.set_defaults(func=score)
    for name in ("merge", "merge03"):
        m = sub.add_parser(name)
        m.add_argument("mode", choices=("imgedit", "pico", "gie", "omniedit_original"))
        m.add_argument("subset")
        m.add_argument("shard_count", type=int)
        m.set_defaults(func=merge)
    return p


if __name__ == "__main__":
    args = parser().parse_args()
    if args.command in ("score", "score03") and not (0 <= args.shard_index < args.shard_count):
        raise SystemExit("shard_index must satisfy 0 <= index < shard_count")
    if args.command in ("score", "score03") and (not args.gen_model or not args.review_model):
        raise SystemExit("gen-model and review-model must be non-empty; full scoring always uses answer review")
    args.func(args)
