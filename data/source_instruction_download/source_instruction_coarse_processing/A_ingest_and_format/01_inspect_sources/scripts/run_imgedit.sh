#!/usr/bin/env bash
# ImgEdit A/01：抽样检查原始 parquet 的字段结构。
#
# 在本阶段目录运行：
#   bash scripts/run_imgedit.sh help   # 查看帮助；不传参数也只显示帮助
#   bash scripts/run_imgedit.sh run    # 检查 ImgEdit，生成字段报告
#   SAMPLE_SIZE=200 bash scripts/run_imgedit.sh run
#
# 处理范围：ImgEdit 原始 parquet（包括 reference）；此步只检查结构，
# 不逐条筛选人物相关性。reference 的排除在 A/02 原 parser 中执行。
# 输入位置：复用 A/02 configs/sources_config.py 中的 ImgEdit 数据目录。
# 输出：outputs/imgedit/fields.json、reports/imgedit.html；重跑会更新报告。
# 配置：SAMPLE_SIZE 默认 100（原检查器采样参数）；PYTHON_BIN 默认 python3。
# 不调用模型、不下载图片；始终前台运行。
set -euo pipefail
MODE="${1:-help}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
MODULE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${MODULE_DIR}"
if (( $# > 1 )); then
    echo "只接受一个阶段参数；其他配置见脚本顶部的环境变量。" >&2
    exit 2
fi
SAMPLE_SIZE="${SAMPLE_SIZE:-100}" # 字段检查采样量；不是逐条语义筛选
case "${MODE}" in
    run)
        "${PYTHON_BIN}" -B -u scripts/run_inspect_all.py --source imgedit \
            --sample_size "${SAMPLE_SIZE}" --output reports/imgedit.html
        ;;
    help|-h|--help)
        echo "用法：bash scripts/run_imgedit.sh run"
        echo "检查 ImgEdit 全部 parquet 的字段结构，输出 outputs/imgedit/fields.json。"
        echo "配置示例：SAMPLE_SIZE=100 bash scripts/run_imgedit.sh run"
        ;;
    *) echo "未知阶段：${MODE}" >&2; exit 2 ;;
esac
