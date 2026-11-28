#!/usr/bin/env bash
# 筛源图：量分辨率 → 打美学分 → 按阈值切。
# 离线跑，模型权重先用 run_online.sh 下好。
#
#   bash scripts/run.sh pico sft
#   bash scripts/run.sh pico all
#   bash scripts/run.sh imgedit all
#   bash scripts/run.sh omniedit_original all
#   bash scripts/run.sh omniedit_original original
#
# 输入是 B/05_post_processing 的产出（URL 已解析成本地图片）。
# 两步各自独立落盘，中断了单独重跑某一步即可：
#   outputs/01_resolution_measuring/<source_name>/<source_subset>/   全量 + size
#   outputs/02_aesthetic_scoring/  <source_name>/<source_subset>/   全量 + aesthetic_clipscore
#
# 01/02 只测量、不筛选，输入多少条就写多少条；筛选由后续步骤（06/07）根据需要进行。
# 01/02 都按 uid 断点续传（追加写），中断了重跑同一条命令即可。
#
# 加新数据集：在下面 if 里加一个分支，指定 input_file / image_key / 三个 output。
# image_key 指哪个字段是**自然摄影图** —— 验收标准筛的是自然图，不一定是 src。
# 有的数据集是「用真实照片当目标、生成图当输入」构造的反向对，扩展时要先确认。

set -u

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
instruction_dir="${project_dir}/data/source_instruction_download/"
image_dir=${project_dir}"/data/source_image_download"

module_dir=${project_dir}"/src/dataset_collection/C_image_processing/05_filter_src_image/" # 代码目录在这里

# python -m src.xxx 要求 cwd 是模块目录，不能靠调用者自己先 cd
cd "${module_dir}" || exit 1

# B/05_post_processing 只产出 00_resolve_local_path 这一个目录（URL → 本地图片名）。
input_dir="${instruction_dir}/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path/"


# conda activate 是 shell 函数，脚本里得先 source 才有定义
source /environment/miniconda3/etc/profile.d/conda.sh
conda activate imgqual

#conda create -n imgqual python=3.11
#conda activate imgqual
#pip install -r /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/05_filter_src_image/scripts/requirements.txt

MODE=${1:-}
SUBSET=${2:-}
# 第三个参数选择阶段；省略时执行全部阶段。第二个参数 all 仅表示全部子集。
STAGE=${3:-all}
if [ "$STAGE" != "01" ] && [ "$STAGE" != "02" ] && [ "$STAGE" != "all" ]; then
    echo "无效阶段：${STAGE}；可选：01、02、all" >&2
    exit 1
fi
if [ "$#" -gt 3 ]; then
    echo "Usage: $0 <数据集> <子集|all> [01|02|all]" >&2
    exit 1
fi
echo "[run] dataset=${MODE} subset=${SUBSET} stage=${STAGE}"

# 【历史参考】原先的阈值筛选逻辑已移至后续步骤（06/07）按需进行。
# 以下是 02_aesthetic_scoring 全量数据的分布统计，供后续步骤参考：
#
# 短边下限：短边 >= MIN_SHORT_SIDE 的留下，小于的丢掉。
# **1024 是下游模型的硬性输入要求**，不是画质偏好，所以不因为留存量少就往下调。
# 同类工作：ImgEdit 的标准是短边 > 1280、美学 > 4.75 —— 理由见 README。
#
# 全量 429,904 条（02_aesthetic_scoring，七个子集合计）按短边切：
#
#   子集                              全量    >=512    >=768   >=1024  >=1024且aes>=5.5
#   gie/omniedit/complex            78,670   78,669   77,328   17,185         14,726
#   gie/omniedit/original          250,750  250,735  228,716   45,529         32,448
#   gie/omniedit/rewrite            17,616   17,616   16,017    3,261          2,230
#   gie/ultraedit                    3,744    3,744        0        0              0
#   pico/multi-turn                 34,296   34,008   13,458    1,388             90
#   pico/preference                  8,956    8,878    3,556      336             20
#   pico/sft                        35,872   35,602   13,890    1,424            100
#   合计                           429,904  429,252  352,965   69,123         49,614
#
# 两个子集会被 1024 打到近乎归零，是数据源本身的性质，不是筛错了：
#   ultraedit  源图**全部**是 512x512（UltraEdit 就以 512 发布），一条不剩。
#   pico       源图是 Open Images 的 Flickr 照片，多数不到 1024，6,289 → 210 条。
# 所以 1024 这条线下实际可用的只有 omniedit（49,404 条）。

if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(sft preference multi-turn)
    elif [ "$MODE" = "gie" ]; then
        all_subsets=(ultraedit omniedit/original omniedit/complex omniedit/rewrite)
    elif [ "$MODE" = "imgedit" ]; then
        # Hybrid 目录键仍为 hybrid；当前仅含 part0/2/6 的 2,915 条可溯源记录，不是完整 Hybrid。
        # 三个多轮子集仅恢复自然图溯源命中的 case，保留所选 real_image_ref。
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
    
        # input file
        input_file="${input_dir}/${source_name}/pico/${sub}/hc_labeled.jsonl"
    
        # input images
        input_image_dir="${image_dir}/pico_download/outputs/source_images"
    
        # 过滤字段
        image_key="real_image_ref"
    
        # output file
        output_measure_file="${module_dir}/outputs/01_resolution_measuring/${source_name}/pico/${sub}/hc_labeled.jsonl"
        output_aesthetic_file="${module_dir}/outputs/02_aesthetic_scoring/${source_name}/pico/${sub}/hc_labeled.jsonl"

        # display
        echo "input file: "${input_file}
        echo "input images dir: "${input_image_dir}
        echo "image_key: "${image_key}
        echo "output_measure_file: "${output_measure_file}
        echo "output_aesthetic_file: "${output_aesthetic_file}

        # ---- 01 量分辨率（全量，不筛；约 2 分钟）----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.measure_resolution \
                --input_file ${input_file} \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --output_file "${output_measure_file}"
        fi

        # ---- 02 美学打分（全量，不筛；要开模型，慢，按 uid 断点续传）----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_measure_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_measure_file}" >&2
                continue
            fi
            python -m src.score_images \
                --input_file ${output_measure_file} \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --output_file "${output_aesthetic_file}"
        fi

    done
elif [ "$MODE" = "imgedit" ]; then
    # ImgEdit B/05 stores references relative to imgedit_download/outputs.
    # real_image_ref includes Add targets and verified multi-turn images.
    source_name="imgedit"
    input_image_dir="${image_dir}/imgedit_download/outputs"
    image_key="real_image_ref"
    for sub in "${all_subsets[@]}"; do
        echo "[imgedit] ===== ${sub} ====="
        input_file="${input_dir}/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        output_measure_file="${module_dir}/outputs/01_resolution_measuring/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        output_aesthetic_file="${module_dir}/outputs/02_aesthetic_scoring/${source_name}/imgedit/${sub}/hc_labeled.jsonl"
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.measure_resolution \
                --input_file "${input_file}" --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" --output_file "${output_measure_file}" || exit 1
        fi
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_measure_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_measure_file}" >&2
                continue
            fi
            python -m src.score_images \
                --input_file "${output_measure_file}" --image_key "${image_key}" \
                --input_image_dir "${input_image_dir}" --output_file "${output_aesthetic_file}" || exit 1
        fi
    done
elif [ "$MODE" = "gie" ]; then
    # gpt-image-edit-1.5m
    #   bash scripts/run.sh gie all
    #   bash scripts/run.sh gie ultraedit
    #   bash scripts/run.sh gie omniedit/complex
    #
    # SUBSET 直接传相对路径。omniedit 在 04 那边分 original/complex/rewrite
    # 三个子集（它本来就是三个 OmniEdit 变体），ultraedit 是平的。
    source_name="gpt-image-edit-1.5m"

    for sub in "${all_subsets[@]}"; do
        echo "[gie] ===== ${sub} ====="

        input_file="${instruction_dir}/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path/${source_name}/${sub}/hc_labeled.jsonl"

        # 图片只到 <数据集> 这一级，没有子集层 —— 下载时三个 omniedit 子集
        # 共用同一批 175 个分卷，被并成了一个 TSV，所以落盘是平目录。
        input_image_dir="${image_dir}/gpt_image_1_5m_download/outputs/source_images/${sub%%/*}"

        # real_image_ref 已由 B/05 的 src/gie/resolve_local_path.py 写好，值是 "<id>.jpg"
        image_key="real_image_ref"

        output_measure_file="${module_dir}/outputs/01_resolution_measuring/${source_name}/${sub}/hc_labeled.jsonl"
        output_aesthetic_file="${module_dir}/outputs/02_aesthetic_scoring/${source_name}/${sub}/hc_labeled.jsonl"

        echo "input file: "${input_file}
        echo "input images dir: "${input_image_dir}
        echo "image_key: "${image_key}
        echo "output_measure_file: "${output_measure_file}
        echo "output_aesthetic_file: "${output_aesthetic_file}

        # 上一步的产出没出来就别往下跑，否则 01 失败会连环炸出三个
        # FileNotFoundError（脚本只有 set -u，没有 set -e）。

        # ---- 01 量分辨率 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.measure_resolution \
                --input_file ${input_file} \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --output_file "${output_measure_file}" || continue
        fi

        # ---- 02 美学打分 ----
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_measure_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_measure_file}" >&2
                continue
            fi
            python -m src.score_images \
                --input_file "${output_measure_file}" \
                --image_key ${image_key} \
                --input_image_dir ${input_image_dir} \
                --output_file "${output_aesthetic_file}" || continue
        fi

    done
elif [ "$MODE" = "omniedit_original" ]; then
    # Official OmniEdit source images, joined to the standalone B05 input.
    source_name="omniedit_original"
    input_image_dir="${image_dir}/omniedit_original_download"
    for sub in "${all_subsets[@]}"; do
        echo "[omniedit_original] ===== ${sub} ====="
        input_file="${input_dir}/${source_name}/${sub}/hc_labeled.jsonl"
        output_measure_file="${module_dir}/outputs/01_resolution_measuring/${source_name}/${sub}/hc_labeled.jsonl"
        output_aesthetic_file="${module_dir}/outputs/02_aesthetic_scoring/${source_name}/${sub}/hc_labeled.jsonl"
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "01" ]; then
            if [ ! -f "${input_file}" ]; then
                echo "[skip] 缺少 01 输入：${input_file}" >&2
                continue
            fi
            python -m src.measure_resolution \
                --input_file "${input_file}" \
                --image_key real_image_ref \
                --input_image_dir "${input_image_dir}" \
                --output_file "${output_measure_file}" || continue
        fi
        if [ "$STAGE" = "all" ] || [ "$STAGE" = "02" ]; then
            if [ ! -f "${output_measure_file}" ]; then
                echo "[skip] 缺少 02 输入：${output_measure_file}" >&2
                continue
            fi
            python -m src.score_images \
                --input_file "${output_measure_file}" --image_key real_image_ref \
                --input_image_dir "${input_image_dir}" \
                --output_file "${output_aesthetic_file}" || continue
        fi
    done
else
    echo "Usage: $0 {pico|gie|imgedit|omniedit_original} <子集|all> [01|02|all]"
    echo "  $0 pico {sft|preference|multi-turn|all} [01|02|all]"
    echo "  $0 gie  {ultraedit|omniedit/original|omniedit/complex|omniedit/rewrite|all} [01|02|all]"
    echo "  $0 imgedit {action|add|adjust_canny|background|hybrid|remove|replace|style_transfer|all} [01|02|all]"
    echo "  $0 omniedit_original {original|rewrite|complex|all} [01|02|all]"
    echo "  阶段参数省略时默认为 all，依序执行 01、02。"
    exit 1
fi

