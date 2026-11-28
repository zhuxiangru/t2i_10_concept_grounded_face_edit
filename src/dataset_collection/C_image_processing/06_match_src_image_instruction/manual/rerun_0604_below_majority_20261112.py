#!/usr/bin/env python3
"""Retry the three failed 16-row 06/04 runs with a replacement fix model."""
import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import rerun_0604_low_votes_20261111 as base

ROOT = Path(__file__).resolve().parents[1]
REJUDGE = ROOT / "manual/rejudge_below_majority_0604_20261111/results.jsonl"
PRIOR_RUN = ROOT / "manual/rerun_0604_low_votes_20261111"
WORK = ROOT / "manual/rerun_0604_below_majority_20261112"
RETRY_WORK = ROOT / "manual/rerun_0604_below_majority_20261112_qwen_fix"
MODELS = ["qwen3.8-flash", "MiniMax-M3.1-Flash", "gpt-6-sol"]
FIX_MODEL = "qwen3.8-flash"


def prepare():
    selected = {row["uid"]: row for row in base.load_jsonl(REJUDGE)}
    if len(selected) != 16:
        raise ValueError(f"expected 16 unique review results, got {len(selected)}")
    prior_ids = {row["uid"]: row for row in base.load_jsonl(PRIOR_RUN / "ids.jsonl")}
    initial_manifest = {row["uid"] for row in base.load_jsonl(WORK / "manifest.jsonl")}
    failed = {row["uid"] for row in base.load_jsonl(WORK / "apply_errors.jsonl")}
    if len(initial_manifest) != 13 or len(failed) != 3 or initial_manifest | failed != set(selected):
        raise ValueError("the initial 16-row run must contain 13 applied rows and 3 errors")

    rows = []
    found = set()
    for source in sorted({Path(row["source_file"]) for row in selected.values()}):
        for record in base.load_jsonl(source):
            uid = record["uid"]
            if uid not in selected:
                continue
            review = selected[uid]
            prior = prior_ids[uid]
            if (uid not in failed or review["source_file"] != str(source)
                    or prior["source_file"] != str(source) or review["dataset"] != prior["dataset"]):
                continue
            found.add(uid)
            rows.append({
                "uid": uid,
                "dataset": prior["dataset"],
                "source_file": str(source),
                "record": record,
                "source_record_sha256": base.digest(record),
                "recheck_pass_votes": prior["recheck_pass_votes"],
            })
    if found != failed:
        raise ValueError(f"missing failed UIDs: {failed - found}")
    return sorted(rows, key=lambda row: row["uid"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "run", "apply"])
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")

    rows = prepare()
    if args.mode == "prepare":
        print(json.dumps({"prepared": len(rows), "models": MODELS,
                          "fix_model": FIX_MODEL}, ensure_ascii=False))
        return

    base.WORK = RETRY_WORK
    base.REVIEW_MODELS = MODELS
    base.FIX_MODEL = FIX_MODEL
    if args.mode == "run":
        import importlib
        module = importlib.import_module("src.04_judge_and_fix_forward")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(base.run_one, module, row): row["uid"] for row in rows}
            for future in as_completed(futures):
                state = future.result()
                print(json.dumps({"completed_uid": state["uid"],
                                  "status": state["status"],
                                  "verdict": state.get("final_verdict")}, ensure_ascii=False), flush=True)
        statuses = Counter(base.load_jsonl(base.checkpoint(row["uid"]))[0]["status"] for row in rows)
        print(json.dumps({"total": len(rows), "statuses": dict(statuses)}, ensure_ascii=False))
    else:
        base.apply(rows)


if __name__ == "__main__":
    main()
