#!/usr/bin/env bash
# encoding=utf-8
#
# Download pico/* src images from Flickr URLs.
#
# Modes:
#   smoke    50 images from rule-keep, fast sanity check
#   keep     rule-keep records only      (~25,657)
#   llm      LLM-passed pico records      (~40,829, needs --unified to backfill URLs)
#   all      rule-keep + LLM-passed       (~66,486, deduped)

set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-smoke}"
shift || true

# Pick python: prefer bagel env on the server, fall back to system python3.
if [[ -x /data2/zxr/envs/bagel/bin/python ]]; then
    PY=/data2/zxr/envs/bagel/bin/python
else
    PY=python3
fi

CONC="${CONC:-6}"
KEEP_INPUT="../filter_user_text_experiments/data/hc_keep.jsonl"
LLM_INPUT="../filter_user_text_experiments/data/hc_mini_labeled.jsonl"

# unified_instructions.jsonl is needed to backfill src_image_ref into LLM-labeled
# records (which strip that field). Pick whichever copy exists.
UNIFIED="${UNIFIED:-}"
if [[ -z "$UNIFIED" ]]; then
    for cand in \
        "/data1/zxr/data/data/unified_instructions.jsonl" \
        "../filter_user_text_experiments/data/unified_instructions.jsonl"; do
        if [[ -f "$cand" ]]; then UNIFIED="$cand"; break; fi
    done
fi

[[ -f "$KEEP_INPUT" ]] || { echo "missing input: $KEEP_INPUT"; exit 1; }

echo "[run] python  : $PY"
echo "[run] unified : ${UNIFIED:-<none>}"
echo

case "$MODE" in
  smoke)
    OUT="outputs/smoke"
    echo "[smoke] downloading 50 images from rule-keep (pico/*)"
    "$PY" -m src.download_pico_images \
      --input "$KEEP_INPUT" \
      --output_dir "$OUT" \
      --filter_rule_keep \
      --concurrency "$CONC" \
      --max_records 50 \
      "$@"
    ;;

  keep)
    OUT="outputs/keep"
    echo "[keep] downloading rule-keep records (~25,657 from pico/sft + pico/preference)"
    "$PY" -m src.download_pico_images \
      --input "$KEEP_INPUT" \
      --output_dir "$OUT" \
      --filter_rule_keep \
      --concurrency "$CONC" \
      "$@"
    ;;

  llm)
    [[ -f "$LLM_INPUT" ]] || { echo "missing input: $LLM_INPUT"; exit 1; }
    [[ -f "$UNIFIED"   ]] || { echo "missing unified file (set UNIFIED=path)"; exit 1; }
    OUT="outputs/llm"
    echo "[llm] downloading LLM-passed pico records (~40,829 records)"
    "$PY" -m src.download_pico_images \
      --input "$LLM_INPUT" \
      --output_dir "$OUT" \
      --filter_llm_hc \
      --unified "$UNIFIED" \
      --concurrency "$CONC" \
      "$@"
    ;;

  all)
    [[ -f "$LLM_INPUT" ]] || { echo "missing input: $LLM_INPUT"; exit 1; }
    [[ -f "$UNIFIED"   ]] || { echo "missing unified file (set UNIFIED=path)"; exit 1; }
    OUT="outputs/all"
    echo "[all] downloading rule-keep + LLM-passed (~66,486 records)"
    # Pass 1: rule-keep (URLs already present)
    "$PY" -m src.download_pico_images \
      --input "$KEEP_INPUT" \
      --output_dir "$OUT" \
      --filter_rule_keep \
      --concurrency "$CONC" \
      "$@"
    # Pass 2: LLM-passed (needs URL backfill from unified)
    "$PY" -m src.download_pico_images \
      --input "$LLM_INPUT" \
      --output_dir "$OUT" \
      --filter_llm_hc \
      --unified "$UNIFIED" \
      --concurrency "$CONC" \
      "$@"
    ;;

  *)
    echo "usage: $0 {smoke|keep|llm|all} [--max_records N] [--concurrency N]"
    exit 1
    ;;
esac
