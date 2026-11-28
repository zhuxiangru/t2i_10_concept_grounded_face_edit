#!/usr/bin/env bash
# ImgEdit B/05：读取全部 B/04 人相关记录，按子集解析源图及目标图路径。
# 用法（在 B/05 目录）：
#   bash scripts/run_imgedit.sh help
#   bash scripts/run_imgedit.sh run
#   bash scripts/run_imgedit.sh run add
#   WORKERS=16 bash scripts/run_imgedit.sh run
# run：本地文件大小/SHA-256/图片格式检查 → 逐 UID 回写 → 核对原字段与输入哈希。
# Add 选目标图；三个多轮子集选经验证的 real_image_ref（可能是中间图）。
# 中间命中拆为 to_initial/to_final；指令分别取原顺序前后片段。
# 拆分后的原 B/04 字段与完整轮次保存在 multiturn_source 中。
# local_images 和 real_image_ref 相对下载模块 outputs/；多轮 turns 保留原顺序。
# 输入：B/04 outputs/imgedit/imgedit/*/hc_labeled.jsonl，仅 is_human_centric == true。
# 输出：本阶段 outputs/00_resolve_local_path/imgedit/imgedit/<子集>/hc_labeled.jsonl。
# 汇总：同一 imgedit/imgedit 目录下 summary.json、unavailable_images.json。
# WORKERS 默认 16，控制本地图片校验并发；PYTHON_BIN 默认 python3。
# INPUT_ROOT、DOWNLOAD_ROOT、OUTPUT_ROOT 可覆盖默认路径。
# 始终前台运行并显示百分比；不调用模型、不补下载、不复制/删除图片、不修改 B/04。
# run 会重建 B/05 的 ImgEdit 输出；图片校验需要读取已下载图片的完整字节。
set -euo pipefail
MODULE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT_DIR="$(cd -- "${MODULE_DIR}/../../../../.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
WORKERS="${WORKERS:-16}"
INPUT_ROOT="${INPUT_ROOT:-${MODULE_DIR}/../04_filter_instruction_llm/outputs/imgedit/imgedit}"
DOWNLOAD_ROOT="${DOWNLOAD_ROOT:-${PROJECT_DIR}/data/source_image_download/imgedit_download}"
OUTPUT_ROOT="${OUTPUT_ROOT:-${MODULE_DIR}/outputs/00_resolve_local_path/imgedit/imgedit}"
case "${1:-help}" in
    run)
        subset_args=()
        if [[ "${2:-}" =~ ^(add|content_memory|content_understanding|version_backtracking)$ ]]; then
            subset_args=(--subset "$2")
        elif [ -n "${2:-}" ]; then
            echo "未知子集：$2" >&2; exit 2
        fi
        "${PYTHON_BIN}" -B -u "${MODULE_DIR}/src/imgedit/resolve_local_path.py" \
            --input-root "${INPUT_ROOT}" --download-root "${DOWNLOAD_ROOT}" \
            --output-root "${OUTPUT_ROOT}" --workers "${WORKERS}" "${subset_args[@]}"
        ;;
    help|-h|--help)
        echo '用法：bash scripts/run_imgedit.sh run [add|content_memory|content_understanding|version_backtracking]'
        echo 'WORKERS=16 控制校验并发；缺所选自然图的记录不输出。详见文件头注释。'
        ;;
    *) echo "未知操作：$1" >&2; exit 2 ;;
esac
