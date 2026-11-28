# ImgEdit 请从本阶段目录使用 bash scripts/run_imgedit.sh；以下为旧操作备忘。
# Phase 04 操作备忘 —— 逐段拷进终端跑，不是一键脚本。
# 目录：04_filter_instruction_llm/scripts/
#
# 2026-08-21 起 04 按数据集分目录，三步（抽唯一指令 / 查缓存标注 / 摊回全量）
# 统一由 run_all_leaves.py 驱动，不再手工逐步敲、也不再合并成 hc_all.jsonl。
#
# 所有命令都能直接重跑，已完成的自动跳过，中断了原地续跑。
#
# 引擎一律用 gemini-3.5-flash-lite（脚本默认值也是它）。别手滑跑 3.6-flash，
# 贵得多。3.6 只在少数条目反复过不去时临时补漏。
#
# 数据现状（2026-08-21 重跑，全部从产出统计）：
#   21 个叶子，hc_labeled 合计 1,180,288 条，缺标注 0，hc=true 824,102
#   各叶 unique_instructions 合计 942,537，全局去重后 895,299
#   缓存 outputs/_cache/labels.db：895,299 条，engine=gemini-3.5-flash-lite + gemini-3.6-flash
#
# 「人物相关」只包括 hc=true 的那 824,102 条。03 的 hc_bypass.jsonl（853,781 条）
# 是**判不了**而非人物 —— 中文指令（关键词表是英文的）+ 无输入图。


# =================================================================
# ── 0. 先看会跑哪些叶子、各多少条，不实际调用 ─────────────────────
# 预期：21 个叶子，合计 1,180,288 条

python3 run_all_leaves.py --dry-run


# =================================================================
# ── 1. 验证轮：拿一个小叶子先跑 ───────────────────────────────────
# 换 engine 或改了 prompt/taxonomy 之后必跑这步再上全量。

python3 run_all_leaves.py --source imgedit/imgedit/style_transfer \
    --engine gemini-3.5-flash-lite --limit 200


# =================================================================
# ── 2. 全量 ───────────────────────────────────────────────────────
# 存量那 895,299 条的 engine 是两个模型名拼起来的（首轮 3.5-flash-lite +
# 3.6-flash 重标补漏，逐条分不出来）。要复用必须原样写出来，不写就不命中，
# 会重新花钱标一遍。

LEGACY='gemini-3.5-flash-lite + gemini-3.6-flash'

nohup python3 run_all_leaves.py \
    --engine gemini-3.5-flash-lite \
    --concurrency 16 \
    --cache-accept-engine "$LEGACY" \
    > ../outputs/run_all_leaves.log 2>&1 &

tail -f ../outputs/run_all_leaves.log

# 叶子是串行跑的，别改成并行 —— 并行会让两个叶子同时把同一句指令送出去，
# 跨数据集省下的 47,238 次调用又花回去了。


# =================================================================
# ── 3. 对账 ───────────────────────────────────────────────────────
# 预期：21 个叶子，1,180,288 条，缺标注 0，[OK] 对账通过

python3 rollup_stats.py


# =================================================================
# ── 4. 按数据源看 taxonomy 分布 ───────────────────────────────────

python3 stats_by_source_group.py --output ../outputs/stats_by_source.tsv


# =================================================================
# ── 单个数据集重跑（只动自己那几个文件，不碰别人的）───────────────

# python3 run_all_leaves.py --source pico-banana-400k \
#     --engine gemini-3.5-flash-lite --cache-accept-engine "gemini-3.5-flash-lite + gemini-3.6-flash"


# =================================================================
# ── 缓存查看 ─────────────────────────────────────────────────────

# sqlite3 ../outputs/_cache/labels.db \
#   "SELECT prompt_version, engine, COUNT(*) FROM labels GROUP BY 1,2;"

# 存量导入（一次性，已跑过；换 prompt 后不要重跑，指纹变了旧标注本就该失效）
# python3 import_legacy_cache.py --dry-run
