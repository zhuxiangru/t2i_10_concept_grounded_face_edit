#!/bin/bash
# 运行 Instruction Synthesis Pipeline（支持增量扩展）

set -e

# 参数：目标数量（默认 100）
TARGET=${1:-100}
DATASETS="ffhq sfhq celebamask-hq"

echo "================================"
echo "Instruction Synthesis Pipeline"
echo "Target: $TARGET samples per dataset"
echo "================================"
echo ""

cd "$(dirname "$0")/../src"

# 推断 repo root 和 source_base
REPO_ROOT="$(cd "$(dirname "$0")/../../../../.." && pwd)"
SOURCE_BASE="$REPO_ROOT/data/source_image_download"

# Step 1: 抽样
echo "Step 1/4: Sampling source images..."
for ds in $DATASETS; do
    echo "  - $ds: target $TARGET"
    python3 -m sample_source_pool \
        --dataset $ds \
        --target $TARGET \
        --output ../outputs/$ds/sampled_uids.jsonl
done
echo ""

# Step 2: 下载图片
echo "Step 2/4: Downloading images..."
for ds in $DATASETS; do
    echo "  - $ds"
    python3 -m download_images \
        --input ../outputs/$ds/sampled_uids.jsonl \
        --output-dir ../outputs/$ds/images/ \
        --dataset $ds \
        --source-base "$SOURCE_BASE" \
        --concurrency 8
done
echo ""

# Step 3: 生成复杂指令
echo "Step 3/4: Generating complex instructions (multimodal LLM)..."
for ds in $DATASETS; do
    echo "  - $ds"
    python3 -m generate_complex_inst \
        --input ../outputs/$ds/sampled_uids.jsonl \
        --images ../outputs/$ds/images/ \
        --output ../outputs/$ds/generated_instructions.jsonl \
        --model gemini-3.6-flash \
        --concurrency 4
done
echo ""

# Step 4: 用 Phase 04 标注器验证
echo "Step 4/4: Validating with Phase 04 taxonomy labeler..."
for ds in $DATASETS; do
    echo "  - $ds"
    python3 -m validate_with_04 \
        --input ../outputs/$ds/generated_instructions.jsonl \
        --output ../outputs/$ds/validated.jsonl \
        --engine gemini-3.6-flash
done
echo ""

echo "================================"
echo "Pipeline completed!"
echo ""
echo "Check results:"
for ds in $DATASETS; do
    echo "  - outputs/$ds/validated.jsonl"
done
echo ""
echo "Usage:"
echo "  bash run_pipeline.sh         # 默认 100 条"
echo "  bash run_pipeline.sh 1000    # 扩展到 1000 条"
echo "================================"
