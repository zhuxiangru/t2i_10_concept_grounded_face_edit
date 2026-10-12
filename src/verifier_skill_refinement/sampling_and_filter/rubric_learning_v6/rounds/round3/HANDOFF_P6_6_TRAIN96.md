# v5 P6.6 Train96 Handoff — 新窗口跑

**创建**: 2026-07-19
**新窗口目标**: 在 train96 (96 case) 上跑 P6.6 干净版 pipeline, 拿 binary/tier 数字, 对比
v4.10 (70.7%) 和 P6.5 (55.4%). 8-10h 后台.
**决策阈值**: binary ≥ 74% (超 v4.10 净 +3pp) = 真进步.

---

## 上下文速览

### 已确定的 P6.6 干净版 pipeline

```
Phase A: Detector N=3 采样 + union merge (Loop 2 attribute-aware DP3 gap-check)
    ↓
Phase A.5: MPF Classifier (per-ROI, task_context=precision_edit STRICT)
    - 每 ROI 判 M / P / F
    - Sub-ROI 拆分 (dimension: style/identity/pose/content/structure)
    ↓
Phase C: Judge per-ROI (F 跳过, M/P 判)
    ↓
Aggregator: DP-aware Router 三档规则表
    - DP_EXECUTION (DP1): M+no_change→fail
    - DP_PRESERVE (DP4/DP3): P 走 preserve 规则, M 上 skip
    - DP_SANITY (DP5/DP7/DP8/DP10/DP13/DP6/DP2): violation→fail 其他→pass
    - F 一律 skip
```

### wrong18 上验证结果 (采样波动范围)

- **P6.6 clean = 12-14/18 = 66.7~77.8%** (LLM 单次 rerun 可翻 2-3 case)
- **P6.3b baseline (无 MPF) = 15/18 = 83.3%**
- 差距在噪声范围内, wrong18 上 SOP 调优徒劳, 上 train96 拿真信号

### 关键背景 (5 个 memory 条目)

1. `project_p66_current_state` — 当前干净版状态 (2026-07-19)
2. `project_p66_mpf_handoff` — 12 条 Q&A 签字, 架构决定
3. `project_router_dp_aware_fix` — DP-aware Router 实施
4. `project_pico8b68_stubborn` — 顽固失败 case (不管)
5. `project_train96_p6_5_baseline` — P6.5 无 MPF 的 train96 baseline (55.4%)

---

## 执行步骤

### Step 1: 确认 pipeline 状态 (5 min)

```bash
cd /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter
# 确认没有 SOP Patch B 残留
grep -c "编辑对象 vs 物理载体\|文字/招牌/logo 类指令" rubric_learning_v5/sop/roi_detector.md
# 应该 = 0
grep -c "EDIT OBJECT vs PHYSICAL CARRIER\|SPECIAL RULE FOR DP4_preserve" rubric_learning_v5/tools/mpf_classifier.py
# 应该 = 0
```

### Step 2: 检查 blinded_input_v4_10_train96.jsonl 有 task_context 字段

```bash
head -1 rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl | python3 -c "import json,sys; d=json.load(sys.stdin); print('task_context:', d.get('task_context','MISSING'))"
```
应该输出 `task_context: precision_edit`. 若没有, 按 memory `project_p66_mpf_handoff` 里
提到的一次性脚本补上.

### Step 3: 备份 P6.5 baseline (若还没备份)

```bash
if [ -f rubric_learning_v5/rounds/round3/v5_train96.jsonl ]; then
  test -f rubric_learning_v5/rounds/round3/v5_train96.jsonl.p6_5.bak || \
    cp rubric_learning_v5/rounds/round3/v5_train96.jsonl \
       rubric_learning_v5/rounds/round3/v5_train96.jsonl.p6_5.bak
fi
```

### Step 4: 后台跑 train96

```bash
# 清空当前 jsonl 以便干净 rerun
> rubric_learning_v5/rounds/round3/v5_train96.jsonl

nohup python3 -m rubric_learning_v5.scripts.run_train96 > /tmp/train96_p6_6.log 2>&1 &
echo "pid=$!"
```

估计 8-10h. Resume 已支持 (Ctrl-C 中断后可以再跑, 会跳过已完成 UID).

注意: proxy 抖动会导致 ProxyError 但有 max_web_retries=10 兜底. 若发现进度长时间不推进
(>30 min 不动), 可以杀掉 PID 重启 (resume 生效).

### Step 5: 分析结果 (10 min)

```bash
python3 -m rubric_learning_v5.scripts.eval_train96_p6_5
# 或者写新的 eval_train96_p6_6.py, 复用 wrong18 eval 逻辑
```

对比表:

| variant | binary | FP (漏 fail) | FN (过严) | per-op breakdown |
|---|---|---|---|---|
| v4.8.2 | 65.2% | 13 | 12 | — |
| v4.10 | 70.7% | 21 | 4 | — |
| **P6.5 (无 MPF)** | 55.4% | 2 | 39 | age_gender 38%, identity_swap 25%, stylize_* 43-50% |
| **P6.6 (MPF, 本次)** | ? | ? | ? | ? |

关键关注:
- identity_swap: P6.5 = 25%, 目标 ≥ 75%
- age_gender: P6.5 = 38%, 目标 ≥ 75%
- stylize_preserve_id: P6.5 = 50%, 目标 ≥ 75%
- stylize_symbolic: P6.5 = 43%, 目标 ≥ 60%

### Step 6: 写结果文档

`rounds/round3/RESULT_P6_6_TRAIN96.md` 记录:
- 最终 binary/tier 表
- Per-op 拆解 vs P6.5 baseline
- FN/FP 分布 (哪些 case 系统性错)
- Classifier 输出统计 (M/P/F 比例, sub-ROI 生成频率, all-F fallback 触发次数)
- 决策建议 (下一步动 SOP 层 / Judge mini-SOP / 还是 Classifier prompt)

Memory 加一条:
`[v5 P6.6 train96 (2026-07-XX)](project_p66_mpf_result.md) — train96 XX%, per-op ...`

---

## 决策矩阵

| binary 结果 | 动作 |
|---|---|
| ≥ 74% (超 v4.10 净 +3pp) | 收工. 生产上线 P6.6, 归档 pipeline. |
| 71~73% (略超 v4.10) | 上生产, 但继续观察 per-op 未治部分, 视情况加 SOP/mini-SOP 补丁 |
| 60~70% (超 P6.5 但没超 v4.10) | 分析 per-op 哪里没治. 常见方向:<br>- stylize_symbolic DP1 "没变到 LEGO" → 改 dp1 mini-SOP<br>- age_gender 系列 DP4 仍误报 → Classifier 收紧 M 判据<br>- Classifier over-eager 判 F → registry strictness_block 收紧 |
| < 55% (回退) | 严重问题. 检查 Router 规则表 bug + Classifier 输出分布, 可能需要回退到 P6.5 |

---

## 已否决方案 (不要重试)

见 `scripts/deprecated/README.md`:
- Loop 1 reflection rejudge (net negative)
- Loop 1 offline rule rescore (net negative)
- Judge vote-N3 (零收益)
- **SOP Patch B v3** (net -2 on wrong18, 治 1 拖 3)

---

## 起手 prompt (复制到新窗口)

> 读 `sampling_and_filter/rubric_learning_v5/rounds/round3/HANDOFF_P6_6_TRAIN96.md` 和
> memory `project_p66_current_state`. 按 checklist 顺序跑 train96 全量 (P6.6 干净版,
> 无 SOP Patch B). 跑完写 `RESULT_P6_6_TRAIN96.md` + memory 归档. 不要在中途改 SOP
> 或 Classifier prompt.
