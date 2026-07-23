#!/usr/bin/env bash
# encoding=utf-8
#
# FPS rank over precomputed embeddings, optionally slicing a [start, end)
# range to fps_<start>_<end>.jsonl per op.
#
# Usage:
#   bash scripts/run_fps_rank.sh
#   bash scripts/run_fps_rank.sh --per_op_start 0 --per_op_end 5000
#   bash scripts/run_fps_rank.sh --ops multi_person_edit,clothing_edit \
#       --per_op_start 0 --per_op_end 5000

set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PY:-python3}"

"$PY" -m src.fps_rank \
    --root outputs \
    --device cuda \
    "$@"
