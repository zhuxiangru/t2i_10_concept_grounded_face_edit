#!/bin/bash
# ============================================================================
# run_score.sh
#
# 对统一后的编辑指令进行知识密度打分（默认 GPT-5.4）。
#
# 必须在 filter_user_text_experiments/ 项目根目录下运行：
#     bash scripts/run_score.sh [--start N --end N --limit N --concurrency N ...]
#
# 用法：
#   1. 前台运行（实时看日志）：
#      bash scripts/run_score.sh --limit 100
#
#   2. 后台运行（长任务）：
#      nohup bash scripts/run_score.sh > /dev/null 2>&1 &
#      tail -f logs/score_*.log
#
#   3. 指定行范围（采样不同部分 / 多机并行分片）：
#      bash scripts/run_score.sh --start 0 --end 100000
#      bash scripts/run_score.sh --start 1550000 --end 1560000
#
#   4. 多机/多进程并行不同段（写到不同 output 文件）：
#      bash scripts/run_score.sh --start 0       --end 500000  --output data/scored_part1.jsonl
#      bash scripts/run_score.sh --start 500000  --end 1000000 --output data/scored_part2.jsonl
#
#   5. 中断后恢复：直接重新运行同一命令，自动跳过已完成 UID。
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

INPUT="data/unified_instructions.jsonl"
OUTPUT="data/scored_instructions.jsonl"
LOG_DIR="logs"
mkdir -p "$LOG_DIR"

CONCURRENCY=15
ENGINE="gpt-5.4"
LIMIT=0
START=0
END=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --concurrency) CONCURRENCY="$2"; shift 2 ;;
        --engine)      ENGINE="$2";      shift 2 ;;
        --limit)       LIMIT="$2";       shift 2 ;;
        --start)       START="$2";       shift 2 ;;
        --end)         END="$2";         shift 2 ;;
        --input)       INPUT="$2";       shift 2 ;;
        --output)      OUTPUT="$2";      shift 2 ;;
        -h|--help)     sed -n '2,30p' "$0"; exit 0 ;;
        *) echo "[ERROR] Unknown option: $1" >&2; exit 1 ;;
    esac
done

if [ ! -f "$INPUT" ]; then
    echo "[ERROR] Input file not found: $INPUT (cwd=$(pwd))" >&2
    exit 1
fi

TOTAL=$(wc -l < "$INPUT" | tr -d ' ')
DONE=0
[ -f "$OUTPUT" ] && DONE=$(wc -l < "$OUTPUT" | tr -d ' ')

LOG_FILE="${LOG_DIR}/score_$(date +%Y%m%d_%H%M%S)_s${START}_e${END}.log"

echo "=============================================="
echo " Knowledge Density Scoring"
echo "=============================================="
echo " Project root: $PROJECT_ROOT"
echo " Input:        $INPUT  ($TOTAL records)"
echo " Output:       $OUTPUT (already done: $DONE)"
echo " Log:          $LOG_FILE"
echo " Range:        [$START, $END) (0 = no bound)"
echo " Concurrency:  $CONCURRENCY"
echo " Engine:       $ENGINE"
echo " Limit:        $LIMIT (0 = all in range)"
echo "=============================================="

python3 -m src.core.score \
    --input        "$INPUT" \
    --output       "$OUTPUT" \
    --concurrency  "$CONCURRENCY" \
    --engine       "$ENGINE" \
    --limit        "$LIMIT" \
    --start        "$START" \
    --end          "$END" \
    2>&1 | tee -a "$LOG_FILE"

echo
echo "[DONE] Results: $OUTPUT"
echo "[DONE] Log:     $LOG_FILE"
