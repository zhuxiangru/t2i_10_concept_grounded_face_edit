"""Collect failed uids per op into failed_final.jsonl, round-aware.

Reads:
  outputs/<op>/all.jsonl                                              (full pool)
  data/b2_<op>.jsonl  or  data/b3_<op>.jsonl                          (sampled)
  outputs/<op>/random_0_10.jsonl                                      (b1 smoke)
  outputs/<op>/attempts/generator/gpt-image-2/round*/png/<uid>.png    (success per round)
  outputs/<op>/attempts/generator/gpt-image-2/round*/errors.jsonl     (failures per round)

The "expected" uid set per op = b1 smoke uids ∪ b2-or-b3 uids (the ones we
actually scheduled for generation), not the full all.jsonl pool.

For each expected uid with NO png across any round, emit one line in
  outputs/<op>/attempts/generator/gpt-image-2/failed_final.jsonl
with:
  {uid, source_subset, _category, _operation_type, edit_type, src_path,
   instruction, attempts: [{round, status, http_code, error}, ...],
   n_attempts}

Usage:
  python -m src.collect_failed --root outputs --data_dir data
  python -m src.collect_failed --ops face_edit,age_gender
"""

import argparse
import json
import logging
import os
from collections import defaultdict
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

B2_OPS = {"age_gender", "body_edit", "face_edit"}


def load_jsonl(path):
    """Yield each parsed object."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def expected_uids_for(op, op_dir, data_dir):
    """Return the set of uids that were actually scheduled for generation.
    Combines b1 smoke (random_0_10.jsonl) + b2/b3 sampled jsonl.
    """
    uids = set()
    # b1 smoke
    smoke = op_dir / "random_0_10.jsonl"
    for r in load_jsonl(smoke):
        if r.get("uid"):
            uids.add(r["uid"])
    # b2 or b3
    bx = data_dir / (("b2_" if op in B2_OPS else "b3_") + op + ".jsonl")
    for r in load_jsonl(bx):
        if r.get("uid"):
            uids.add(r["uid"])
    return uids


def collect_op(op_dir, data_dir):
    """For one op, scan all rounds and emit failed_final.jsonl.

    Returns (n_total_expected, n_failed, n_attempts).
    """
    op = op_dir.name

    # 1. Load full pool from all.jsonl (for record metadata)
    records = {}
    for r in load_jsonl(op_dir / "all.jsonl"):
        if r.get("uid"):
            records[r["uid"]] = r

    # 2. Determine the expected set (b1 smoke ∪ b2-or-b3)
    expected = expected_uids_for(op, op_dir, data_dir)
    if not expected:
        log.warning("[%s] no expected uids found, skipping", op)
        return 0, 0, 0

    # 3. Find generator/<model>/ subdirs
    gen_root = op_dir / "attempts" / "generator"
    if not gen_root.exists():
        log.warning("[%s] no attempts/generator/, skipping", op)
        return len(expected), len(expected), 0

    done_uids = set()
    attempts_by_uid = defaultdict(list)

    for model_dir in sorted(gen_root.iterdir()):
        if not model_dir.is_dir():
            continue
        model = model_dir.name
        for round_dir in sorted(model_dir.iterdir()):
            if not round_dir.is_dir() or not round_dir.name.startswith("round"):
                continue
            round_label = round_dir.name

            png_dir = round_dir / "png"
            if png_dir.exists():
                for p in png_dir.glob("*.png"):
                    done_uids.add(p.stem)

            for err in load_jsonl(round_dir / "errors.jsonl"):
                uid = err.get("uid")
                if not uid:
                    continue
                attempts_by_uid[uid].append({
                    "round":     round_label,
                    "model":     model,
                    "status":    err.get("status"),
                    "http_code": err.get("http_code"),
                    "error":     (err.get("error") or "")[:300],
                })

    # 4. Failed = expected and no png across any round
    failed_uids = [uid for uid in expected if uid not in done_uids]

    # 5. Write failed_final.jsonl
    primary_model = "gpt-image-2"
    out_path = gen_root / primary_model / "failed_final.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for uid in sorted(failed_uids):
            rec = records.get(uid)
            if not rec:
                continue
            rec = rec.copy()
            rec["attempts"]   = attempts_by_uid.get(uid, [])
            rec["n_attempts"] = len(rec["attempts"])
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    n_total    = len(expected)
    n_failed   = len(failed_uids)
    n_attempts = sum(len(v) for v in attempts_by_uid.values())
    log.info("[%-25s] failed=%-5d / %-5d  (attempts logged: %d)  -> %s",
             op, n_failed, n_total, n_attempts, out_path)
    return n_total, n_failed, n_attempts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="outputs")
    ap.add_argument("--data_dir", default="data")
    ap.add_argument("--ops",  default="",
                    help="comma-separated ops; default = all")
    args = ap.parse_args()

    root = Path(args.root)
    data_dir = Path(args.data_dir)
    if args.ops:
        op_dirs = [root / op for op in args.ops.split(",") if op]
    else:
        op_dirs = sorted([d for d in root.iterdir() if d.is_dir()])
    op_dirs = [d for d in op_dirs if (d / "all.jsonl").exists()]

    total_total = total_failed = total_attempts = 0
    for d in op_dirs:
        nt, nf, na = collect_op(d, data_dir)
        total_total += nt
        total_failed += nf
        total_attempts += na

    log.info("=" * 60)
    log.info("DONE")
    log.info("  total expected uids:     %d", total_total)
    log.info("  total failed:            %d (%.2f%%)",
             total_failed, 100.0 * total_failed / max(total_total, 1))
    log.info("  total attempts logged:   %d", total_attempts)


if __name__ == "__main__":
    main()

