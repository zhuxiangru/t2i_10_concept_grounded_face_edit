# encoding=utf-8
"""Sample N human-centric records for smoke pipeline.

Combines:
  data/output/01_rule_filter/hc_keep.jsonl            — rule-keep records (category pre-filled)
  data/output/03_llm_filter/hc_mini_labeled.jsonl — LLM-labeled records (may have
                                  is_human_centric=true/false)

Selects only records that:
  (1) are human-centric (rule-keep OR llm says true)
  (2) have a downloadable src image (pico/* only — Flickr URL or absolute http)

Applies UNIFORM sampling across category (equal quota per category that
has pool > 0). Jay's requirement is diversity, not priority weighting.

Usage:
    python -m src.sample.sample_for_smoke \
        --keep data/output/01_rule_filter/hc_keep.jsonl \
        --labeled data/output/03_llm_filter/hc_mini_labeled.jsonl \
        --n 200 \
        --out data/smoke_200.jsonl
"""

import argparse
import json
import logging
import random
from collections import Counter, defaultdict
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# downloadable-image subsets (per FILTERING_PLAN §7)
DOWNLOADABLE_SUBSETS = {"pico/sft", "pico/preference", "pico/multi-turn"}


def _has_url(rec):
    """Whether we can fetch the src image directly."""
    sub = rec.get("source_subset", "")
    if sub not in DOWNLOADABLE_SUBSETS:
        return False
    s = rec.get("src_image_ref") or ""
    return s.startswith("http")


def load_keep(path):
    """rule-keep records carry `hc_pre_category` + `hc_pre_operation_type`;
    treat as human-centric. Both fields are projected into the unified
    `_category` / `_operation_type` slots used by downstream sampling/filtering."""
    out = []
    if not Path(path).exists():
        log.info(f"skip missing: {path}")
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            rec["_category"] = rec.get("hc_pre_category")
            rec["_operation_type"] = rec.get("hc_pre_operation_type")
            rec["_source_stage"] = "rule_keep"
            out.append(rec)
    return out


def load_labeled(path):
    """labeled records: keep only is_human_centric=true."""
    out = []
    if not Path(path).exists():
        log.info(f"skip missing: {path}")
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            hc = rec.get("hc_llm") or {}
            if "_error" in hc:
                continue
            if not hc.get("is_human_centric"):
                continue
            rec["_category"] = hc.get("category")
            rec["_operation_type"] = hc.get("operation_type")
            rec["_person_scope"] = hc.get("person_scope")
            rec["_demographic_hints"] = hc.get("demographic_hints")
            rec["_source_stage"] = "llm_pending"
            out.append(rec)
    return out


def merge_with_unified(records, unified_path):
    """Re-attach src_image_ref/raw from the unified file (rule_keep already
    has it, but labeled records were stripped)."""
    needed = {r["uid"] for r in records}
    by_uid = {}
    with open(unified_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec["uid"] in needed:
                by_uid[rec["uid"]] = rec
                if len(by_uid) == len(needed):
                    break
    for r in records:
        u = by_uid.get(r["uid"])
        if u:
            r.setdefault("src_image_ref", u.get("src_image_ref"))
            r.setdefault("tgt_image_ref", u.get("tgt_image_ref"))
            r.setdefault("previous_turns", u.get("previous_turns"))
            r.setdefault("raw", u.get("raw"))


def uniform_sample(pool, n, seed=42):
    """Sample n records with equal quota per category.

    Each category present in pool gets floor(n / num_cats) slots.
    Remainder goes to the categories with the largest pools.
    Categories whose pool is smaller than their quota take all available.
    """
    rng = random.Random(seed)
    by_cat = defaultdict(list)
    for r in pool:
        cat = r.get("_category")
        if cat:
            by_cat[cat].append(r)

    cats = sorted(by_cat.keys())
    if not cats:
        log.warning("no eligible categories with pool > 0")
        return []

    base = n // len(cats)
    remainder = n - base * len(cats)

    # distribute remainder to cats with largest pools
    cats_by_size = sorted(cats, key=lambda c: len(by_cat[c]), reverse=True)
    targets = {c: base for c in cats}
    for c in cats_by_size[:remainder]:
        targets[c] += 1

    picked = []
    log.info("Per-category sampling targets (uniform):")
    for c in cats:
        avail = by_cat[c]
        want = min(targets[c], len(avail))
        rng.shuffle(avail)
        picked.extend(avail[:want])
        log.info(f"  {c:<22}  pool={len(avail):>6}  target={targets[c]:>3}  taken={want:>3}")
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep",     default="data/output/01_rule_filter/hc_keep.jsonl")
    ap.add_argument("--labeled",  default="data/output/03_llm_filter/hc_mini_labeled.jsonl")
    ap.add_argument("--unified",  default="data/input/unified_instructions.jsonl")
    ap.add_argument("--n",        type=int, default=200)
    ap.add_argument("--out",      default="data/smoke_200.jsonl")
    ap.add_argument("--seed",     type=int, default=42)
    ap.add_argument("--require_url", action="store_true", default=True)
    args = ap.parse_args()

    log.info("loading rule-keep ...")
    keep = load_keep(args.keep)
    log.info(f"  loaded {len(keep)} rule-keep records")

    log.info("loading llm-labeled ...")
    labeled = load_labeled(args.labeled)
    log.info(f"  loaded {len(labeled)} llm-labeled (is_human_centric=true)")

    merged = keep + labeled
    log.info(f"merged pool: {len(merged)}")

    if not merged:
        log.error("empty pool. did you run hc_rule_filter / hc_filter first?")
        return

    log.info("re-attaching src_image_ref from unified file ...")
    merge_with_unified(merged, args.unified)

    if args.require_url:
        before = len(merged)
        merged = [r for r in merged if _has_url(r)]
        log.info(f"filtered to downloadable URL: {before} -> {len(merged)}")

    log.info("Pool by category:")
    cnt = Counter(r["_category"] for r in merged)
    for c, n in cnt.most_common():
        log.info(f"  {c:<22}  {n}")

    picked = uniform_sample(merged, args.n, args.seed)
    log.info(f"\npicked {len(picked)}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fout:
        for r in picked:
            r.pop("_source_stage", None)
            fout.write(json.dumps(r, ensure_ascii=False) + "\n")
    log.info(f"saved -> {args.out}")


if __name__ == "__main__":
    main()
