"""Build merged candidate pool.

Steps:
  1. Load hc_keep.jsonl (rule-keep) → 25,657 records, take hc_pre_category /
     hc_pre_operation_type as the canonical (_category, _operation_type).
  2. Load hc_mini_labeled.jsonl, keep is_human_centric=true (no _error),
     take hc_llm.category / hc_llm.operation_type.
  3. Apply DROP_RULES from config.py:
       drop omniedit/original × face_edit
       drop hqedit/edit (all ops)
  4. Reattach edit_type from unified_instructions.jsonl by uid (PICO has it,
     others may be null).
  5. Write data/merged_pool.jsonl (one record per line; full pool).
  6. Group by _operation_type and write outputs/<op>/all.jsonl per op.
  7. Write outputs/_summary.tsv with per-op counts.

Each record in the output:
  {
    "uid":              "...",
    "source_subset":    "pico/sft" | "omniedit/original" | ...,
    "instruction":      "...",
    "_category":        "face_edit" | ...,
    "_operation_type":  "face_edit" | ...,
    "edit_type":        str | null,           # PICO-only, from unified
    "src_path":         "pico_image_download/outputs/oi_all/images/<uid>.jpg" | ...,
    "_stage":           "rule_keep" | "llm_labeled",
    "is_multi_turn":    bool,
    "turn_index":       int | null
  }
"""

import argparse
import json
import logging
import os
from collections import Counter
from pathlib import Path

# Local import: works whether run as `python -m src.build_merged_pool`
# or `python src/build_merged_pool.py`.
try:
    from . import config as cfg
except ImportError:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import config as cfg


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def stream_jsonl(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def normalize_keep(rec):
    return {
        "uid":             rec.get("uid"),
        "source_subset":   rec.get("source_subset"),
        "instruction":     rec.get("instruction"),
        "_category":       rec.get("hc_pre_category"),
        "_operation_type": rec.get("hc_pre_operation_type"),
        "_stage":          "rule_keep",
        "is_multi_turn":   bool(rec.get("is_multi_turn")),
        "turn_index":      rec.get("turn_index"),
    }


def normalize_labeled(rec):
    hc = rec.get("hc_llm") or {}
    if "_error" in hc:
        return None
    if not hc.get("is_human_centric"):
        return None
    return {
        "uid":             rec.get("uid"),
        "source_subset":   rec.get("source_subset"),
        "instruction":     rec.get("instruction"),
        "_category":       hc.get("category"),
        "_operation_type": hc.get("operation_type"),
        "_stage":          "llm_labeled",
        "is_multi_turn":   bool(rec.get("is_multi_turn")),
        "turn_index":      rec.get("turn_index"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep",     default="../filter_user_text_experiments/data/output/01_rule_filter/hc_keep.jsonl")
    ap.add_argument("--labeled",  default="../filter_user_text_experiments/data/output/03_llm_filter/hc_mini_labeled.jsonl")
    ap.add_argument("--unified",  default="../filter_user_text_experiments/data/input/unified_instructions.jsonl")
    ap.add_argument("--out",      default="data/merged_pool.jsonl")
    ap.add_argument("--out_per_op_dir", default="outputs",
                    help="dir to write outputs/<op>/all.jsonl + _summary.tsv")
    ap.add_argument("--check_src", action="store_true",
                    help="verify each src_path exists on disk; if missing, set src_path=null but keep record")
    args = ap.parse_args()

    log.info("loading hc_keep ...")
    pool = []
    seen_uids = set()
    n_keep = 0
    for rec in stream_jsonl(args.keep):
        norm = normalize_keep(rec)
        if not norm["uid"] or not norm["instruction"]:
            continue
        if norm["uid"] in seen_uids:
            continue
        seen_uids.add(norm["uid"])
        pool.append(norm)
        n_keep += 1
    log.info("  hc_keep: %d records", n_keep)

    log.info("loading hc_mini_labeled (HC=true only) ...")
    n_lab = 0
    n_lab_dup_uid = 0
    for rec in stream_jsonl(args.labeled):
        norm = normalize_labeled(rec)
        if norm is None:
            continue
        if not norm["uid"] or not norm["instruction"]:
            continue
        if norm["uid"] in seen_uids:
            n_lab_dup_uid += 1
            continue
        seen_uids.add(norm["uid"])
        pool.append(norm)
        n_lab += 1
    log.info("  hc_mini_labeled (kept): %d records  (skipped %d uid-collisions)",
             n_lab, n_lab_dup_uid)
    log.info("  pre-filter pool size: %d", len(pool))

    log.info("applying drop rules (SAMPLING_FILTER_DECISION §1) ...")
    n_drop_op = 0
    n_drop_subset = 0
    kept = []
    for r in pool:
        if cfg.is_dropped(r["source_subset"], r["_operation_type"]):
            if r["source_subset"] == "hqedit/edit":
                n_drop_subset += 1
            else:
                n_drop_op += 1
            continue
        kept.append(r)
    log.info("  dropped omni/original × face_edit: %d", n_drop_op)
    log.info("  dropped hqedit/edit (all):         %d", n_drop_subset)
    log.info("  post-filter pool size:             %d", len(kept))

    log.info("attaching src_path ...")
    n_unmapped = 0
    for r in kept:
        sp = cfg.src_path_for(r["uid"], r["source_subset"])
        if sp is None:
            n_unmapped += 1
        r["src_path"] = sp
    if n_unmapped:
        log.warning("  %d records had no subset_dir mapping (src_path=null)",
                    n_unmapped)

    if args.check_src:
        log.info("checking src_path existence on disk ...")
        n_missing = 0
        for r in kept:
            if r["src_path"] and not os.path.exists(r["src_path"]):
                r["src_path"] = None
                n_missing += 1
        log.info("  src_path missing on disk: %d", n_missing)

    log.info("attaching edit_type from unified_instructions.jsonl ...")
    needed_uids = {r["uid"] for r in kept}
    edit_type_by_uid = {}
    for rec in stream_jsonl(args.unified):
        u = rec.get("uid")
        if u in needed_uids:
            et = rec.get("edit_type")
            if et is not None:
                edit_type_by_uid[u] = et
            if len(edit_type_by_uid) == len(needed_uids):
                break
    log.info("  edit_type filled for %d / %d records (PICO has, others null)",
             len(edit_type_by_uid), len(kept))
    for r in kept:
        r["edit_type"] = edit_type_by_uid.get(r["uid"])

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    log.info("writing merged_pool: %s", args.out)
    with open(args.out, "w", encoding="utf-8") as fout:
        for r in kept:
            fout.write(json.dumps(r, ensure_ascii=False))
            fout.write("\n")

    log.info("grouping by _operation_type → per-op all.jsonl ...")
    out_per_op_dir = Path(args.out_per_op_dir)
    out_per_op_dir.mkdir(parents=True, exist_ok=True)
    by_op = {}
    for r in kept:
        op = r["_operation_type"] or "unknown"
        by_op.setdefault(op, []).append(r)
    for op, recs in by_op.items():
        d = out_per_op_dir / op
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "all.jsonl", "w", encoding="utf-8") as fout:
            for r in recs:
                fout.write(json.dumps(r, ensure_ascii=False))
                fout.write("\n")
        log.info("  %-25s %7d -> %s/all.jsonl", op, len(recs), d)

    summary_path = out_per_op_dir / "_summary.tsv"
    log.info("writing summary: %s", summary_path)
    sorted_ops = sorted(by_op.items(), key=lambda kv: -len(kv[1]))
    with open(summary_path, "w", encoding="utf-8") as fout:
        fout.write("operation_type\tn\tpct\n")
        total = sum(len(v) for v in by_op.values())
        for op, recs in sorted_ops:
            fout.write("{}\t{}\t{:.2f}%\n".format(op, len(recs), 100.0 * len(recs) / total))
        fout.write("TOTAL\t{}\t100.00%\n".format(total))

    log.info("=" * 60)
    log.info("DONE")
    log.info("  merged_pool:  %s   (%d records)", args.out, len(kept))
    log.info("  per-op dir:   %s/", out_per_op_dir)


if __name__ == "__main__":
    main()
