#!/usr/bin/env python3
"""Rerun 06/04 for the 1/3 and 0/3 cohort, then replace matching records."""
import argparse
import hashlib
import importlib
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
RECHECK = ROOT / "manual/recheck_low_votes_20261111"
WORK = ROOT / "manual/rerun_0604_low_votes_20261111"
OUTPUT_ROOT = ROOT / "outputs/04_judge_and_fix_forward"
DATA_ROOT = ROOT.parents[3] / "data/source_image_download"
REVIEW_MODELS = ["qwen3.8-flash", "MiniMax-M3.1-Flash", "gemini-3.8-flash"]
FIX_MODEL = "gpt-6-luna"
MAX_FIX_RETRIES = 3


def atomic_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.new")
    temp.write_bytes(content)
    os.replace(temp, path)


def load_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def checkpoint(uid):
    return WORK / "checkpoints" / (hashlib.sha256(uid.encode()).hexdigest() + ".json")


def image_path(dataset, record):
    root = (DATA_ROOT / "pico_download/outputs/source_images" if dataset == "pico"
            else DATA_ROOT / "imgedit_download/outputs")
    ref = ((record.get("local_images") or {}).get("real_image_ref")
           or record.get("real_image_ref")
           or (record.get("local_images") or {}).get("src_image_ref"))
    if not ref:
        raise ValueError(f"{record['uid']}: no source image reference")
    from image_paths import resolve_image_path
    return resolve_image_path(root, ref)


def prepare():
    candidates = {}
    for row in load_jsonl(RECHECK / "results.jsonl"):
        if not row["complete"] or row["pass_votes"] > 1:
            continue
        if row["uid"] in candidates:
            raise ValueError(f"duplicate recheck UID: {row['uid']}")
        candidates[row["uid"]] = row
    if len(candidates) != 542:
        raise ValueError(f"expected 542 low-vote rows, found {len(candidates)}")

    rows = []
    found = set()
    for source in sorted({Path(row["source_file"]) for row in candidates.values()}):
        for record in load_jsonl(source):
            uid = record["uid"]
            if uid not in candidates:
                continue
            if candidates[uid]["source_file"] != str(source):
                raise ValueError(f"source mismatch: {uid}")
            if record.get("forward_info", {}).get("summary", {}).get("instruction") != candidates[uid]["instruction"]:
                raise ValueError(f"instruction mismatch: {uid}")
            found.add(uid)
            rows.append({"uid": uid, "dataset": candidates[uid]["dataset"],
                         "source_file": str(source), "record": record,
                         "source_record_sha256": digest(record),
                         "recheck_pass_votes": candidates[uid]["pass_votes"]})
    if found != set(candidates):
        raise ValueError(f"missing source records: {len(set(candidates) - found)}")
    if len({row["uid"] for row in rows}) != len(rows):
        raise ValueError("duplicate source UID")
    rows.sort(key=lambda row: row["uid"])
    atomic_bytes(WORK / "ids.jsonl", "".join(json.dumps({k: row[k] for k in
        ("uid", "dataset", "source_file", "recheck_pass_votes")}, ensure_ascii=False) + "\n"
        for row in rows).encode())
    atomic_bytes(WORK / "preparation.json", (json.dumps({
        "total": len(rows), "by_dataset": dict(Counter(row["dataset"] for row in rows)),
        "by_vote": dict(Counter(f"{row['recheck_pass_votes']}/3" for row in rows)),
        "review_models": REVIEW_MODELS, "fix_model": FIX_MODEL,
        "max_fix_retries": MAX_FIX_RETRIES,
    }, ensure_ascii=False, indent=2) + "\n").encode())
    return rows


def run_one(module, row):
    path = checkpoint(row["uid"])
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("source_record_sha256") != row["source_record_sha256"]:
            raise ValueError(f"checkpoint source mismatch: {row['uid']}")
        if state.get("status") == "ok":
            return state
    else:
        state = {"uid": row["uid"], "dataset": row["dataset"],
                 "source_file": row["source_file"],
                 "source_record_sha256": row["source_record_sha256"],
                 "status": "running"}
    try:
        record = row["record"]
        forward_info = module.process_one_record(
            record["uid"], record["instructions"], record["classify_info"]["categories"],
            image_path(row["dataset"], record), REVIEW_MODELS, FIX_MODEL, MAX_FIX_RETRIES)
        state.update({"status": "ok", "forward_info": forward_info,
                      "final_verdict": forward_info["summary"]["forward_verdict"],
                      "fix_attempts": forward_info["summary"]["fix_attempts"]})
        state.pop("error", None)
    except Exception as exc:
        state.update({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
    atomic_bytes(path, (json.dumps(state, ensure_ascii=False) + "\n").encode())
    return state


def apply(rows):
    by_uid = {}
    errors = []
    for row in rows:
        state_path = checkpoint(row["uid"])
        if not state_path.exists():
            errors.append({"uid": row["uid"], "error": "missing checkpoint"})
            continue
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("status") != "ok":
            errors.append({"uid": row["uid"], "error": state.get("error", "not complete")})
            continue
        by_uid[row["uid"]] = state
    atomic_bytes(WORK / "apply_errors.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in errors).encode())

    grouped = {}
    rows = [row for row in rows if row["uid"] in by_uid]
    for row in rows:
        grouped.setdefault(row["source_file"], {})[row["uid"]] = row
    rendered = {}
    manifest = []
    for source_name, wanted in grouped.items():
        source = Path(source_name)
        original = source.read_bytes()
        output_lines = []
        found = set()
        for line in original.decode("utf-8").splitlines():
            record = json.loads(line)
            row = wanted.get(record["uid"])
            if row is None:
                output_lines.append(line)
                continue
            found.add(record["uid"])
            state = by_uid[record["uid"]]
            updated = dict(record)
            updated["forward_info"] = state["forward_info"]
            output_lines.append(json.dumps(updated, ensure_ascii=False))
            manifest.append({"uid": record["uid"], "dataset": row["dataset"],
                             "source_file": source_name,
                             "recheck_pass_votes": row["recheck_pass_votes"],
                             "new_forward_verdict": state["final_verdict"],
                             "fix_attempts": state["fix_attempts"],
                             "instruction_changed": int(
                                 record["forward_info"]["summary"]["instruction"] !=
                                 state["forward_info"]["summary"]["instruction"])})
        if found != set(wanted):
            raise ValueError(f"missing UIDs in {source}: {len(set(wanted) - found)}")
        rendered[source] = (original, ("\n".join(output_lines) + "\n").encode("utf-8"))

    # Validate all files before touching production.
    for source, (original, _) in rendered.items():
        if source.read_bytes() != original:
            raise ValueError(f"source changed during apply: {source}")
    for source, (original, output) in rendered.items():
        backup = WORK / "backup" / source.relative_to(OUTPUT_ROOT)
        if backup.exists() and backup.read_bytes() != original:
            raise ValueError(f"backup differs: {backup}")
        if not backup.exists():
            atomic_bytes(backup, original)
        atomic_bytes(source, output)
    atomic_bytes(WORK / "manifest.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in manifest).encode())
    summary = {"updated": len(manifest), "skipped_errors": len(errors), "source_files_updated": len(rendered),
               "by_dataset": dict(Counter(x["dataset"] for x in manifest)),
               "new_verdict": dict(Counter(x["new_forward_verdict"] for x in manifest)),
               "instruction_changed": sum(x["instruction_changed"] for x in manifest),
               "production_modified": True}
    atomic_bytes(WORK / "summary.json", (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps(summary, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "run", "apply"])
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    rows = prepare()
    if args.mode == "prepare":
        print(json.dumps({"prepared": len(rows)}, ensure_ascii=False)); return
    module = importlib.import_module("src.04_judge_and_fix_forward")
    if args.mode == "run":
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(run_one, module, row) for row in rows]
            for n, future in enumerate(as_completed(futures), 1):
                state = future.result()
                if n % 25 == 0:
                    print(json.dumps({"completed": n, "total": len(rows), "uid": state["uid"]}), flush=True)
    else:
        apply(rows)


if __name__ == "__main__":
    main()
