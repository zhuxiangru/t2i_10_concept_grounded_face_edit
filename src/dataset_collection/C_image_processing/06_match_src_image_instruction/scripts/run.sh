#!/usr/bin/env bash
# 指令是否
# •	A long, detailed instruction
# •	One concise, natural language instruction that a user might give to an image editing model
# •	The instruction MUST be grounded in the visible content (objects, colors, positions) and be closely related to the image content.
# •	编辑的操作包括不限于：删除、增加、修改、替换、交换等。
# •	编辑指令的类型涉及到人脸、毛发、身体躯干、人像整体四个大类的编辑。

set -u

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
instruction_dir="${project_dir}/data/source_instruction_download/"
image_dir=${project_dir}"/data/source_image_download"
# 代码目录在这里
module_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction/" 
# 读 05_filter_src_image 全量测量值。
input_dir="${project_dir}/src/dataset_collection/C_image_processing/05_filter_src_image/outputs/02_aesthetic_scoring/"

# 调用的模型。必须在 src/llm_client/model_registry.py 里注册过
ENGINE_LIGHT="${ENGINE_LIGHT:-gpt-5.6-luna}"
ENGINE_MID="${ENGINE_MID:-gpt-5.6-sol}"
ENGINE_HIGH="${ENGINE_HIGH:-gpt-5.6-sol-xhigh}"

# 调用llm的并发数(与batch大小无关)
CALL_LLM_WORKER_LIGHT="${CALL_LLM_WORKER_LIGHT:-40}"
CALL_LLM_WORKER_MID="${CALL_LLM_WORKER_MID:-12}"
CALL_LLM_WORKER_HIGH="${CALL_LLM_WORKER_HIGH:-12}"

# ---- 阈值参数（改这两个参数无需重跑以前的结果）----
MIN_SHORT_SIDE="${MIN_SHORT_SIDE:-1024}" # 图片短边最小值（像素）,来自 real_image_ref_info.size.short_side
MIN_AESTHETIC_CLIP="${MIN_AESTHETIC_CLIP:-5.5}" # CLIP 美学分最小值（1-10），来自 real_image_ref_info.aesthetic_score
MIN_AESTHETIC_PORTRAIT="${MIN_AESTHETIC_PORTRAIT:-6}" # VLM 人像美学分(1-10) ，人工级评分 + 人像判断, 5 分是不美不丑。在 03 产生

MODE=$1
SUBSET=$2

# 产出路径里 <数据集>/<子集> 那一段，pico 和 gie 形状不同：
#   pico: pico-banana-400k/pico/sft
#   gie:  gpt-image-edit-1.5m/omniedit/original
if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(pico/sft pico/preference pico/multi-turn)
    elif [ "$MODE" = "gie" ]; then
        all_subsets=(ultraedit omniedit/original omniedit/complex omniedit/rewrite)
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
        output_classify_file="${module_dir}/outputs/01_classify_edit_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_quality_file="${module_dir}/outputs/02_judge_image_quality/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_valid_file="${module_dir}/outputs/03_judge_valid_instruction/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_fix_forward_file="${module_dir}/outputs/03_judge_and_fix_forward/${source_name}/${sub}/hc_labeled.jsonl"
        output_fix_invalid_file="${module_dir}/outputs/04_fix_invalid_instruction/${source_name}/${sub}/hc_labeled.jsonl"
        output_verify_reverse_file="${module_dir}/outputs/05_verify_reverse_instruction/${source_name}/${sub}/hc_labeled.jsonl"

        # 输出的上游文件夹，方便查找已判过的case直接复用，不重复调 VLM。
        output_scan_classify_root="${module_dir}/outputs/01_classify_edit_taxonomy/${source_name}"
        output_scan_image_quality_root="${module_dir}/outputs/02_judge_image_quality/${source_name}"
        output_scan_judge_valid_root="${module_dir}/outputs/03_judge_valid_instruction/${source_name}"
        output_scan_judge_and_fix_forward_root="${module_dir}/outputs/03_judge_and_fix_forward/${source_name}"
        output_scan_fix_invalid_root="${module_dir}/outputs/04_fix_invalid_instruction/${source_name}"
        output_scan_verify_reverse_root="${module_dir}/outputs/05_verify_reverse_instruction/${source_name}"

        # display
        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo "input file: "${input_file}
        echo "input images dir: "${input_image_dir}
        echo "image_key: "${image_key}
        echo "engine_light: "${ENGINE_LIGHT}
        echo "engine_mid: "${ENGINE_MID}
        echo "output_classify_file: "${output_classify_file}
        echo "output_image_quality_file: "${output_image_quality_file}
        echo "output_judge_valid_file: "${output_judge_valid_file}
        echo "output_judge_and_fix_forward_file: "${output_judge_and_fix_forward_file}
        echo "output_fix_invalid_file: "${output_fix_invalid_file}
        echo "output_verify_reverse_file: "${output_verify_reverse_file}
        echo "output_scan_classify_root: "${output_scan_classify_root}
        echo "output_scan_image_quality_root: "${output_scan_image_quality_root}
        echo "output_scan_judge_valid_root: "${output_scan_judge_valid_root}
        echo "output_scan_judge_and_fix_forward_root: "${output_scan_judge_and_fix_forward_root}
        echo "output_scan_fix_invalid_root: "${output_scan_fix_invalid_root}
        echo "output_scan_verify_reverse_root: "${output_scan_verify_reverse_root}

        if [ ! -f "${input_file}" ]; then
            echo "[skip] 缺输入。先跑 C/05 的 02 步（美学打分）:"
            echo "       bash scripts/run.sh pico ${sub}"
            continue
        fi

        # ---- 01 按四大类体系重新分类，按阈值筛选（纯文本，不读图）----
        python -m src.01_classify_edit_taxonomy \
            --input_file ${input_file} \
            --image_key ${image_key} \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --engine ${ENGINE_LIGHT} \
            --worker "${CALL_LLM_WORKER_LIGHT}" \
            --output_scan_root "${output_scan_classify_root}" \
            --output_file "${output_classify_file}"

        # ---- 02 读图：是不是人像、美感几分。按图去重，不看指令 ----
        python -m src.02_judge_image_quality \
            --input_file ${output_classify_file} \
            --image_key ${image_key} \
            --input_image_dir ${input_image_dir} \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --engine ${ENGINE_LIGHT} \
            --worker "${CALL_LLM_WORKER_LIGHT}" \
            --output_scan_root "${output_scan_image_quality_root}" \
            --output_file "${output_image_quality_file}"

        # ---- 03 NEW: 多模型 review + 单模型 fix forward（循环）----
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
        # 结论：准确性 > 数量。3 个强模型一致判断，比 5 个模型（其中 3 个不靠谱）投票更可靠。
        #
        # 详细的测试过程、模型对比、设计理由见：tests/test_single_case_mllm_vote.py
        # 运行测试：python3 tests/test_single_case_mllm_vote.py
        # - "为什么选这 3 个模型？" → 看 run.sh 的注释
        # - "具体怎么测的？测试数据是什么？" → 运行 python3 tests/test_single_case_mllm_vote.py
        # - "想测试其他模型怎么办？" → 修改测试脚本的 review_models 参数
        python -m src.03_judge_and_fix_forward \
            --input_file ${output_image_quality_file} \
            --image_key ${image_key} \
            --input_image_dir ${input_image_dir} \
            --review_models gpt-5.6-sol,gemini-3.8-flash,claude-opus-5 \
            --fix_model gpt-5.6-sol \
            --precheck_engine gpt-5.6-sol \
            --max_fix_retries 3 \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
            --output_scan_root "${output_scan_judge_and_fix_forward_root}" \
            --output_file "${output_judge_and_fix_forward_file}" \
            --workers "${CALL_LLM_WORKER_MID}"

        # # ---- 03 OLD: 读图 + 读指令：指令点名的对象在不在图里、那块区域够不够编 ----
        # # （已被上面的新 03 替代，保留注释用于对比）
        # python -m src.03_judge_valid_instruction \
        #     --input_file ${output_image_quality_file} \
        #     --image_key ${image_key} \
        #     --input_image_dir ${input_image_dir} \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
        #     --engine ${ENGINE_MID} \
        #     --workers "${CALL_LLM_WORKER_MID}" \
        #     --output_scan_root "${output_scan_judge_valid_root}" \
        #     --output_file "${output_judge_valid_file}"
    	    

        # # ---- 04  OLD: 改写正向指令，并写出反向指令 A' -> A ----
        # python -m src.04_fix_invalid_instruction \
        #     --input_file ${output_judge_valid_file} \
        #     --image_key ${image_key} \
        #     --input_image_dir ${input_image_dir} \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
        #     --engine ${ENGINE_MID} \
        #     --workers "${CALL_LLM_WORKER_MID}" \
        #     --output_scan_root "${output_scan_fix_invalid_root}" \
        #     --output_file "${output_fix_invalid_file}"
            

        # # ---- 05  OLD: 复核反向指令是否自足（只看 A' 也能执行），不干净就重写----
        # # 内部两次独立调用：reviewer 审、generator 改，两头都是 gpt-5.4，来回最多 3 轮。
        # # 不吃上面那个 ENGINE（那个只管 01/02），要换用 --reviewer_engine /
        # # --generator_engine。改满 3 轮还没干净的不删，verify_info.clean=false 标着。
        # python -m src.05_verify_reverse_instruction \
        #     --input_file ${output_fix_invalid_file} \
        #     --image_key ${image_key} \
        #     --input_image_dir ${input_image_dir} \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
        #     --reviewer_engine ${ENGINE_MID} \
        #     --generator_engine ${ENGINE_MID} \
        #     --workers "${CALL_LLM_WORKER_MID}" \
        #     --output_scan_root "${output_scan_verify_reverse_root}" \
        #     --output_file "${output_verify_reverse_file}"
            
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

        # 图片只到 <数据集> 这一级，没有子集层 —— 三个 omniedit 子集下载时
        # 共用同一批 175 个分卷，被并成一个 TSV，所以落盘是平目录。
        input_image_dir="${image_dir}/gpt_image_1_5m_download/outputs/source_images/${sub%%/*}"

        image_key="real_image_ref"

        # 输出文件
        output_classify_file="${module_dir}/outputs/01_classify_edit_taxonomy/${source_name}/${sub}/hc_labeled.jsonl"
        output_image_quality_file="${module_dir}/outputs/02_judge_image_quality/${source_name}/${sub}/hc_labeled.jsonl"
        output_judge_and_fix_forward_file="${module_dir}/outputs/03_judge_and_fix_forward/${source_name}/${sub}/hc_labeled.jsonl"

        # 输出的上游文件夹，方便查找已判过的 case 直接复用，不重复调 VLM。
        output_scan_classify_root="${module_dir}/outputs/01_classify_edit_taxonomy/${source_name}"
        # omniedit 三个子集共用同一批图，02 扫描根设在 <数据集> 这一级互相能看见。
        # ⚠ 别并行跑 subset：互相扫不到对方还没写出的结果，共图会被判两遍。
        output_scan_image_quality_root="${module_dir}/outputs/02_judge_image_quality/${source_name}"
        output_scan_judge_and_fix_forward_root="${module_dir}/outputs/03_judge_and_fix_forward/${source_name}"

        echo "阈值参数（全部步骤都要筛选）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo "input file: "${input_file}
        echo "input images dir: "${input_image_dir}
        echo "image_key: "${image_key}
        echo "engine_light: "${ENGINE_LIGHT}
        echo "engine_mid: "${ENGINE_MID}
        echo "output_classify_file: "${output_classify_file}
        echo "output_image_quality_file: "${output_image_quality_file}
        echo "output_judge_and_fix_forward_file: "${output_judge_and_fix_forward_file}
        echo "output_scan_classify_root: "${output_scan_classify_root}
        echo "output_scan_image_quality_root: "${output_scan_image_quality_root}
        echo "output_scan_judge_and_fix_forward_root: "${output_scan_judge_and_fix_forward_root}

        if [ ! -f "${input_file}" ]; then
            echo "[skip] 缺输入。先跑 C/05 的 02 步（美学打分）:"
            echo "       bash scripts/run.sh gie ${sub}"
            continue
        fi

        # ---- 01 按四大类体系重新分类，落不进体系的标 in_taxonomy=false（纯文本，不读图）----
        python -m src.01_classify_edit_taxonomy \
            --input_file ${input_file} \
            --image_key ${image_key} \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --engine ${ENGINE_LIGHT} \
            --worker "${CALL_LLM_WORKER_LIGHT}" \
            --output_scan_root "${output_scan_classify_root}" \
            --output_file "${output_classify_file}"

        # ---- 02 读图：是不是人像、美感几分。按图去重，不看指令 ----
        python -m src.02_judge_image_quality \
            --input_file ${output_classify_file} \
            --image_key ${image_key} \
            --input_image_dir ${input_image_dir} \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --engine ${ENGINE_LIGHT} \
            --worker "${CALL_LLM_WORKER_LIGHT}" \
            --output_scan_root "${output_scan_image_quality_root}" \
            --output_file "${output_image_quality_file}"

        # ---- 03 NEW: 多模型 review + 单模型 fix forward（循环）----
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
        # 结论：准确性 > 数量。3 个强模型一致判断，比 5 个模型（其中 3 个不靠谱）投票更可靠。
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
        python -m src.03_judge_and_fix_forward \
            --input_file ${output_image_quality_file} \
            --image_key ${image_key} \
            --input_image_dir ${input_image_dir} \
            --review_models gpt-5.6-sol,gemini-3.8-flash,claude-opus-5 \
            --fix_model gpt-5.6-sol \
            --precheck_engine gpt-5.6-sol \
            --max_fix_retries 3 \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
            --output_scan_root "${output_scan_judge_and_fix_forward_root}" \
            --output_file "${output_judge_and_fix_forward_file}" \
            --workers "${CALL_LLM_WORKER_MID}"
            
        # # ---- 03 读图 + 读指令：指令点名的对象在不在图里、那块区域够不够编 ----
        # python -m src.03_judge_valid_instruction \
        #     --input_file ${output_image_quality_file} \
        #     --image_key ${image_key} \
        #     --input_image_dir ${input_image_dir} \
        #     --output_scan_root "${output_scan_root_02}" \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_image_aesthetic ${MIN_IMAGE_AESTHETIC} \
        #     --engine ${ENGINE} \
        #     --output_file "${output_judge_valid_file}" \
        #     --workers "${CALL_LLM_WORKER_MID}"

        # # ---- 04 改写正向指令，并写出反向指令 A' -> A ----
        # python -m src.04_fix_invalid_instruction \
        #     --input_file ${output_judge_valid_file} \
        #     --image_key ${image_key} \
        #     --input_image_dir ${input_image_dir} \
        #     --output_scan_root "${output_scan_root_02}" \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_image_aesthetic ${MIN_IMAGE_AESTHETIC} \
        #     --engine ${ENGINE} \
        #     --output_file "${output_fix_invalid_file}" \
        #     --workers "${CALL_LLM_WORKER_MID}"

        # # ---- 05 复核反向指令是否自足（只看 A' 也能执行），不干净就重写----
        # python -m src.05_verify_reverse_instruction \
        #     --input_file ${output_fix_invalid_file} \
        #     --image_key ${image_key} \
        #     --input_image_dir ${input_image_dir} \
        #     --output_scan_root "${output_scan_root_02}" \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_image_aesthetic ${MIN_IMAGE_AESTHETIC} \
        #     --output_file "${output_verify_reverse_file}" \
        #     --workers "${CALL_LLM_WORKER_MID}"
    done
else
    echo "Usage: $0 {pico|gie} ..."
    echo "  $0 pico {sft|preference|multi-turn|all}"
    echo "  $0 gie  {ultraedit|omniedit/original|omniedit/complex|omniedit/rewrite|all}"
    exit 1
fi
