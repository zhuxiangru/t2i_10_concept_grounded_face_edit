#!/bin/zsh
# Detached chain: wait for the preflight batch (PID passed as $1) to exit,
# then run the three whole-pipeline engine speed tests SEQUENTIALLY (never
# concurrently — they share one vectorengine key and would rate-limit each
# other). gpt-5.4 runs in the SAME batch as the baseline so it's comparable.
set -u
cd "$(dirname "$0")"
PREFLIGHT_PID="${1:-}"
N="${2:-20}"
CW="${3:-3}"
LOGDIR=/tmp
STAMP=$(date +%Y%m%d_%H%M%S)

echo "[chain] started $(date)  preflight_pid=$PREFLIGHT_PID N=$N case_workers=$CW"

if [[ -n "$PREFLIGHT_PID" ]]; then
  echo "[chain] waiting for preflight PID $PREFLIGHT_PID to exit..."
  while kill -0 "$PREFLIGHT_PID" 2>/dev/null; do
    sleep 30
  done
  echo "[chain] preflight PID $PREFLIGHT_PID gone at $(date). Cooling down 15s."
  sleep 15
fi

run_engine () {
  local eng="$1"
  local log="$LOGDIR/engine_speed_${eng}_${STAMP}.log"
  echo "[chain] === $eng START $(date) -> $log ==="
  python3 -u -m rubric_learning_v5.scripts.run_engine_speed_test \
      --engine "$eng" --n "$N" --case_workers "$CW" > "$log" 2>&1
  echo "[chain] === $eng DONE $(date) rc=$? ==="
}

run_engine gpt-5.6-luna
sleep 15
run_engine gemini-3.6-flash

# gpt-5.4 baseline dropped per user 2026-08-05: speed already known (~161s/case),
# and re-running a full train96 baseline is too slow. Historical acc 70.7/72.8
# stands as reference; luna/gemini acc here is single-run N=20 (Detector noise).

echo "[chain] ALL DONE $(date)"
