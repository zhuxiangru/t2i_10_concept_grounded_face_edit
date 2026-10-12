#!/usr/bin/env bash
# 虽然图片都是url, 但是用url的通用下载方法会遇到flickr的rate limit
# 因此需要借助open images的接口下载。可以大规模并发

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_download_dir="${project_dir}/data/source_image_download/pico_download"
instruction_dir="${project_dir}/data/source_instruction_download"

# cd 之后相对路径就失效了，先把自己的绝对路径存下来，供 all 模式自调用
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"

cd "$image_download_dir" || exit 1

MODE=$1
shift || true   # 不传参数时 shift 会报 out of range，这里吞掉，交给下面的 *) 打 usage
# 这一步已经把第 1 个参数（即 smoke/keep/llm/all）给“踢掉”了！
# $@表示输入的全部参数。
# 因为有shift, 此时 $@ 里就只剩下第 2 个以及后面的所有参数

# -----------------------------------------------------------------------------
# 1. 确保基础元数据 CSV 存在（不存在则自动下载）
# -----------------------------------------------------------------------------
IMAGEID2URL_INPUT="data/train-images-boxable-with-rotation.csv"

if [[ ! -f "$IMAGEID2URL_INPUT" ]]; then
    mkdir -p data
    echo "[init] $IMAGEID2URL_INPUT 文件不存在，正在下载..."
    wget "https://storage.googleapis.com/openimages/2018_04/train/train-images-boxable-with-rotation.csv" -O "$IMAGEID2URL_INPUT"
fi

# -----------------------------------------------------------------------------
# 2. 图像下载逻辑
# -----------------------------------------------------------------------------


# 其实就是经过rule_filter + llm_filter之后产生的文件
SFT_FILTERED_INSTRUCTION_INPUT="${instruction_dir}/source_instruction_coarse_processing/B_instruction_processing/04_filter_instruction_llm/outputs/pico-banana-400k/pico/sft/hc_labeled.jsonl"
PREFER_FILTERED_INSTRUCTION_INPUT="${instruction_dir}/source_instruction_coarse_processing/B_instruction_processing/04_filter_instruction_llm/outputs/pico-banana-400k/pico/preference/hc_labeled.jsonl"
MULTITURN_FILTERED_INSTRUCTION_INPUT="${instruction_dir}/source_instruction_coarse_processing/B_instruction_processing/04_filter_instruction_llm/outputs/pico-banana-400k/pico/multi-turn/hc_labeled.jsonl"

case "$MODE" in
  smoke)
    python -m src.download_via_openimages \
      --input "$SFT_FILTERED_INSTRUCTION_INPUT" \
      --csv "$IMAGEID2URL_INPUT" \
      --output_dir "outputs/smoke_tmp" \
      --filter_llm_hc \
      --max_records 30 --concurrency 8 "$@"
    ;;
  sft)
    python -m src.download_via_openimages \
      --input "$SFT_FILTERED_INSTRUCTION_INPUT" \
      --csv "$IMAGEID2URL_INPUT" \
      --output_dir "outputs" \
      --images_dir "outputs/source_images" \
      --manifest "outputs/manifests/src_manifest.jsonl" \
      --errors "outputs/manifests/src_errors.jsonl" \
      --filter_llm_hc \
      --concurrency "${CONC:-16}" "$@"
    ;;
  preference)
    python -m src.download_via_openimages \
      --input "$PREFER_FILTERED_INSTRUCTION_INPUT" \
      --csv "$IMAGEID2URL_INPUT" \
      --output_dir "outputs" \
      --images_dir "outputs/source_images" \
      --manifest "outputs/manifests/src_manifest.jsonl" \
      --errors "outputs/manifests/src_errors.jsonl" \
      --filter_llm_hc \
      --concurrency "${CONC:-16}" "$@"
    ;;
  multi-turn)
    python -m src.download_via_openimages \
      --input "$MULTITURN_FILTERED_INSTRUCTION_INPUT" \
      --csv "$IMAGEID2URL_INPUT" \
      --output_dir "outputs" \
      --images_dir "outputs/source_images" \
      --manifest "outputs/manifests/src_manifest.jsonl" \
      --errors "outputs/manifests/src_errors.jsonl" \
      --filter_llm_hc \
      --concurrency "${CONC:-16}" "$@"
    ;;
  all)
    # 用 bash "$SELF" 而不是 $0：cd 之后相对路径失效，且本文件没有执行位。
    # && 串联：任一子集失败就中止，不会把错误吞掉。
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


