#!/usr/bin/env bash
# run.sh 的 03 分片版。模型、阈值、路径和 Python 参数均保持与 run.sh 一致；
# 仅将 01/02/03 文件切换到 prepare 已生成的独立分片目录。

set -u

# 07/08 按 uid 处理指令及其生成结果；同一数据集内 uid 不跨 subset 重复，
# 因此跨 subset 扫描无法复用结果，还会重复加载当前输出和其他 subset 的整条记录，浪费内存。
# 05/06 的图像级判断可按 real_image_ref 跨 subset 复用，避免相同图像重复判断；
# 那里的图像复用机制仍有用，不应随 07 一起取消。

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_dir="${project_dir}/data/source_image_download"
# 代码目录在这里
module_dir="${project_dir}/src/dataset_collection/C_image_processing/07_generate_tgt_image/"
# 读 06 的最终正向指令产物。
input_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction/outputs/04_judge_and_fix_forward/"

# python -m src.xxx 从代码目录启动，评估入口通过完整包名导入。
export PYTHONPATH="${project_dir}/src/verifier_skill_refinement/sampling_and_filter${PYTHONPATH:+:$PYTHONPATH}"
cd "${module_dir}" || exit 1

# ---- 01 出题和 03/04 回答参数 ----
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
# 这是从历史分歧集定向抽取的样本，一致率不是人工准确率，也不代表 07 出题或回答审查的准确率；MiniMax 正式结果保留。详见本目录 README 和 06 对照 HTML。
# QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-deepseek-v4.1-flash-1017}"
# QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-deepseek-v4.1-flash-getoken}"
# QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-gpt-6.1-terra}"
# QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-gemini-3.8-flash}"
# QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-gpt-6-luna}"
# QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-qwen3.8-flash}"
# QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-MiniMax-M3.1-Flash}"
QUESTION_GEN_ENGINE="${QUESTION_GEN_ENGINE:-gpt-6.2-sol-tiantoken}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-MiniMax-M3.1-Flash}"
QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6.2-sol-tiantoken}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6.1-sol-tiantoken}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6.2-sol-tiantoken}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6-sol-getoken}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gemini-3.8-flash}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-qwen3.8-flash}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6.1-terra}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-deepseek-v4.1-flash-1017}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-deepseek-v4.1-flash-getoken}"

# ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-deepseek-v4.1-flash-1017}"
# ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-deepseek-v4.1-flash-getoken}"
# ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-gpt-6.1-terra}"
# ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-gemini-3.8-flash}"
# ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-gpt-6-luna}"
# ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-qwen3.8-flash}"
# ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-MiniMax-M3.1-Flash}"
ANSWER_GEN_ENGINE="${ANSWER_GEN_ENGINE:-gpt-6.2-sol-tiantoken}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-MiniMax-M3.1-Flash}"
ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6.2-sol-tiantoken}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6.1-sol-tiantoken}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6-sol-tiantoken}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6-sol-getoken}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gemini-3.8-flash}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-qwen3.8-flash}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6.1-terra}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-deepseek-v4.1-flash-1017}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-deepseek-v4.1-flash-getoken}"

# 07/03设置
MAX_QUESTION_REVISIONS="${MAX_QUESTION_REVISIONS:-10}"
MAX_ANSWER_REVISIONS="${MAX_ANSWER_REVISIONS:-10}"
Q_THRESHOLD="${Q_THRESHOLD:-5}"
C_THRESHOLD="${C_THRESHOLD:-6}"
E_THRESHOLD="${E_THRESHOLD:-6}"
P_THRESHOLD="${P_THRESHOLD:-6}"
PHOTO_FORMAT="${PHOTO_FORMAT:-jpeg}"
JPEG_QUALITY="${JPEG_QUALITY:-90}"

# ---- 并发参数 ----
# 外层 = 同时处理的记录数；内层 = 每条记录同时生成的图片数。
# 02 图片 API 并发上限 = 外层 WORKERS × 内层 CONCURRENT_PER_WORKER；当前默认值为 20 × 1 = 20。
# 01 的 QUESTION_WORKERS 和 03 的 ANSWER_WORKERS 默认也继承 WORKERS（相应阶段启用时）。
WORKERS="${WORKERS:-1}"                             # 02 外层：同时处理的记录数
CONCURRENT_PER_WORKER="${CONCURRENT_PER_WORKER:-1}"  # 02 内层：每条记录同时生成的图片数
LOOP_WORKERS="${LOOP_WORKERS:-1}"                    # 04 外层：同时处理的记录数

# ---- 阈值参数（01/02/03/04 共用；03/04 的 Q/C/E/P 用于候选筛选）----
# 所有阶段必须 image_in_taxonomy.in_taxonomy is True（06/03）；缺失/待检查/失败/错误均跳过。
MIN_SHORT_SIDE="${MIN_SHORT_SIDE:-512}"          # real_image_ref_info.size.short_side
MIN_AESTHETIC_CLIP="${MIN_AESTHETIC_CLIP:-5.5}"   # real_image_ref_info.aesthetic_clipscore
MIN_AESTHETIC_PORTRAIT="${MIN_AESTHETIC_PORTRAIT:-7}"  # real_image_ref_portrait_info.aesthetic_score（06/02 产出）

# ---- 生成参数（02/04 用）----
NUM_GEN="${NUM_GEN:-1}"                   # 完成检查的候选数下限；生成时补齐 gen1..genN
# EDIT_MODELS="${EDIT_MODELS:-nano-banana-pro,nano-banana-2,gemini-nano-banana-2.1,gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,MiniMax-H3-Image,gpt-image-2}"  # 一个名称用单模型；多个名称逐张随机抽取；未设置或为空时使用默认池
# EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,MiniMax-H3-Image-local-139,MiniMax-H3-Image-local-140,MiniMax-H3-Image-local-Context-IR-139,MiniMax-H3-Image-local-Context-IR-140,gemini-nano-banana-2.1,doubao-seedream-5-5}"
# EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,gemini-nano-banana-2.1-c}"
# EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,gemini-nano-banana-2.1-c,nano-banana-pro,gemini-nano-banana-2.1,gpt-image-2,gpt-image-2.5-flare-c,gpt-image-2.5-sunburst-c,gpt-image-2.6-flare-c,gpt-image-2.6-sunburst-c,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140}"
EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,gemini-nano-banana-2.1-c,nano-banana-pro,gemini-nano-banana-2.1,gpt-image-2,gpt-image-2.5-flare-c,gpt-image-2.5-sunburst-c,gpt-image-2.6-flare-c,gpt-image-2.6-sunburst-c}"
# EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,gemini-nano-banana-2.1-c,doubao-seedream-5-5,nano-banana-pro,gemini-nano-banana-2.1,gpt-image-2,MiniMax-H3-Image-minimax}"
# EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,MiniMax-H3-Image，MiniMax-H3-Image-local-140,MiniMax-H3-Image-local-139,MiniMax-H3-Image-local-Context-IR-139,MiniMax-H3-Image-local-Context-IR-140}"
# EDIT_MODELS="${EDIT_MODELS:-MiniMax-H3-Image-local-139,MiniMax-H3-Image-local-140}"
# EDIT_MODELS="${EDIT_MODELS:-MiniMax-H3-Image-local-Context-IR-140}"
# EDIT_MODELS="${EDIT_MODELS:-doubao-seedream-5-5,nano-banana-pro,gemini-nano-banana-2.1,gemini-nano-banana-2.1-c}"
# EDIT_MODELS="${EDIT_MODELS:-nano-banana-pro,MiniMax-H3-Image-minimax}"
# EDIT_MODELS="${EDIT_MODELS:-gemini-nano-banana-2.1,gpt-image-2.5-flare-c,gpt-image-2.5-sunburst-c,gpt-image-2.6-flare-c,gpt-image-2.6-sunburst-c,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140,MiniMax-H3-Image-local-Context-IR-140}"
# EDIT_MODELS="${EDIT_MODELS:-nano-banana-pro,gemini-nano-banana-2.1,gemini-nano-banana-2.1-c,MiniMax-H3-Image-minimax}"
# 一个名称用单模型；多个名称逐张随机抽取；未设置或为空时使用默认池
generation_model_dir="mixed_models"
# ---- loop 参数（04 用）----
# 每条记录候选图总数最多 MAX_IMAGES 张（包含 02 已有候选）；达到上限仍未选中就标记 drop。
# 04 图片 API 并发上限 = 外层 LOOP_WORKERS × 内层 LOOP_GEN_CONCURRENCY；当前默认值为 20 × 1 = 20。
MAX_IMAGES="${MAX_IMAGES:-10}"           # 每条记录候选图片总数上限
LOOP_NUM_GEN="${LOOP_NUM_GEN:-1}"         # 每条记录每轮尝试生成的图片数
LOOP_GEN_CONCURRENCY="${LOOP_GEN_CONCURRENCY:-1}" # 04 内层：每条记录同时生成的图片数

# 每个 subset 按所选阶段执行；默认 01 出题 → 02 生成候选 → 03 回答选图 → 04 循环补图。
QUESTION_WORKERS="${QUESTION_WORKERS:-$WORKERS}"
ANSWER_WORKERS="${ANSWER_WORKERS:-$WORKERS}"

MODE=${1:-}
SUBSET=${2:-}
STAGE=${3:-}
PART=${4:-}
TOTAL_PARTS=${5:-}

# 合并已完成的 03 分片：保持与本脚本相同的入口，避免手动拼接 JSONL。
if [ "$STAGE" = "merge" ]; then
    if [ "$MODE" != "omniedit_original" ] || [ "$SUBSET" != "original" ] || [ "$#" -ne 3 ]; then
        echo "Usage: $0 omniedit_original original merge" >&2
        exit 1
    fi
    shard_root="${module_dir}/outputs/03_judge_and_select_best_shards/${MODE}/${SUBSET}"
    python scripts/shard_stage03.py merge --work-root "${shard_root}"
    exit $?
fi

if [ "$STAGE" = "status" ]; then
    if [ "$#" -ne 3 ]; then
        echo "Usage: $0 <数据集> <子集> status" >&2
        exit 1
    fi
    shard_root="${module_dir}/outputs/03_judge_and_select_best_shards/${MODE}/${SUBSET}"
    python scripts/shard_stage03.py status --work-root "${shard_root}"
    exit $?
fi

if [ "$STAGE" != "03" ]; then
    echo "分片版只运行 03 阶段。" >&2
    exit 1
fi
if [ "$#" -ne 5 ]; then
    echo "Usage: $0 <数据集> <子集> 03 <当前片号> <总片数>" >&2
    echo "       $0 omniedit_original original merge" >&2
    echo "Example: $0 omniedit_original original 03 01 15" >&2
    exit 1
fi
if ! [[ "$PART" =~ ^[0-9]{2}$ ]] || ! [[ "$TOTAL_PARTS" =~ ^[1-9][0-9]*$ ]]; then
    echo "当前片号必须是两位数（如 01），总片数必须是正整数。" >&2
    exit 1
fi
if [ "$SUBSET" = "all" ]; then
    echo "分片版必须指定单个 subset，不能使用 all。" >&2
    exit 1
fi
if [ "$MODE" = "gie" ]; then
    echo "分片版按当前任务排除 gie/*。" >&2
    exit 1
fi

echo "[run] dataset=${MODE} subset=${SUBSET} stage=03 part=${PART}/${TOTAL_PARTS}"

configure_stage03_shard() {
    local relative_path shard_root actual_total part_number shard_index shard_dir
    relative_path="${output_judge_and_select_file#${module_dir}/outputs/03_judge_and_select_best/}"
    shard_root="${module_dir}/outputs/03_judge_and_select_best_shards/${relative_path%/hc_labeled.jsonl}"

    shopt -s nullglob
    local shard_dirs=("${shard_root}"/shard_*)
    actual_total=${#shard_dirs[@]}
    part_number=$((10#${PART}))
    if [ "$actual_total" -eq 0 ]; then
        echo "没有已准备的分片：${shard_root}" >&2
        exit 1
    fi
    if [ "$TOTAL_PARTS" -ne "$actual_total" ]; then
        echo "总片数不匹配：命令填写 ${TOTAL_PARTS}，实际准备 ${actual_total}。" >&2
        exit 1
    fi
    if [ "$part_number" -lt 1 ] || [ "$part_number" -gt "$actual_total" ]; then
        printf '片号无效：%s；可用范围 01-%02d。\n' "$PART" "$actual_total" >&2
        exit 1
    fi

    python - "$shard_root/manifest.json" "$Q_THRESHOLD" "$C_THRESHOLD" "$E_THRESHOLD" "$P_THRESHOLD" <<'PYCONFIG'
import json, sys
with open(sys.argv[1]) as stream:
    manifest = json.load(stream)
expected = dict(zip(("Q_threshold", "C_threshold", "E_threshold", "P_threshold"), map(float, sys.argv[2:])))
if manifest.get("selection_version") != "max_gap_single_defect_e_band_p_v2" or any(manifest.get(k) != v for k, v in expected.items()):
    raise SystemExit("分片 manifest 与当前选择规则不一致；请先完成迁移或使用匹配配置，勿直接续跑。")
PYCONFIG
    if [ "$?" -ne 0 ]; then exit 1; fi

    shard_index=$((part_number - 1))
    shard_dir=$(printf '%s/shard_%04d' "$shard_root" "$shard_index")
    output_questions_file="${shard_dir}/questions.jsonl"
    output_collect_and_generate_file="${shard_dir}/input.jsonl"
    output_judge_and_select_file="${shard_dir}/results.jsonl"
    stage03_shard_root="$shard_root"
    stage03_shard_index="$shard_index"
    printf '[shard] part %02d/%02d -> %s\n' "$part_number" "$actual_total" "$shard_dir"
}

verify_stage03_shard() {
    python "${module_dir}/scripts/shard_stage03.py" verify \
        --work-root "$stage03_shard_root" \
        --shard-index "$stage03_shard_index"
}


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
if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(pico/sft pico/preference pico/multi-turn)
    elif [ "$MODE" = "gie" ]; then
        all_subsets=(ultraedit omniedit/original omniedit/complex omniedit/rewrite)
    elif [ "$MODE" = "imgedit" ]; then
        all_subsets=(action add adjust_canny background content_memory content_understanding hybrid remove replace style_transfer version_backtracking) # background和style_transfer是空的，都在“是否是人像编辑”的判断中，被筛掉了。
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
        pool_name="${source_name}"

        # input file（06 的 04_judge_and_fix_forward 产出）
        # 严格按照输入多少条就输出多少条
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # input images
        input_image_dir="${image_dir}/pico_download/outputs/source_images"

        # 主要检查的图片的字段
        image_key="real_image_ref"

        # JSONL 用 pico/sft，图片池沿用 sft。
        image_subset="${sub#*/}"

        # 输出图片。04 与 02 分开，避免 02 扫描时混入补图候选。
        output_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"

        # 输出辅助图，与图片池路径一一对应，不放在 JSONL 目录下。
        output_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"

        # 题目直接读取 06，独立于候选图和答案进度。
        output_questions_file="${module_dir}/outputs/01_generate_questions/${source_name}/${sub}/hc_labeled.jsonl"
        # 输出文件
        output_collect_and_generate_file="${module_dir}/outputs/02_collect_and_generate_candidates/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_select_file="${module_dir}/outputs/03_judge_and_select_best/${source_name}/${sub}/hc_labeled.jsonl"
        output_loop_generate_file="${module_dir}/outputs/04_loop_generate_until_pass/${source_name}/${sub}/hc_labeled.jsonl"
        configure_stage03_shard

        # display
        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  身体可见区域：image_in_taxonomy.in_taxonomy is True（所有阶段必需）'
        echo "input_file: ${input_file}"
        echo "input_image_dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "edit_models: ${EDIT_MODELS}"
        echo "num_gen: ${NUM_GEN}"
        echo "question_gen_engine: ${QUESTION_GEN_ENGINE}"
        echo "question_review_engine: ${QUESTION_REVIEW_ENGINE}"
        echo "answer_gen_engine: ${ANSWER_GEN_ENGINE}"
        echo "answer_review_engine: ${ANSWER_REVIEW_ENGINE}"
        echo "q_threshold: ${Q_THRESHOLD}"
        echo "c_threshold: ${C_THRESHOLD}"
        echo "e_threshold: ${E_THRESHOLD}"
        echo "p_threshold: ${P_THRESHOLD}"
        echo "output_image_dir: ${output_image_dir}"
        echo "loop_image_dir: ${loop_image_dir}"
        echo "output_auxiliary_dir: ${output_auxiliary_dir}"
        echo "loop_auxiliary_dir: ${loop_auxiliary_dir}"
        echo "output_collect_and_generate_file: ${output_collect_and_generate_file}"
        echo "output_judge_and_select_file: ${output_judge_and_select_file}"
        echo "output_loop_generate_file: ${output_loop_generate_file}"

        # ---- 01 独立出题：无需 02 输出或 tgt 图片 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_generate_questions \
                --input_file "${input_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --question_engine "${QUESTION_GEN_ENGINE}" \
                --question_review_engine "${QUESTION_REVIEW_ENGINE}" \
                --max_question_revisions "${MAX_QUESTION_REVISIONS}" \
                --output_file "${output_questions_file}" \
                --workers "${QUESTION_WORKERS}" || exit 1
        fi

        # ---- 02 收集池子图 + 生成 N 张候选图 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_questions_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_questions_file}" >&2
                continue
            fi
            python -m src.02_collect_and_generate_candidates \
                --input_file "${output_questions_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_image_dir "${output_image_dir}" \
                --num_gen "${NUM_GEN}" \
                --models "${EDIT_MODELS}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_collect_and_generate_file}" \
                --workers "${WORKERS}" \
                --concurrent_per_worker "${CONCURRENT_PER_WORKER}" || exit 1
        fi


        # ---- 03 只回答、验证并选择 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_collect_and_generate_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_collect_and_generate_file}" >&2
                continue
            fi
            python -m src.03_judge_and_select_best \
                --input_file "${output_collect_and_generate_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --auxiliary_root "${output_auxiliary_dir}" \
                --output_file "${output_judge_and_select_file}" \
                --workers "${ANSWER_WORKERS}" || exit 1
            verify_stage03_shard || exit 1
        fi

        # ---- 04 循环补图 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_judge_and_select_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_judge_and_select_file}" >&2
                continue
            fi
            python -m src.04_loop_generate_until_pass \
                --input_file "${output_judge_and_select_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_file "${output_loop_generate_file}" \
                --gen_pool_dir "${loop_image_dir}" \
                --auxiliary_root "${loop_auxiliary_dir}" \
                --models "${EDIT_MODELS}" \
                --max_images "${MAX_IMAGES}" \
                --num_gen_per_round "${LOOP_NUM_GEN}" \
                --gen_concurrency "${LOOP_GEN_CONCURRENCY}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --workers "${LOOP_WORKERS}" || exit 1
        fi

    done
elif [ "$MODE" = "gie" ]; then
    # gpt-image-edit-1.5m
    #   bash scripts/run.sh gie all
    #   bash scripts/run.sh gie omniedit/original
    for sub in "${all_subsets[@]}"; do
        echo "[gie] ===== ${sub} ====="

        source_name="gpt-image-edit-1.5m"
        # JSONL 用 gpt-image-edit-1.5m，图片池沿用 gpt-image-1_5m。
        pool_name="gpt-image-1_5m"

        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # OmniEdit 由官方配对清单解析；不再引用旧下载目录。
        if [[ "${sub%%/*}" == "omniedit" ]]; then
            input_image_dir="${image_dir}/omniedit_original_download"
        else
        input_image_dir="${image_dir}/gpt_image_1_5m_download/outputs/source_images/${sub%%/*}"
        fi

        image_key="real_image_ref"
        image_subset="${sub}"

        # 输出图片。04 与 02 分开，避免 02 扫描时混入补图候选。
        output_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"

        # 输出辅助图，与图片池路径一一对应，不放在 JSONL 目录下。
        output_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"

        # 题目直接读取 06，独立于候选图和答案进度。
        output_questions_file="${module_dir}/outputs/01_generate_questions/${source_name}/${sub}/hc_labeled.jsonl"
        # 输出文件
        output_collect_and_generate_file="${module_dir}/outputs/02_collect_and_generate_candidates/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_select_file="${module_dir}/outputs/03_judge_and_select_best/${source_name}/${sub}/hc_labeled.jsonl"
        output_loop_generate_file="${module_dir}/outputs/04_loop_generate_until_pass/${source_name}/${sub}/hc_labeled.jsonl"
        configure_stage03_shard

        # display
        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  身体可见区域：image_in_taxonomy.in_taxonomy is True（所有阶段必需）'
        echo "input_file: ${input_file}"
        echo "input_image_dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "edit_models: ${EDIT_MODELS}"
        echo "num_gen: ${NUM_GEN}"
        echo "question_gen_engine: ${QUESTION_GEN_ENGINE}"
        echo "question_review_engine: ${QUESTION_REVIEW_ENGINE}"
        echo "answer_gen_engine: ${ANSWER_GEN_ENGINE}"
        echo "answer_review_engine: ${ANSWER_REVIEW_ENGINE}"
        echo "q_threshold: ${Q_THRESHOLD}"
        echo "c_threshold: ${C_THRESHOLD}"
        echo "e_threshold: ${E_THRESHOLD}"
        echo "p_threshold: ${P_THRESHOLD}"
        echo "output_image_dir: ${output_image_dir}"
        echo "loop_image_dir: ${loop_image_dir}"
        echo "output_auxiliary_dir: ${output_auxiliary_dir}"
        echo "loop_auxiliary_dir: ${loop_auxiliary_dir}"
        echo "output_collect_and_generate_file: ${output_collect_and_generate_file}"
        echo "output_judge_and_select_file: ${output_judge_and_select_file}"
        echo "output_loop_generate_file: ${output_loop_generate_file}"

        # ---- 01 独立出题：无需 02 输出或 tgt 图片 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_generate_questions \
                --input_file "${input_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --question_engine "${QUESTION_GEN_ENGINE}" \
                --question_review_engine "${QUESTION_REVIEW_ENGINE}" \
                --max_question_revisions "${MAX_QUESTION_REVISIONS}" \
                --output_file "${output_questions_file}" \
                --workers "${QUESTION_WORKERS}" || exit 1
        fi

        # ---- 02 收集池子图 + 生成 N 张候选图 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_questions_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_questions_file}" >&2
                continue
            fi
            python -m src.02_collect_and_generate_candidates \
                --input_file "${output_questions_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_image_dir "${output_image_dir}" \
                --num_gen "${NUM_GEN}" \
                --models "${EDIT_MODELS}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_collect_and_generate_file}" \
                --workers "${WORKERS}" \
                --concurrent_per_worker "${CONCURRENT_PER_WORKER}" || exit 1
        fi


        # ---- 03 只回答、验证并选择：不再生成题目 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_collect_and_generate_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_collect_and_generate_file}" >&2
                continue
            fi
            python -m src.03_judge_and_select_best \
                --input_file "${output_collect_and_generate_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --auxiliary_root "${output_auxiliary_dir}" \
                --output_file "${output_judge_and_select_file}" \
                --workers "${ANSWER_WORKERS}" || exit 1
            verify_stage03_shard || exit 1
        fi

        # ---- 04 循环补图 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_judge_and_select_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_judge_and_select_file}" >&2
                continue
            fi
            python -m src.04_loop_generate_until_pass \
                --input_file "${output_judge_and_select_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_file "${output_loop_generate_file}" \
                --gen_pool_dir "${loop_image_dir}" \
                --auxiliary_root "${loop_auxiliary_dir}" \
                --models "${EDIT_MODELS}" \
                --max_images "${MAX_IMAGES}" \
                --num_gen_per_round "${LOOP_NUM_GEN}" \
                --gen_concurrency "${LOOP_GEN_CONCURRENCY}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --workers "${LOOP_WORKERS}" || exit 1
        fi

    done
elif [ "$MODE" = "omniedit_original" ]; then
    # 对应 06_match_src_image_instruction 的 omniedit_original 独立数据集分支。
    #   bash scripts/run.sh omniedit_original all
    for sub in "${all_subsets[@]}"; do
        echo "[omniedit_original] ===== ${sub} ====="

        source_name="omniedit_original"
        pool_name="omniedit_original"

        # 输入沿用 06 的 outputs/04_judge_and_fix_forward/<source_name>/<subset> 结构。
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"
        input_image_dir="${image_dir}/omniedit_original_download"
        image_key="real_image_ref"
        image_subset="${sub}"

        # 图片池、辅助图和 JSONL 均独立落在 omniedit_original 数据集目录下。
        output_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"
        output_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"

        output_questions_file="${module_dir}/outputs/01_generate_questions/${source_name}/${sub}/hc_labeled.jsonl"
        output_collect_and_generate_file="${module_dir}/outputs/02_collect_and_generate_candidates/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_select_file="${module_dir}/outputs/03_judge_and_select_best/${source_name}/${sub}/hc_labeled.jsonl"
        output_loop_generate_file="${module_dir}/outputs/04_loop_generate_until_pass/${source_name}/${sub}/hc_labeled.jsonl"
        configure_stage03_shard

        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  身体可见区域：image_in_taxonomy.in_taxonomy is True（所有阶段必需）'
        echo "input_file: ${input_file}"
        echo "input_image_dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "edit_models: ${EDIT_MODELS}"
        echo "num_gen: ${NUM_GEN}"
        echo "question_gen_engine: ${QUESTION_GEN_ENGINE}"
        echo "question_review_engine: ${QUESTION_REVIEW_ENGINE}"
        echo "answer_gen_engine: ${ANSWER_GEN_ENGINE}"
        echo "answer_review_engine: ${ANSWER_REVIEW_ENGINE}"
        echo "q_threshold: ${Q_THRESHOLD}"
        echo "c_threshold: ${C_THRESHOLD}"
        echo "e_threshold: ${E_THRESHOLD}"
        echo "p_threshold: ${P_THRESHOLD}"
        echo "output_image_dir: ${output_image_dir}"
        echo "loop_image_dir: ${loop_image_dir}"
        echo "output_auxiliary_dir: ${output_auxiliary_dir}"
        echo "loop_auxiliary_dir: ${loop_auxiliary_dir}"
        echo "output_collect_and_generate_file: ${output_collect_and_generate_file}"
        echo "output_judge_and_select_file: ${output_judge_and_select_file}"
        echo "output_loop_generate_file: ${output_loop_generate_file}"

        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_generate_questions \
                --input_file "${input_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --question_engine "${QUESTION_GEN_ENGINE}" \
                --question_review_engine "${QUESTION_REVIEW_ENGINE}" \
                --max_question_revisions "${MAX_QUESTION_REVISIONS}" \
                --output_file "${output_questions_file}" \
                --workers "${QUESTION_WORKERS}" || exit 1
        fi

        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_questions_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_questions_file}" >&2
                continue
            fi
            python -m src.02_collect_and_generate_candidates \
                --input_file "${output_questions_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_image_dir "${output_image_dir}" \
                --num_gen "${NUM_GEN}" \
                --models "${EDIT_MODELS}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_collect_and_generate_file}" \
                --workers "${WORKERS}" \
                --concurrent_per_worker "${CONCURRENT_PER_WORKER}" || exit 1
        fi

        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_collect_and_generate_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_collect_and_generate_file}" >&2
                continue
            fi
            python -m src.03_judge_and_select_best \
                --input_file "${output_collect_and_generate_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --auxiliary_root "${output_auxiliary_dir}" \
                --output_file "${output_judge_and_select_file}" \
                --workers "${ANSWER_WORKERS}" || exit 1
            verify_stage03_shard || exit 1
        fi

        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_judge_and_select_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_judge_and_select_file}" >&2
                continue
            fi
            python -m src.04_loop_generate_until_pass \
                --input_file "${output_judge_and_select_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_file "${output_loop_generate_file}" \
                --gen_pool_dir "${loop_image_dir}" \
                --auxiliary_root "${loop_auxiliary_dir}" \
                --models "${EDIT_MODELS}" \
                --max_images "${MAX_IMAGES}" \
                --num_gen_per_round "${LOOP_NUM_GEN}" \
                --gen_concurrency "${LOOP_GEN_CONCURRENCY}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --workers "${LOOP_WORKERS}" || exit 1
        fi
    done
elif [ "$MODE" = "imgedit" ]; then
    # bash scripts/run.sh imgedit {action|add|adjust_canny|background|content_memory|content_understanding|hybrid|remove|replace|style_transfer|version_backtracking|all}
    for sub in "${all_subsets[@]}"; do
        echo "[imgedit] ===== ${sub} ====="

        source_name="imgedit"
        pool_name="${source_name}"

        input_file="${input_dir}/${source_name}/imgedit/${sub}/hc_labeled.jsonl"

        # real_image_ref 包含 source_images/ 或 target_images/ 前缀；Add 也按字段读取。
        input_image_dir="${image_dir}/imgedit_download/outputs"

        image_key="real_image_ref"
        image_subset="${sub}"

        # 输出图片。04 与 02 分开，避免 02 扫描时混入补图候选。
        output_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"

        # 输出辅助图，与图片池路径一一对应，不放在 JSONL 目录下。
        output_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/round0/png"
        loop_auxiliary_dir="${project_dir}/data/generated_auxiliary_pool/${pool_name}/${image_subset}/attempts/generator/${generation_model_dir}/loop/png"

        # 题目直接读取 06，独立于候选图和答案进度。
        output_questions_file="${module_dir}/outputs/01_generate_questions/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        # 输出文件
        output_collect_and_generate_file="${module_dir}/outputs/02_collect_and_generate_candidates/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        output_judge_and_select_file="${module_dir}/outputs/03_judge_and_select_best/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        output_loop_generate_file="${module_dir}/outputs/04_loop_generate_until_pass/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        configure_stage03_shard

        # display
        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo '  身体可见区域：image_in_taxonomy.in_taxonomy is True（所有阶段必需）'
        echo "input_file: ${input_file}"
        echo "input_image_dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "edit_models: ${EDIT_MODELS}"
        echo "num_gen: ${NUM_GEN}"
        echo "question_gen_engine: ${QUESTION_GEN_ENGINE}"
        echo "question_review_engine: ${QUESTION_REVIEW_ENGINE}"
        echo "answer_gen_engine: ${ANSWER_GEN_ENGINE}"
        echo "answer_review_engine: ${ANSWER_REVIEW_ENGINE}"
        echo "q_threshold: ${Q_THRESHOLD}"
        echo "c_threshold: ${C_THRESHOLD}"
        echo "e_threshold: ${E_THRESHOLD}"
        echo "p_threshold: ${P_THRESHOLD}"
        echo "output_image_dir: ${output_image_dir}"
        echo "loop_image_dir: ${loop_image_dir}"
        echo "output_auxiliary_dir: ${output_auxiliary_dir}"
        echo "loop_auxiliary_dir: ${loop_auxiliary_dir}"
        echo "output_collect_and_generate_file: ${output_collect_and_generate_file}"
        echo "output_judge_and_select_file: ${output_judge_and_select_file}"
        echo "output_loop_generate_file: ${output_loop_generate_file}"

        # ---- 01 独立出题：无需 02 输出或 tgt 图片 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.01_generate_questions \
                --input_file "${input_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --question_engine "${QUESTION_GEN_ENGINE}" \
                --question_review_engine "${QUESTION_REVIEW_ENGINE}" \
                --max_question_revisions "${MAX_QUESTION_REVISIONS}" \
                --output_file "${output_questions_file}" \
                --workers "${QUESTION_WORKERS}" || exit 1
        fi

        # ---- 02 收集池子图 + 生成 N 张候选图 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_questions_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_questions_file}" >&2
                continue
            fi
            python -m src.02_collect_and_generate_candidates \
                --input_file "${output_questions_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_image_dir "${output_image_dir}" \
                --num_gen "${NUM_GEN}" \
                --models "${EDIT_MODELS}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --output_file "${output_collect_and_generate_file}" \
                --workers "${WORKERS}" \
                --concurrent_per_worker "${CONCURRENT_PER_WORKER}" || exit 1
        fi


        # ---- 03 只回答、验证并选择：不再生成题目 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "03" ]; then
            if [ ! -f "${output_collect_and_generate_file}" ]; then
                echo "[skip] 缺少 03 输入：${output_collect_and_generate_file}" >&2
                continue
            fi
            python -m src.03_judge_and_select_best \
                --input_file "${output_collect_and_generate_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --auxiliary_root "${output_auxiliary_dir}" \
                --output_file "${output_judge_and_select_file}" \
                --workers "${ANSWER_WORKERS}" || exit 1
            verify_stage03_shard || exit 1
        fi

        # ---- 04 循环补图 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "04" ]; then
            if [ ! -f "${output_judge_and_select_file}" ]; then
                echo "[skip] 缺少 04 输入：${output_judge_and_select_file}" >&2
                continue
            fi
            python -m src.04_loop_generate_until_pass \
                --input_file "${output_judge_and_select_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_file "${output_loop_generate_file}" \
                --gen_pool_dir "${loop_image_dir}" \
                --auxiliary_root "${loop_auxiliary_dir}" \
                --models "${EDIT_MODELS}" \
                --max_images "${MAX_IMAGES}" \
                --num_gen_per_round "${LOOP_NUM_GEN}" \
                --gen_concurrency "${LOOP_GEN_CONCURRENCY}" \
                --min_short_side "${MIN_SHORT_SIDE}" \
                --min_aesthetic_clip "${MIN_AESTHETIC_CLIP}" \
                --min_aesthetic_portrait "${MIN_AESTHETIC_PORTRAIT}" \
                --judge_engine "${ANSWER_GEN_ENGINE}" \
                --answer_review_engine "${ANSWER_REVIEW_ENGINE}" \
                --max_answer_revisions "${MAX_ANSWER_REVISIONS}" \
                --Q_threshold "${Q_THRESHOLD}" \
                --C_threshold "${C_THRESHOLD}" \
                --E_threshold "${E_THRESHOLD}" \
                --P_threshold "${P_THRESHOLD}" \
                --photo_format "${PHOTO_FORMAT}" \
                --jpeg_quality "${JPEG_QUALITY}" \
                --workers "${LOOP_WORKERS}" || exit 1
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
