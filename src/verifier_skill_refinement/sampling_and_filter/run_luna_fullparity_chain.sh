#!/bin/zsh
# 同口径全量补测: luna 补到 92 (续跑) -> luna-max 全量 92。
# 都走真实 Detector + JUDGE_WORKERS=16 + case_workers=6，与 sol 全量口径一致，
# 这样 luna / luna-max / sol / gpt-5.4(live) 才可比。串行，不抢 key。
set -u
cd "$(dirname "$0")"
STAMP=$(date +%Y%m%d_%H%M%S)

run_engine () {
  local eng="$1"
  local log="/tmp/engine_speed_${eng}_full_${STAMP}.log"
  echo "[chain] === $eng START $(date) -> $log ==="
  JUDGE_WORKERS=16 python3 -u -m rubric_learning_v5.scripts.run_engine_speed_test \
      --engine "$eng" --n 92 --case_workers 6 > "$log" 2>&1
  echo "[chain] === $eng DONE $(date) rc=$? ==="
}

run_engine gpt-5.6-luna
sleep 15
run_engine gpt-5.6-luna-max
echo "[chain] ALL DONE $(date)"
