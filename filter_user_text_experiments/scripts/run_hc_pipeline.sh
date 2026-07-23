#!/bin/bash
# ============================================================================
# run_hc_pipeline.sh — 完整 pipeline，按 FILTERING_PLAN.md 执行
#
# v3 (2026-05-27)：mini 单阶段，prompt v3 一次输出全 schema（含 operation_type）。
# 已删除 v2 的 promote / full / full_direct stage（不再需要）。
#
# 用法（必须在项目根目录运行）：
#
#   1) 一键全跑（默认 200 条 smoke）：
#      bash scripts/run_hc_pipeline.sh
#
#   2) 分步运行：
#      bash scripts/run_hc_pipeline.sh rule        # ① 规则筛（全量, ~3 min）
#      bash scripts/run_hc_pipeline.sh calibrate   # ②a 校准 mini 准确率（100 样本）
#      bash scripts/run_hc_pipeline.sh llm_mini    # ②b mini 单阶段全 schema
#      bash scripts/run_hc_pipeline.sh sample      # ③ 类目均衡采样
#      bash scripts/run_hc_pipeline.sh download    # ④ 下载源图
#      bash scripts/run_hc_pipeline.sh generate    # ⑤ GPT-Image 生图
#
#   3) llm_mini 范围采样（分段试跑 / 多机分片 / 断点续传）：
#      # 跑指定行号区间
#      bash scripts/run_hc_pipeline.sh llm_mini --mini_start 0 --mini_end 10000
#      # 接着跑下一段
#      bash scripts/run_hc_pipeline.sh llm_mini --mini_start 10000 --mini_end 20000
#      # 全量（end=0 表示到 EOF）
#      bash scripts/run_hc_pipeline.sh llm_mini --mini_start 0 --mini_end 0
#
#      断点续传：同一个 output 重跑会自动跳过已完成的 UID。
#
#   4) 修改 N: bash scripts/run_hc_pipeline.sh sample --n 500
#
# 输出文件：
#   data/output/01_rule_filter/hc_keep.jsonl              — ① 规则保留（已知 human-centric, ~26k）
#   data/output/01_rule_filter/hc_pending.jsonl           — ① 规则待筛（~36 万）
#   data/output/01_rule_filter/hc_drop_summary.tsv        — ① 丢弃聚合
#   data/output/02_calibrate/calibrate_mini_results.jsonl — ②a 校准结果
#   data/output/03_llm_filter/hc_mini_labeled.jsonl      — ②b mini 全 schema 标注
#   data/smoke_${N}.jsonl           — ③ 采样
#   data/images/                    — ④ 下载的源图
#   data/images_gen/                — ⑤ 生成的目标图
#   logs/hc_*.log                   — 各阶段日志
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

mkdir -p logs data

STAGE="${1:-all}"
shift || true

# default knobs (可被命令行覆盖)
N=200
MINI_START=0            # ②b mini 起始行号（0-based, inclusive）
MINI_END=0              # ②b mini 结束行号（exclusive, 0=EOF）
#MINI_ENGINE="gpt-5.4-mini"
MINI_ENGINE="gpt-5.4-mini-2026-03-17"
MINI_CONC=8             # mini 速度快，可以高并发
#MINI_CONC=3
CALIB_NPOS=50
CALIB_NNEG=50
GEN_CONC=4
GEN_MODEL="gpt-image-1"
GEN_QUALITY="medium"
GEN_SIZE="1024x1024"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --n)              N="$2";              shift 2 ;;
    --mini_start)     MINI_START="$2";     shift 2 ;;
    --mini_end)       MINI_END="$2";       shift 2 ;;
    --mini_engine)    MINI_ENGINE="$2";    shift 2 ;;
    --mini_conc)      MINI_CONC="$2";      shift 2 ;;
    --calib_npos)     CALIB_NPOS="$2";     shift 2 ;;
    --calib_nneg)     CALIB_NNEG="$2";     shift 2 ;;
    --gen_conc)       GEN_CONC="$2";       shift 2 ;;
    --gen_model)      GEN_MODEL="$2";      shift 2 ;;
    --gen_quality)    GEN_QUALITY="$2";    shift 2 ;;
    --gen_size)       GEN_SIZE="$2";       shift 2 ;;
    *) echo "[WARN] unknown option: $1"; shift ;;
  esac
done

ts() { date +%Y%m%d_%H%M%S; }

run_rule() {
  echo "─── ① rule filter ───"
  python3 -m src.core.hc_rule_filter \
      2>&1 | tee "logs/hc_rule_$(ts).log"
}

run_calibrate() {
  echo "─── ②a calibrate mini ($CALIB_NPOS pos + $CALIB_NNEG neg) ───"
  python3 -m src.core.calibrate_mini \
      --keep    data/output/01_rule_filter/hc_keep.jsonl \
      --unified data/input/unified_instructions.jsonl \
      --n_pos "$CALIB_NPOS" --n_neg "$CALIB_NNEG" \
      --engine "$MINI_ENGINE" \
      --concurrency "$MINI_CONC" \
      --out data/output/02_calibrate/calibrate_mini_results.jsonl \
      2>&1 | tee "logs/hc_calibrate_$(ts).log"
}

run_llm_mini() {
  echo "─── ②b LLM mini single-stage (engine=$MINI_ENGINE start=$MINI_START end=$MINI_END conc=$MINI_CONC) ───"
  python3 -m src.core.hc_filter \
      --input  data/output/01_rule_filter/hc_pending.jsonl \
      --output data/output/03_llm_filter/hc_mini_labeled.jsonl \
      --engine "$MINI_ENGINE" \
      --concurrency "$MINI_CONC" \
      --start "$MINI_START" \
      --end   "$MINI_END" \
      2>&1 | tee "logs/hc_llm_mini_$(ts).log"
}

run_sample() {
  echo "─── ③ stratified sample N=$N ───"
  python3 -m src.sample.sample_for_smoke \
      --keep    data/output/01_rule_filter/hc_keep.jsonl \
      --labeled data/output/03_llm_filter/hc_mini_labeled.jsonl \
      --unified data/input/unified_instructions.jsonl \
      --n "$N" \
      --out data/smoke_${N}.jsonl \
      2>&1 | tee "logs/hc_sample_$(ts).log"
}

run_download() {
  echo "─── ④ download source images ───"
  python3 -m src.io.download_src_images \
      --input  data/smoke_${N}.jsonl \
      --out_dir data/images \
      --concurrency 8 \
      --want_tgt 0 \
      2>&1 | tee "logs/hc_download_$(ts).log"
}

run_generate() {
  echo "─── ⑤ GPT-Image generation (model=$GEN_MODEL conc=$GEN_CONC) ───"
  python3 -m src.core.generate_targets \
      --sample       data/smoke_${N}.jsonl \
      --src_manifest data/images/manifest.tsv \
      --out_dir      data/images_gen \
      --model        "$GEN_MODEL" \
      --size         "$GEN_SIZE" \
      --quality      "$GEN_QUALITY" \
      --concurrency  "$GEN_CONC" \
      2>&1 | tee "logs/hc_generate_$(ts).log"
}

case "$STAGE" in
  rule)       run_rule ;;
  calibrate)  run_calibrate ;;
  llm_mini)   run_llm_mini ;;
  sample)     run_sample ;;
  download)   run_download ;;
  generate)   run_generate ;;
  all)
    run_rule
    run_calibrate
    run_llm_mini
    run_sample
    run_download
    run_generate
    ;;
  *)
    echo "Usage: $0 [rule|calibrate|llm_mini|sample|download|generate|all] [opts]"
    exit 1
    ;;
esac

echo
echo "[DONE] stage: $STAGE"
echo "review web: open review/review_images.html in browser"
