#!/usr/bin/env bash
set -euo pipefail

module_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
project_dir="$(cd -- "$module_dir/../../../.." && pwd)"
cd "$module_dir"
num_gen="${NUM_GEN:-1}"
models="${EDIT_MODELS:-gemini-nano-banana-2.1-c,gpt-image-2.5-flare-c,gpt-image-2.5-sunburst-c,gpt-image-2.6-flare-c,gpt-image-2.6-sunburst-c,nano-banana-pro-tiantoken}"
workers="${WORKERS:-20}"
concurrent_per_worker="${CONCURRENT_PER_WORKER:-1}"
export PYTHONPATH="$project_dir/src/verifier_skill_refinement/sampling_and_filter${PYTHONPATH:+:$PYTHONPATH}"

# # ---------------------------------------------------------------------------
# # pico: multi-turn, preference, sft
# # ---------------------------------------------------------------------------

# pico/multi-turn
input_file="outputs/01_generate_questions/pico-banana-400k/pico/multi-turn/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/pico_download/outputs/source_images"
output_file="outputs/02_collect_and_generate_candidates_new_v2pico-banana-400k/pico/multi-turn/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/pico-banana-400k/multi-turn/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# pico/preference
input_file="outputs/01_generate_questions/pico-banana-400k/pico/preference/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/pico_download/outputs/source_images"
output_file="outputs/02_collect_and_generate_candidates_new_v2pico-banana-400k/pico/preference/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/pico-banana-400k/preference/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# pico/sft
input_file="outputs/01_generate_questions/pico-banana-400k/pico/sft/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/pico_download/outputs/source_images"
output_file="outputs/02_collect_and_generate_candidates_new_v2pico-banana-400k/pico/sft/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# ---------------------------------------------------------------------------
# imgedit: action, add, adjust_canny, background, content_memory,
# content_understanding, hybrid, remove, replace, style_transfer,
# version_backtracking
# ---------------------------------------------------------------------------

# imgedit/action
input_file="outputs/01_generate_questions/imgedit/imgedit/action/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/action/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/action/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/add
input_file="outputs/01_generate_questions/imgedit/imgedit/add/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/add/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/add/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/adjust_canny
input_file="outputs/01_generate_questions/imgedit/imgedit/adjust_canny/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/adjust_canny/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/adjust_canny/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/background
input_file="outputs/01_generate_questions/imgedit/imgedit/background/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/background/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/background/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/content_memory
input_file="outputs/01_generate_questions/imgedit/imgedit/content_memory/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/content_memory/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/content_memory/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/content_understanding
input_file="outputs/01_generate_questions/imgedit/imgedit/content_understanding/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/content_understanding/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/content_understanding/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/hybrid
input_file="outputs/01_generate_questions/imgedit/imgedit/hybrid/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/hybrid/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/hybrid/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/remove
input_file="outputs/01_generate_questions/imgedit/imgedit/remove/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/remove/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/remove/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/replace
input_file="outputs/01_generate_questions/imgedit/imgedit/replace/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/replace/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/replace/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/style_transfer
input_file="outputs/01_generate_questions/imgedit/imgedit/style_transfer/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/style_transfer/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/style_transfer/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# imgedit/version_backtracking
input_file="outputs/01_generate_questions/imgedit/imgedit/version_backtracking/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/imgedit_download/outputs"
output_file="outputs/02_collect_and_generate_candidates_new_v2imgedit/imgedit/version_backtracking/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/imgedit/version_backtracking/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# ---------------------------------------------------------------------------
# omniedit_original: original, rewrite, complex
# ---------------------------------------------------------------------------

# omniedit_original/original
input_file="outputs/01_generate_questions/omniedit_original/original/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/omniedit_original_download"
output_file="outputs/02_collect_and_generate_candidates_new_v2omniedit_original/original/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/omniedit_original/original/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# omniedit_original/rewrite
input_file="outputs/01_generate_questions/omniedit_original/rewrite/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/omniedit_original_download"
output_file="outputs/02_collect_and_generate_candidates_new_v2omniedit_original/rewrite/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/omniedit_original/rewrite/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"

# omniedit_original/complex
input_file="outputs/01_generate_questions/omniedit_original/complex/hc_labeled.jsonl"
input_image_dir="$project_dir/data/source_image_download/omniedit_original_download"
output_file="outputs/02_collect_and_generate_candidates_new_v2omniedit_original/complex/hc_labeled.jsonl"
output_image_dir="$project_dir/data/generated_image_pool/omniedit_original/complex/attempts/generator/mixed_models/round0/png"
[[ -f "$input_file" ]] || { echo "缺少 01 输入：$input_file" >&2; exit 1; }
mkdir -p "$(dirname -- "$output_file")"
python -m src.02_collect_and_generate_candidates_new \
    --input_file "$input_file" \
    --input_image_dir "$input_image_dir" \
    --image_key real_image_ref \
    --output_image_dir "$output_image_dir" \
    --output_file "$output_file" \
    --num_gen "$num_gen" \
    --models "$models" \
    --min_short_side 512 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 7 \
    --workers "$workers" \
    --concurrent_per_worker "$concurrent_per_worker" 2>&1 | tee "$output_file.run.log"
