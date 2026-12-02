#!/usr/bin/env bash
# 读取 07 的输出，为 best_qualified 选中的目标图生成 tgt → src 的反向指令。
# generate → review → fix/review；原样保留未通过筛选的记录，输入多少条就输出多少条。

set -eu

# 08 使用具体指令和图片生成、审查反向指令，并非纯图片判断。
# 同一数据集内 uid 不跨 subset 重复，跨 subset UID 扫描无复用收益，且重复加载整条记录浪费内存。
# 05 和 06/02 的纯图片判断仍保留按图片引用跨 subset 复用，避免相同图像重复判断。

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_dir="${project_dir}/data/source_image_download"
# 代码目录在这里
module_dir="${project_dir}/src/dataset_collection/C_image_processing/08_generate_reverse_instruction"
# 只读 07/04 最终产物；必须同时有 accepted 状态和可定位的 best_qualified。
input_dir="${project_dir}/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/04_loop_generate_until_pass"

cd "${module_dir}" || exit 1

# 调用的模型，在本目录 src/llm_client/model_registry.py 中配置。
# GENERATOR_ENGINE="${GENERATOR_ENGINE:-gpt-6.1-terra}"
# GENERATOR_ENGINE="${GENERATOR_ENGINE:-gpt-6-luna}"
GENERATOR_ENGINE="${GENERATOR_ENGINE:-qwen3.8-flash}"
# GENERATOR_ENGINE="${GENERATOR_ENGINE:-deepseek-v4.1-flash}"
# GENERATOR_ENGINE="${GENERATOR_ENGINE:-deepseek-v4.1-flash-1017}"
# 可将第三个模型替换为 gemini-3.8-flash：REVIEW_MODELS="gpt-6-sol,MiniMax-M3.1-Flash,gemini-3.8-flash"
# 参考 06 forward Judge：2026-11-09 历史 Sonnet/MiniMax 分歧集确定性取前 100 条，以相同原图、指令和 Judge prompt 复判。
# 与正式 MiniMax 的定向复判对照（MiniMax 正式结果：98 pass / 2 fail）：
# | 模型                         | 本轮 pass | 本轮 fail | 与正式 MiniMax 一致 |
# |------------------------------|-----------|-----------|---------------------|
# | MiniMax-M3.1-Flash（正式）   |        98 |         2 | 基线                |
# | DeepSeek V4.1 Flash 1017     |        94 |         6 | 94/100（94%）       |
# | Qwen 3.8 Flash               |        99 |         1 | 99/100（99%）       |
# | Gemini 3.8 Flash             |        97 |         3 | 97/100（97%）       |
# | Gemini 4 Argon               |        92 |         8 | 92/100（92%）       |
# | GPT-6-sol                    |        94 |         6 | 94/100（94%）       |
# 这是正向原始分歧集中的定向样本，一致率不是人工准确率，也未验证 08 反向审查效果；MiniMax 正式结果保留。详见本目录 README 和 06 对照 HTML。
# REVIEW_MODELS="${REVIEW_MODELS:-qwen3.8-flash,MiniMax-M3.1-Flash,gemini-3.8-flash}"
# REVIEW_MODELS="${REVIEW_MODELS:-qwen3.8-flash,MiniMax-M3.1-Flash,gpt-6-sol-getoken}"
# REVIEW_MODELS="${REVIEW_MODELS:-qwen3.8-flash,MiniMax-M3.1-Flash,gpt-6-sol-tiantoken}"
# REVIEW_MODELS="${REVIEW_MODELS:-deepseek-v4.1-flash-1017,MiniMax-M3.1-Flash,gpt-6-sol-tiantoken}"
REVIEW_MODELS="${REVIEW_MODELS:-deepseek-v4.1-flash-1017,gemini-3.8-flash,gpt-6-sol-tiantoken}"
# FIX_MODEL="${FIX_MODEL:-gpt-6-luna}"
# FIX_MODEL="${FIX_MODEL:-qwen3.8-flash}"
# FIX_MODEL="${FIX_MODEL:-deepseek-v4.1-flash}"
FIX_MODEL="${FIX_MODEL:-deepseek-v4.1-flash-1017}"

# 调用 llm 的样本并发数；1 表示串行。
CALL_LLM_WORKER_MID="${CALL_LLM_WORKER_MID:-30}"
MAX_FIX_RETRIES="${MAX_FIX_RETRIES:-${MAX_FIX_TRIES:-5}}" # 修改次数上限；0 表示生成后只审查一次

# ---- 阈值参数（与 07 一致；06/04 默认 512/5/6，07/08 默认 512/5.5/7）----
# 所有阶段必须 image_in_taxonomy.in_taxonomy is True（06/03）；缺失/待检查/失败/错误均跳过。
MIN_SHORT_SIDE="${MIN_SHORT_SIDE:-512}" # real_image_ref_info.size.short_side
MIN_AESTHETIC_CLIP="${MIN_AESTHETIC_CLIP:-5.5}" # real_image_ref_info.aesthetic_clipscore
MIN_AESTHETIC_PORTRAIT="${MIN_AESTHETIC_PORTRAIT:-7}" # real_image_ref_portrait_info.aesthetic_score

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
    echo "Usage: $0 {pico|gie|imgedit|omniedit_original} {subset|all} [01|all]"
    exit 1
fi
MODE=${1:-}
SUBSET=${2:-}
# 第三个参数选择阶段；省略时执行全部阶段。第二个参数 all 仅表示全部子集。
STAGE=${3:-all}
if [ "$STAGE" != "01" ] && [ "$STAGE" != "all" ]; then
    echo "无效阶段：${STAGE}；可选：01、all" >&2
    exit 1
fi
echo "[run] dataset=${MODE} subset=${SUBSET} stage=${STAGE}"
case "$MODE" in
    pico|gie|imgedit|omniedit_original) ;;
    *) echo "Unknown mode: $MODE (expected pico, gie, imgedit or omniedit_original)"; exit 1 ;;
esac

# pico 同时接受 sft 和 pico/sft，JSONL 目录统一使用 pico/sft。
if [ "$MODE" = "pico" ]; then
    case "$SUBSET" in
        sft|preference|multi-turn) SUBSET="pico/${SUBSET}" ;;
    esac
fi

# 产出路径里 <数据集>/<子集> 那一段，pico 和 gie 形状不同：
#   pico: pico-banana-400k/pico/sft
#   gie:  gpt-image-edit-1.5m/omniedit/original
#   imgedit: imgedit/imgedit/content_memory
if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(pico/sft pico/preference pico/multi-turn)
    elif [ "$MODE" = "gie" ]; then
        all_subsets=(ultraedit omniedit/original omniedit/complex omniedit/rewrite)
    elif [ "$MODE" = "omniedit_original" ]; then
        all_subsets=(original rewrite complex)
    elif [ "$MODE" = "imgedit" ]; then
        all_subsets=(action add adjust_canny background content_memory content_understanding hybrid remove replace style_transfer version_backtracking)
    fi
else
    all_subsets=("$SUBSET")
fi

if [ "$MODE" = "pico" ] || [ "$MODE" = "imgedit" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[all] ===== ${MODE} / ${sub} ====="

        source_name="pico-banana-400k"
        record_subset="${sub}"
        input_image_dir="${image_dir}/pico_download/outputs/source_images"
        if [ "$MODE" = "imgedit" ]; then
            source_name="imgedit"
            record_subset="imgedit/${sub}"
            input_image_dir="${image_dir}/imgedit_download/outputs"
        fi

        # input file（07/04 产出，accepted 且包含 best_qualified）
        # 严格按照输入多少条就输出多少条
        input_file="${input_dir}/${source_name}/${record_subset}/hc_labeled.jsonl"

        # 主要检查的图片的字段
        image_key="real_image_ref"

        # 输出文件
        output_judge_and_fix_reverse_file="${module_dir}/outputs/01_judge_and_fix_reverse/${source_name}/${record_subset}/hc_labeled.jsonl"


        # display
        echo "阈值参数："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  身体可见区域：image_in_taxonomy.in_taxonomy is True（所有阶段必需）'
        echo "input_file: ${input_file}"
        echo "input_image_dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "generator_engine: ${GENERATOR_ENGINE}"
        echo "review_models: ${REVIEW_MODELS}"
        echo "fix_model: ${FIX_MODEL}"
        echo "max_fix_retries: ${MAX_FIX_RETRIES}"
        echo "workers: ${CALL_LLM_WORKER_MID}"
        echo "output_judge_and_fix_reverse_file: ${output_judge_and_fix_reverse_file}"


        # ---- 生成反向指令 + review + fix（循环）----
        # 只使用 best_qualified 的第一张；只有 reverse_verdict=pass 可作为合格训练指令。
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_judge_and_fix_reverse \
                --input_file "${input_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --generator_engine "${GENERATOR_ENGINE}" \
                --review_models "${REVIEW_MODELS}" \
                --fix_model "${FIX_MODEL}" \
                --max_fix_retries "${MAX_FIX_RETRIES}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_judge_and_fix_reverse_file}" \
                --workers "${CALL_LLM_WORKER_MID}"
        fi
    done
elif [ "$MODE" = "gie" ] || [ "$MODE" = "omniedit_original" ]; then
    # gie 与独立 omniedit_original 均保留上游 source/subset 目录结构
    #   bash scripts/run.sh gie all
    #   bash scripts/run.sh gie omniedit/original
    for sub in "${all_subsets[@]}"; do
        echo "[gie] ===== ${MODE} / ${sub} ====="

        source_name="gpt-image-edit-1.5m"
        if [ "$MODE" = "omniedit_original" ]; then
            source_name="omniedit_original"
        fi

        # input file（07/04 产出，accepted 且包含 best_qualified）
        # 严格按照输入多少条就输出多少条
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # input images
        if [ "$MODE" = "omniedit_original" ] || [[ "${sub%%/*}" == "omniedit" ]]; then
            input_image_dir="${image_dir}/omniedit_original_download"
        else
        input_image_dir="${image_dir}/gpt_image_1_5m_download/outputs/source_images/${sub%%/*}"
        fi

        # 主要检查的图片的字段
        image_key="real_image_ref"

        # 输出文件
        output_judge_and_fix_reverse_file="${module_dir}/outputs/01_judge_and_fix_reverse/${source_name}/${sub}/hc_labeled.jsonl"


        # display
        echo "阈值参数："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  身体可见区域：image_in_taxonomy.in_taxonomy is True（所有阶段必需）'
        echo "input_file: ${input_file}"
        echo "input_image_dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "generator_engine: ${GENERATOR_ENGINE}"
        echo "review_models: ${REVIEW_MODELS}"
        echo "fix_model: ${FIX_MODEL}"
        echo "max_fix_retries: ${MAX_FIX_RETRIES}"
        echo "workers: ${CALL_LLM_WORKER_MID}"
        echo "output_judge_and_fix_reverse_file: ${output_judge_and_fix_reverse_file}"


        # ---- 生成反向指令 + review + fix（循环）----
        # 只使用 best_qualified 的第一张；只有 reverse_verdict=pass 可作为合格训练指令。
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_judge_and_fix_reverse \
                --input_file "${input_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --generator_engine "${GENERATOR_ENGINE}" \
                --review_models "${REVIEW_MODELS}" \
                --fix_model "${FIX_MODEL}" \
                --max_fix_retries "${MAX_FIX_RETRIES}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_judge_and_fix_reverse_file}" \
                --workers "${CALL_LLM_WORKER_MID}"
        fi
    done
else
    echo "Usage: $0 {pico|gie|imgedit|omniedit_original} <子集|all> [01|all]"
    echo "  $0 pico {sft|preference|multi-turn|all} [01|all]"
    echo "  $0 gie  {ultraedit|omniedit/original|omniedit/complex|omniedit/rewrite|all} [01|all]"
    echo "  $0 imgedit {action|add|adjust_canny|background|content_memory|content_understanding|hybrid|remove|replace|style_transfer|version_backtracking|all} [01|all]"
    echo "  $0 omniedit_original {original|rewrite|complex|all} [01|all]"
    echo "  阶段参数省略时默认为 all，依序执行 01。"
    exit 1
fi
