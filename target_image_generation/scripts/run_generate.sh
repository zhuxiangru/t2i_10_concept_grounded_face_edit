#!/usr/bin/env bash
# encoding=utf-8
#
# Run GPT-Image target generation against an input jsonl.
#
# Usage:
#   bash scripts/run_generate.sh                           # full file
#   bash scripts/run_generate.sh --start_idx 0 --end_idx 2 # 2-record smoke
#   bash scripts/run_generate.sh --start_idx 0 --end_idx 30
#   bash scripts/run_generate.sh --start_idx 0 --end_idx 0 --concurrency 5  # full
#
# start_idx is inclusive, end_idx is exclusive. end_idx=0 means "no upper bound".
#
# Each (start, end) range writes to outputs/range_<start>_<end>/.

set -euo pipefail

cd "$(dirname "$0")/.."

# Pick python
if [[ -x /environment/miniconda3/envs/system/bin/python ]]; then
    PY=/environment/miniconda3/envs/system/bin/python
elif [[ -x /environment/miniconda3/bin/python ]]; then
    PY=/environment/miniconda3/bin/python
else
    PY=python3
fi

# API key: env first, then config.py
API_KEY="${OPENAI_API_KEY:-}"
if [[ -z "$API_KEY" ]]; then
    API_KEY=$($PY -c "
import sys
sys.path.insert(0, 'src')
try:
    import config
    print(getattr(config, 'API_KEY', '') or '')
except Exception:
    pass
" 2>/dev/null)
fi
if [[ -z "$API_KEY" ]]; then
    echo "[fatal] OPENAI_API_KEY not in env and no API_KEY in src/config.py"
    exit 1
fi

# Default base url
BASE_URL="${OPENAI_BASE_URL:-https://www.nbwcode.top/v1}"

# Default input
INPUT="${INPUT:-data/samples_for_gpt.jsonl}"
[[ -f "$INPUT" ]] || { echo "missing input: $INPUT"; exit 1; }

# Parse --start_idx / --end_idx (everything else is forwarded to Python)
START_IDX=0
END_IDX=0
EXTRA=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --start_idx)
            START_IDX="$2"; shift 2 ;;
        --end_idx)
            END_IDX="$2"; shift 2 ;;
        *)
            EXTRA+=("$1"); shift ;;
    esac
done

# Compute output dir from range
if [[ "$END_IDX" -eq 0 ]]; then
    RANGE_TAG="range_${START_IDX}_end"
else
    RANGE_TAG="range_${START_IDX}_${END_IDX}"
fi
OUT="outputs/${RANGE_TAG}"

echo "[run] python:      $PY"
echo "[run] input:       $INPUT"
echo "[run] start_idx:   $START_IDX"
echo "[run] end_idx:     $END_IDX (0 = no limit)"
echo "[run] output_dir:  $OUT"
echo "[run] base_url:    $BASE_URL"
echo

"$PY" -m src.generate_targets \
    --input "$INPUT" \
    --output_dir "$OUT" \
    --base_url "$BASE_URL" \
    --api_key "$API_KEY" \
    --start_idx "$START_IDX" \
    --end_idx "$END_IDX" \
    "${EXTRA[@]}"
