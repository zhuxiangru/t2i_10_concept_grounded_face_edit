#!/bin/bash
# 下载 FFHQ 原图（marcosv/ffhq-dataset，70,000 张 1024×1024 PNG）
#
# 就是 `hf download` 加两样东西：
#   1. 环境变量  —— HF_ENDPOINT 走镜像（huggingface.co 直连返回 000）
#                    HF_HUB_DISABLE_XET=1 关掉 Xet
#   2. 重试循环  —— hf-mirror 会限流，7 万个文件必然撞 429
#
# 关于 429：Xet 存储要逐文件请求 /xet-read-token，70,000 个文件把镜像打到
#   "429 Too Many Requests ... /xet-read-token/..."
# 关掉 Xet 走经典 LFS/CDN 路径就不碰那个 endpoint 了。并发也压到 4。
#
# 用法:
#   bash download_ffhq.sh                 # 全量 7 个 Part（≈95GB）
#   bash download_ffhq.sh Part1           # 只下 Part1（10,000 张，≈13.6GB）
#   bash download_ffhq.sh Part2 Part3     # 追加下载
#   MAX_WORKERS=2 bash download_ffhq.sh   # 还撞 429 就再降并发
#
# 断点续传：已下好的文件会跳过，中断了重跑同一条命令即可。

set -uo pipefail

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_XET="${HF_HUB_DISABLE_XET:-1}"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$(dirname "$HERE")/outputs"
REPO="marcosv/ffhq-dataset"
MAX_WORKERS="${MAX_WORKERS:-4}"
MAX_RETRIES="${MAX_RETRIES:-20}"

if [ $# -gt 0 ]; then
    PARTS=("$@")
else
    PARTS=(Part1 Part2 Part3 Part4 Part5 Part6 Part7)
fi

INCLUDE=()
for p in "${PARTS[@]}"; do
    INCLUDE+=(--include "$p/*.png")
done

echo "endpoint : $HF_ENDPOINT"
echo "xet      : disabled=$HF_HUB_DISABLE_XET"
echo "parts    : ${PARTS[*]}"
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

echo "==> 各 Part 张数:"
for p in "${PARTS[@]}"; do
    [ -d "$OUT/$p" ] && printf "  %-8s %6d 张\n" "$p" "$(ls "$OUT/$p" | wc -l)"
done
