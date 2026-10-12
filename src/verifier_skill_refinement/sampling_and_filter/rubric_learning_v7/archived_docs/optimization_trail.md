# v5 Pipeline Optimization Trail (P6.1 – P6.18)

本文档从对话历史 (Claude Code jsonl, 2026-07-15 ~ 2026-07-28) 复盘 v5 pipeline 每一轮迭代的
触发问题、假设、修改、评估结果、结论。配套代码快照见 `snapshots/p6_*/`。

**P6.14 起每个版本另有独立的 `VERSION_RATIONALE.md`** 放在对应快照目录里, 含完整指标表、
case 级 flip 分析 (含 uid)、错误分析。本文档只做脉络概览:

| 版本 | 快照目录 | 详细文档 |
|---|---|---|
| P6.14 | `snapshots/p6_14_engine_selection_20260724/` | 引擎选型横向实验 (18 runs) |
| P6.15 | `snapshots/p6_15_current_20260727/` | schema 补全 + SSIM/API 修复 |
| P6.16 | `snapshots/p6_16_revert_relocate_20260727/` | 回退 tier2 重定位 (方案 X) |
| P6.17 | `snapshots/p6_17_detector_revert_p611_20260727/` | Detector SOP 退回 P6.11 |
| P6.18 | `snapshots/p6_18_dp_split_20260728/` (中间态)<br>`snapshots/p6_18_serial_20260728/` (当前) | DP 分组 fan-out + 串行化 |

**GT 权威来源**: `rubric_learning_archive/rounds/round2/annotations_updated.json` 的
`manual_verdict` 字段 (240 条: pass=107 / fail=127 / delete=4 / skip=2)。
注意 `blinded_input_*.jsonl` 是盲化输入, **不含 GT**, 不可用来算准确率。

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

## Round P6.14 — Detector/Judge 引擎选型横向实验 (2026-07-24 ~ 07-25)

**触发问题**: 跨版本教训 #2 已确认 wrong18 是噪声区间, 用户进一步指出回退信号可能来自
**MLLM/LLM 抖动或幻觉**而非 SOP 本身 —— 所以要先锁定最强模型底座, 把这个混淆变量压掉,
"让主要的影响因素尽可能变成 sop/tool 本身"。

**代码基座**: 全部跑在 commit `c9fa32e` (P6.11) 上, 不改 SOP/逻辑, 单变量只换模型底座。

**具体修改**: 无代码改动。6 组配置 (Detector 引擎 × Judge 引擎) × 3 次重跑 = 18 个 run。

**评估结果** (wrong18, N=18, GT=manual_verdict, 3run mean):

| 配置 (Detector/Judge) | mean acc | FP avg | FN avg |
|---|---|---|---|
| **gpt5.6sol / fable** | **74.1%** | **2.7** | **2.0** |
| gpt5.6sol / opus | 66.7% | 2.7 | 3.3 |
| opus / fable | 60.2%* | 1.7 | 1.3 |
| gpt5.4 / fable | 53.7% | 4.3 | 4.0 |
| gpt5.4 / opus | 51.9% | 1.0 | 7.7 |
| gemini / fable | 38.9% | 2.7 | 8.3 |

\* opus-Detector 大面积 errored (run2/run3 各 14/13 条), 样本残缺不可信。期间还发现
opus 报 503 的**根因是配置错误** (gpt-5.4 的 key 不能调 opus), 不是 API 抖动。

**case 级**: `gpt5.4-det` → `gpt5.6sol-det` = **6 FIXED / 0 BROKE** (纯净 net win)。
残余 3 个 both_bad: `pico_8b68…` (已知顽固 subtle-smile)、`gie_a38cfe…` (FP)、
`pico_3b37bc…` (FN)。

**结论**: **采纳 `DETECTOR_ENGINE = gpt-5.6-sol`**, Judge 保持 `gpt-5.4`。确立了
"**先锁模型底座, 再调 SOP**"的顺序。

---

## Round P6.15 — Detector schema 补全 + SSIM/API 基础设施修复 (2026-07-27)

**触发问题**: 三条线索汇合 —— (A) Detector 输出 schema 缺 `tier`/`relocation_strategy`
字段, 下游拿到 None (commit `1c7d401` / `424a304`); (B) `similarity_metrics.py` 用了
`multichannel=True` 但环境 skimage 是 0.18.3 需要 `channel_axis`, **SSIM 全线抛异常被吞成
`-1.0`, 污染 train96 的 42 个 case / 277 个 ROI**; (C) "503 抖动"实为配置错误。

**具体修改**: schema 补字段; `per_roi_verdicts` 保留 metadata; SSIM 参数修正;
新增 `model_registry.py` 建立模型→(url,key) 确定性映射, 删掉随机选 key (503 根因);
`max_web_retries` 回归默认 10。

**评估结果**: train96 最后一次全量 = `pre_p615b` 的 **92 条 72.8%** (TP=29 FP=15 FN=10 TN=38, 全 gpt-5.4 单引擎; **FP>FN 说明偏松**, 按 FP 优先不是好基线)。
`ssim_bug_42cases` 的 74.4% 是废 SSIM 跑出的, **不可作基线**。

**结论**: 基础设施 bug 会静默污染大批指标而不报错。催生
`feedback_incomplete_info_no_scoring` (任一 ROI 出错整 case 不打分) 和
`feedback_stop_and_report_real_error` (配置错误 ≠ 瞬时抖动)。本快照是
`feedback_snapshot_before_edit` 的第一个完整安全点。

---

## Round P6.16 — 回退 Phase A+ tier2 MLLM 重定位 (方案 X) (2026-07-27)

**触发问题**: 单 case `gie_b00c35c1332b89f9` 暴露完整失败链 —— 重定位只框住一处地平线,
而需保留的星空/极光/雪地是**散落多块**覆盖不全 → 框内混入新增城市 → MPF 判成 M
(must-change) → 改动被放过 (FN) → 且 MLLM 吐 `x_max=1110` 越界, `_validate_relocation`
**无上界校验**放行 → crop 抛 ValueError → 错误闸门 → 整 case unscored。

**具体修改** (方案 X): 删掉 `judge_uid.py` Phase A+ 的"有 tier2 就调 MLLM 重定位"分支,
所有 DP4 ROI 走直接映射 `src_bbox = tgt_bbox`; `roi_relocate.py` MLLM 代码保留骨架待重设计;
Classifier 失败接入错误闸门 (原先静默降级为 P 并真参与打分); 清理 `src_image_wh` 死代码。

**评估结果**: ⚠️ 未跑全量, 以单 case 判据驱动决策。

**结论**: "重定位"思路有**结构性缺陷** —— 一个矩形框无法覆盖散落多块的 preserve 区域,
框大必然混入新增内容 → 必然判 M → 必然放过改动。不是参数能救的, 是建模错了。
三处**静默 fallback** (重定位 fallback / Classifier 降 P / SSIM 吞 -1.0) 都是"不崩但悄悄
改变判据", 比崩掉更危险。

---

## Round P6.17 — Detector SOP 整体退回 P6.11 (2026-07-27)

**触发问题**: 用户指出 P6.16 留下"半拉子" —— 上游不再产出 `tier`/`relocation_strategy`,
下游还在读: `similarity_metrics.py` 用 tier 选 SSIM 阈值, tier 恒 None → 走 else 分支 →
**统一用较松阈值**, 不崩但**悄悄放松了 DP4 相似度判据** (违反 FP 优先)。用户判据: "这个是
6.11 里没有的吗? 如果 6.11 没有, 那么删了呗" + 删除前提是 6.15/6.16 已备份。

**具体修改**: `sop/roi_detector.md` **541 → 255 行** (= P6.11); 删掉 `similarity_metrics.py`
的 tier 阈值分支、`mllm_crop_judge.py` 的 `semantic_relocation` 措辞分支、`judge_uid.py`
的 tier 读取。原则: 上游不再产出的字段, 下游读取代码一并删除。

**评估结果**: wrong18 (gpt-5.4 det) = **18 条 61.1%** (TP=8 FP=3 FN=4 TN=3)。
同底座对比 P6.14 的 gpt5.4-det 53.7% → **+7.4pt**。train96/test264 未跑。

**结论**: **回退要回退到底**。只砍上游留下游 = 字段恒 None → 静默走默认分支的行为漂移。
SOP 行数 541→255 也说明 tier 分级塞了一倍多内容却没换来收益。

---

## Round P6.18 — Detector 按 DP 分组 fan-out + 串行化 (2026-07-28)

**触发问题**: Detector 覆盖不全 (P6.16/17 继承)。一次调用要顾 13 个 DP, 注意力摊薄,
未提及区域的多块拆分做不到位。**假设**: 拆成按 DP 分组的多次专注调用可提高覆盖完整度。

**具体修改**: `mllm_roi_detect.py` 新增 `DP_GROUPS` 五分组, 每组一次调用 (基础 SOP +
该组 `[FOCUS]` 注入):
`G1_target` (DP1/2/6/13) / `G2_preserve` (DP4/9) / `G3_scope` (DP3) / `G4_body` (DP5) /
`G5_world` (DP7/8/10)。`G2_preserve` 的 focus 明确要求"未提及区域常是散落多块, **必须逐块
各拆一条独立 ROI**, 不许用一个大框硬盖多块 —— 覆盖优先" (直接针对 gie_b00c35c 写的)。
组内 N 次 union-merge, **跨组 concat**。任一组全部调用失败 → `RuntimeError` (信息不完整
绝不打分)。

随后发现并发 fan-out 使峰值 in-flight = `CASE_WORKERS × groups × N`, **打爆本地 socket**
(batch run exit 144) → **fan-out 改串行**, case 级线程池 (`CASE_WORKERS=3`) 成为唯一并发来源,
峰值收口到 3。故有两个快照: `p6_18_dp_split` (并发, 中间态) 与 `p6_18_serial` (串行, 当前)。

**评估结果**: 单 case `gie_b00c35c` = **fail/severe, min_score=0, driver=DP4_preserve,
26 ROIs, errored=None**, 845s, ✅ 匹配 GT=fail。DP4 拆出 **9 条独立 preserve ROI**
(上方星云/左下蓝光/中央蓝光/左右雪脊/银河带/左上右上星场…), 正是 P6.16 "单 ROI 覆盖不了
散落多块"的直接修复 —— 该 case 从 unscored 变成正确 fail。
⚠️ train96 (`v5_train96.jsonl` 只剩 6 条) / wrong18 / test264 **均未跑全量**。

**结论**: 分组 fan-out 对覆盖率有效。并发结构要按峰值算 (fan-out × case pool 是乘法)。
**已知风险**: 跨组 concat 假设未验证 (`project_detector_split_concat_risk`) —— 若出现
重复扣分/判据冲突/ROI 膨胀, 先查这里。**最大评估债务: P6.16/17/18 连续三版缺 train96 全量验证。**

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
9. **先锁模型底座, 再调 SOP** (P6.14): 模型抖动是混淆变量, 不压掉的话所有 SOP 实验信号都不可信。
   选型要 3 次重跑取 mean + case 级 FIXED/BROKE 对照, 单次跑分说明不了问题。
10. **静默 fallback 是隐性 FN 的温床** (P6.15/16/17): 三处"不崩但悄悄改判据"的降级
    (SSIM 吞成 -1.0 / Classifier 降 P / tier 恒 None 走松阈值) 比直接崩掉更危险 ——
    崩了会被发现, 悄悄放松判据不会。
11. **回退要回退到底** (P6.17): 只砍上游产出、留着下游读取, 会产生"字段恒 None → 静默走
    默认分支"的行为漂移。上游删字段, 下游读取代码一并删。
12. **越界/非法值校验要在产生点做** (P6.16): 指望下游兜底的代价是整个 case 报废。
13. **并发结构按峰值算, 不按平均** (P6.18): fan-out × case pool 是乘法关系, 加一层 fan-out
    就把峰值放大 5N 倍。并发来源要收口到单一处。
14. **配置错误 ≠ 瞬时抖动** (P6.15): 遇 API 失败先拉完整 error body。"503/抖动"这种说法
    不许用来打发确定性的配置问题 (`feedback_stop_and_report_real_error`)。
15. **未验证的改动不算改完** (P6.16/17/18): 连续三版缺 train96 全量回归, 是当前最大的评估债务。
    单 case 判据足够驱动"回退"决策, 但不足以确认"改好了"。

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

### P6.15 基础设施 bug (2026-07-27)

> **[user]** never say "503/API jitter"; fetch full error body, config errors ≠ transient jitter

> **[assistant]** 503 的根因**不是 API 抖动而是配置错误** —— gpt-5.4 的 key 根本不能调 opus。拉完整 error body 才看出来。

> **[assistant]** skimage 0.18.3 要求 `channel_axis`，代码用的是 `multichannel=True` → SSIM 全部抛异常被吞成 `-1.0`。train96 有 **42 个 case / 277 个 ROI** 的 SSIM 是废值。

> **[user]** max_web_retries 回默认 10；任一 ROI 出错则整 case 不打分；不许用残缺信息粉饰太平

> **[user]** 每个新版本先完整备份旧版本再改；用全量目录复制不用写死清单

### P6.16 回退重定位 (2026-07-27)

> **[assistant]** 重定位只框住一处地平线，但需保留的星空/极光/雪地是散落多块，覆盖不全；框内混入新增城市 → 被 MPF 判成 M(must-change) → 改动被放过；且 MLLM 吐出 x_max=1110 越界 → crop 失败 → 错误闸门拒绝打分。

> **[user]** 重定位这条路走不通，回退，逻辑重新设计。

> **[assistant]** `_validate_relocation` 只检查 `x1<x2 / y1<y2` 和 None，**没有校验上界 ≤1000**。所以 MLLM 吐 `x_max=1110` 会通过校验写进 `tgt_bbox`，到 crop 阶段才炸，代价是整个 case 报废。

### P6.17 回退到底 (2026-07-27)

> **[user]** 但有一个下游依赖要处理，否则会留下新的半拉子：恢复后 Detector 不再输出 tier/relocation_strategy 字段，而下游还在读它们 —— similarity_metrics.py 用 tier 选 SSIM 阈值。恢复后 tier 恒为 None → 走 else 分支，即统一用较松阈值。不会崩，但等于悄悄改变了 DP4 的相似度判据。

> **[user]** 这个是 6.11 里没有的吗？如果 6.11 没有，那么删了呗。注意，删掉的前提是 6.15，6.16 已经把这些文件备份了哦

### P6.18 分组 fan-out + 工作方式反馈 (2026-07-28)

> **[user]** 你改来改去有时候反而更加糟糕了。你改之前问问我

> **[user]** "Log is empty" 扯淡不扯淡

> **[assistant]** (自我纠正) 之前那句 `verdict=None` 是**我解析用错了字段** —— 判分结果在 `aggregated.verdict` 里，不在顶层。结果一直是好的，是我读错了位置报成空。

> **[user]** crop 只是图片范围，不是中途的图片本身吧？编辑模型生成的图片就不用保存了，因为所有过程共享的。难道中途有得到的什么图片本身吗

> **[assistant]** crop 都是 `tempfile.mkstemp` 写到 `/tmp`，docstring 明写 "Caller is responsible for cleanup"。它 100% 能从 `源图 + bbox 坐标` 复现，是派生物不是新信息 —— 不用备份。pipeline 中途落盘的全是文本/JSON。

> **[user]** 你先不要删除，你告诉我为什么要删除？万一删错了怎么办？如果你觉得历史版本会让文件夹不干净，那么你哪怕放到一个单独的"无法判断版本"或者"v5 之后版本"的文件夹，也不要直接删除。直接删除是一个很糟糕的选择，这说明你没有给文件找到核实的归属！

> **[user]** 除了要保存的文件，你还需要找一下 6.11 之后的所有版本更新的原因（什么版本是什么版本的后继、当前版本 wrong18/train96/test264 的准确率召回率、各个版本 subdomain 的准确率召回率、FP 和 FN 的情况、什么 case 变好了什么变坏了、case 的错误分析、case 的 id、因为什么原因更新了等等），这些内容很重要，对于之后分析版本更新的动力和原因至关重要。
