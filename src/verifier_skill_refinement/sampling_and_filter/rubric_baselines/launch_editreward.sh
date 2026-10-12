#!/bin/bash
# Launch script for the EditReward FastAPI server (run inside tmux).
set -euo pipefail
cd /data2/zxr/rubric_baselines/EditReward/EditReward
export CUDA_VISIBLE_DEVICES=0
export ER_CONFIG=/data2/zxr/rubric_baselines/EditReward/EditReward/config/EditReward-Qwen2.5-7B-VL.yaml
export ER_CKPT=/data2/zxr/huggingface_models/TIGER-Lab_EditReward-Qwen2.5-VL-7B
export ER_PORT=8101
exec /data2/zxr/envs/zxr_editreward/bin/python /data2/zxr/rubric_baselines/serve_editreward.py \
  2>&1 | tee /data2/zxr/rubric_baselines/editreward_serve.log
