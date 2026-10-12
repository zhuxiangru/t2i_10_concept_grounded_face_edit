"""Run the full v7 rubric over every candidate in every group.

Unlike ``probe_dp15_consistency`` (DP15 only, ~1 call per candidate), this runs
the complete Detector -> Classifier -> Judge -> Aggregate pipeline per
candidate, which is what the two-stage selection needs: the non-DP15
dimensions form the correctness gate, and DP15 ranks the survivors.

Resume is keyed on ``(group_id, candidate_id)``.  A row counts as complete only
if it carries a successful aggregate that actually contains DP15 -- a record
that errored in Phase A, or one whose aggregate has no DP15 score, is retried
rather than silently treated as done.  Without the DP15 check a partial run
would poison selection: the ranking key would be missing and every candidate in
the group would fall through the gate.

Usage:
    python -m rubric_learning_v7.scripts.run_candidate_groups \
        rubric_learning_v7/data/candidate_groups_all.jsonl \
        --output rubric_learning_v7/rounds/candidate_runs.jsonl \
        --selection-output rubric_learning_v7/rounds/candidate_selection.jsonl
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

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rubric_learning_v7.orchestrator.candidate_selector import (
    DEFAULT_GATE_SCORE,
    select_best_candidate,
)
from rubric_learning_v7.orchestrator.judge_one import judge_one
from rubric_learning_v7.validators.candidate_group_validator import (
    load_candidate_groups,
    validate_candidate_group,
)

DP15 = "DP15_minimal_edit"
WRITE_LOCK = threading.Lock()

# Matches the v6 runner default; each judge_one is itself internally concurrent,
# so raising this multiplies MLLM pressure rather than adding linear speedup.
DEFAULT_WORKERS = int(os.environ.get("CASE_WORKERS", "3"))


def _row_is_complete(row: dict) -> bool:
    """True only for a usable aggregate that includes the DP15 ranking key."""
    if row.get("error"):
        return False
    result = row.get("result") or {}
    if result.get("error"):
        return False
    agg = result.get("aggregated") or {}
    if agg.get("verdict") in (None, "errored"):
        return False
    scores = agg.get("dp_scores") or {}
    return DP15 in scores


def _load_done(output: Path) -> set:
    done = set()
    if not output.exists():
        return done
    for line in open(output):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if _row_is_complete(row):
            done.add((row.get("group_id"), row.get("candidate_id")))
    return done


def _write_row(output: Path, row: dict) -> None:
    with WRITE_LOCK:
        with open(output, "a") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _run_one(group: dict, candidate: dict, output: Path, args) -> dict:
    row = {
        "group_id": group["group_id"],
        "candidate_id": candidate["candidate_id"],
        # Carried so candidate_selector can verify the scored result really
        # belongs to this group rather than trusting positional alignment.
        "source_uid": group["source_uid"],
        "instruction": group["instruction"],
        "src_path": group["src_path"],
        "tgt_path": candidate["tgt_path"],
    }
    started = time.time()
    try:
        row["result"] = judge_one(
            uid=f"{group['group_id']}::{candidate['candidate_id']}",
            op=group.get("op") or "",
            instruction=group["instruction"],
            src_path=group["src_path"],
            tgt_path=candidate["tgt_path"],
            engine=args.engine,
            judge_engine=args.judge_engine,
            detector_engine=args.detector_engine,
            all_engine=args.all_engine,
            verbose=False,
        )
    except Exception as exc:  # noqa: BLE001 - a failed candidate must not kill the sweep
        row["error"] = f"{type(exc).__name__}: {exc}"
    row["elapsed"] = round(time.time() - started, 2)

    _write_row(output, row)
    return row


def _rows_by_group(output: Path) -> dict:
    by_group: dict = {}
    if not output.exists():
        return by_group
    for line in open(output):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if _row_is_complete(row):
            # Later complete rows win, so a retry supersedes an earlier attempt.
            by_group.setdefault(row["group_id"], {})[row["candidate_id"]] = row
    return by_group


def write_selection(groups: list, output: Path, selection_output: Path,
                    gate_score: int) -> dict:
    """Apply two-stage selection to whatever complete rows exist on disk."""
    by_group = _rows_by_group(output)
    stats = {"groups": 0, "selected": 0, "no_qualified": 0, "incomplete": 0}

    selection_output.parent.mkdir(parents=True, exist_ok=True)
    with open(selection_output, "w") as handle:
        for group in groups:
            scored = list(by_group.get(group["group_id"], {}).values())
            if len(scored) < len(group["candidates"]):
                # Selecting from a partial group would compare a candidate
                # against an absent rival and call it a winner.
                stats["incomplete"] += 1
                continue
            decision = select_best_candidate(group, scored, gate_score=gate_score)
            stats["groups"] += 1
            if decision["selected_candidate_id"] is None:
                stats["no_qualified"] += 1
            else:
                stats["selected"] += 1
            handle.write(json.dumps(decision, ensure_ascii=False) + "\n")
    return stats


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--selection-output", type=Path, default=None)
    parser.add_argument("--group-id", action="append", default=None,
                        help="run only these group ids (repeatable)")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--gate-score", type=int, default=DEFAULT_GATE_SCORE)
    parser.add_argument("--skip-path-check", action="store_true",
                        help="skip image existence validation")
    parser.add_argument("--engine", default=None)
    parser.add_argument("--judge-engine", default=None)
    parser.add_argument("--detector-engine", default=None)
    parser.add_argument("--all-engine", default=None)
    parser.add_argument("--select-only", action="store_true",
                        help="re-run selection over existing rows, no MLLM calls")
    args = parser.parse_args(argv)

    groups = load_candidate_groups(args.manifest)

    errors: list = []
    for group in groups:
        errors.extend(validate_candidate_group(
            group, check_paths=not args.skip_path_check, require_labels=False,
        ))
    if errors:
        print("Invalid manifest:\n" + "\n".join(errors), file=sys.stderr)
        return 2

    if args.group_id:
        wanted = set(args.group_id)
        groups = [g for g in groups if g["group_id"] in wanted]
        missing = wanted - {g["group_id"] for g in groups}
        if missing:
            print(f"unknown group id(s): {sorted(missing)}", file=sys.stderr)
            return 2
    if args.limit is not None:
        groups = groups[: args.limit]

    selection_output = args.selection_output or args.output.with_name(
        args.output.stem + "_selection.jsonl"
    )

    if not args.select_only:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        done = _load_done(args.output)

        jobs = [
            (group, candidate)
            for group in groups
            for candidate in group["candidates"]
            if (group["group_id"], candidate["candidate_id"]) not in done
        ]
        total = len(jobs)
        print(f"candidate run: {len(groups)} group(s), {total} candidate(s) pending "
              f"({len(done)} already complete), workers={args.workers}", flush=True)

        completed = 0
        if total:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = {
                    pool.submit(_run_one, g, c, args.output, args): (g, c)
                    for g, c in jobs
                }
                for future in as_completed(futures):
                    g, c = futures[future]
                    completed += 1
                    row = future.result()
                    agg = (row.get("result") or {}).get("aggregated") or {}
                    status = row.get("error") or (
                        f"{agg.get('verdict')} min={agg.get('min_score')} "
                        f"dp15={(agg.get('dp_scores') or {}).get(DP15, {}).get('score')}"
                    )
                    print(f"[{completed}/{total}] {g['group_id']}/{c['candidate_id']} "
                          f"-> {status} ({row['elapsed']}s)", flush=True)

    stats = write_selection(groups, args.output, selection_output, args.gate_score)
    print()
    print(f"selection written -> {selection_output}")
    print(f"  groups decided:    {stats['groups']}")
    print(f"    selected:        {stats['selected']}")
    print(f"    no qualified:    {stats['no_qualified']}")
    print(f"  groups incomplete: {stats['incomplete']} (skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())