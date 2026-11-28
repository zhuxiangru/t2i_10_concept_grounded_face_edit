#!/usr/bin/env bash
# 把选出来的训练对渲染成一张 HTML，人工看质量用。**纯只读**：不碰
# selected_images.jsonl、不碰池子、不调任何 API，跑几遍都一样。
#
#   bash scripts/preview.sh pico sft
#   bash scripts/preview.sh pico all          # 每个子集各出一张
#
# 产出：outputs/<数据集>/pico/<子集>/preview.html
#
# 自包含 —— 图 base64 内嵌、缩到 MAX_PX（默认 768）、没有外链。服务器上没浏览器，
# 所以不能引本地路径，得整张 scp 下来看：
#
#   scp <host>:<上面那个路径> .   然后双击
#
# 看的是训练对的真实方向：输入 = A'（这一步选出来的编辑图），输出 = A（自然摄影图），
# prompt = verify_info.instruction（reverse）。生成时用的 forward 那条在折叠区里。
#
# 超过 SAMPLE_N（默认 20）条就随机抽，**种子固定**（SEED，默认 0）—— 同一份产出
# 重跑得到同一批样本，两次人工检查才可比。想换一批：
#
#   SEED=7 bash scripts/preview.sh pico sft
#   SAMPLE_N=0 bash scripts/preview.sh pico sft      # 不抽样，全渲染（图多了很大）
#   MAX_PX=1200 bash scripts/preview.sh pico sft     # 看细节，文件也跟着变大

set -u

cd "$(dirname "$0")/.."

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_dir="${project_dir}/data/source_image_download"

module_dir="${project_dir}/src/dataset_collection/C_image_processing/08_generate_reverse_instruction"
legacy_image_module_dir="${project_dir}/src/dataset_collection/C_image_processing/07_generate_tgt_image"

input_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction/outputs/05_verify_reverse_instruction/"

MODE=$1
SUBSET=$2

# 超过这么多条就随机抽；0 = 全渲染
SAMPLE_N="${SAMPLE_N:-20}"
# 抽样种子，固定住是有意的（见上面）
SEED="${SEED:-0}"
# 内嵌前把图长边缩到这么大
MAX_PX="${MAX_PX:-768}"

# 06 的两层阈值目录，必须跟 run.sh 用的一致（默认值也跟那边对齐，理由见 run.sh）
MIN_SHORT_SIDE="${MIN_SHORT_SIDE:-1024}"
MIN_AESTHETIC_SCORE="${MIN_AESTHETIC_SCORE:-5.5}"
MIN_IMAGE_AESTHETIC="${MIN_IMAGE_AESTHETIC:-6}"
TIER="${MIN_SHORT_SIDE}_${MIN_AESTHETIC_SCORE//./_}"

if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(sft preference multi-turn)
    fi
else
    all_subsets=("$SUBSET")
fi

if [ "$MODE" = "pico" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[all] ===== ${MODE} / ${sub} ====="

        source_name="pico-banana-400k"

        # 路径构造和 run.sh 一模一样，改那边这边也要跟着改
        input_file="${input_dir}/${source_name}/pico/${sub}/${TIER}/${MIN_IMAGE_AESTHETIC}/hc_labeled.jsonl"
        input_image_dir="${image_dir}/pico_download/outputs/source_images"
        image_key="real_image_ref"

        output_dir="${module_dir}/outputs/${source_name}/pico/${sub}/${TIER}/${MIN_IMAGE_AESTHETIC}"
        legacy_output_dir="${legacy_image_module_dir}/outputs/${source_name}/pico/${sub}/${TIER}/${MIN_IMAGE_AESTHETIC}"
        selected_file="${legacy_output_dir}/selected_images.jsonl"
        state_dir="${legacy_output_dir}/pipeline_state"
        preview_file="${output_dir}/preview.html"

        echo "selected_file:   ${selected_file}   ← 渲染哪些由它决定"
        echo "state_dir:       ${state_dir}"
        echo "preview_file:    ${preview_file}   ← 产出"

        if [ ! -s "${selected_file}" ]; then
            echo "[skip] ${selected_file} 不存在或是空的 —— 这个子集还没跑出合格的 A'"
            continue
        fi

        python -m src.preview_pairs \
            --selected_file "${selected_file}" \
            --input_file "${input_file}" \
            --state_dir "${state_dir}" \
            --input_image_dir "${input_image_dir}" \
            --image_key "${image_key}" \
            --output_file "${preview_file}" \
            --title "${source_name} / ${sub}" \
            --sample_n ${SAMPLE_N} \
            --seed ${SEED} \
            --max_px ${MAX_PX}
    done
else
    echo "Usage: $0 {pico} {sft|preference|multi-turn|all}"
    exit 1
fi
