#!/usr/bin/env bash
# encoding=utf-8
#
# Download src images via Open Images S3 (bypasses Flickr rate limits).
#
# Modes:
#   smoke   30 records from LLM-pass — fast sanity check
#   keep    rule-keep records          (~25,657)
#   llm     LLM-passed pico records    (~40,829)
#   all     keep + llm into one dir    (~66,486 deduped)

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

CONC="${CONC:-16}"
KEEP_INPUT="../filter_user_text_experiments/data/hc_keep.jsonl"
LLM_INPUT="../filter_user_text_experiments/data/hc_mini_labeled.jsonl"
CSV="${CSV:-data/train-images-boxable-with-rotation.csv}"

# unified for backfilling src_image_ref into LLM-labeled records
UNIFIED="${UNIFIED:-}"
if [[ -z "$UNIFIED" ]]; then
    for cand in \
        "/data1/zxr/data/data/unified_instructions.jsonl" \
        "../filter_user_text_experiments/data/unified_instructions.jsonl"; do
        if [[ -f "$cand" ]]; then UNIFIED="$cand"; break; fi
    done
fi

[[ -f "$KEEP_INPUT" ]] || { echo "missing input: $KEEP_INPUT"; exit 1; }
[[ -f "$CSV"        ]] || { echo "missing CSV: $CSV — run scripts/fetch_oi_csv.sh first"; exit 1; }

echo "[run] python  : $PY"
echo "[run] csv     : $CSV"
echo "[run] unified : ${UNIFIED:-<none>}"
echo

case "$MODE" in
  smoke)
    [[ -f "$LLM_INPUT" ]] || { echo "missing input: $LLM_INPUT"; exit 1; }
    [[ -f "$UNIFIED"   ]] || { echo "missing unified file"; exit 1; }
    OUT="outputs/oi_smoke"
    echo "[smoke] 30 records from LLM-pass via Open Images S3"
    "$PY" -m src.download_via_openimages \
      --input "$LLM_INPUT" \
      --unified "$UNIFIED" \
      --csv "$CSV" \
      --output_dir "$OUT" \
      --filter_llm_hc \
      --max_records 30 \
      --concurrency 8 \
      "$@"
    ;;

  keep)
    OUT="outputs/oi_keep"
    echo "[keep] downloading rule-keep records (~25,657)"
    "$PY" -m src.download_via_openimages \
      --input "$KEEP_INPUT" \
      --csv "$CSV" \
      --output_dir "$OUT" \
      --filter_rule_keep \
      --concurrency "$CONC" \
      "$@"
    ;;

  llm)
    [[ -f "$LLM_INPUT" ]] || { echo "missing input: $LLM_INPUT"; exit 1; }
    [[ -f "$UNIFIED"   ]] || { echo "missing unified file"; exit 1; }
    OUT="outputs/oi_llm"
    echo "[llm] downloading LLM-pass pico records (~40,829)"
    "$PY" -m src.download_via_openimages \
      --input "$LLM_INPUT" \
      --unified "$UNIFIED" \
      --csv "$CSV" \
      --output_dir "$OUT" \
      --filter_llm_hc \
      --concurrency "$CONC" \
      "$@"
    ;;

  all)
    [[ -f "$LLM_INPUT" ]] || { echo "missing input: $LLM_INPUT"; exit 1; }
    [[ -f "$UNIFIED"   ]] || { echo "missing unified file"; exit 1; }
    OUT="outputs/oi_all"
    echo "[all] downloading rule-keep + LLM-pass into one dir (deduped)"
    "$PY" -m src.download_via_openimages \
      --input "$KEEP_INPUT" \
      --csv "$CSV" \
      --output_dir "$OUT" \
      --filter_rule_keep \
      --concurrency "$CONC" \
      "$@"
    "$PY" -m src.download_via_openimages \
      --input "$LLM_INPUT" \
      --unified "$UNIFIED" \
      --csv "$CSV" \
      --output_dir "$OUT" \
      --filter_llm_hc \
      --concurrency "$CONC" \
      "$@"
    ;;

  *)
    echo "usage: $0 {smoke|keep|llm|all} [extra args]"
    exit 1
    ;;
esac
