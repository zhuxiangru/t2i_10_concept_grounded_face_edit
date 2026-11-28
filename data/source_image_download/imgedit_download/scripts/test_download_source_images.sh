#!/usr/bin/env bash
# ImgEdit 下载器的离线检查，不启动下载、不调用分类模型。
#
#   bash scripts/test_download_source_images.sh           # 全部检查
#   bash scripts/test_download_source_images.sh unit      # 仅下载器单元测试
#   bash scripts/test_download_source_images.sh parquet   # 仅本地 parquet 检查
#
# unit：跨分片读取、按清单提取、缺图报告、续传及 SHA-256 校验。
#       测试数据写入临时目录；不会修改正在下载的分片或正式源图。
# parquet：读取已有 metadata 的文件头，统计记录数并检查能否打开。
set -euo pipefail

# ==================== 运行配置 ====================
MODE="${1:-all}"                          # all / unit / parquet
PYTHON_BIN="${PYTHON_BIN:-python3}"        # 与下载入口使用同一 Python 环境

# ==================== 路径配置 ====================
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MODULE_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
UNIT_TEST="${MODULE_DIR}/src/test_download_source_images.py"
PARQUET_CHECK="${MODULE_DIR}/src/check_parquet.py"

usage() {
    cat <<'EOF'
用法：bash scripts/test_download_source_images.sh [all|unit|parquet]

  all       依次执行单元测试和本地 parquet 检查（默认）。
  unit      验证下载及提取逻辑，使用临时测试数据，不联网。
  parquet   检查本地 parquet 能否读取并统计总记录数，需要 pyarrow。

任一步失败即返回非零退出码。此入口不验证全部真实源图已下载完成。
EOF
}

if (( $# > 1 )); then
    echo "错误：只接收一个检查范围参数。" >&2
    usage >&2
    exit 2
fi

case "${MODE}" in
    all)
        echo "[1/2] 检查下载器：跨分片读取、源图提取、续传和校验。"
        "${PYTHON_BIN}" -B "${UNIT_TEST}" -v
        "${PYTHON_BIN}" -B "${MODULE_DIR}/src/test_download_image_pairs.py" -v
        echo "[2/2] 检查本地 parquet，统计记录数。"
        "${PYTHON_BIN}" -B "${PARQUET_CHECK}"
        echo "全部离线检查通过。"
        ;;

    unit)
        echo "[unit] 仅运行下载器单元测试。"
        "${PYTHON_BIN}" -B "${UNIT_TEST}" -v
        "${PYTHON_BIN}" -B "${MODULE_DIR}/src/test_download_image_pairs.py" -v
        echo "下载器单元测试通过。"
        ;;

    parquet)
        echo "[parquet] 仅检查本地 metadata 文件。"
        "${PYTHON_BIN}" -B "${PARQUET_CHECK}"
        echo "Parquet 检查通过。"
        ;;

    help|-h|--help)
        usage
        ;;

    *)
        echo "错误：未知检查范围 '${MODE}'，请选择 all、unit 或 parquet。" >&2
        usage >&2
        exit 2
        ;;
esac
