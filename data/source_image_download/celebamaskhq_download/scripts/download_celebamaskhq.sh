#!/bin/bash
# 下载 CelebAMask-HQ（v-xchen-v/celebamask_hq，6 个 parquet 分片，共 30,000 条）
#
# 就是 `hf download` 加环境变量 + 429 重试循环，然后调 extract_parquet.py 解包
# （parquet 里图片是内嵌的，06_target_image_generation 需要磁盘上的图片文件）。
#
# 为什么不用 liusq/CelebAMask-HQ：那是单个 2.94GB zip，没法只下一部分。
# 这个 repo 分 6 片，单片 ≈476MB / 5,000 张。两者内容一致。
#
# 用法:
#   bash download_celebamaskhq.sh              # 全量 6 片（≈2.9GB parquet + ≈4.9GB 解包）
#   bash download_celebamaskhq.sh 0            # 只下分片 0（5,000 张，≈476MB）
#   bash download_celebamaskhq.sh 1 2          # 追加下载
#   NO_EXTRACT=1 bash download_celebamaskhq.sh 0   # 只下不解包
#
# 断点续传：已下好的 parquet 跳过，已解包的图片跳过。

set -uo pipefail

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_XET="${HF_HUB_DISABLE_XET:-1}"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$(dirname "$HERE")/outputs"
REPO="v-xchen-v/celebamask_hq"
MAX_WORKERS="${MAX_WORKERS:-4}"
MAX_RETRIES="${MAX_RETRIES:-20}"

if [ $# -gt 0 ]; then
    SHARDS=("$@")
else
    SHARDS=(0 1 2 3 4 5)
fi

INCLUDE=()
for s in "${SHARDS[@]}"; do
    INCLUDE+=(--include "$(printf 'data/train-%05d-of-00006.parquet' "$s")")
done
INCLUDE+=(--include "id2label.json")

echo "endpoint : $HF_ENDPOINT"
echo "shards   : ${SHARDS[*]}"
echo "workers  : $MAX_WORKERS"
echo "out      : $OUT"

for attempt in $(seq 1 "$MAX_RETRIES"); do
    if hf download "$REPO" --repo-type dataset \
        "${INCLUDE[@]}" --local-dir "$OUT" --max-workers "$MAX_WORKERS"; then
        echo "==> 下载完成"
        break
    fi
    if [ "$attempt" -eq "$MAX_RETRIES" ]; then
        echo "!! 重试 $MAX_RETRIES 次仍失败"
        exit 1
    fi
    WAIT=$(( 10 * 2 ** (attempt > 5 ? 5 : attempt - 1) ))
    echo "[$attempt/$MAX_RETRIES] 失败（多半是 429 限流），${WAIT}s 后重试，已下好的会跳过..."
    sleep "$WAIT"
done

if [ -n "${NO_EXTRACT:-}" ]; then
    echo "==> 按要求跳过解包，parquet 在 $OUT/data/"
    exit 0
fi

echo "==> 解包成图片文件"
python3 "$HERE/extract_parquet.py" --out-dir "$OUT" --shards "${SHARDS[@]}"
