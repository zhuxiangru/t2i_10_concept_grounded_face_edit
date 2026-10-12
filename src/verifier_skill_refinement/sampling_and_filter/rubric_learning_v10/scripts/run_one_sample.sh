#!/usr/bin/env bash

# 修改下面的参数值，再运行：bash scripts/run_one_sample.sh

# 项目地址。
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

# 输出目录：保存辅助图、评分结果和交互日志。
auxiliary_root="$project_root/outputs/pico_29"

# 留空运行全部样本；只跑一组时填写 ID，例如 "pico_sft_229964_v0"。
# uid=""
uid="pico_sft_229964_v0"

# 问题生成模型、问题检查模型、图片评审模型。
question_engine="gpt-5.6-luna"
question_review_engine="gpt-5.6-luna"
judge_engine="gpt-5.6-luna"

# 问题未通过检查时最多修改几次；0 表示只检查，不修改。
max_question_revisions=3

# Q 和 H 的合格分数，范围为 0～10。
Q_threshold=6.0
H_threshold=7.0

# 辅助图格式：jpeg 或 png；jpeg_quality 只对 jpeg 生效。
photo_format="jpeg"
jpeg_quality=90

# 将上面填写的值逐项传给 Python；行尾的反斜杠表示命令在下一行继续。
python "$project_root/src/orchestrator/run_one_sample.py" \
    --instruction-json "$instruction_json_sft" "$instruction_json_preference" "$instruction_json_multi_turn" \
    --src-root "$src_root" \
    --tgt-root "$tgt_root" \
    --auxiliary-root "$auxiliary_root" \
    --uid "$uid" \
    --question-engine "$question_engine" \
    --question-review-engine "$question_review_engine" \
    --max-question-revisions "$max_question_revisions" \
    --judge-engine "$judge_engine" \
    --Q-threshold "$Q_threshold" \
    --H-threshold "$H_threshold" \
    --photo-format "$photo_format" \
    --jpeg-quality "$jpeg_quality"
