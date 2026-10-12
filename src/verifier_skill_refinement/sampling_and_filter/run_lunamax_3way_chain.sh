#!/bin/zsh
# luna-max 同引擎三件套的后两件: 等 verifier(PID $1) 跑完 ->
#   1) 一次性裸判 (naive judge, 1 call/case)
#   2) N=3 平均判官 (naive judge vote)
# 都用 gpt-5.6-luna-max, 全量 92, case_workers=6。串行不抢 key。
# 配合已在跑的 luna-max verifier, 凑齐同引擎三种模式, 干净判 verifier 机制增益。
set -u
cd "$(dirname "$0")"
VER_PID="${1:-}"
STAMP=$(date +%Y%m%d_%H%M%S)

if [[ -n "$VER_PID" ]]; then
  echo "[chain] 等 verifier PID $VER_PID 跑完..."
  while kill -0 "$VER_PID" 2>/dev/null; do sleep 20; done
  echo "[chain] verifier 结束 $(date). 冷却 15s。"; sleep 15
fi

echo "[chain] === luna-max 一次性裸判 START $(date) ==="
python3 -u -m rubric_learning_v5.scripts.run_naive_judge_baseline \
    --engine gpt-5.6-luna-max --case_workers 6 \
    > /tmp/naive_lunamax_1shot_${STAMP}.log 2>&1
echo "[chain] === 一次性 DONE $(date) rc=$? ==="
sleep 15

echo "[chain] === luna-max N=3 平均 START $(date) ==="
python3 -u -m rubric_learning_v5.scripts.run_naive_judge_vote \
    --engine gpt-5.6-luna-max --n_vote 3 --case_workers 6 \
    > /tmp/naive_lunamax_n3_${STAMP}.log 2>&1
echo "[chain] === N=3 DONE $(date) rc=$? ==="
echo "[chain] ALL DONE $(date)"
