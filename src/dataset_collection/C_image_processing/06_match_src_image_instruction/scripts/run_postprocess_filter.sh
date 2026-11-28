#!/usr/bin/env bash
# 从 01/02/03/04 的产出中删除满足条件的样本
# 删除后重新跑 run.sh 即可

set -euo pipefail

# ============================================================
# 用户配置
# ============================================================

# 筛选条件（Python 表达式，返回 True 的记录会被删除）
FILTER_CONDITION='not r.get("classify_info", {}).get("in_taxonomy") or any(c.get("category") == "whole_person_editing" for c in r.get("classify_info", {}).get("categories", []))'

# 数据集路径
SOURCE_NAME="pico-banana-400k"
SUBSET="pico/sft"

# ============================================================
# 以下不需要修改
# ============================================================

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
module_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction"

output_01="${module_dir}/outputs/01_classify_instruction_in_taxonomy/${SOURCE_NAME}/${SUBSET}/hc_labeled.jsonl"
output_02="${module_dir}/outputs/02_judge_image_quality/${SOURCE_NAME}/${SUBSET}/hc_labeled.jsonl"
output_03="${module_dir}/outputs/03_classify_image_in_taxonomy/${SOURCE_NAME}/${SUBSET}/hc_labeled.jsonl"
output_04="${module_dir}/outputs/04_judge_and_fix_forward/${SOURCE_NAME}/${SUBSET}/hc_labeled.jsonl"

timestamp=$(date +%Y%m%d_%H%M%S)
backup_dir="${module_dir}/outputs/backups/before_filter_${timestamp}"

echo "============================================================"
echo "删除满足条件的样本"
echo "============================================================"
echo ""

# 备份
mkdir -p "${backup_dir}"
[ -f "${output_01}" ] && cp "${output_01}" "${backup_dir}/01_hc_labeled.jsonl"
[ -f "${output_02}" ] && cp "${output_02}" "${backup_dir}/02_hc_labeled.jsonl"
[ -f "${output_03}" ] && cp "${output_03}" "${backup_dir}/03_hc_labeled.jsonl"
[ -f "${output_04}" ] && cp "${output_04}" "${backup_dir}/04_hc_labeled.jsonl"
echo "✓ 备份完成: ${backup_dir}"
echo ""

# 删除
for output_file in "${output_01}" "${output_02}" "${output_03}" "${output_04}"; do
    [ ! -f "${output_file}" ] && continue

    step_name=$(basename $(dirname $(dirname "${output_file}")))

    python3 <<PYEOF
import json

kept = 0
removed = 0

with open("${output_file}") as f:
    lines = f.readlines()

with open("${output_file}", "w") as f:
    for line in lines:
        if not line.strip():
            continue
        r = json.loads(line)
        if ${FILTER_CONDITION}:
            removed += 1
        else:
            f.write(line)
            kept += 1

print(f"${step_name}: 保留 {kept}，删除 {removed}")
PYEOF
done

echo ""
echo "✓ 完成！现在运行 bash scripts/run.sh pico ${SUBSET} 重新处理删除的样本"
