# ImgEdit 请从本阶段目录使用 bash scripts/run_imgedit.sh；以下为旧操作备忘。
# Phase 03 操作备忘 —— 逐段拷进终端跑，不是一键脚本。
# 目录：03_filter_instruction_rule/scripts/

cd /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/03_filter_instruction_rule/scripts

# ── 全量（21 个叶子，约 10 分钟）───────────────────────────────────
# 输入自动 glob 02 的 **/unified_train_dev.jsonl，不必手工列数据集。
# glob 空了会非零退出，不会跑出一堆空文件还报成功。
nohup python3 run_rule_filter.py > ../outputs/filter_run.log 2>&1 &
tail -f ../outputs/filter_run.log

# ── 对账（拆成一个数据集一个目录后，全局总数才有人看）──────────────
# 预期：21 个叶子，合计 4,291,950，[OK] 对账通过
python3 rollup_stats.py

# ── 单个数据集重跑（"w" 模式只截自己那几个文件，不动别人的）─────────
# python3 run_rule_filter.py --source pico-banana-400k
# python3 run_rule_filter.py --source imgedit/imgedit/hybrid

# ── 冒烟 ──────────────────────────────────────────────────────────
# python3 run_rule_filter.py --source imgedit/imgedit/style_transfer \
#     --limit 500 --out-dir /tmp/smoke

# ── 看产出 ────────────────────────────────────────────────────────
# find ../outputs -name 'hc_stats.json' -not -path '*/.*' | wc -l    # 应为 21
# cat ../outputs/pico-banana-400k/pico/sft/hc_stats.json
