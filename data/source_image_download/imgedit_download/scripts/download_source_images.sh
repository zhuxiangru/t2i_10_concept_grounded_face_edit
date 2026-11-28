#!/usr/bin/env bash
# B/04 源图 + 目标图下载：逐组下载、选择性提取、核对配对记录、清理归档。
# 支持所有 11 个 B/04 子集，包括三个多轮子集。
# 旧 source-only 任务须先在原终端 Ctrl+C 并等待退出；本脚本不会杀死旧进程。
set -euo pipefail
MODE="${1:-status}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
REFRESH_REMOTE="${REFRESH_REMOTE:-0}"
WORKERS="${WORKERS:-4}"
GROUP="${GROUP:-all}"
CLEANUP_ARCHIVES="${CLEANUP_ARCHIVES:-1}" # 默认按组清理；0 保留归档
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MODULE_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
PYTHON_SCRIPT="${MODULE_DIR}/src/download_image_pairs.py"
PLAN_FILE="${MODULE_DIR}/data/image_pair_download_plan.json"
LOG_FILE="${MODULE_DIR}/logs/image_pairs/manager.log"
usage() {
    cat <<'HELP'
用法：bash scripts/download_source_images.sh {prepare|download|status}
  prepare  筛选 B/04 人相关记录，建立源图、目标图、多轮顺序和配对清单。
  download 逐组下载并校验，提取所需图片，核对图片及记录后清理归档。
  status   查看配对任务进度（不传参数时执行此项）。

  WORKERS=1..8       分片下载并发，默认 4。
  GROUP=all          全部归档，或指定归档名。
  CLEANUP_ARCHIVES=1 默认开启清理；0 保留归档。
  REFRESH_REMOTE=1   prepare 时刷新多轮元数据，版本锁定到现有单轮清单。
  PYTHON_BIN=python3 Python 解释器，prepare 需要 pyarrow。

输出：outputs/source_images/、outputs/target_images/、outputs/records/。
多轮保留每轮输入/输出、指令及顺序，包括没有图片的指令轮。
缺图组保留归档并报告；原 source-only 完成记录不能用于授权清理。
修改脚本不会改变正在运行的进程；先在原终端 Ctrl+C 并等待退出再切换。
未完成分片自动续传；默认前台运行，Ctrl+C 停止。
HELP
}
if (( $# > 1 )); then usage >&2; exit 2; fi
case "${MODE}" in
    prepare)
        case "${REFRESH_REMOTE}" in
            0) "${PYTHON_BIN}" -B -u "${PYTHON_SCRIPT}" prepare ;;
            1) "${PYTHON_BIN}" -B -u "${PYTHON_SCRIPT}" prepare --refresh-remote ;;
            *) echo '错误：REFRESH_REMOTE 必须为 0 或 1。' >&2; exit 2 ;;
        esac
        ;;
    download)
        if [[ ! -f "${PLAN_FILE}" ]]; then
            echo '错误：请先运行 prepare，旧源图清单不能用于配对下载。' >&2; exit 1
        fi
        if [[ ! "${WORKERS}" =~ ^[1-8]$ || -z "${GROUP}" ]]; then
            echo '错误：WORKERS 必须为 1～8，GROUP 不可为空。' >&2; exit 2
        fi
        ARGS=(--workers "${WORKERS}")
        case "${CLEANUP_ARCHIVES}" in
            0) ARGS+=(--keep-archives) ;;
            1) ;;
            *) echo '错误：CLEANUP_ARCHIVES 必须为 0 或 1。' >&2; exit 2 ;;
        esac
        if [[ "${GROUP}" != all ]]; then ARGS+=(--group "${GROUP}"); fi
        echo "[download] 配对下载：归档=${GROUP}，并发=${WORKERS}，完成后清理=${CLEANUP_ARCHIVES}"
        mkdir -p "$(dirname -- "${LOG_FILE}")"
        "${PYTHON_BIN}" -B -u "${PYTHON_SCRIPT}" download "${ARGS[@]}" 2>&1 | tee -i -a "${LOG_FILE}"
        ;;
    status)
        if [[ ! -f "${PLAN_FILE}" ]]; then
            echo '尚无配对下载清单，请先运行 prepare。旧任务进度可用 python3 -B src/download_source_images.py status 查看。' >&2
            exit 1
        fi
        "${PYTHON_BIN}" -B "${PYTHON_SCRIPT}" status
        ;;
    help|-h|--help) usage ;;
    *) usage >&2; exit 2 ;;
esac
