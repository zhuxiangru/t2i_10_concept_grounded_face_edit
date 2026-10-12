#!/usr/bin/env bash
# 联网的事都在这儿：装环境 + 下模型。跑完一次就不用再跑了。
# 之后 run.sh 完全离线。
#
#   bash scripts/run_online.sh

mode=$1
subset=$2

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
model_dir=${project_dir}/data/huggingface_models

# 官方 huggingface.co / github.com 在这台机器直连会被 SSL 掐断，走镜像
export HF_ENDPOINT=https://hf-mirror.com

# --- 环境 ---
conda create -y -n imgqual python=3.11
conda activate imgqual
# 如果cpu机器
pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
# 如果gpu机器，要下载对应版本的torch torchvision
pip install transformers tqdm pillow "httpx[socks]"   # socks: 这机器走 SOCKS 代理，hf CLI 需要

# --- 模型 ---
hf download openai/clip-vit-large-patch14 \
    --local-dir ${model_dir}/clip-vit-large-patch14

hf download camenduru/improved-aesthetic-predictor "sac+logos+ava1-l14-linearMSE.pth" \
    --local-dir ${model_dir}/laion-aesthetic-predictor-v2

# ```
# clip-vit-large-patch14/                    1.6G  OpenAI CLIP ViT-L/14
# laion-aesthetic-predictor-v2/
# └── sac+logos+ava1-l14-linearMSE.pth       3.6M  美学回归头（只有 MLP）
# ```

# **clip-vit-large-patch14** —— 两个塔。美学打分**只用图像塔**（文本塔实测 0 次调用，
# 挂 forward hook 验过），所以不需要 caption；03 算图文一致性才两个塔都用。

# **laion-aesthetic-predictor-v2** —— LAION 用来从 LAION-5B 切出 LAION-Aesthetics
# 子集的那把尺子，ImgEdit 报的分也是它，分数可比。

# ```
# 图 → CLIP 图像塔 → 768维 → L2归一化 → MLP 768→1024→128→64→16→1 → 1-10 分
# ```

# `laion-aesthetic-predictor-v2/sac+logos+ava1-l14-linearMSE.pth` 里只有 MLP 头（所以才 3.6M），训练数据是 AVA + SAC + LAION-Logos 的人工美学评分。

echo "done. 接下来: bash scripts/run.sh $mode $subset"
