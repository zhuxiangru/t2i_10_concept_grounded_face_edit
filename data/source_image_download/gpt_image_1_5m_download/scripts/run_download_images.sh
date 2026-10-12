#!/usr/bin/env bash
# 并行启动各子集的 tar 流式下载。
#
# 不含 hqedit —— HQ-Edit 是全合成数据集，input 侧也是模型（DALL-E 3）生成的，
# 没有自然摄影图。本项目要的是真实照片作为源图，所以整个 hqedit 不用。
# 已下的 hqedit_edit / hqedit_generate（26,372 张）已删除。
#
# 注意：omniedit 三个子集已合并成一趟（共用同一批 175 个分卷），
# 不要再按子集分别启动。

set -euo pipefail

cd /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/gpt_image_1_5m_download

SUBSETS=${*:-"ultraedit omniedit"}

mkdir -p logs
for s in $SUBSETS; do
  nohup bash scripts/run_hf_tar.sh "$s" > "logs/hf_$s.log" 2>&1 &
  echo "$s started: PID=$!"
done

# 等 30 秒看启动状态（进度条用 \r，要转成 \n 才看得清）
sleep 30
for s in $SUBSETS; do
  echo "--- $s ---"
  tail -c 500 "logs/hf_$s.log" | tr "\r" "\n" | tail -3
done
