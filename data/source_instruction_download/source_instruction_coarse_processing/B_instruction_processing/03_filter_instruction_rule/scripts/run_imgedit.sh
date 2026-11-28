#!/usr/bin/env bash
# ImgEdit B/03：复用原关键词规则，统一处理单轮和多轮。
#
# 在本阶段目录运行：
#   bash scripts/run_imgedit.sh help   # 查看帮助；不传参数也只显示帮助
#   bash scripts/run_imgedit.sh run    # 重建全部 ImgEdit 规则筛选结果
#   PROGRESS_EVERY=10000 bash scripts/run_imgedit.sh run
#   OUT_DIR=/tmp/imgedit_b03 bash scripts/run_imgedit.sh run
#
# 输入：INPUT_ROOT 下 ImgEdit 的 unified_train_dev.jsonl，默认 A/02 outputs。
# 范围：八个单轮和三个多轮子集，共用原有规则；保留多轮 instructions 数组。
# 输出：OUT_DIR/imgedit/imgedit/<子集>/ 下的 hc_keep.jsonl、hc_pending.jsonl、
# hc_bypass.jsonl、hc_drop_samples.jsonl 和 hc_stats.json。
# keep/pending 交给 B/04；bypass 表示未能筛选，不等于人物相关通过。
# 配置：INPUT_ROOT、OUT_DIR（默认本阶段 outputs）、PYTHON_BIN（默认 python3）；
# PROGRESS_EVERY 默认 20000，即每处理 20000 条打印进度。
# 注意：run 重建 ImgEdit 的本阶段输出；恢复 B/04 时不需要重跑本步。
# 不调用模型、不下载图片；始终前台执行。
set -euo pipefail
MODE="${1:-help}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
MODULE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${MODULE_DIR}"
if (( $# > 1 )); then
    echo "只接受一个阶段参数；其他配置见脚本顶部的环境变量。" >&2
    exit 2
fi
INPUT_ROOT="${INPUT_ROOT:-${MODULE_DIR}/../../A_ingest_and_format/02_unified_parser/outputs}"
OUT_DIR="${OUT_DIR:-${MODULE_DIR}/outputs}"
PROGRESS_EVERY="${PROGRESS_EVERY:-20000}" # 每处理多少条记录打印进度
case "${MODE}" in
    run)
        "${PYTHON_BIN}" -B -u scripts/run_rule_filter.py \
            --source imgedit/imgedit/ --input-root "${INPUT_ROOT}" \
            --out-dir "${OUT_DIR}" --progress-every "${PROGRESS_EVERY}"
        ;;
    help|-h|--help)
        echo "用法：bash scripts/run_imgedit.sh run"
        echo "复用原关键词规则，一次处理 A/02 的全部 ImgEdit 子集。"
        echo "重建 ImgEdit 的 keep/pending/bypass/drop 统计；不调用 LLM。"
        echo "配置：INPUT_ROOT、OUT_DIR、PROGRESS_EVERY=20000、PYTHON_BIN。"
        ;;
    *) echo "未知阶段：${MODE}" >&2; exit 2 ;;
esac
