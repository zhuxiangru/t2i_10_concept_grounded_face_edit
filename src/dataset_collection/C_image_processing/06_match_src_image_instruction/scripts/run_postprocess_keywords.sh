#!/usr/bin/env bash
# 从 03/04/05 的产出中删除包含指定关键词的样本
# 删除后重新跑 run.sh 即可

set -euo pipefail

# ============================================================
# 用户配置
# ============================================================

# 筛选关键词（grep -iE 的正则，多个关键词用 | 分隔）
# 示例：'left|right'  /  'blonde|blond'  /  'tattoo'
FILTER_KEYWORDS='left|right'

# 数据集路径
SOURCE_NAME="pico-banana-400k"
SUBSET="pico/multi-turn"

# ============================================================
# 以下不需要修改
# ============================================================

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
module_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction"

output_03="${module_dir}/outputs/03_classify_image_in_taxonomy/${SOURCE_NAME}/${SUBSET}/hc_labeled.jsonl"
output_04="${module_dir}/outputs/04_judge_and_fix_forward/${SOURCE_NAME}/${SUBSET}/hc_labeled.jsonl"
output_05="${module_dir}/outputs/05_verify_reverse_instruction/${SOURCE_NAME}/${SUBSET}/hc_labeled.jsonl"

timestamp=$(date +%Y%m%d_%H%M%S)
backup_dir="${module_dir}/outputs/backups/before_keywords_${timestamp}"

echo "============================================================"
echo "删除包含关键词的样本: ${FILTER_KEYWORDS}"
echo "============================================================"
echo ""

# 备份
mkdir -p "${backup_dir}"
[ -f "${output_03}" ] && cp "${output_03}" "${backup_dir}/03_hc_labeled.jsonl"
[ -f "${output_04}" ] && cp "${output_04}" "${backup_dir}/04_hc_labeled.jsonl"
[ -f "${output_05}" ] && cp "${output_05}" "${backup_dir}/05_hc_labeled.jsonl"
echo "✓ 备份完成: ${backup_dir}"
echo ""

# 删除
for output_file in "${output_03}" "${output_04}" "${output_05}"; do
    [ ! -f "${output_file}" ] && continue

    step_name=$(basename $(dirname $(dirname "${output_file}")))

    temp_file="${output_file}.tmp"
    grep -viE "${FILTER_KEYWORDS}" "${output_file}" > "${temp_file}" || true

    kept=$(wc -l < "${temp_file}")
    removed=$(($(wc -l < "${output_file}") - kept))

    mv "${temp_file}" "${output_file}"

    echo "${step_name}: 保留 ${kept}，删除 ${removed}"
done

echo ""
echo "✓ 完成！现在运行 bash scripts/run.sh pico ${SUBSET} 重新处理删除的样本"
