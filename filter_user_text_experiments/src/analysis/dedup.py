# encoding=utf-8
"""Deduplicate a scored JSONL file: keep latest record per uid; if any
non-error version exists for a uid, prefer it.

Usage:
    python -m src.analysis.dedup data/scored_pico_sft.jsonl [--inplace]
    python -m src.analysis.dedup data/*.jsonl --inplace
"""

import argparse
import json
import os
import shutil


def has_error(rec):
    s = rec.get("llm_score") or {}
    return "_error" in s


def dedup(path, inplace):
    by_uid = {}
    n_in = 0
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            n_in += 1
            rec = json.loads(line)
            uid = rec.get("uid")
            if not uid:
                continue
            prev = by_uid.get(uid)
            if prev is None:
                by_uid[uid] = rec
                continue
            # prefer non-error; if both same status, keep latest (this one)
            if has_error(prev) and not has_error(rec):
                by_uid[uid] = rec
            elif not has_error(prev) and has_error(rec):
                pass  # keep old
            else:
                by_uid[uid] = rec  # latest

    out_path = path if inplace else path + ".dedup.jsonl"
    if inplace:
        shutil.copyfile(path, path + ".bak")

    with open(out_path, "w") as f:
        for rec in by_uid.values():
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"[DEDUP] {path}: {n_in} -> {len(by_uid)}  ({'inplace' if inplace else out_path})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--inplace", action="store_true",
                    help="rewrite the file (backup at .bak)")
    args = ap.parse_args()
    for p in args.files:
        if not os.path.exists(p):
            print(f"[SKIP] missing: {p}")
            continue
        dedup(p, args.inplace)


if __name__ == "__main__":
    main()
