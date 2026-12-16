#!/usr/bin/env bash
# run.sh 的 04 分片版。配置区的分组、参数顺序和备选模型注释与 run_03_sharded.sh 一致；
# 参数在本文件配置后传给执行器，03 输入、04 输出切换到独立分片目录。

set -euo pipefail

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
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6-sol-tiantoken}"
# QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6.1-sol-tiantoken}"
QUESTION_REVIEW_ENGINE="${QUESTION_REVIEW_ENGINE:-gpt-6.2-sol-tiantoken}"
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
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6-sol-tiantoken}"
# ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6.1-sol-tiantoken}"
ANSWER_REVIEW_ENGINE="${ANSWER_REVIEW_ENGINE:-gpt-6.2-sol-tiantoken}"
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
# EDIT_MODELS="${EDIT_MODELS:-gemini-nano-banana-2.1-c,gpt-image-2.5-flare-c,gpt-image-2.5-sunburst-c,gpt-image-2.6-flare-c,gpt-image-2.6-sunburst-c,nano-banana-pro-tiantoken}"
# EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,gemini-nano-banana-2.1-c,doubao-seedream-5-5,nano-banana-pro,gemini-nano-banana-2.1,gpt-image-2,MiniMax-H3-Image-minimax}"
# EDIT_MODELS="${EDIT_MODELS:-gpt-image-2.5-flare,gpt-image-2.5-sunburst,gpt-image-2.6-flare,gpt-image-2.6-sunburst,MiniMax-H3-Image，MiniMax-H3-Image-local-140,MiniMax-H3-Image-local-139,MiniMax-H3-Image-local-Context-IR-139,MiniMax-H3-Image-local-Context-IR-140}"
# EDIT_MODELS="${EDIT_MODELS:-MiniMax-H3-Image-local-139,MiniMax-H3-Image-local-140}"
# EDIT_MODELS="${EDIT_MODELS:-MiniMax-H3-Image-local-Context-IR-140}"
# EDIT_MODELS="${EDIT_MODELS:-doubao-seedream-5-5,nano-banana-pro,gemini-nano-banana-2.1,gemini-nano-banana-2.1-c}"
# EDIT_MODELS="${EDIT_MODELS:-nano-banana-pro,MiniMax-H3-Image-minimax}"
EDIT_MODELS="${EDIT_MODELS:-gemini-nano-banana-2.1-c,gpt-image-2.5-flare-c,gpt-image-2.5-sunburst-c,gpt-image-2.6-flare-c,gpt-image-2.6-sunburst-c,nano-banana-pro-tiantoken,MiniMax-H3-Image-local-Context-IR-140}"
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

# ---- 04 分片参数与入口 ----
# 示例：先准备，再在不同终端运行不同片号，全部完成后合并。
# bash scripts/run_04_sharded.sh omniedit_original original prepare 15
# bash scripts/run_04_sharded.sh omniedit_original original 04 01 15
# bash scripts/run_04_sharded.sh omniedit_original original status
# bash scripts/run_04_sharded.sh omniedit_original original merge
# 总生成并发 = 同时运行的分片数 × LOOP_WORKERS × LOOP_GEN_CONCURRENCY。
# 留空使用 outputs/04_loop_generate_until_pass_shards/<数据集>/<子集>。
SHARD_WORK_ROOT="${SHARD_WORK_ROOT:-}"
if [ -n "$SHARD_WORK_ROOT" ]; then export SHARD_WORK_ROOT; else unset SHARD_WORK_ROOT; fi

# 配置传递到 run.sh，优先于其默认值；仅执行 04，不执行 01/02/03。
export QUESTION_GEN_ENGINE QUESTION_REVIEW_ENGINE ANSWER_GEN_ENGINE ANSWER_REVIEW_ENGINE MAX_QUESTION_REVISIONS MAX_ANSWER_REVISIONS Q_THRESHOLD C_THRESHOLD E_THRESHOLD P_THRESHOLD PHOTO_FORMAT JPEG_QUALITY WORKERS CONCURRENT_PER_WORKER LOOP_WORKERS MIN_SHORT_SIDE MIN_AESTHETIC_CLIP MIN_AESTHETIC_PORTRAIT NUM_GEN EDIT_MODELS MAX_IMAGES LOOP_NUM_GEN LOOP_GEN_CONCURRENCY QUESTION_WORKERS ANSWER_WORKERS

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python "$script_dir/shard_stage04.py" "$@"
