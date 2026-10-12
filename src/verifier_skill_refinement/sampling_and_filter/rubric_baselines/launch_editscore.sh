#!/bin/bash
# Launch script for the EditScore FastAPI server (run inside tmux).
# Default: Qwen3-VL-8B (+LoRA) on card 3. Override via env before calling.
set -euo pipefail
cd /data2/zxr/rubric_baselines/EditScore
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-3}
export ES_BACKBONE=${ES_BACKBONE:-qwen3vl_vllm}
export ES_BASE=${ES_BASE:-/data2/zxr/huggingface_models/Qwen_Qwen3-VL-8B-Instruct}
export ES_LORA=${ES_LORA:-/data2/zxr/huggingface_models/EditScore_EditScore-Qwen3-VL-8B-Instruct}
export ES_CACHE=${ES_CACHE:-/data2/zxr/rubric_baselines/editscore_merged/qwen3vl8b}
export ES_GPU_UTIL=${ES_GPU_UTIL:-0.38}
export ES_PORT=${ES_PORT:-8102}
export PYTHONUNBUFFERED=1
exec /data2/zxr/envs/zxr_editscore/bin/python /data2/zxr/rubric_baselines/serve_editscore.py \
  2>&1 | tee /data2/zxr/rubric_baselines/editscore_serve.log
