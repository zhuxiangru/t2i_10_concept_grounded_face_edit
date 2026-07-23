# encoding=utf-8
"""Calibrate GPT-5.4-mini on a labelled gold set before running on full pool.

Constructs gold set from rule-based decisions:
  positives (~human-centric=true): random sample from data/output/01_rule_filter/hc_keep.jsonl
  negatives (~human-centric=false): random sample from PICO_DROP rows

Runs hc_filter mini mode on this set, computes:
  - accuracy
  - precision / recall / F1 on is_human_centric
  - confusion matrix
  - per-source-subset breakdown

If mini-recall >= 0.95, mini is safe to use full-volume.

Usage:
    python -m src.core.calibrate_mini \
        --n_pos 50 --n_neg 50 \
        --engine gpt-5.4-mini \
        --concurrency 5
"""

import argparse
import json
import logging
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from src.core.hc_filter import filter_one
from src.core.hc_rule_filter import PICO_DROP


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def load_pos(n, keep_path, seed):
    """rule-keep records: ground truth = human_centric"""
    pool = []
    with open(keep_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            rec["_gt"] = True
            pool.append(rec)
    rng = random.Random(seed)
    rng.shuffle(pool)
    return pool[:n]


def load_neg(n, unified_path, seed):
    """PICO_DROP records: ground truth = NOT human_centric (high confidence)."""
    pool = []
    with open(unified_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("edit_type") in PICO_DROP:
                rec["_gt"] = False
                pool.append(rec)
                if len(pool) >= n * 4:
                    break
    rng = random.Random(seed)
    rng.shuffle(pool)
    return pool[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep",     default="data/output/01_rule_filter/hc_keep.jsonl")
    ap.add_argument("--unified",  default="data/input/unified_instructions.jsonl")
    ap.add_argument("--n_pos",    type=int, default=50)
    ap.add_argument("--n_neg",    type=int, default=50)
    ap.add_argument("--engine",   default="gpt-5.4-mini")
    ap.add_argument("--mode",     default="mini")
    ap.add_argument("--concurrency", type=int, default=5)
    ap.add_argument("--out",      default="data/output/02_calibrate/calibrate_mini_results.jsonl")
    ap.add_argument("--seed",     type=int, default=42)
    args = ap.parse_args()

    log.info(f"loading positives from {args.keep} ...")
    pos = load_pos(args.n_pos, args.keep, args.seed)
    log.info(f"  got {len(pos)} positives")

    log.info(f"loading negatives (PICO_DROP) from {args.unified} ...")
    neg = load_neg(args.n_neg, args.unified, args.seed)
    log.info(f"  got {len(neg)} negatives")

    gold = pos + neg
    if not gold:
        log.error("empty gold set")
        return

    log.info(f"\ncalling {args.engine} ({args.mode}) on {len(gold)} samples ...\n")
    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {pool.submit(filter_one, r, args.engine, args.mode): r for r in gold}
        for fut in as_completed(futures):
            try:
                rec = fut.result()
                src = futures[fut]
                rec["_gt"] = src["_gt"]
                results.append(rec)
            except Exception as e:
                log.error(f"worker raised: {e}")

    elapsed = time.time() - t0
    log.info(f"done in {elapsed:.1f}s")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fout:
        for r in results:
            fout.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ── compute metrics ──
    tp = fp = tn = fn = err = 0
    for r in results:
        gt = r["_gt"]
        hc = r.get("hc_llm") or {}
        if "_error" in hc:
            err += 1
            continue
        pred = bool(hc.get("is_human_centric"))
        if pred and gt:
            tp += 1
        elif pred and not gt:
            fp += 1
        elif not pred and not gt:
            tn += 1
        else:
            fn += 1

    n_eval = tp + fp + tn + fn
    if n_eval == 0:
        log.error("nothing classified")
        return

    accuracy = (tp + tn) / n_eval
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    log.info("\n" + "=" * 60)
    log.info(f"  Confusion (n={n_eval}, errors={err})")
    log.info("=" * 60)
    log.info(f"                  pred=TRUE   pred=FALSE")
    log.info(f"  gt=TRUE   (HC)    {tp:5}        {fn:5}")
    log.info(f"  gt=FALSE (-HC)    {fp:5}        {tn:5}")
    log.info("\n  Accuracy:  %.3f" % accuracy)
    log.info("  Precision: %.3f  (of pred=true, fraction truly HC)" % precision)
    log.info("  Recall:    %.3f  (of true HC, fraction caught)  ← KEY" % recall)
    log.info("  F1:        %.3f" % f1)

    if recall >= 0.95:
        log.info("\n  ✅ recall >= 0.95 — mini is SAFE to use full-volume")
    elif recall >= 0.90:
        log.info("\n  ⚠️  recall in [0.90, 0.95) — usable but expect ~10% loss")
    else:
        log.info("\n  ❌ recall < 0.90 — too risky, prefer full mode or a stronger mini")

    # show some FN (mini missed real HC)
    log.info("\n  Sample FN (mini missed real human-centric):")
    n_show = 0
    for r in results:
        if not r["_gt"]:
            continue
        hc = r.get("hc_llm") or {}
        if "_error" in hc:
            continue
        if hc.get("is_human_centric"):
            continue
        n_show += 1
        if n_show > 5:
            break
        log.info(f"    [{r['source_subset']}]  {r['instruction'][:140]}")
        log.info(f"      mini reject_reason: {hc.get('reject_reason')}")


if __name__ == "__main__":
    main()
