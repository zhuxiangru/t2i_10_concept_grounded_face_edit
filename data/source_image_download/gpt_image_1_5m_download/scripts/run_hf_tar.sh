#!/usr/bin/env bash
# encoding=utf-8
#
# 从 HuggingFace 的 tar.gz 分卷里抽取源图（UCSC-VLAA/GPT-Image-Edit-1.5M）。
# 分卷落在 --tmp_dir，解压后即删，不会把完整 tar 写盘。
#
# Modes:
#   omniedit    175 分卷（~3.5 TB 流量）—— 三个子集合并成一趟，别分开跑
#   ultraedit     4 分卷（~80 GB 流量）
#
# 不含 hqedit —— HQ-Edit 是全合成数据集，input 侧也是 DALL-E 3 生成的，
# 没有自然摄影图，本项目不用。
#
# 落盘：outputs/source_images/<数据集>/<原始id>.jpg
# 目录按上游数据集分而非按子集 —— 同一张原图常被多个子集引用，一份即可。

set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")/../.."

MODE="${1:-ultraedit}"
shift || true

if [[ -x /environment/miniconda3/bin/python ]]; then
    PY=/environment/miniconda3/bin/python
else
    PY=python3
fi

NEEDIDS_DIR="${NEEDIDS_DIR:-data/need_ids}"
OUT_BASE="outputs/source_images"
TGT_BASE="outputs/target_images"
# 分卷临时目录默认放本地盘：工作盘是 NFS（实测写 58 MB/s），放 NFS 上
# 下载和解压会互抢带宽，实测拖到 55 分钟/卷。本地盘 1.1 GB/s。
TMP_DIR="${TMP_DIR:-/tmp/gie_parts_$MODE}"

case "$MODE" in
  omniedit)
    SUBSET=omniedit
    TSV="$NEEDIDS_DIR/omniedit.tsv"
    OUT="$OUT_BASE/omniedit"
    TGT="$TGT_BASE/omniedit"
    ;;
  ultraedit)
    SUBSET=ultraedit
    TSV="$NEEDIDS_DIR/ultraedit.tsv"
    OUT="$OUT_BASE/ultraedit"
    TGT="$TGT_BASE/ultraedit"
    ;;
  *)
    echo "usage: $0 {omniedit|ultraedit} [extra_args...]"
    echo
    echo "TSV 由 scripts/make_need_tsv.py 生成："
    echo "    python3 scripts/make_need_tsv.py --out_dir data/need_ids"
    exit 1
    ;;
esac

if [[ ! -f "$TSV" ]]; then
    echo "missing TSV: $TSV"
    echo "先跑: python3 scripts/make_need_tsv.py --out_dir $NEEDIDS_DIR"
    exit 1
fi

mkdir -p "$OUT" "$TGT" "$TMP_DIR" logs

echo "[run] subset:     $SUBSET"
echo "[run] tsv:        $TSV (lines: $(wc -l < "$TSV"))"
echo "[run] output_dir: $OUT (已有 $(find "$OUT" -name '*.jpg' 2>/dev/null | wc -l) 张)"
echo "[run] target_dir: $TGT (已有 $(find "$TGT" -name '*.jpg' 2>/dev/null | wc -l) 张)"
echo "[run] tmp_dir:    $TMP_DIR"
echo

"$PY" -m src.download_hf_tar_window \
    --subset "$SUBSET" \
    --tsv "$TSV" \
    --output_dir "$OUT" \
    --target_dir "$TGT" \
    --tmp_dir "$TMP_DIR" \
    "$@"
