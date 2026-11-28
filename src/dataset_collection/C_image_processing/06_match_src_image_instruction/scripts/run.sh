#!/usr/bin/env bash
# 指令是否
# •	A long, detailed instruction
# •	One concise, natural language instruction that a user might give to an image editing model
# •	The instruction MUST be grounded in the visible content (objects, colors, positions) and be closely related to the image content.
# •	编辑的操作包括不限于：删除、增加、修改、替换、交换等。
# •	编辑指令的类型涉及到人脸、毛发、身体躯干、人像整体四个大类的编辑。

set -eu

# 06/03、06/04 使用指令类别或具体指令，UID 不跨 subset 重复，跨 subset 扫描无收益且浪费内存。
# 06/02 的纯图片判断仍保留按图片引用的跨 subset 复用。

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
instruction_dir="${project_dir}/data/source_instruction_download/"
image_dir=${project_dir}"/data/source_image_download"
# 代码目录在这里
module_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction"
# 读 05_filter_src_image 全量测量值。
input_dir="${project_dir}/src/dataset_collection/C_image_processing/05_filter_src_image/outputs/02_aesthetic_scoring"

# 调用的模型。必须在 src/llm_client/model_registry.py 里注册过
# ENGINE_LIGHT="${ENGINE_LIGHT:-gpt-6-luna}"
# ENGINE_MID="${ENGINE_MID:-gpt-6-sol}"
# ENGINE_HIGH="${ENGINE_HIGH:-gpt-6-sol-xhigh}"

# GENERATOR_ENGINE 用于 01 分类、02 图像质量和 03 pre-check。
# GENERATOR_ENGINE="${GENERATOR_ENGINE:-gpt-6-luna}"
GENERATOR_ENGINE="${GENERATOR_ENGINE:-deepseek-v4.1-flash-1017}"
# 2026-11-09：历史 Sonnet/MiniMax 分歧集按临时脚本确定性顺序取前 100 条，使用相同原图、指令和 Judge prompt 复判。
# 与正式 MiniMax 的定向复判对照（MiniMax 正式结果：98 pass / 2 fail）：
# | 模型                         | 本轮 pass | 本轮 fail | 与正式 MiniMax 一致 |
# |------------------------------|-----------|-----------|---------------------|
# | MiniMax-M3.1-Flash（正式）   |        98 |         2 | 基线                |
# | DeepSeek V4.1 Flash 1017     |        94 |         6 | 94/100（94%）       |
# | Qwen 3.8 Flash               |        99 |         1 | 99/100（99%）       |
# | Gemini 3.8 Flash             |        97 |         3 | 97/100（97%）       |
# | Gemini 4 Argon               |        92 |         8 | 92/100（92%）       |
# | GPT-6-sol                    |        94 |         6 | 94/100（94%）       |
# 这是定向分歧样本上的一致率，不是人工准确率，也不能单独证明哪个模型更准确；正式 MiniMax 结果保留。
# 逐条样本、图片、理由和限制见 README.md 链接的 all_models_100_review.html。
# REVIEW_MODELS="${REVIEW_MODELS:-gpt-6-sol,qwen3.8-flash,gemini-3.8-flash}"
# REVIEW_MODELS="${REVIEW_MODELS:-qwen3.8-flash,MiniMax-M3.1-Flash,gemini-3.8-flash}"
REVIEW_MODELS="${REVIEW_MODELS:-qwen3.8-flash,MiniMax-M3.1-Flash,gpt-6-sol}"
# FIX_MODEL="${FIX_MODEL:-gpt-6-luna}"
# FIX_MODEL="${FIX_MODEL:-deepseek-v4.1-flash-1017}"
FIX_MODEL="${FIX_MODEL:-MiniMax-M3.1-Flash}"

# 调用llm的并发数(与batch大小无关)
CALL_LLM_WORKER_LIGHT="${CALL_LLM_WORKER_LIGHT:-40}"
CALL_LLM_WORKER_MID="${CALL_LLM_WORKER_MID:-10}"
CALL_LLM_WORKER_HIGH="${CALL_LLM_WORKER_HIGH:-10}"

# 重新修改次数
MAX_FIX_TRIES="${MAX_FIX_TRIES:-5}"

# 06/04 必须 image_in_taxonomy.in_taxonomy is True；缺失/待检查/失败/错误均跳过。
# 此条件不用于 01/02/03，03 负责产生身体区域检查结果。
# ---- 阈值参数（改这两个参数无需重跑以前的结果）----
MIN_SHORT_SIDE="${MIN_SHORT_SIDE:-512}" # 图片短边最小值（像素）,来自 real_image_ref_info.size.short_side
MIN_AESTHETIC_CLIP="${MIN_AESTHETIC_CLIP:-5}" # CLIP 美学分最小值（1-10），来自 real_image_ref_info.aesthetic_clipscore
MIN_AESTHETIC_PORTRAIT="${MIN_AESTHETIC_PORTRAIT:-6}" # VLM 人像美学分(1-10) ，人工级评分 + 人像判断, 5 分是不美不丑。在 03 产生

MODE=${1:-}
SUBSET=${2:-}
# 第三个参数选择阶段；省略时执行全部阶段。第二个参数 all 仅表示全部子集。
STAGE=${3:-all}
if [ "$STAGE" != "01" ] && [ "$STAGE" != "02" ] && [ "$STAGE" != "03" ] && [ "$STAGE" != "04" ] && [ "$STAGE" != "all" ]; then
    echo "无效阶段：${STAGE}；可选：01、02、03、04、all" >&2
    exit 1
fi
if [ "$#" -gt 3 ]; then
    echo "Usage: $0 <数据集> <子集|all> [01|02|03|04|all]" >&2
    exit 1
fi
echo "[run] dataset=${MODE} subset=${SUBSET} stage=${STAGE}"

# pico 同时接受 sft 和 pico/sft，JSONL 目录统一使用 pico/sft。
if [ "$MODE" = "pico" ]; then
    case "$SUBSET" in
        sft|preference|multi-turn) SUBSET="pico/${SUBSET}" ;;
    esac
fi

# 产出路径里 <数据集>/<子集> 那一段，pico 和 gie 形状不同：
#   pico: pico-banana-400k/pico/sft
#   gie:  gpt-image-edit-1.5m/omniedit/original
#   imgedit: imgedit/imgedit/action
#   omniedit_original: omniedit_original/original
if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(pico/sft pico/preference pico/multi-turn)
    elif [ "$MODE" = "gie" ]; then
        all_subsets=(ultraedit omniedit/original omniedit/complex omniedit/rewrite)
    elif [ "$MODE" = "imgedit" ]; then
        # Hybrid 目录键仍为 hybrid；当前仅含 part0/2/6 的 2,915 条可溯源记录，不是完整 Hybrid。
        # 三个多轮子集仅保留自然图溯源命中的 case，按 real_image_ref 读取。
        all_subsets=(action add adjust_canny background content_memory content_understanding hybrid remove replace style_transfer version_backtracking)
    elif [ "$MODE" = "omniedit_original" ]; then
        all_subsets=(original rewrite complex)
    fi
else
    all_subsets=("$SUBSET")
fi



if [ "$MODE" = "pico" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[all] ===== ${MODE} / ${sub} ====="

        source_name="pico-banana-400k"

        # input file（05 的 02_aesthetic_scoring 全量产出，01-05 会按阈值筛选）
        # 严格按照输入多少条就输出多少条
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # input images
        input_image_dir="${image_dir}/pico_download/outputs/source_images"

        # 主要检查的图片的字段
        image_key="real_image_ref"

        # 输出文件
        output_classify_file="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_quality_file="${module_dir}/outputs/02_judge_image_quality/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_in_taxonomy_file="${module_dir}/outputs/03_classify_image_in_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_fix_forward_file="${module_dir}/outputs/04_judge_and_fix_forward/${source_name}/${sub}/hc_labeled.jsonl"

        # 输出的上游文件夹，方便查找已判过的case直接复用，不重复调 VLM。
        output_scan_classify_root="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}"
        output_scan_image_quality_root="${module_dir}/outputs/02_judge_image_quality/${source_name}"

        # display
        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  06/04 另需：image_in_taxonomy.in_taxonomy is True'
        echo "input file: "${input_file}
        echo "input images dir: "${input_image_dir}
        echo "image_key: "${image_key}
        echo "generator_engine: ${GENERATOR_ENGINE}"
        echo "review_models: ${REVIEW_MODELS}"
        echo "fix_model: ${FIX_MODEL}"
        echo "output_classify_file: "${output_classify_file}
        echo "output_image_quality_file: "${output_image_quality_file}
        echo "output_image_in_taxonomy_file: "${output_image_in_taxonomy_file}
        echo "output_judge_and_fix_forward_file: "${output_judge_and_fix_forward_file}
        echo "output_scan_classify_root: "${output_scan_classify_root}
        echo "output_scan_image_quality_root: "${output_scan_image_quality_root}


        # ---- 01 按四大类体系重新分类，按阈值筛选（纯文本，不读图）----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_classify_instruction_in_taxonomy \
                --input_file ${input_file} \
                --image_key ${image_key} \
                --min_short_side ${MIN_SHORT_SIDE} \
                --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_classify_root}" \
                --output_file "${output_classify_file}"
        fi

        # ---- 02 读图：是不是人像、美感几分。按图去重，不看指令 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_classify_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_classify_file}" >&2
                continue
            fi
            python -m src.02_judge_image_quality \
                --input_file ${output_classify_file} \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --min_short_side ${MIN_SHORT_SIDE} \
                --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_image_quality_root}" \
                --output_file "${output_image_quality_file}"
        fi

        # ---- 04: 多模型 review + 单模型 fix forward（循环）----
        # 读图 + 读指令：多模型投票判定 forward 在 A 上能不能落地，单模型循环改写直到 pass
        # 输出：judge_info（多模型投票结果 + review_history）+ fix_info（改写后的 forward）
        # 注意：不再生成 reverse，reverse 移到编辑后单独做（需要看到真实的 A'）
        #
        # Review 模型选择（3 个模型，避免 2 个模型 1:1 平局）：
        # ⚠️ 不要随便换模型！某些模型在空间方向判断（left/right）上非常不可靠。
        #
        # 已测试模型总结（test case: pico_sft_206205_v0 方向错误检测）：
        #   ✓ gpt-5.6-sol:       准确识别方向错误，判断稳定可靠
        #   ✓ gemini-3.8-flash:  准确识别方向错误，成本效益好
        #   ✓ claude-opus-5:     判断最详细，能区分真正的方向错误 vs 参考系混淆
        #
        #   ✗ MiniMax-M3:        方向判断不可靠，把错误的 "viewer's right" 判断为正确
        #   ✗ qwen3.5-flash:     同样把方向错误判断为正确
        #   ✗ glm-5.3-flash:     判断不准确，降低投票准确性
        #   ✗ gpt-5.4:           准确性不如 gpt-5.6-sol
        #   ✗ claude-sonnet-5:   不如 claude-opus-5 准确
        #
        # 实测对比：
        #   5 模型（含 MiniMax-M3/qwen3.5-flash/glm-5.3-flash）：grounded 3/5 → pass（错误放行）
        #   3 模型（gpt-5.6-sol/gemini-3.8-flash/claude-opus-5）：grounded 0/3 → fail（正确识别）
        #
        # 结论：准确性 > 数量。3 个强模型按 2/3 多数票判断，比 5 个模型（其中 3 个不靠谱）投票更可靠。
        #
        # 详细的测试过程、模型对比、设计理由见：tests/test_single_case_mllm_vote.py
        # 运行测试：python3 tests/test_single_case_mllm_vote.py
        # - "为什么选这 3 个模型？" → 看 run.sh 的注释
        # - "具体怎么测的？测试数据是什么？" → 运行 python3 tests/test_single_case_mllm_vote.py
        # - "想测试其他模型怎么办？" → 修改测试脚本的 review_models 参数
        # ---- 03 Body visual region check: 逐条保存，支持断点续跑 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_image_quality_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_image_quality_file}" >&2
                continue
            fi
            python -m src.03_classify_image_in_taxonomy \
                --input_file "${output_image_quality_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_file "${output_image_in_taxonomy_file}" 
        fi

        # # # ---- 04 Review/Fix: reads 03; does not call body-region checks ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_image_in_taxonomy_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_image_in_taxonomy_file}" >&2
                continue
            fi
            python -m src.04_judge_and_fix_forward \
                --input_file "${output_image_in_taxonomy_file}" \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --review_models "${REVIEW_MODELS}" \
                --fix_model "${FIX_MODEL}" \
                --max_fix_retries "${MAX_FIX_TRIES}" \
                --min_short_side ${MIN_SHORT_SIDE} \
                --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
                --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
                --output_file "${output_judge_and_fix_forward_file}" \
                --workers "${CALL_LLM_WORKER_MID}"
        fi

    done

elif [ "$MODE" = "imgedit" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[imgedit] ===== ${sub} ====="

        source_name="imgedit"

        # C/05 的全量美学打分结果；各步骤按阈值筛选，但保留全部输入记录。
        input_file="${input_dir}/${source_name}/imgedit/${sub}/hc_labeled.jsonl"

        # real_image_ref 相对 imgedit_download/outputs（例如 source_images/action/xxx.jpg）。
        # Add 的自然原图是原数据的目标图，B/05 已将 real_image_ref 指向 target_images/。
        # 其他子集指向 source_images/；这里统一读取 real_image_ref，无需单独处理 Add。
        input_image_dir="${image_dir}/imgedit_download/outputs"
        image_key="real_image_ref"

        # 输出文件
        output_classify_file="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        output_image_quality_file="${module_dir}/outputs/02_judge_image_quality/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        output_image_in_taxonomy_file="${module_dir}/outputs/03_classify_image_in_taxonomy/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        output_judge_and_fix_forward_file="${module_dir}/outputs/04_judge_and_fix_forward/${source_name}/imgedit/${sub}/hc_labeled.jsonl"

        # 扫描同一数据集的已有结果，供断点续跑与跨 subset 复用。
        output_scan_classify_root="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}"
        output_scan_image_quality_root="${module_dir}/outputs/02_judge_image_quality/${source_name}"

        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  06/04 另需：image_in_taxonomy.in_taxonomy is True'
        echo "input file: ${input_file}"
        echo "input images dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "generator_engine: ${GENERATOR_ENGINE}"
        echo "review_models: ${REVIEW_MODELS}"
        echo "fix_model: ${FIX_MODEL}"
        echo "output_classify_file: ${output_classify_file}"
        echo "output_image_quality_file: ${output_image_quality_file}"
        echo "output_image_in_taxonomy_file: ${output_image_in_taxonomy_file}"
        echo "output_judge_and_fix_forward_file: ${output_judge_and_fix_forward_file}"
        echo "output_scan_classify_root: ${output_scan_classify_root}"
        echo "output_scan_image_quality_root: ${output_scan_image_quality_root}"


        # ---- 01 按四大类体系重新分类，按阈值筛选（纯文本，不读图）----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_classify_instruction_in_taxonomy \
                --input_file "${input_file}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_classify_root}" \
                --output_file "${output_classify_file}"
        fi

        # ---- 02 读图：是不是人像、美感几分。按图去重，不看指令 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_classify_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_classify_file}" >&2
                continue
            fi
            python -m src.02_judge_image_quality \
                --input_file "${output_classify_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_image_quality_root}" \
                --output_file "${output_image_quality_file}"
        fi

        # # ---- 04 多模型 review + 单模型循环修正正向指令 ----
        # # 与 Pico 相同：读图及指令，写出 judge_info 和 fix_info。
        # ---- 03 Body visual region check: 逐条保存，支持断点续跑 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_image_quality_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_image_quality_file}" >&2
                continue
            fi
            python -m src.03_classify_image_in_taxonomy \
                --input_file "${output_image_quality_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_file "${output_image_in_taxonomy_file}" 
        fi

        # ---- 04 Review/Fix: reads 03; does not call body-region checks ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_image_in_taxonomy_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_image_in_taxonomy_file}" >&2
                continue
            fi
            python -m src.04_judge_and_fix_forward \
                --input_file "${output_image_in_taxonomy_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --review_models "${REVIEW_MODELS}" \
                --fix_model "${FIX_MODEL}" \
                --max_fix_retries "${MAX_FIX_TRIES}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_judge_and_fix_forward_file}" \
                --workers "${CALL_LLM_WORKER_MID}"
        fi
    done

elif [ "$MODE" = "gie" ]; then
    # gpt-image-edit-1.5m
    #   bash scripts/run.sh gie all
    #   bash scripts/run.sh gie omniedit/original
    #
    # 01 跑完看过通过率了（1024 档：original 71.5%、complex 10.3%、
    # rewrite 25.0%），量级可控，02-05 跟 pico 一样接上，形状照抄。
    for sub in "${all_subsets[@]}"; do
        echo "[gie] ===== ${sub} ====="

        source_name="gpt-image-edit-1.5m"

        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # OmniEdit 已迁移：由官方清单按图片 ID 解析目录、扩展名及真实原图侧。
        if [[ "${sub%%/*}" == "omniedit" ]]; then
            input_image_dir="${image_dir}/omniedit_original_download"
        else
        input_image_dir="${image_dir}/gpt_image_1_5m_download/outputs/source_images/${sub%%/*}"
        fi

        image_key="real_image_ref"

        # 输出文件
        output_classify_file="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_quality_file="${module_dir}/outputs/02_judge_image_quality/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_in_taxonomy_file="${module_dir}/outputs/03_classify_image_in_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_fix_forward_file="${module_dir}/outputs/04_judge_and_fix_forward/${source_name}/${sub}/hc_labeled.jsonl"

        # 输出的上游文件夹，方便查找已判过的 case 直接复用，不重复调 VLM。
        output_scan_classify_root="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}"
        # omniedit 三个子集共用同一批图，02 扫描根设在 <数据集> 这一级互相能看见。
        # ⚠ 别并行跑 subset：互相扫不到对方还没写出的结果，共图会被判两遍。
        output_scan_image_quality_root="${module_dir}/outputs/02_judge_image_quality/${source_name}"

        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  06/04 另需：image_in_taxonomy.in_taxonomy is True'
        echo "input file: "${input_file}
        echo "input images dir: "${input_image_dir}
        echo "image_key: "${image_key}
        echo "generator_engine: ${GENERATOR_ENGINE}"
        echo "review_models: ${REVIEW_MODELS}"
        echo "fix_model: ${FIX_MODEL}"
        echo "output_classify_file: "${output_classify_file}
        echo "output_image_quality_file: "${output_image_quality_file}
        echo "output_image_in_taxonomy_file: "${output_image_in_taxonomy_file}
        echo "output_judge_and_fix_forward_file: "${output_judge_and_fix_forward_file}
        echo "output_scan_classify_root: "${output_scan_classify_root}
        echo "output_scan_image_quality_root: "${output_scan_image_quality_root}


        # ---- 01 按四大类体系重新分类，落不进体系的标 in_taxonomy=false（纯文本，不读图）----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_classify_instruction_in_taxonomy \
                --input_file ${input_file} \
                --image_key ${image_key} \
                --min_short_side ${MIN_SHORT_SIDE} \
                --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_classify_root}" \
                --output_file "${output_classify_file}"
        fi

        # ---- 02 读图：是不是人像、美感几分。按图去重，不看指令 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_classify_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_classify_file}" >&2
                continue
            fi
            python -m src.02_judge_image_quality \
                --input_file ${output_classify_file} \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --min_short_side ${MIN_SHORT_SIDE} \
                --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_image_quality_root}" \
                --output_file "${output_image_quality_file}"
        fi

        # ---- 04: 多模型 review + 单模型 fix forward（循环）----
        # 读图 + 读指令：多模型投票判定 forward 在 A 上能不能落地，单模型循环改写直到 pass
        # 输出：judge_info（多模型投票结果 + review_history）+ fix_info（改写后的 forward）
        # 注意：不再生成 reverse，reverse 移到编辑后单独做（需要看到真实的 A'）
        #
        # Review 模型选择（3 个模型，避免 2 个模型 1:1 平局）：
        # ⚠️ 不要随便换模型！某些模型在空间方向判断（left/right）上非常不可靠。
        #
        # 已测试模型总结（test case: pico_sft_206205_v0 方向错误检测）：
        #   ✓ gpt-5.6-sol:       准确识别方向错误，判断稳定可靠
        #   ✓ gemini-3.8-flash:  准确识别方向错误，成本效益好
        #   ✓ claude-opus-5:     判断最详细，能区分真正的方向错误 vs 参考系混淆
        #
        #   ✗ MiniMax-M3:        方向判断不可靠，把错误的 "viewer's right" 判断为正确
        #   ✗ qwen3.5-flash:     同样把方向错误判断为正确
        #   ✗ glm-5.3-flash:     判断不准确，降低投票准确性
        #   ✗ gpt-5.4:           准确性不如 gpt-5.6-sol
        #   ✗ claude-sonnet-5:   不如 claude-opus-5 准确
        #
        # 实测对比：
        #   5 模型（含 MiniMax-M3/qwen3.5-flash/glm-5.3-flash）：grounded 3/5 → pass（错误放行）
        #   3 模型（gpt-5.6-sol/gemini-3.8-flash/claude-opus-5）：grounded 0/3 → fail（正确识别）
        #
        # 结论：准确性 > 数量。3 个强模型按 2/3 多数票判断，比 5 个模型（其中 3 个不靠谱）投票更可靠。
        #
        # Fix 模型选择（单个模型 + 多轮重试）：
        # 理念：Review 强 + Fix 弱（有反馈循环兜底）> Review 弱 + Fix 强
        #
        # 已测试模型总结（pico all 数据集，29 条需要 review 的记录）：
        #   ✓ gemini-3.8-flash:  修复效率 100%（9 条需修复，全部 1 次成功）
        #                        关键 case（pico_sft_237277_v0）1 次修复成功
        #                        第 1 轮识别问题更全面（9/29 需修复 vs MiniMax 7/29）
        #                        价格便宜（flash 级别）
        #
        #   ✗ MiniMax-M3:        修复效率 85.7%（7 条需修复，1 条需要 2 次）
        #                        关键 case 需要 2 次修复（第 1 次改得不彻底）
        #                        第 1 轮判断较宽松（可能漏掉问题）
        #
        #   ✗ gpt-5.6-luna:      倾向于"换措辞"而非"真正改动作或结果"
        #                        看到 FIX OPTIONS 但不执行
        #
        # 结论：gemini-3.8-flash 在修复质量、效率、成本上都优于其他候选模型。
        #
        # 详细的测试过程、模型对比、设计理由见：tests/test_single_case_mllm_vote.py
        # 运行测试：python3 tests/test_single_case_mllm_vote.py
        # ---- 03 Body visual region check: 逐条保存，支持断点续跑 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_image_quality_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_image_quality_file}" >&2
                continue
            fi
            python -m src.03_classify_image_in_taxonomy \
                --input_file "${output_image_quality_file}" \
                --output_file "${output_image_in_taxonomy_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}"
        fi

        # ---- 04 Review/Fix: reads 03; does not call body-region checks ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_image_in_taxonomy_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_image_in_taxonomy_file}" >&2
                continue
            fi
            python -m src.04_judge_and_fix_forward \
                --input_file "${output_image_in_taxonomy_file}" \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --review_models "${REVIEW_MODELS}" \
                --fix_model "${FIX_MODEL}" \
                --max_fix_retries "${MAX_FIX_TRIES}" \
                --min_short_side ${MIN_SHORT_SIDE} \
                --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
                --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
                --output_file "${output_judge_and_fix_forward_file}" \
                --workers "${CALL_LLM_WORKER_MID}"
        fi
            
    done

elif [ "$MODE" = "omniedit_original" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[omniedit_original] ===== ${sub} ====="

        source_name="omniedit_original"

        # C/05 的全量美学打分结果；各步骤按阈值筛选，但保留全部输入记录。
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # 与 C/05 一致：real_image_ref 已含 outputs/.../omniedit_original/... 相对路径。
        # 自然图可能来自 source_images 或 target_images，统一按 real_image_ref 读取。
        input_image_dir="${image_dir}/omniedit_original_download"
        image_key="real_image_ref"

        # 输出文件
        output_classify_file="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_quality_file="${module_dir}/outputs/02_judge_image_quality/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_in_taxonomy_file="${module_dir}/outputs/03_classify_image_in_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_fix_forward_file="${module_dir}/outputs/04_judge_and_fix_forward/${source_name}/${sub}/hc_labeled.jsonl"

        # 扫描同一数据集的已有结果，供断点续跑与跨 subset 复用。
        output_scan_classify_root="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${source_name}"
        output_scan_image_quality_root="${module_dir}/outputs/02_judge_image_quality/${source_name}"

        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  06/04 另需：image_in_taxonomy.in_taxonomy is True'
        echo "input file: ${input_file}"
        echo "input images dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "generator_engine: ${GENERATOR_ENGINE}"
        echo "review_models: ${REVIEW_MODELS}"
        echo "fix_model: ${FIX_MODEL}"
        echo "output_classify_file: ${output_classify_file}"
        echo "output_image_quality_file: ${output_image_quality_file}"
        echo "output_image_in_taxonomy_file: ${output_image_in_taxonomy_file}"
        echo "output_judge_and_fix_forward_file: ${output_judge_and_fix_forward_file}"
        echo "output_scan_classify_root: ${output_scan_classify_root}"
        echo "output_scan_image_quality_root: ${output_scan_image_quality_root}"


        # ---- 01 按四大类体系重新分类，按阈值筛选（纯文本，不读图）----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_classify_instruction_in_taxonomy \
                --input_file "${input_file}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_classify_root}" \
                --output_file "${output_classify_file}"
        fi

        # ---- 02 读图：是不是人像、美感几分。按图去重，不看指令 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_classify_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_classify_file}" >&2
                continue
            fi
            python -m src.02_judge_image_quality \
                --input_file "${output_classify_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_scan_root "${output_scan_image_quality_root}" \
                --output_file "${output_image_quality_file}"
        fi

        # # ---- 04 多模型 review + 单模型循环修正正向指令 ----
        # # 与 Pico 相同：读图及指令，写出 judge_info 和 fix_info。
        # ---- 03 Body visual region check: 逐条保存，支持断点续跑 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_image_quality_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_image_quality_file}" >&2
                continue
            fi
            python -m src.03_classify_image_in_taxonomy \
                --input_file "${output_image_quality_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --engine "${GENERATOR_ENGINE}" \
                --worker "${CALL_LLM_WORKER_LIGHT}" \
                --output_file "${output_image_in_taxonomy_file}" 
        fi

        # ---- 04 Review/Fix: reads 03; does not call body-region checks ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_image_in_taxonomy_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_image_in_taxonomy_file}" >&2
                continue
            fi
            python -m src.04_judge_and_fix_forward \
                --input_file "${output_image_in_taxonomy_file}" \
                --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" \
                --review_models "${REVIEW_MODELS}" \
                --fix_model "${FIX_MODEL}" \
                --max_fix_retries "${MAX_FIX_TRIES}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_judge_and_fix_forward_file}" \
                --workers "${CALL_LLM_WORKER_MID}"
        fi
    done

else
    echo "Usage: $0 {pico|gie|imgedit|omniedit_original} <子集|all> [01|02|03|04|all]"
    echo "  $0 pico {sft|preference|multi-turn|all} [01|02|03|04|all]"
    echo "  $0 gie  {ultraedit|omniedit/original|omniedit/complex|omniedit/rewrite|all} [01|02|03|04|all]"
    echo "  $0 imgedit {action|add|adjust_canny|background|content_memory|content_understanding|hybrid|remove|replace|style_transfer|version_backtracking|all} [01|02|03|04|all]"
    echo "  $0 omniedit_original {original|rewrite|complex|all} [01|02|03|04|all]"
    echo "  阶段参数省略时默认为 all，依序执行 01、02、03、04。"
    exit 1
fi
