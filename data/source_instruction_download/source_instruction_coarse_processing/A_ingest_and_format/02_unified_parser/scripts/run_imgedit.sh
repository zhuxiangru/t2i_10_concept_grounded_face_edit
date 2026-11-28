#!/usr/bin/env bash
# ImgEdit A/02：统一解析全部适用子集，单轮和多轮共用本入口。
#
# 在本阶段目录运行：
#   bash scripts/run_imgedit.sh help   # 查看帮助；不传参数也只显示帮助
#   bash scripts/run_imgedit.sh run    # 重建全部 ImgEdit 解析结果
#   OUT_DIR=/tmp/imgedit_a02 bash scripts/run_imgedit.sh run  # 输出到其他目录
#
# 输入：configs/sources_config.py 指定的 ImgEdit parquet 目录。
# 范围：八个单轮和三个多轮子集；reference_extract/reference_replace 被排除。
# 多轮：每段对话保留为一条记录，instructions 数组保持原顺序。
# 输出：OUT_DIR/imgedit/imgedit/<子集>/unified_train_dev.jsonl 及 stats.json。
# 配置：OUT_DIR 默认本阶段 outputs；PYTHON_BIN 默认 python3。
# 注意：run 会重建 ImgEdit 输出，不是只补三个多轮子集。
# 恢复 B/04 标注时不需要重跑本步；不调用模型、不下载图片，前台执行。
set -euo pipefail
MODE="${1:-help}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
MODULE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${MODULE_DIR}"
if (( $# > 1 )); then
    echo "只接受一个阶段参数；其他配置见脚本顶部的环境变量。" >&2
    exit 2
fi
# 使用 sources_config.py 中的 ImgEdit parquet 目录，一次解析所有分片。
# 同一次解析保留跨分片 UID 计数；不逐文件调用造成覆盖或 UID 冲突。
# reference 两个子集由原 parser 排除；多轮保留完整 instructions 数组。
OUT_DIR="${OUT_DIR:-${MODULE_DIR}/outputs}"
case "${MODE}" in
    run)
        "${PYTHON_BIN}" -B -u scripts/run_parser.py --source imgedit \
            --emit sequence --strict --out-dir "${OUT_DIR}"
        ;;
    help|-h|--help)
        echo "用法：bash scripts/run_imgedit.sh run"
        echo "统一解析八个单轮及三个多轮子集；重建所选 ImgEdit 输出。"
        echo "配置示例：OUT_DIR=/tmp/imgedit_a02 bash scripts/run_imgedit.sh run"
        ;;
    *) echo "未知阶段：${MODE}" >&2; exit 2 ;;
esac
