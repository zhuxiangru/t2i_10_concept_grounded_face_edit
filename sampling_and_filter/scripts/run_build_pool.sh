#!/usr/bin/env bash
# encoding=utf-8
#
# Build the merged candidate pool from hc_keep + hc_mini_labeled,
# applying SAMPLING_FILTER_DECISION rules, and write per-op all.jsonl.
#
# Run from the sampling_and_filter/ directory.

set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -x /environment/miniconda3/envs/system/bin/python ]]; then
    PY=/environment/miniconda3/envs/system/bin/python
elif [[ -x /environment/miniconda3/bin/python ]]; then
    PY=/environment/miniconda3/bin/python
else
    PY=python3
fi

"$PY" -m src.build_merged_pool \
    --keep    ../filter_user_text_experiments/data/output/01_rule_filter/hc_keep.jsonl \
    --labeled ../filter_user_text_experiments/data/output/03_llm_filter/hc_mini_labeled.jsonl \
    --unified ../filter_user_text_experiments/data/input/unified_instructions.jsonl \
    --out     data/merged_pool.jsonl \
    --out_per_op_dir outputs \
    "$@"
