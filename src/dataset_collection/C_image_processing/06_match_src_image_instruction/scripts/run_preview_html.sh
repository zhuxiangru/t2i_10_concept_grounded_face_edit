#!/bin/bash
# Generate HTML preview for forward instruction annotation
# Usage: bash run_preview_html.sh {pico|gie} {sft|preference|multi-turn|all|...} [num_samples]
#   MODE: pico or gie
#   SUBSET: sft, preference, multi-turn, or "all" for pico
#           ultraedit, omniedit/original, omniedit/complex, omniedit/rewrite, or "all" for gie
#   num_samples: number of samples to preview (default: 30)

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
OUTPUT_BASE="${SCRIPT_DIR}/../outputs"
PREVIEW_DIR="${OUTPUT_BASE}/preview"

MODE=$1
SUBSET=$2
NUM_SAMPLES="${3:-30}"

if [ -z "$MODE" ] || [ -z "$SUBSET" ]; then
    echo "Usage: $0 {pico|gie} {subset|all} [num_samples]"
    echo "  pico subsets: sft, preference, multi-turn, all"
    echo "  gie subsets: ultraedit, omniedit/original, omniedit/complex, omniedit/rewrite, all"
    echo "  num_samples is for each subset"
    exit 1
fi

# Create preview directory if it doesn't exist
mkdir -p "${PREVIEW_DIR}"

echo "=== Generate HTML Preview for Annotation ==="
echo "Mode: ${MODE}"
echo "Dataset subset: ${SUBSET}"
echo "Preview samples: ${NUM_SAMPLES}"
echo ""

generate_preview() {
    local mode=$1
    local subset=$2

    if [ "$mode" = "pico" ]; then
        local source_name="pico-banana-400k"
        local jsonl_path="${OUTPUT_BASE}/04_judge_and_fix_forward/${source_name}/pico/${subset}/hc_labeled.jsonl"
        local image_base="/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/"
        local output_path="${PREVIEW_DIR}/preview_annotation_pico_${subset//\//_}.html"
    elif [ "$mode" = "gie" ]; then
        local source_name="gpt-image-edit-1.5m"
        local jsonl_path="${OUTPUT_BASE}/04_judge_and_fix_forward/${source_name}/${subset}/hc_labeled.jsonl"
        if [[ "${subset%%/*}" == "omniedit" ]]; then
            local image_base="/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/omniedit_original_download/"
        else
            local image_base="/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/gpt_image_1_5m_download/outputs/source_images/${subset%%/*}/"
        fi
        local output_path="${PREVIEW_DIR}/preview_annotation_gie_${subset//\//_}.html"
    else
        echo "⚠ Unknown mode: ${mode}"
        return
    fi

    if [ ! -f "${jsonl_path}" ]; then
        echo "⚠ Skipping ${subset}: JSONL not found at ${jsonl_path}"
        return
    fi

    echo "Processing ${mode}/${subset}..."
    python3 "${SCRIPT_DIR}/../src/generate_preview_html.py" \
        --jsonl "${jsonl_path}" \
        --output "${output_path}" \
        --image-base "${image_base}" \
        --num-samples "${NUM_SAMPLES}"

    echo "✓ Preview generated: ${output_path}"
    echo ""
}

if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        echo "Generating previews for all pico datasets..."
        echo ""
        generate_preview "pico" "sft"
        generate_preview "pico" "preference"
        generate_preview "pico" "multi-turn"
    elif [ "$MODE" = "gie" ]; then
        echo "Generating previews for all gie datasets..."
        echo ""
        generate_preview "gie" "ultraedit"
        generate_preview "gie" "omniedit/original"
        generate_preview "gie" "omniedit/complex"
        generate_preview "gie" "omniedit/rewrite"
    fi
    echo "=== All previews generated ==="
else
    generate_preview "${MODE}" "${SUBSET}"
    echo "=== Preview generated ==="
fi

echo ""
echo "Open the HTML file(s) in a browser to start annotation."
echo "Output directory: ${PREVIEW_DIR}"
