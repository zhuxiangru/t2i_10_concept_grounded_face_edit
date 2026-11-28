#!/usr/bin/env bash
# Usage: bash scripts/run_preview_html.sh {pico|gie} {subset|all} [num_samples] [all|pass|fail]
set -euo pipefail

if [ "$#" -lt 2 ] || [ "$#" -gt 4 ]; then
    echo "Usage: $0 {pico|gie} {subset|all} [num_samples=30] [all|pass|fail]"
    exit 1
fi
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODULE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PROJECT_DIR="$(cd "${MODULE_DIR}/../../../.." && pwd)"
MODE="$1"
SUBSET="$2"
NUM_SAMPLES="${3:-30}"
VERDICT="${4:-all}"
case "$MODE" in
    pico)
        SOURCE_NAME="pico-banana-400k"
        SUBSET="${SUBSET#pico/}"
        if [ "$SUBSET" = all ]; then
            SUBSETS=(pico/sft pico/preference pico/multi-turn)
        else
            SUBSETS=("pico/${SUBSET}")
        fi ;;
    gie)
        SOURCE_NAME="gpt-image-edit-1.5m"
        if [ "$SUBSET" = all ]; then
            SUBSETS=(ultraedit omniedit/original omniedit/complex omniedit/rewrite)
        else
            SUBSETS=("$SUBSET")
        fi ;;
    *) echo "Unknown mode: $MODE (expected pico or gie)"; exit 1 ;;
esac
case "$VERDICT" in all|pass|fail) ;; *) echo "Invalid verdict: $VERDICT"; exit 1 ;; esac
if ! [[ "$NUM_SAMPLES" =~ ^[1-9][0-9]*$ ]]; then
    echo "num_samples must be a positive integer"
    exit 1
fi
for sub in "${SUBSETS[@]}"; do
    JSONL="${MODULE_DIR}/outputs/judge_and_fix_reverse/${SOURCE_NAME}/${sub}/hc_labeled.jsonl"
    if [ ! -f "$JSONL" ]; then
        echo "[skip] 缺少 08 结果：${JSONL}"
        continue
    fi
    if [ "$MODE" = pico ]; then
        IMAGE_BASE="${PROJECT_DIR}/data/source_image_download/pico_download/outputs/source_images"
    else
        if [[ "${sub%%/*}" == "omniedit" ]]; then
            IMAGE_BASE="${PROJECT_DIR}/data/source_image_download/omniedit_original_download"
        else
            IMAGE_BASE="${PROJECT_DIR}/data/source_image_download/gpt_image_1_5m_download/outputs/source_images/${sub%%/*}"
        fi
    fi
    python3 "${MODULE_DIR}/src/generate_preview_html.py" \
        --jsonl "$JSONL" \
        --output "${MODULE_DIR}/outputs/preview/preview_reverse_${MODE}_${sub//\//_}_${VERDICT}.html" \
        --image-base "$IMAGE_BASE" \
        --num-samples "$NUM_SAMPLES" \
        --verdict "$VERDICT"
done
