#!/usr/bin/env bash
# ImgEdit B/04：全部单轮和多轮共用的语义筛选入口。
# 以下参数是操作选项，不是新增处理阶段；通常正式执行只需 run。
#
# 在本阶段目录运行：
#   bash scripts/run_imgedit.sh help        # 帮助；不传参数也只显示帮助
#   bash scripts/run_imgedit.sh plan        # 列出子集、候选条数，不调用模型、不写输出
#   bash scripts/run_imgedit.sh run         # 正式执行或断点续跑，再验证、对账
#   bash scripts/run_imgedit.sh status      # 离线核对 A/02、B/03、B/04 数量及缺失
#   bash scripts/run_imgedit.sh verify      # 离线逐条检查原字段、UID、指令顺序、标签映射
#   bash scripts/run_imgedit.sh checkpoint  # 标注任务停止后，离线回写已成功标签
#   BATCH_SIZE=25 CONCURRENCY=40 bash scripts/run_imgedit.sh run
#
# 输入：B/03 outputs/imgedit/imgedit/<子集>/ 的 hc_pending.jsonl + hc_keep.jsonl。
# 范围：八个单轮和三个多轮子集；reference 和 B/03 bypass/drop 不进入标注。
# run：原代码抽取唯一指令 → 复用缓存/标注缺失部分 → 回写 hc_labeled.jsonl。
# 多轮整段算一条，instructions 数组保持不变，不逐轮独立标注。
# 配置（可编辑下方默认值或用环境变量覆盖）：
#   ENGINE=gpt-6-luna   模型名，来自本阶段现有模型配置。
#   BATCH_SIZE=20      每个 API 请求最多标注 20 条记录/完整对话，可改成 25 或 30。
#   CONCURRENCY=40     同时请求的批次数，不是每批条数；此处不使用 WORKERS 参数。
#   LEGACY_ENGINE     默认兼容旧 Gemini 标注缓存，避免重复付费标注。
#   PYTHON_BIN=python3 可指定环境中的 Python 路径。
# 请求不传 temperature/top_p；run 可能调用付费接口，其他选项不调用模型。
#
# 输出：本阶段 outputs/imgedit/imgedit/<子集>/ 下的 unique_instructions.jsonl、
# llm_labeled.jsonl、hc_labeled.jsonl 和统计文件；共享缓存为 outputs/_cache/labels.db。
# status（别名 audit）写 outputs/imgedit/ab_coverage.json；
# verify 写 outputs/imgedit/verification.json；run 结束也会生成这两份报告。
# checkpoint 重新回写 hc_labeled.jsonl 和统计，并更新 ab_coverage.json：
# 缺标注的记录保留 llm_label_missing=true，不会伪造通过/不通过标签。
# 缺项或校验失败返回非零退出码；status 的数量核对不能代替 verify 的逐条校验。
#
# 始终前台执行；不要与其他标注任务同时运行 run/checkpoint。
# 恢复 B/04 无需重跑 A/02、B/03；当前这批已完成，不必为了整理代码重新 run。
set -euo pipefail
MODE="${1:-help}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
MODULE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${MODULE_DIR}"
if (( $# > 1 )); then
    echo "只接受一个阶段参数；其他配置见脚本顶部的环境变量。" >&2
    exit 2
fi
# 一个批次是 20 条完整记录/对话；CONCURRENCY 是同时请求的批次数。
# WORKERS 不用于 B/04；此处使用原 CLI 的 --concurrency。
ENGINE="${ENGINE:-gpt-6-luna}"
BATCH_SIZE="${BATCH_SIZE:-20}"             # 可设 20～30；多轮对话不会拆成独立轮次
CONCURRENCY="${CONCURRENCY:-40}"
LEGACY_ENGINE="${LEGACY_ENGINE:-gemini-3.5-flash-lite + gemini-3.6-flash}"
# 不传 temperature/top_p，沿用已修正的实际调用和接口默认值。
case "${MODE}" in
    plan)
        "${PYTHON_BIN}" -B -u scripts/run_all_leaves.py --source imgedit/imgedit/ --dry-run
        ;;
    run)
        echo "[B/04] 全部 ImgEdit 子集：engine=${ENGINE} batch=${BATCH_SIZE} concurrency=${CONCURRENCY}"
        "${PYTHON_BIN}" -B -u scripts/run_all_leaves.py --source imgedit/imgedit/ \
            --engine "${ENGINE}" --batch-size "${BATCH_SIZE}" --concurrency "${CONCURRENCY}" \
            --cache-accept-engine "${LEGACY_ENGINE}"
        "${PYTHON_BIN}" -B -u src/imgedit_workflow.py verify
        "${PYTHON_BIN}" -B -u src/imgedit_workflow.py audit
        ;;
    status|audit)
        "${PYTHON_BIN}" -B -u src/imgedit_workflow.py audit
        ;;
    verify)
        "${PYTHON_BIN}" -B -u src/imgedit_workflow.py verify
        ;;
    checkpoint)
        # 停止标注任务后使用：只回写已有标签，缺标注明确保留 missing 标记。
        "${PYTHON_BIN}" -B -u src/imgedit_workflow.py checkpoint
        ;;
    help|-h|--help)
        cat <<'EOF'
用法：bash scripts/run_imgedit.sh {plan|run|status|verify|checkpoint}
  plan        查看全部子集和候选条数；不标注、不写输出。
  run         原流程抽取→缓存/批量标注→回写→验证→A/B 对账，前台续跑。
  status      离线核对 A/02、B/03、B/04 统计，写 ab_coverage.json；有缺项非零退出。
  verify      逐条验证原始字段、指令顺序、UID、标签映射，写 verification.json。
  checkpoint  标注停止后离线回写已有标签，不调用 API，不伪造缺失标签。
所有模式统一覆盖八个单轮和三个多轮子集；reference 仍按原 parser 排除。
配置示例：BATCH_SIZE=25 CONCURRENCY=40 bash scripts/run_imgedit.sh run
ENGINE 默认 gpt-6-luna；LEGACY_ENGINE 用于复用旧单轮缓存；PYTHON_BIN 可指定解释器。
不必重跑 A/02、B/03 来恢复 B/04。不要与其他标注进程同时运行 run/checkpoint。
EOF
        ;;
    *) echo "未知阶段：${MODE}" >&2; exit 2 ;;
esac
