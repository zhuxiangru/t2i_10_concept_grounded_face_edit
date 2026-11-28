#!/usr/bin/env bash
# 从已有 02 评分结果生成源图 / original tgt 对照 HTML，不调用模型。
# 可从任意工作目录运行；参数原样传给 src.preview_portrait_scores。
# 默认：pico / gie，3–10 分，仅人像，每档最多 12 张，seed=42。
# 示例：
#   bash scripts/run_preview_portrait_scores.sh
#   bash scripts/run_preview_portrait_scores.sh --per-score 24 --seed 123
#   bash scripts/run_preview_portrait_scores.sh --include-non-portraits
#   bash scripts/run_preview_portrait_scores.sh --help

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "${SCRIPT_DIR}/.."

exec python -m src.preview_portrait_scores "$@"
