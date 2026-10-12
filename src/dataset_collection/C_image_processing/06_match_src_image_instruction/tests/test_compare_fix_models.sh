#!/usr/bin/env bash
# 对比不同 fix 模型在相同 case 上的表现
# 用法: bash compare_fix_models.sh [case_uid]
# 例子: bash compare_fix_models.sh pico_sft_237277_v0
#
# 已完成的测试结果（pico all 数据集，29 条需要 review 的记录）：
#
# gemini-3.8-flash:
#   ✓ 修复效率 100%（9 条需修复，全部 1 次成功）
#   ✓ 关键 case（pico_sft_237277_v0）1 次修复成功
#   ✓ 第 1 轮识别问题更全面（9/29 需修复）
#
# MiniMax-M3:
#   ✗ 修复效率 85.7%（7 条需修复，1 条需要 2 次）
#   ✗ 关键 case 需要 2 次修复（第 1 次改得不彻底）
#   ✗ 第 1 轮判断较宽松（7/29 需修复，可能漏掉问题）
#
# 结论：gemini-3.8-flash 已被选为默认 Fix 模型。
#       这个脚本用于测试新的候选模型。

set -euo pipefail

CASE_UID="${1:-pico_sft_237277_v0}"

# 要测试的 fix 模型（便宜的两个）
FIX_MODELS=(
    "gemini-3.8-flash"
    "MiniMax-M3"
)

echo "=========================================="
echo "Testing Case: ${CASE_UID}"
echo "Fix models: ${FIX_MODELS[@]}"
echo "=========================================="

cd "$(dirname "$0")/.."

for fix_model in "${FIX_MODELS[@]}"; do
    echo ""
    echo "=========================================="
    echo "Testing with FIX_MODEL=${fix_model}"
    echo "=========================================="

    # 临时修改 test_single_case_mllm_vote.py 的 FIX_MODEL
    sed -i.bak "s/^FIX_MODEL = .*/FIX_MODEL = \"${fix_model}\"/" \
        tests/test_single_case_mllm_vote.py

    # 运行测试
    python3 tests/test_single_case_mllm_vote.py "${CASE_UID}" \
        2>&1 | tee "tests/output_${CASE_UID}_${fix_model}.log"

    # 恢复原文件
    mv tests/test_single_case_mllm_vote.py.bak tests/test_single_case_mllm_vote.py

    echo ""
    echo "Log saved to: tests/output_${CASE_UID}_${fix_model}.log"
done

echo ""
echo "=========================================="
echo "DONE - Check logs to compare results:"
echo "=========================================="
for fix_model in "${FIX_MODELS[@]}"; do
    echo "  tests/output_${CASE_UID}_${fix_model}.log"
done
