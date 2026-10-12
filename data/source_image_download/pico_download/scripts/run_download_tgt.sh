#!/usr/bin/env bash
# 下载 pico 的 tgt 图（nano-banana 生成的编辑结果），来自 Apple CDN。
# 源图走 run_download_src.sh，两者输入同一批 hc_labeled.jsonl。

set -euo pipefail

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_download_dir="${project_dir}/data/source_image_download/pico_download"
instruction_dir="${project_dir}/data/source_instruction_download"

SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"

cd "$image_download_dir" || exit 1

MODE="${1:-}"
shift || true

BASE="${instruction_dir}/source_instruction_coarse_processing/B_instruction_processing/04_filter_instruction_llm/outputs/pico-banana-400k/pico"
SFT_INPUT="${BASE}/sft/hc_labeled.jsonl"
PREFER_INPUT="${BASE}/preference/hc_labeled.jsonl"
MULTITURN_INPUT="${BASE}/multi-turn/hc_labeled.jsonl"

OUT="outputs/target_images"
MANIFEST="outputs/manifests/tgt_manifest.jsonl"
ERRORS="outputs/manifests/tgt_errors.jsonl"

run_one() {
  local input="$1"; shift
  local subset="$1"; shift
  python -m src.download_pico_tgt \
    --hc_labeled "$input" \
    --subsets "$subset" \
    --output_dir "$OUT" \
    --manifest "$MANIFEST" \
    --errors "$ERRORS" \
    "$@"
}

case "$MODE" in
  smoke)
    python -m src.download_pico_tgt \
      --hc_labeled "$SFT_INPUT" \
      --subsets "pico/sft" \
      --output_dir "outputs/smoke_tgt" \
      --manifest "outputs/smoke_tgt/manifest.jsonl" \
      --errors "outputs/smoke_tgt/errors.jsonl" \
      --max_images 30 --concurrency 8 "$@"
    ;;
  sft)         run_one "$SFT_INPUT"       "pico/sft"         "$@" ;;
  preference)  run_one "$PREFER_INPUT"    "pico/preference"  "$@" ;;
  multi-turn)  run_one "$MULTITURN_INPUT" "pico/multi-turn"  "$@" ;;
  all)
    for sub in sft preference multi-turn; do
      echo "[all] ===== $sub ====="
      bash "$SELF" "$sub" "$@" || { echo "[all] $sub 失败，中止"; exit 1; }
    done
    ;;
  *)
    echo "Usage: $0 {smoke|sft|preference|multi-turn|all} [extra_args...]"
    exit 1
    ;;
esac
