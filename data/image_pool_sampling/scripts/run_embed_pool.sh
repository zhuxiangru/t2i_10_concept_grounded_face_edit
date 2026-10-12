#!/usr/bin/env bash
# encoding=utf-8
#
# Embed all ops (or a subset) using gte-Qwen2-7B-instruct on GPU.
# Default skips no ops; --skip_under 10000 to embed only large ops.

set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PY:-python3}"
export TRANSFORMERS_NO_TF=1

"$PY" -m src.embed_pool \
    --root outputs \
    --model Alibaba-NLP/gte-Qwen2-7B-instruct \
    --batch_size 8 \
    --max_len 512 \
    --dtype float16 \
    "$@"
