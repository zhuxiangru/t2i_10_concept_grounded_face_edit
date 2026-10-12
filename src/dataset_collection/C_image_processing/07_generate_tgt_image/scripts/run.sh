#!/usr/bin/env bash
# 生成编辑后的目标图 A'，并从候选图中选出最优的一张。
#
# 流程：
#   01_collect_and_generate_candidates  → 收集池子图 + 生成 N 张候选图（target_image_info）
#   02_judge_and_select_best            → 判定所有候选图 + 选最高分（select_edited_image_info）
#   03_loop_generate_until_pass         → (可选) 02 没选中的，循环生成直到 pass
#
# 用哪条指令：forward_info.summary.instruction（06/03 定稿的正向指令 A → A'）。
# 01/02/03 内部都从这个路径取，不再有 --instruction_key 参数。
#
# 用法：
#   bash scripts/run.sh pico sft              # 一个 subset
#   bash scripts/run.sh pico all              # 所有 subset
#   GENERATION_RUN=preserve_v1 bash scripts/run.sh pico pico/sft  # 独立试验目录
#
# 只想跑其中某几步，就**把下面不要的那段注释掉**。三步各自是一整块，块首
# 都有 `# ---- 0X ... ----` 这样一行，注释到块尾的空行为止就行。默认 03
# 是注释掉的（附加功能）。
#
# 常见场景：调 rubric 的时候只跑 01 快速出候选图 —— 把 02 那块注释掉。
#   产出：outputs/01_collect_and_generate_candidates/.../hc_labeled.jsonl
#   候选图：data/generated_image_pool/.../<uid>/gen<N>.png
#   rubric 调好后反过来：注释掉 01，只留 02（01 的产出还在，02 直接读）。
#
# --- ⚠ 06 重跑过就得连图一起挖 -------------------------------------------
#
# 06/03 改了 forward_info.summary.instruction，这一步的产出全部作废，要一起挖：
#   outputs/01_collect_and_generate_candidates/.../hc_labeled.jsonl
#   outputs/02_judge_and_select_best/.../hc_labeled.jsonl
#   outputs/03_loop_generate_until_pass/.../hc_labeled.jsonl
#   <output_image_dir>/<uid>/gen<N>.png     ← 最容易漏的一份，在别的目录
#   <loop_image_dir>/<uid>/gen<N>.png       ← 03 的那份，又是另一个目录
#
# 01 的 edit_one_image 是「盘上有就不重新花钱」，所以挖了 jsonl、图留着的话，
# 会在盘上捡到旧指令那张图当新指令的结果 —— 不花钱、不报错、静默用错图。
# 03 的 edit_one_image 同理。

set -u

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_dir="${project_dir}/data/source_image_download"
module_dir="${project_dir}/src/dataset_collection/C_image_processing/07_generate_tgt_image"
# 读 06 的最终产物（03_judge_and_fix_forward，产出 forward_info）
input_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction/outputs/03_judge_and_fix_forward"

# `python -m src.xxx` 要求 cwd 是模块根目录
cd "${module_dir}" || exit 1

# ---- 阈值参数（必须与 06 跑的时候一致，01 用）----
MIN_SHORT_SIDE="${MIN_SHORT_SIDE:-1024}"          # real_image_ref_info.size.short_side
MIN_AESTHETIC_CLIP="${MIN_AESTHETIC_CLIP:-5.5}"   # real_image_ref_info.aesthetic_score
MIN_AESTHETIC_PORTRAIT="${MIN_AESTHETIC_PORTRAIT:-6}"  # image_info.aesthetic_score（06/02 产出）

# ---- 生成参数（01/03 用）----
NUM_GEN="${NUM_GEN:-10}"                  # 候选图总数下限（含池子图），凑够就算完整
EDIT_MODEL="${EDIT_MODEL:-gpt-image-2}"   # 图像编辑模型
# 留空沿用旧目录和复用行为；设置后同时隔离图片、JSONL 和跨 subset 扫描。
# 这是试验目录标签，实际提示词版本记录在每张新图的 gen<N>.prompt.json 中。
GENERATION_RUN="${GENERATION_RUN:-}"
generation_run_prefix=""
if [ -n "${GENERATION_RUN}" ]; then
    if [[ ! "${GENERATION_RUN}" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]]; then
        echo "GENERATION_RUN 必须以字母或数字开头，且只包含字母、数字、下划线、短横线" >&2
        exit 1
    fi
    generation_run_prefix="runs/${GENERATION_RUN}/"
fi
#
# ⚠ 只能用 gpt-image-2，**别用 gpt-image-2-c**（2026-09-06 实测）
#
# 两个模型走同一个 base_url（api.tiantoken.com/v1），只差模型名，但 -c 不认
# `size` 参数：请求发 1024x1024，服务端返回 1254x1254（1254 连 16 的倍数都不是，
# 说明它是自己定的尺寸，不是往合法值取整）。
#
# 后果是每张图都死在校验上：01 传 size="same_ratio"，image_model_client.py:217-225
# 把它解析成具体尺寸的同时**顺手把 kwargs["expected_size"] 也设成同一个值**，
# 所以「请求什么尺寸」和「校验什么尺寸」永远一致 —— 服务端不照做，校验就必挂，
# 而且重试改 prompt 也改不了服务端的输出尺寸。实测每张烧满 3 次调用产出 0 张，
# --num_gen 10 就是一条记录烧 30 次调用、拿回 0 张图。
#
# gpt-image-2 实测正常：`✓ Image verified: 1024x1024`，29 条记录 231 次调用
# 全部成功、失败 0 次。

# ---- 判定参数（02/03 用）----
MIN_SCORE="${MIN_SCORE:-7}"               # min-of-DP 分数线，**必须是整数**。7=严格 pass，5=连 border-pass 一起收

# ---- 并发参数 ----
WORKERS="${WORKERS:-12}"                             # 外层：同时处理几条记录
CONCURRENT_PER_WORKER="${CONCURRENT_PER_WORKER:-1}"  # 内层：一条记录内同时生成几张
                                                     # 全局在飞的生成请求 = WORKERS × 这个值
LOOP_WORKERS="${LOOP_WORKERS:-4}"                    # 03 的并发数（循环生成比较慢）

# ---- loop 参数（03 用）----
MAX_LOOP_ROUNDS="${MAX_LOOP_ROUNDS:-3}"   # 最多循环几轮
LOOP_NUM_GEN="${LOOP_NUM_GEN:-5}"         # 每轮生成几张
LOOP_GEN_CONCURRENCY="${LOOP_GEN_CONCURRENCY:-1}"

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

        # input file（06 的 03_judge_and_fix_forward 产出，含 forward_info）
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # input images（自然图 A）
        input_image_dir="${image_dir}/pico_download/outputs/source_images"

        # 主要检查的图片字段
        image_key="real_image_ref"

        # 同一个子集，两边的目录名差一层，别写混：
        #   jsonl  用 ${sub}            = pico/sft   （outputs/.../pico-banana-400k/pico/sft/）
        #   图片池 用 ${image_subset}   = sft        （generated_image_pool/pico-banana-400k/sft/）
        # 图片池那套是 old_run.sh 定的（那边 all_subsets=(sft preference multi-turn)，
        # 裸子集名），盘上 6 月那批图就是这么存的，沿用它。
        #
        # 旧图复用问题已经解决了（2026-09-06，src/00_migrate_pool_uid.py）：盘上原本
        # 12230 个旧命名空间目录 pico_<16位hash>（按源图 Flickr URL 的 hash 命名），
        # 跟上游现在发的 pico_sft_231245_v0 对不上，01 按 uid 拼路径一张都撞不上。
        # 00 已经把三个来源的图（数据集自带 A'、旧 uid 生成图、新 uid 已有图）全部
        # 按「源图 + 指令」匹配后拷进 <池子>/<新uid>/gen<N>.png，旧 uid 目录清零。
        # 所以现在 01 直接按 uid 就能捡到旧图，不需要额外的 manifest 匹配。
        image_subset="${sub#*/}"

        # 新生成的图落进这个目录，按 <uid>/gen<N>.png 存放
        output_image_dir="${project_dir}/data/generated_image_pool/${source_name}/${image_subset}/attempts/generator/${EDIT_MODEL}/${generation_run_prefix}round0/png"

        # 03 的 loop 图**必须另起一个目录**：03 也按 gen<N>.png 编号，
        # 和 01 混在一起的话，01 下次跑会把 03 生成的图当成自己的候选一并收走。
        loop_image_dir="${project_dir}/data/generated_image_pool/${source_name}/${image_subset}/attempts/generator/${EDIT_MODEL}/${generation_run_prefix}loop/png"

        # 输出文件（三步逐级传递，每步加自己的字段）
        output_01_file="${module_dir}/outputs/${generation_run_prefix}01_collect_and_generate_candidates/${source_name}/${sub}/hc_labeled.jsonl"
        output_02_file="${module_dir}/outputs/${generation_run_prefix}02_judge_and_select_best/${source_name}/${sub}/hc_labeled.jsonl"
        output_03_file="${module_dir}/outputs/${generation_run_prefix}03_loop_generate_until_pass/${source_name}/${sub}/hc_labeled.jsonl"

        # 输出的上游文件夹，方便查找已处理过的 case 直接复用，跨 subset 去重
        output_scan_01_root="${module_dir}/outputs/${generation_run_prefix}01_collect_and_generate_candidates/${source_name}"
        output_scan_02_root="${module_dir}/outputs/${generation_run_prefix}02_judge_and_select_best/${source_name}"
        output_scan_03_root="${module_dir}/outputs/${generation_run_prefix}03_loop_generate_until_pass/${source_name}"

        # display
        echo "阈值参数（必须跟 06 一致）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo "  forward_info.summary.forward_verdict == pass"
        echo "input file: ${input_file}"
        echo "input images dir: ${input_image_dir}"
        echo "image_key: ${image_key}"
        echo "num_gen: ${NUM_GEN}（候选图总数下限，含池子图）"
        echo "edit_model: ${EDIT_MODEL}"
        echo "generation_run: ${GENERATION_RUN:-默认目录（复用已有候选）}"
        echo "min_score: ${MIN_SCORE}（判定通过的最低分，整数）"
        echo "output_image_dir: ${output_image_dir}"
        echo "loop_image_dir: ${loop_image_dir}（03 用，和 01 分开）"
        echo "output_01_file: ${output_01_file}"
        echo "output_02_file: ${output_02_file}"
        echo "output_03_file: ${output_03_file}"
        echo "output_scan_01_root: ${output_scan_01_root}"
        echo "output_scan_02_root: ${output_scan_02_root}"
        echo "output_scan_03_root: ${output_scan_03_root}"

        if [ ! -f "${input_file}" ]; then
            echo "[skip] 缺输入。先跑 06 的 03 步（judge_and_fix_forward）:"
            echo "       bash scripts/run.sh pico ${sub}"
            continue
        fi

        # ---- 01 收集池子图 + 生成 N 张候选图 ----
        echo ""
        echo "===== 01_collect_and_generate_candidates ====="
        python -m src.01_collect_and_generate_candidates \
            --input_file "${input_file}" \
            --input_image_dir "${input_image_dir}" \
            --image_key "${image_key}" \
            --output_image_dir "${output_image_dir}" \
            --num_gen ${NUM_GEN} \
            --model "${EDIT_MODEL}" \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
            --output_scan_root "${output_scan_01_root}" \
            --output_file "${output_01_file}" \
            --workers ${WORKERS} \
            --concurrent_per_worker ${CONCURRENT_PER_WORKER}

        # # ---- 02 判定所有候选图 + 选最高分 ----
        # # 阈值参数照样要传：级联过滤约定要求每一步都把上游的业务字段判据重跑一遍，
        # # 02 在这 7 级之上再加自己的一级（candidates 为空的不判）。
        # echo ""
        # echo "===== 02_judge_and_select_best ====="
        # python -m src.02_judge_and_select_best \
        #     --input_file "${output_01_file}" \
        #     --input_image_dir "${input_image_dir}" \
        #     --image_key "${image_key}" \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
        #     --min_score ${MIN_SCORE} \
        #     --output_scan_root "${output_scan_02_root}" \
        #     --output_file "${output_02_file}" \
        #     --workers ${WORKERS}

        # ---- 03 loop 扩展（附加功能，默认注释掉。02 没选中的循环生成直到 pass）----
        # echo ""
        # echo "===== 03_loop_generate_until_pass ====="
        # python -m src.03_loop_generate_until_pass \
        #     --input_file "${output_02_file}" \
        #     --input_image_dir "${input_image_dir}" \
        #     --image_key "${image_key}" \
        #     --gen_pool_dir "${loop_image_dir}" \
        #     --max_rounds ${MAX_LOOP_ROUNDS} \
        #     --num_gen_per_round ${LOOP_NUM_GEN} \
        #     --gen_concurrency ${LOOP_GEN_CONCURRENCY} \
        #     --model "${EDIT_MODEL}" \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
        #     --min_score ${MIN_SCORE} \
        #     --output_scan_root "${output_scan_03_root}" \
        #     --output_file "${output_03_file}" \
        #     --workers ${LOOP_WORKERS}

        echo ""
        echo "===== 完成 ${MODE} / ${sub} ====="
        # 汇总只看「产出文件在不在」，所以注释掉哪一步，它那行自然就不打印了。
        # 用 python3 数，不用 jq（本机没装 jq，2>/dev/null 会把 command not found
        # 吞掉，结果恒为 0）。grep -c 零匹配时退出码是 1，所以要 || true，不然
        # || echo 0 会多打一个数。
        if [ -f "${output_01_file}" ]; then
            echo "01 产出: ${output_01_file}"
            echo "  候选图数: $(python3 -c '
import json, sys
n = 0
for line in open(sys.argv[1], encoding="utf-8"):
    if not line.strip():
        continue
    tii = json.loads(line).get("target_image_info") or {}
    n += len(tii.get("candidates") or [])
print(n)
' "${output_01_file}") 张"
        fi
        if [ -f "${output_02_file}" ]; then
            echo "02 产出: ${output_02_file}"
            echo "  已选中: $(grep -c '"status": "accepted"' "${output_02_file}" || true) 条"
        fi
        if [ -f "${output_03_file}" ]; then
            echo "03 产出: ${output_03_file}"
            echo "  loop 成功: $(grep -c '"final_status": "accepted"' "${output_03_file}" || true) 条"
        fi
        echo ""
    done
elif [ "$MODE" = "gie" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[all] ===== ${MODE} / ${sub} ====="

        source_name="gpt-image-edit-1.5m"

        # ⚠ 上游目录名和图片池目录名不是同一个字符串，别写混：
        #   jsonl（06 产出、07 产出）用 gpt-image-edit-1.5m   ← 带 "edit"、点号
        #   图片池               用 gpt-image-1_5m            ← 无 "edit"、下划线
        # 盘上就是这么两套名字（06/outputs/01_classify_edit_taxonomy/gpt-image-edit-1.5m/
        # 和 data/generated_image_pool/gpt-image-1_5m/），谁也别去改，改了就对不上。
        pool_name="gpt-image-1_5m"

        # input file（06 的 03_judge_and_fix_forward 产出，含 forward_info）
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"

        # 自然图 A 的目录。**gie 比 pico 多一层 <dataset>**：
        # 01:565 是 `Path(input_image_dir) / r[image_key]` 直接拼，不认 dataset，
        # 所以这一层必须由这里拼进去。实测 real_image_ref 拼 source_images/<ref>
        # 全部 0 命中，拼 source_images/<dataset>/<ref> 四个子集 100% 命中
        # （ultraedit 809、complex 14726、original 184067、rewrite 2230）。
        #
        # dataset 只有 omniedit / ultraedit 两个（source_manifest.jsonl 的 dataset
        # 字段就这两个值），omniedit 的三个子集共用同一个 dataset 目录。
        case "${sub}" in
            ultraedit)   dataset="ultraedit" ;;
            omniedit/*)  dataset="omniedit"  ;;
            *) echo "[skip] 不认识的 gie 子集: ${sub}（应为 ultraedit 或 omniedit/{complex,original,rewrite}）"; continue ;;
        esac
        input_image_dir="${image_dir}/gpt_image_1_5m_download/outputs/source_images/${dataset}"

        # 主要检查的图片字段
        image_key="real_image_ref"

        # 图片池的 <子集> 那一段。pico 那边要 ${sub#*/} 砍掉前缀（池子是裸子集名
        # sft/preference/multi-turn），**gie 不能砍** —— 池子里就是
        # omniedit/complex 这种两层形状，砍了就找不到。
        #
        # 这个路径和 00_migrate_pool_uid_gie.py 迁入的目标必须**逐字一致**，
        # 否则 01 扫不到迁进去的 gen*.png（01:335 只扫 <uid>/gen*.png），
        # 那 297416 张就等于没迁、照样花钱重新生成。
        image_subset="${sub}"

        output_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${EDIT_MODEL}/${generation_run_prefix}round0/png"

        # 03 的 loop 图必须另起一个目录（理由同 pico 那边：03 也按 gen<N>.png
        # 编号，混在一起 01 下次跑会把 03 的图当自己的候选收走）
        loop_image_dir="${project_dir}/data/generated_image_pool/${pool_name}/${image_subset}/attempts/generator/${EDIT_MODEL}/${generation_run_prefix}loop/png"

        # 输出文件（三步逐级传递，每步加自己的字段）
        output_01_file="${module_dir}/outputs/${generation_run_prefix}01_collect_and_generate_candidates/${source_name}/${sub}/hc_labeled.jsonl"
        output_02_file="${module_dir}/outputs/${generation_run_prefix}02_judge_and_select_best/${source_name}/${sub}/hc_labeled.jsonl"
        output_03_file="${module_dir}/outputs/${generation_run_prefix}03_loop_generate_until_pass/${source_name}/${sub}/hc_labeled.jsonl"

        # 输出的上游文件夹，方便查找已处理过的 case 直接复用，跨 subset 去重
        output_scan_01_root="${module_dir}/outputs/${generation_run_prefix}01_collect_and_generate_candidates/${source_name}"
        output_scan_02_root="${module_dir}/outputs/${generation_run_prefix}02_judge_and_select_best/${source_name}"
        output_scan_03_root="${module_dir}/outputs/${generation_run_prefix}03_loop_generate_until_pass/${source_name}"

        # display
        echo "阈值参数（必须跟 06 一致）："
        echo "  短边 >= ${MIN_SHORT_SIDE} 像素"
        echo "  CLIP美学 >= ${MIN_AESTHETIC_CLIP}"
        echo "  人像美学 >= ${MIN_AESTHETIC_PORTRAIT}"
        echo "  forward_info.summary.forward_verdict == pass"
        echo "input file: ${input_file}"
        echo "input images dir: ${input_image_dir}（dataset=${dataset}）"
        echo "image_key: ${image_key}"
        echo "num_gen: ${NUM_GEN}（候选图总数下限，含池子图）"
        echo "edit_model: ${EDIT_MODEL}"
        echo "generation_run: ${GENERATION_RUN:-默认目录（复用已有候选）}"
        echo "min_score: ${MIN_SCORE}（判定通过的最低分，整数）"
        echo "output_image_dir: ${output_image_dir}"
        echo "loop_image_dir: ${loop_image_dir}（03 用，和 01 分开）"
        echo "output_01_file: ${output_01_file}"
        echo "output_02_file: ${output_02_file}"
        echo "output_03_file: ${output_03_file}"
        echo "output_scan_01_root: ${output_scan_01_root}"
        echo "output_scan_02_root: ${output_scan_02_root}"
        echo "output_scan_03_root: ${output_scan_03_root}"

        if [ ! -f "${input_file}" ]; then
            echo "[skip] 缺输入。先跑 06 的 03 步（judge_and_fix_forward）:"
            echo "       bash scripts/run.sh gie ${sub}"
            echo "       （写这段的时候 06/03 底下只有 pico-banana-400k，gie 一条都没有；"
            echo "         06/02 对 gie 也只跑了一半 —— ultraedit 缺、omniedit/rewrite 缺 hc_labeled.jsonl）"
            continue
        fi

        # ---- 01 收集池子图 + 生成 N 张候选图 ----
        echo ""
        echo "===== 01_collect_and_generate_candidates ====="
        python -m src.01_collect_and_generate_candidates \
            --input_file "${input_file}" \
            --input_image_dir "${input_image_dir}" \
            --image_key "${image_key}" \
            --output_image_dir "${output_image_dir}" \
            --num_gen ${NUM_GEN} \
            --model "${EDIT_MODEL}" \
            --min_short_side ${MIN_SHORT_SIDE} \
            --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
            --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
            --output_scan_root "${output_scan_01_root}" \
            --output_file "${output_01_file}" \
            --workers ${WORKERS} \
            --concurrent_per_worker ${CONCURRENT_PER_WORKER}

        # # ---- 02 判定所有候选图 + 选最高分 ----
        # # 阈值参数照样要传：级联过滤约定要求每一步都把上游的业务字段判据重跑一遍，
        # # 02 在这 7 级之上再加自己的一级（candidates 为空的不判）。
        # echo ""
        # echo "===== 02_judge_and_select_best ====="
        # python -m src.02_judge_and_select_best \
        #     --input_file "${output_01_file}" \
        #     --input_image_dir "${input_image_dir}" \
        #     --image_key "${image_key}" \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
        #     --min_score ${MIN_SCORE} \
        #     --output_scan_root "${output_scan_02_root}" \
        #     --output_file "${output_02_file}" \
        #     --workers ${WORKERS}

        # ---- 03 loop 扩展（附加功能，默认注释掉。02 没选中的循环生成直到 pass）----
        # echo ""
        # echo "===== 03_loop_generate_until_pass ====="
        # python -m src.03_loop_generate_until_pass \
        #     --input_file "${output_02_file}" \
        #     --input_image_dir "${input_image_dir}" \
        #     --image_key "${image_key}" \
        #     --gen_pool_dir "${loop_image_dir}" \
        #     --max_rounds ${MAX_LOOP_ROUNDS} \
        #     --num_gen_per_round ${LOOP_NUM_GEN} \
        #     --gen_concurrency ${LOOP_GEN_CONCURRENCY} \
        #     --model "${EDIT_MODEL}" \
        #     --min_short_side ${MIN_SHORT_SIDE} \
        #     --min_aesthetic_clip ${MIN_AESTHETIC_CLIP} \
        #     --min_aesthetic_portrait ${MIN_AESTHETIC_PORTRAIT} \
        #     --min_score ${MIN_SCORE} \
        #     --output_scan_root "${output_scan_03_root}" \
        #     --output_file "${output_03_file}" \
        #     --workers ${LOOP_WORKERS}

        echo ""
        echo "===== 完成 ${MODE} / ${sub} ====="
        if [ -f "${output_01_file}" ]; then
            echo "01 产出: ${output_01_file}"
            echo "  候选图数: $(python3 -c '
import json, sys
n = 0
for line in open(sys.argv[1], encoding="utf-8"):
    if not line.strip():
        continue
    tii = json.loads(line).get("target_image_info") or {}
    n += len(tii.get("candidates") or [])
print(n)
' "${output_01_file}") 张"
        fi
        if [ -f "${output_02_file}" ]; then
            echo "02 产出: ${output_02_file}"
            echo "  已选中: $(grep -c '"status": "accepted"' "${output_02_file}" || true) 条"
        fi
        if [ -f "${output_03_file}" ]; then
            echo "03 产出: ${output_03_file}"
            echo "  loop 成功: $(grep -c '"final_status": "accepted"' "${output_03_file}" || true) 条"
        fi
        echo ""
    done
else
    echo "Usage: $0 {pico|gie} {子集|all}"
    echo "  pico: sft | preference | multi-turn | all"
    echo "  gie : ultraedit | omniedit/complex | omniedit/original | omniedit/rewrite | all"
    exit 1
fi
