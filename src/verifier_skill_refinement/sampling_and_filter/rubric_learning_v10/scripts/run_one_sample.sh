#!/usr/bin/env bash
set -euo pipefail

# 修改下面的参数值，再运行：bash scripts/run_one_sample.sh
# 每个样本只出题一次，逐对评估全部已有候选，再按 Q/C → E → P 选择最佳图。
# 本脚本调用真实模型；不负责生成新的候选图。

# 【1. 输入与输出路径】以下变量展开后均为绝对路径。
repo_root="/home/featurize/work/t2i_10_concept_grounded_face_edit"
project_root="$repo_root/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10"

# 输入指令：当前 pico 的 29 组样本来自这三份文件。
instruction_root="$repo_root/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/01_collect_and_generate_candidates/pico-banana-400k/pico"
instruction_json_sft="$instruction_root/sft/hc_labeled.jsonl"
instruction_json_preference="$instruction_root/preference/hc_labeled.jsonl"
instruction_json_multi_turn="$instruction_root/multi-turn/hc_labeled.jsonl"

# 原图目录和候选图目录。
src_root="$repo_root/data/source_image_download/pico_download/outputs/source_images"
tgt_root="$repo_root/data/generated_image_pool/pico-banana-400k"

# 输出：每个 uid 下保存辅助图、result.json 和 interactions.json；根目录保存 run.log。
auxiliary_root="$project_root/outputs/pico_29"

# 留空运行全部样本；只跑一组时填写 ID，例如 "pico_sft_229964_v0"。
# uid=""
uid="pico_sft_229964_v0"

# 同时运行的样本数：1 为串行；只指定一个 uid 时不会增加该样本内部的并发。
concurrency=5

# 【2. 四个模型角色】生成/修改用 luna，审查用 sol，与 Python 默认配置一致。
# question_engine 同时用于题目内容生成和 C/E/P 类型标注。
question_engine="gpt-6-luna"
question_review_engine="gpt-6-sol"
# judge_engine 是答案生成和修改模型，保留原参数名。
judge_engine="gpt-6-luna"
answer_review_engine="gpt-6-sol"

# 不含首次生成；0 表示审查但不修改。达到上限仍未通过时，打印原因并使用最后结果继续。
# 题目内容、类型标注两个阶段各自最多修改次数。
max_question_revisions=3
# 答案阶段最多修改次数。
max_answer_revisions=3

# 【3. 聚合阈值与辅助图格式】
# Q 用于全部题目；C 仅用于 correctness=True 的题目，分数范围为 0～10。
# 没有候选同时通过 Q/C/E/P 时，结果中的 best_tgt_path 为 null。
Q_threshold=5.0
C_threshold=6.0
E_threshold=6.0
P_threshold=6.0

# 辅助图格式：jpeg 或 png；jpeg_quality 只对 jpeg 生效。
photo_format="jpeg"
jpeg_quality=90

# 【4. 调用样本运行入口】-u 让日志立即显示，模型调用和结果保存由 Python 负责。
echo "开始运行 pico 评估，输出目录：$auxiliary_root"
python -u "$project_root/src/orchestrator/run_one_sample.py" \
    --instruction-json "$instruction_json_sft" "$instruction_json_preference" "$instruction_json_multi_turn" \
    --src-root "$src_root" \
    --tgt-root "$tgt_root" \
    --auxiliary-root "$auxiliary_root" \
    --uid "$uid" \
    --concurrency "$concurrency" \
    --question-engine "$question_engine" \
    --question-review-engine "$question_review_engine" \
    --max-question-revisions "$max_question_revisions" \
    --judge-engine "$judge_engine" \
    --answer-review-engine "$answer_review_engine" \
    --max-answer-revisions "$max_answer_revisions" \
    --Q-threshold "$Q_threshold" \
    --C-threshold "$C_threshold" \
    --E-threshold "$E_threshold" \
    --P-threshold "$P_threshold" \
    --photo-format "$photo_format" \
    --jpeg-quality "$jpeg_quality"
