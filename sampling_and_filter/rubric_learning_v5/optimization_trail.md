# v5 Pipeline Optimization Trail (P6.1 – P6.13)

本文档从对话历史 (Claude Code jsonl, 2026-07-15 ~ 2026-07-23) 复盘 v5 pipeline 每一轮迭代的
触发问题、假设、修改、评估结果、结论。配套代码快照见 `snapshots/p6_*/`。

## 评测集说明

| 集合 | N | 用途 |
|---|---|---|
| **smoke5b** | 5 | 快速烟囱测试 (回归 sanity) |
| **wrong18** | 18 | v4.10 判错的 18 个 UID (curated 小样本, 围绕 P6.3b 失败点选) |
| **train96** | 92 | 主训练验证集 (剔除 4 个 gt=delete), 真信号 |
| **test264** | 264 | held-out 大规模验证集 (按 op 分层) |

**关键 baseline**: v4.10 在 train96 = **70.7%**。v5 的目标是在 train96 上超过它。

**核心方法论 (贯穿全程)**: *test-driven / regression-gated rubric distillation* —
一条经验要不要进 SOP，只看大规模验证后性能是否下降 (net win 才留、净负就回退)，
且采用**多目标 / axis-guarded 回退**: 即使聚合准确率持平，只要在意的 per-dimension
指标 (如 must-preserve 的 FP 率) 下降也回退。每次改动**尽量只改 1–2 处**，以保证回退信号可归因。

---

## Round P6.1 — Initial v5 build (2026-07-15)

**触发问题**: v5 pipeline 从零搭建。把 v4 的单体 rubric 拆成 Detector SOP (`roi_detector.md`) +
8 个 per-DP mini-SOP (dp1/dp3/dp4/dp5/dp6/dp7/dp8/dp9) + tools (cv2_crop, mllm_roi_detect,
mllm_crop_judge) + orchestrator (judge_uid, aggregator)。

**具体修改**: 全部文件首次创建。Detector/Judge 走 JSON-only 输出模式 (pre-CoT)。

**评估结果**: 建立初始可跑 pipeline。

**结论**: 采纳作为起点。

---

## Round P6.2 — 强制 Chain-of-Thought (C1+C2) (2026-07-15)

**触发问题**: JSON-only 模式下 Detector/Judge 推理浅，ROI 覆盖不全。

**假设 / 修改方案**: 强制两步 CoT 输出 —— 先自然语言推理再 ```json```。

**具体修改**:
- `roi_detector.md`: 加 "STRICT 2 步 Chain-of-Thought" 输出格式 (step1_analysis → step2 ROI)。
- `mllm_roi_detect.py`: 去掉 `json_object` mode，允许 MLLM 先输出 CoT prose。
- `mllm_crop_judge.py`: 挂载 DP mini-SOP。

**评估结果**: smoke5b **5/5 = 100%**；wrong18 **13/18 fixed (72%)，0 new-break**。

**结论**: 采纳。ROI 平均覆盖从 5.4 → 6.4。

---

## Round P6.3 / P6.3b — Aggregator + DP4/DP6 校准 (2026-07-16)

**触发问题**: aggregator 只有 pass/severe 两档，中间地带判决粗糙。gie_e933 tone 漏检。

**假设 / 修改方案**:
- P6.3: aggregator `derive_verdict` 加中间 "moderate" 档 + certain-violation flag。
- P6.3b: 在 P6.3 上叠加 DP4 tone/lighting salience 分层 + DP6 certainty 校准。

**评估结果**:
- P6.3 (aggregator only): wrong18 严格解释下 **16/18 = 89% strict**，smoke5b 保持 5/5。
- P6.3b (+DP4 tone + DP6 certainty): strong-improvement 全面提升。

**关键 tradeoff (Path B 教训)**: 曾试过把 "strong_pass" 逻辑塞进 aggregator，破坏了 smoke5b
(逐 case 回退)，回滚 SOP，从 `.p6_2.bak` 恢复。**教训: aggregator 改动要 smoke5b 先过。**

**结论**: 采纳 P6.3b。稳定状态 = SOP P6.2 (4 CoT) + Aggregator P6.3 中间档 + DP4/DP6 校准。

---

## Round P6.4 / P6.4b — Loop 2 跨实例 scope gap-check (2026-07-16 ~ 07-17)

**触发问题**: 多实例编辑 (multi-person) 时 Detector 漏列部分实例的 DP3_scope ROI。

**假设 / 修改方案**: mllm_roi_detect 加跨实例 scope gap-check (Loop 2)。P6.4b 改为 attribute-aware。

**关键分析**: 旧 Loop 2 触发条件是"Detector 完全没列 DP3_scope ROI 才追加"，但实际上 Detector
几乎每个 case 都会主动列 DP3_scope ROI (内容不一定对)，所以触发不了。改成 attribute-aware。

**评估结果**: wrong18 binary 15/18 = 83.3% (Loop 2 未实质起作用)。成本 +50% 单 case。

**结论**: 采纳代码但 Loop 2 效果有限。**决定先跑 train96 看真信号** (用户: "wrong18 只 18 case，
噪声/信号比很难拆开；train96 96 才是真信号")。

---

## Round P6.5 — BASELINE: train96 首次正式评测 (2026-07-17 ~ 07-18)

**触发问题**: 需要在 train96 上建立 v5 的真实 baseline，对齐 v4.10 的 70.7%。

**标注 / review**: 发现 4 个 case GT 是 delete (标注被撤)，不计分 → N=92。

**评估结果**: train96 **51/92 = 55.4%** binary (远低于 wrong18 的 83.3%，也远低于 v4.10 70.7%)。
- **DP4_preserve 是主犯**: 28/39 false-fail。abstract-transform ops 系统性过严。
- 关键教训: **wrong18 (83%) 是 curated 小样本过拟合** —— 18 个 case 围绕 P6.3b 失败点选，
  Judge 在那个分布下 by construction 显得好用。

**结论**: 采纳为 baseline (`project_train96_p6_5_baseline.md`)。诊断: 不是"DP4 调紧就行"，
而是 **DP4 打分和 GT 相关性极弱**。下一步引入 MPF 架构。

**Loop 1/Loop 3 的否决**: Loop 3 (verb 表 gap-check) 在 wrong18 上 8 个 gap 只 1 个真 (87% 假警报)，
不实装。Loop 1 (rejudge_reflection) 保留但优先级低。

---

## Round P6.6 / P6.6b — MPF Classifier + Router (2026-07-18 ~ 07-19)

**触发问题**: DP4 过严来自"分不清哪些 ROI 是必须保持 (M) / 必须编辑的对象 (P) / 自由区 (F)"。

**假设 / 修改方案**: 引入 M/P/F 三分 Classifier (`mpf_classifier.py`) + judge_uid orchestrator 重写
(Phase A → Classifier → Router → D)。DP-aware Router 三档规则。

**具体修改**:
- 新建 `mpf_classifier.py` (M/P/F 分类 + sub-ROI 拆分)。
- `judge_uid.py`: +247/-72 大重写，orchestrator 架构。
- Loop 1 `rejudge_reflection` 废弃 (2026-07-18)。

**评估结果**:
- DP-aware Router 把 wrong18 从 13/18 → **14/18 = 77.8%** (3 flip 全对)。
- **但 train96 净负: 50.0%** vs P6.5 55.4% vs v4.10 70.7%。**sub-ROI 扩张 73/96 是主犯** (FN 大爆)。

**P6.6b 验假说**: 关闭 sub-ROI 扩张。结果 wrong18 = 11–13/18 (在 12–14/18 **LLM 采样噪声区间**内)，
train96 with-sub-ROI = 50%。SOP patches 07-19: 属性保持原则 (roi_detector), relocate≠replace
classifier fix, judge_uid Phase C.5 op-conditional subject override。text/sign 强制拆 3 ROI 实验
(SOP Patch B) wrong18 从 14 掉到 12/18 (**net -2**)，**已撤回**。

**结论**: **P6.6 MPF 层净负，回退**。教训: (1) wrong18 12–14/18 是噪声区间，分不清 SOP 改动好坏；
(2) train96 里 text/sign 只 8 个 (8.3%)，即便全治好 +8pp，但 SOP 让 pipeline 变严会让 GT=pass
的 case 翻 fail，FN 大爆。**这是 regression-gate 的第一个"净负就回退"活证据。**

---

## Round P6.7 — Judge crop_context + bbox_1000 (2026-07-20)

**触发问题**: Judge 只看局部 crop，无法判断整图 zoom / 主体尺寸，DP6 误判。

**假设 / 修改方案**: 给 Judge crop 注入上下文 —— bbox_1000 坐标 + 源图尺寸。

**具体修改**:
- `mllm_crop_judge.py`: 加 `bbox_1000` + `crop_context` 参数 (+42 行)。
- `judge_uid.py`: 加载源图 wh 一次，传维度提示 (dimension hints = PRIORITY guidance, not exclusive)。
- `dp4_preserve_mini.md`: 加物理副作用豁免章节 (+41 行)。
- `dp6_spatial_mini.md`: 加 `unverifiable` (纯背景 / 只看局部 crop 无法确定整图 zoom)。

**评估结果**: train96 66.3% (含 GT 修正后基线)；wrong18 61.1% → 72.2% (+2, 从 P6.4b 恢复一部分)。
FN 27→18，FP 4→13 (结构变了，binary 相同)。

**结论**: 采纳。GT 今日修正共 +8 TP。

---

## Round P6.8 — Judge CoT 自我合理化实验 (FAILED) (2026-07-20)

**触发问题**: 想让 Judge 通过更强 CoT 自己想清楚 target_side_effect 边界。

**假设 / 修改方案**: DP4/DP6 mini-SOP 加 "P6.8 强制 CoT" reformat + judge_uid override。

**评估结果**: **失败**。wrong18 **55.6%**。Judge 的 CoT **自我合理化** target-adjacent changes
当成 `target_side_effect`，越想越错。

**结论**: **废弃**。教训: CoT 不是万能，给模型更多推理空间反而放大它的系统性偏差。
先回退到 P6.7 (wrong18 13/18)，再考虑收紧 `target_side_effect` 定义 (要"物理上必然遮挡"才算，
"周边被重绘"不算)。

---

## Round P6.9 / P6.9-loose — change_type_classifier + Fix A/B (2026-07-21)

**触发问题**: 不同 op 类别 (deep-transform vs local-edit) 该用不同严格度，但判决规则一刀切。

**假设 / 修改方案**:
- 新建 `change_type_classifier.py`。
- judge_uid Phase C.5 op-conditional overrides。
- P6.9-loose: Fix A (identity_swap / age_gender, 严格) vs Fix B (local-edit, relaxed) 分档规则。

**评估结果**:
- P6.9 (offline rescore): train96 **59/92 = 64.1% (Δ = −2)**。
- P6.9-loose: train96 **63/92 = 67.4~68.5%** (FN=12, FP=14)，vs P6.7 baseline **+2 cases**。

**结论**: 采纳 P6.9-loose。task a 落地。

---

## Round P6.10 — Subtask 分解在 Detector SOP (FAILED) (2026-07-21)

**触发问题**: 复合指令 (多 subtask) 时 DP1_execution ROI 数量和 subtask 对不上。

**假设 / 修改方案**: Detector SOP 加 subtask 分解 —— 每个 subtask 强制生成 exactly 1 个
DP1_execution ROI (roi_detector.md +103 行示例)。

**评估结果**: **失败**。改 Detector SOP 引发 **~80/96 case Detector 输出漂移** ——
Detector 是整条 pipeline 的上游，SOP 一动，全下游 ROI 全变，无法归因。

**结论**: **回退** (roi_detector 从峰值 13300 bytes 一路砍回 8830)。
**核心教训: 改 Detector SOP 的 blast radius 极大，宁可改下游 Judge mini-SOP。**

---

## Round P6.11 — Fix A DP1 quality + Fix B accessory + Fix C-ext (2026-07-21 ~ 07-22)

**触发问题**: P6.9-loose 后残余 FP，且 stylize 类有 DP3_scope spillover 误判。

**假设 / 修改方案** (只改 judge_uid + dp1，不碰 Detector):
- Fix A: DP1 quality standard (`dp1_execution_mini.md` 重写，+41/-27)。
- Fix B: 扩展到 accessory_edit (narrow extension)。
- Fix C-ext: override P+DP3_scope stylize spillover。
- Detector SOP 从 P6.10 subtask 实验回退 (回到 8830)。

**评估结果**: train96 **63/92，FP=12 FN=17** (`project_p611_baseline.md`)。
FP-priority net win vs P6.9 (低 FP 优先原则，`feedback_fp_priority`)。

**结论**: **采纳**。这是 **regression-gate "FP-priority net win 就留"的活证据**。
**== 当前 disk 工作树状态** (regenerated p6_11 与 disk 全 16 文件逐字节一致)。

---

## Round P6.12 — Detector zoom SOP + cv2 upscale (P1+P2) (2026-07-23, pending)

**触发问题**: zoom / close-up 类指令 —— Detector 把 zoom 误标 DP6_spatial 违规；
且小 ROI crop 分辨率太低，Judge (MLLM) 看不清细节。

**假设 / 修改方案** (两个正交改动):
- **P1**: `roi_detector.md` 加 "Zoom / close-up 类指令特例" (DP6_spatial 表格加 zoom 豁免)。
- **P2**: `cv2_crop.py` 小 ROI upscale (short-side < 阈值则放大)；judge_uid 用 raw-pixel crop 算
  cv2 stats (保持 SSIM/color 度量)，MLLM 看 upscaled 图。
- `roi_success_criteria.py` 新建 (DP1_execution 预计算 success_criteria 注入实验)。

**标注 / review**: `train96_p611_vs_p612_flips.html` (P6.11 vs P6.12 flip 对比)。

**评估结果**: 未完整落地评测 (pending)。success_criteria 注入实验后被撤回 (mllm_crop_judge +23/-23)。

**结论**: **pending / 未采纳**。P1 改 Detector SOP 违反 P6.10 的教训 (blast radius 大)，
促成 P6.13 的方案 B。

---

## Round P6.13 — 方案 B: zoom 移到 mini-SOP (P2 only) (2026-07-23, pending)

**触发问题**: P6.12 的 P1 改了 Detector SOP，重蹈 P6.10 覆辙的风险。

**假设 / 修改方案 (tradeoff: 改 Detector SOP vs 改 Judge mini-SOP)**:
- **方案 B**: zoom 特例从 Detector SOP **移到 DP6/DP4/DP3 mini-SOP** 的 verdict rules zoom 段
  (下游 Judge 层，blast radius 小)。
- Detector SOP **回退到 no-zoom (8830)**。
- 保留 P2 (cv2 upscale)。

**评估结果**: 未完整落地评测 (pending)。disk 上 dp3/dp4/dp6 的 zoom 段在 07-23 15:40 又被移除
(振荡回 P6.11 状态)，说明方案 B 也未最终采纳。

**结论**: **pending / 未采纳**。体现了"改 Detector SOP vs 改 mini-SOP"这个反复权衡：
P6.10 证明改 Detector 危险，P6.13 试图用 mini-SOP 承接 zoom 逻辑，但最终 disk 振荡回 P6.11。

---

## 跨版本教训总结

1. **改 Detector SOP 的 blast radius 极大** (P6.10: ~80/96 case 输出漂移)。宁可改下游 Judge mini-SOP。
2. **wrong18 是噪声区间** (12–14/18 = LLM 采样波动)。SOP 改动好坏要在 train96 (N=92) 上看真信号。
3. **wrong18 curated 小样本会过拟合** —— 83% 的高分是 by-construction，不代表泛化。
4. **regression-gate 活证据**: P6.6 MPF 净负 → 回退；P6.11 FP-priority net win → 留。
5. **多目标回退**: 聚合准确率持平不够，per-dimension (如 must-preserve FP 率) 掉也回退。
6. **小步更新 (每次 1–2 处)** 是回退信号可归因的前提；一次改 5 处回退了，分不清哪处坏。
7. **系统性错位先查语义/实现，别第一时间归结为"过严"** (`feedback_semantic_bug_vs_strict`)。
8. **CoT 不是万能** (P6.8): 给模型更多推理空间会放大它的系统性偏差 (自我合理化)。

---

## ===== 原始对话摘录 (Appendix) =====

> 保留用户关键决策语句和 assistant 关键分析结论。挑关键 tradeoff / 错误分析 / 方案选择段落，非全 dump。

### P6.5 baseline (2026-07-18)

> **[assistant]** 出了。核心数字 **binary 51/96 = 53.1%**... **Binary (剔除 4 个 gt=delete)：51/92 = 55.4%** ← 远低于 wrong18 的 83.3%，也远低于 90% 生产门槛。

> **[assistant]** 不是 DP4"过严调紧就 OK"，而是 **DP4 打出来的分数和 GT 相关性极弱**... wrong18 (83%) 大概率是 curated 小样本的过拟合——18 个 case 是围绕 P6.3b 的失败点选的，Judge 在那个分布下 by construction 显得好用。

> **[assistant]** 你选哪个？我建议**先跑 train96**——如果 train96 上 P6.4b 已经 ≥85%，那 wrong18 的这 5 个错就是过拟合的噪声，不必再改 SOP。

### P6.6 MPF Router (2026-07-18 ~ 07-19)

> **[assistant]** DP-aware Router 把 wrong18 从 13/18 (72.2%) 提到 14/18 (77.8%)... 三个 flip 全部正确 (fail→pass，全命中 GT)。

> **[assistant]** P6.6 M/P/F Classifier + DP-aware Router... 主战场是 train96 (55.4% → 目标 74-77%)。wrong18 只 18 case 采样有限。

> **[assistant]** **重要收获**：wrong18 = 12-14/18 = **LLM 采样噪声区间**... sub-ROI on/off 差异都在 12-14/18 波动范围内，wrong18 上分不清。

> **[assistant]** SOP Patch B v3 (text/sign 强制拆 3 ROI): wrong18 12/18 = 66.7% (**net -2**), ❌ 已撤回。

### P6.8 CoT 灾难 (2026-07-20 ~ 07-21)

> **[assistant]** **P6.8 disaster (55.6% wrong18)**: Judge's CoT self-rationalized target-adjacent changes as `target_side_effect`.

> **[assistant]** 先回退到 P6.7（wrong18 13/18），再考虑如何**收紧 `target_side_effect` 的定义**——需要更严格的标准（比如"物理上必然遮挡"才算副作用，"周边区域被重绘"不算）。

### P6.9-loose (2026-07-21)

> **[assistant]** ## P6.9-loose 结果：train96 = 62/92 = 67.4% (Δ = +1)... P6.9-loose fresh train96 结果：**63/92 = 68.5%**（FN=12, FP=14），vs P6.7 baseline +2 cases。

### P6.10 Detector 漂移 (2026-07-21)

> **[assistant]** **关键**: 从 v5 P6.10 开始, DP1_execution ROI **数量必须 = subtask 数量**... (随后回退) 改 Detector SOP 会引发大量 case Detector 输出漂移。

### 方法论讨论 (2026-07-23) — regression-gated rubric distillation

> **[assistant]** **regression-gated 更新**：一条经验要不要进 SOP，只看大规模验证后性能是否下降（你 memory 里 P6.6 净负就回退、FP-priority 净赢就留，这就是活的证据）。

> **[assistant]** axis-guarded 接受：仅当所有 d 上 a_d(s') ≥ a_d(s) 才接受（任一维度退化则回退）。

> **[user]** 还有一点，为了保证能准确识别出需要回退的地方，我们每次修改，都尽可能只改 1-2 处，这样如果性能退化了，我们能准确指导什么原因。不然如果改的地方多最后又回退了，反而浪费了可能真有用的修改。

> **[assistant]** 如果你一次改 5 处然后回退了，你知道"这批改动整体是坏的"，但**不知道是哪一处坏的**... 连同那 5 处里可能真有用的 3 处一起丢掉。

> **[user]** 哦对了，还有因素导致回退，可能是 MLLM/LLM 的抖动或者幻觉。所以我们在尽量避免这个，用最强的模型来降低这里出错的概率。让主要的影响因素尽可能变成 sop/tool 本身。

> **[assistant]** 回退信号的完整解读链是：**回退 → 排 D (judge 错，用大验证+最强模型+GT 反查) → 若非 D，再分 A (拆解不忠实，细化) / B (真 trade-off，停机) / C (人没看见，ROI grounding 去救)。**
