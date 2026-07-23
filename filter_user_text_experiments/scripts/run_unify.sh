#!/bin/bash
# ============================================================================
# run_unify.sh
#
# 把原始数据集（GIE-1.5M + Pico-Banana-400K）合并成统一 JSONL：
#     data/input/unified_instructions.jsonl
#
# 必须在 filter_user_text_experiments/ 项目根目录下运行：
#     bash scripts/run_unify.sh
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

GIE_DIR="data/input/source_dataset/UCSC-VLAA_GPT-Image-Edit-1.5M_gpt-image-edit-training/training_json"
PICO_DIR="data/input/source_dataset/apple_pico-banana-text"
OUTPUT="data/input/unified_instructions.jsonl"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --gie_dir)  GIE_DIR="$2";  shift 2 ;;
        --pico_dir) PICO_DIR="$2"; shift 2 ;;
        --output)   OUTPUT="$2";   shift 2 ;;
        -h|--help)  sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "[ERROR] Unknown option: $1" >&2; exit 1 ;;
    esac
done

echo "[INFO] GIE_DIR  = $GIE_DIR"
echo "[INFO] PICO_DIR = $PICO_DIR"
echo "[INFO] OUTPUT   = $OUTPUT"

python3 -m src.core.unify \
    --gie_dir  "$GIE_DIR" \
    --pico_dir "$PICO_DIR" \
    --output   "$OUTPUT"
