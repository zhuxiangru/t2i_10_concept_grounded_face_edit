#!/usr/bin/env bash
# encoding=utf-8
#
# Random sampling per operation_type.
# Usage:
#   bash scripts/run_select_random.sh --per_op_start 0 --per_op_end 10
#   bash scripts/run_select_random.sh --per_op_start 0 --per_op_end 5000
#   bash scripts/run_select_random.sh --per_op_start 10 --per_op_end 100 --ops face_edit,body_edit

set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -x /environment/miniconda3/envs/system/bin/python ]]; then
    PY=/environment/miniconda3/envs/system/bin/python
elif [[ -x /environment/miniconda3/bin/python ]]; then
    PY=/environment/miniconda3/bin/python
else
    PY=python3
fi

"$PY" -m src.select_random --root outputs --seed 42 "$@"
