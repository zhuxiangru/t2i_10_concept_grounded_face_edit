#!/usr/bin/env bash
# 简化版生成脚本：从 pico 采样最多 10 张图片，不使用 rubric 判断
#
# 与 run.sh 的区别：
#   - 不使用 judge_one 判定，生成成功即接受
#   - 支持采样模式：top50 / random / all
#   - 检查现有图片数量，达到目标就停止
#   - 可以跨不同 subset 采样以获得多样性
#
# 用法：
#   bash scripts/run_simple.sh pico sft          # 从 sft 采样 top50，生成最多 10 张
#   bash scripts/run_simple.sh pico all          # 从所有 subset 采样
#   MAX_IMAGES=20 bash scripts/run_simple.sh pico sft   # 生成 20 张
#   SAMPLE_MODE=random bash scripts/run_simple.sh pico sft   # 随机采样

set -u

cd "$(dirname "$0")/.."

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_dir="${project_dir}/data/source_image_download"
module_dir="${project_dir}/src/dataset_collection/C_image_processing/07_generate_tgt_image/"
input_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction/outputs/05_verify_reverse_instruction/"

MODE=$1
SUBSET=$2

# 配置参数
MAX_IMAGES="${MAX_IMAGES:-10}"         # 最多生成多少张
SAMPLE_MODE="${SAMPLE_MODE:-top50}"    # 采样模式: top50 / random / all
SEED="${SEED:-42}"                     # 随机种子

# 06 的产出路径配置（与 run.sh 保持一致）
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
        echo "[simple_gen] ===== ${MODE} / ${sub} ====="

        source_name="pico-banana-400k"

        # input file：06 的最终产物
        input_file="${input_dir}/${source_name}/pico/${sub}/${TIER}/${MIN_IMAGE_AESTHETIC}/hc_labeled.jsonl"

        # input images：自然图 A
        input_image_dir="${image_dir}/pico_download/outputs/source_images"

        # 记录里存图片文件名的字段
        image_key="real_image_ref"

        # 拿哪条指令去生成
        instruction_key="fix_info.instruction"

        # 池子一：Apple 用 nano-banana 生成的那批，按记录里的 tgt_image_ref 找
        tgt_pool_dir="${image_dir}/pico_download/outputs/target_images/generator/nano-banana/round0/png"

        # 池子二：我们自己用 gpt-image-2 生成过的那批，按源图 hash 找 + 核对指令
        gen_pool_root="${project_dir}/data/generated_image_pool/${source_name}"
        # 源图落盘名是 ImageID，池子文件名是 pico_<hash>，靠这个 manifest 中转
        hash_manifest="${image_dir}/pico_download/outputs/manifests/src_manifest.jsonl"

        # output dir：简化版输出目录
        output_dir="${module_dir}/outputs/${source_name}/pico/${sub}/${TIER}/${MIN_IMAGE_AESTHETIC}/simple_gen"

        # 核心产出：生成的 A'，每行 {uid, pool_path, accepted_from, source_subset, instruction}
        selected_file="${output_dir}/selected_images.jsonl"

        # 新生成的图直接落进这个目录，按 <uid>/gen<N>.png 存放
        gen_pool_dir="${project_dir}/data/generated_image_pool/${source_name}/${sub}/simple_gen/generator/gpt-image-2/round0/png"

        # display
        echo "input file:      ${input_file}"
        echo "tier:            ${TIER} / ${MIN_IMAGE_AESTHETIC}"
        echo "input images:    ${input_image_dir}"
        echo "image_key:       ${image_key}"
        echo "instruction_key: ${instruction_key}"
        echo "sample_mode:     ${SAMPLE_MODE}"
        echo "max_images:      ${MAX_IMAGES}"
        echo "seed:            ${SEED}"
        echo "tgt_pool_dir:    ${tgt_pool_dir}"
        echo "gen_pool_root:   ${gen_pool_root}"
        echo "hash_manifest:   ${hash_manifest}"
        echo "--- 产出 ---"
        echo "selected_file:   ${selected_file}"
        echo "gen_pool_dir:    ${gen_pool_dir}"
        echo "output_dir:      ${output_dir}"

        # 检查输入文件是否存在
        if [ ! -f "${input_file}" ]; then
            echo "ERROR: 输入文件不在: ${input_file}" >&2
            echo "       06 的产出按阈值档分目录。这个子集现有的档：" >&2
            ls -1 "${input_dir}/${source_name}/pico/${sub}/" 2>/dev/null | sed 's/^/         /' >&2
            echo "       用 MIN_SHORT_SIDE=<数> MIN_AESTHETIC_SCORE=<数> MIN_IMAGE_AESTHETIC=<数> 指定" >&2
            echo "       当前 TIER=${TIER} MIN_IMAGE_AESTHETIC=${MIN_IMAGE_AESTHETIC}" >&2
            exit 1
        fi

        # 运行简化版生成脚本
        python -m src.simple_generate \
            --input_file "${input_file}" \
            --input_image_dir "${input_image_dir}" \
            --image_key "${image_key}" \
            --instruction_key "${instruction_key}" \
            --tgt_pool_dir "${tgt_pool_dir}" \
            --gen_pool_root "${gen_pool_root}" \
            --hash_manifest "${hash_manifest}" \
            --output_dir "${output_dir}" \
            --gen_pool_dir "${gen_pool_dir}" \
            --sample_mode "${SAMPLE_MODE}" \
            --max_images ${MAX_IMAGES} \
            --seed ${SEED}

        echo ""
        echo "===== 完成 ${MODE} / ${sub} ====="
        echo "生成结果: ${selected_file}"
        if [ -f "${selected_file}" ]; then
            echo "已生成图片数: $(wc -l < "${selected_file}")"
        fi
        echo ""
    done
else
    echo "Usage: $0 {pico} {sft|preference|multi-turn|all}"
    exit 1
fi
