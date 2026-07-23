"""Scan outputs/<op>/{tgt/<uid>.png, all.jsonl} and emit a flat index.json
for the annotation HTML to consume.

Each entry: {uid, op, src_path, tgt_path, instruction, source_subset,
            judge: optional gpt-5.4 score if judge.jsonl exists}

Usage:
  python -m src.build_review_index --root outputs --out review/index.json
  # or limit
  python -m src.build_review_index --root outputs --out review/index.json \\
      --per_op 30 --ops face_edit,age_gender
"""

import argparse
import glob
import json
import logging
import os
import random
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def load_jsonl_index(path):
    """uid -> record."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                if "uid" in r:
                    out[r["uid"]] = r
            except json.JSONDecodeError:
                continue
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="outputs",
                    help="dir holding <op>/all.jsonl + <op>/tgt/")
    ap.add_argument("--out",  default="review/index.json")
    ap.add_argument("--ops",  default="",
                    help="comma-separated; default = all ops")
    ap.add_argument("--per_op", type=int, default=0,
                    help="cap per-op samples (0 = all). Random sample of "
                         "available tgt pngs.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--web_root", default=".",
                    help="prefix for src/tgt paths in the JSON, relative to "
                         "wherever annotate.html will be served from")
    args = ap.parse_args()

    root = Path(args.root)
    if args.ops:
        op_dirs = [root / op for op in args.ops.split(",") if op]
    else:
        op_dirs = sorted([d for d in root.iterdir() if d.is_dir()])
    op_dirs = [d for d in op_dirs if (d / "all.jsonl").exists()]

    rng = random.Random(args.seed)
    by_op = {}
    counts = {}

    for d in op_dirs:
        op = d.name
        all_uids = load_jsonl_index(d / "all.jsonl")
        tgt_dir = d / "attempts" / "generator" / "gpt-image-2" / "round0" / "png"
        if not tgt_dir.exists():
            counts[op] = 0
            continue
        # tgt png list
        pngs = sorted(p for p in tgt_dir.glob("*.png"))
        rng.shuffle(pngs)
        if args.per_op:
            pngs = pngs[:args.per_op]
        # judge scores if present (from claude-sonnet-4-6 round0)
        judge_path = d / "attempts" / "judger" / "claude-sonnet-4-6" / "round0" / "judge.jsonl"
        judge_idx = load_jsonl_index(judge_path)

        op_entries = []
        for png in pngs:
            uid = png.stem
            rec = all_uids.get(uid)
            if not rec:
                continue
            src = rec.get("src_path")
            if not src or not os.path.exists(src):
                if src and not src.startswith("/"):
                    candidate = "/home/featurize/work/t2i_10_concept_grounded_face_edit/" + src
                    if os.path.exists(candidate):
                        src = candidate
                    else:
                        continue
                else:
                    continue
            entry = {
                "uid":           uid,
                "op":            op,
                "src_path":      src,
                "tgt_path":      str(png),
                "instruction":   rec.get("instruction"),
                "source_subset": rec.get("source_subset"),
                "edit_type":     rec.get("edit_type"),
            }
            j = judge_idx.get(uid)
            if j and j.get("status") == "ok":
                entry["judge"] = {
                    "model":    "claude-sonnet-4-6",
                    "round":    "round0",
                    "scores":   j.get("scores"),
                    "weighted": j.get("weighted"),
                    "verdict":  j.get("verdict"),
                    "reason":   j.get("reason"),
                }
            op_entries.append(entry)
        by_op[op] = op_entries
        counts[op] = len(op_entries)
        log.info("[%s] %d entries", op, len(op_entries))

    # Interleave: A1, B1, C1, ..., A2, B2, C2, ...
    # so when scrolling top-to-bottom every op is seen first.
    entries = []
    op_names = sorted(by_op)
    max_len = max((len(by_op[o]) for o in op_names), default=0)
    for i in range(max_len):
        for op in op_names:
            arr = by_op[op]
            if i < len(arr):
                entries.append(arr[i])

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=0)
    log.info("wrote %s with %d total entries", out_path, len(entries))


if __name__ == "__main__":
    main()
