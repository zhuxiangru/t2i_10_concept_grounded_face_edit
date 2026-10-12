# Rubric v6 Pipeline 架构小结（2026-08-21）

记录 v6 verifier pipeline 的模块拆解、DP 关注角度表、分数段含义表，以及用于画架构图的 prompt。方便以后查看，不用每次重新梳理代码。

---

## 1. 整体架构：8 个阶段

输入：**源图 (src) + 编辑指令 (instruction) + 生成图 (tgt)**，按顺序流经以下阶段：

1. **Phase A — ROI Detector**（`tools/mllm_roi_detect.py`）
   MLLM 找出所有"可能发生变化"的区域，输出 bbox_1000 + hypothesis + dp_category。
   为抗单次~35%不稳定，用 N=3 采样 + IoU=0.3 跨次并集合并（宁可多框、不可漏框）。

2. **Phase A.5 — M/P/F Classifier**（`tools/mpf_classifier.py`）
   只看 src（不看 tgt），给每个 ROI 打标签：
   - **M** = must-change（指令要求这里变）
   - **P** = must-preserve（默认档）
   - **F** = free（改不改都行，需要授权，用得保守）
   可能建议 sub-ROI 拆分。这是"事前"范围划定，和 Phase C.6 的"事后"授权判断是两套独立逻辑。

3. **Phase B — cv2 Measurer**
   纯 CV 测量（crop、baseline 全图统计），不调模型，给 Judge 提供客观数值参考。

4. **Phase C — Per-ROI Judge**（`tools/mllm_crop_judge.py`）
   核心判断模块。每个 ROI 按 `dp_category` 加载对应 mini-SOP（`DP_MINI_SOP` 表，DP1/2/3/4/5/6/7/8/9/10/13 共 11 个维度已注册），逼模型"先自然语言推理，再输出 JSON"，输出 `verdict`（no_change/violation/authorized/unverifiable）+ `certainty`（certain/plausible/speculative）。F 标签的 ROI 跳过不进 Judge。

5. **Phase C.5 — Router + Change-type Classifier**（`tools/mpf_router.py` + `change_type_classifier.py`）
   Router 是纯文本逻辑（不调模型），按 DP 类型分三桶决定 `(M/P/F, verdict) → routed_outcome`：
   - **EXECUTION**（DP1）：M+authorized→pass，M+no_change→fail（该动没动），P→skipped_mismatch
   - **PRESERVE**（DP4/DP3）：P+no_change→pass，P+violation→fail，P+authorized→pass（Judge 事后追认覆盖 Classifier 事前 P，"副产品豁免"）
   - **SANITY**（DP2/5/6/7/8/9/10/13）：只看 verdict，violation→fail，其余→pass，跟 M/P 标签无关
   `change_type_classifier.py`（纯文本 LLM，不看图）先把 Judge 的自然语言观察分类成 8 种 change_type，供 override 逻辑用——目的是把"语义分类"从 Judge 的视觉判断里剥离，避免 Judge 自我合理化。

6. **Phase C.6 — Authorization Arbiter**（`tools/authorization_arbiter.py`，条件触发）
   只对"driving violation"（verdict=violation + certain + routed_outcome=fail）的 ROI 跑，强模型（gpt-5.6-sol）事后追认：看 src/tgt 实际 crop，判断变化是否是指令的"因果必然"结果。只能把 violation 翻成 authorized（fail→pass），不能反向。判准 A 严（因果必然性），默认偏 DENY。

7. **Phase C.7 — Spatial Geometry Verifier**（`tools/spatial_geometry_verifier.py`，v6 新增，默认开启，条件触发）
   只对 DP2/DP6/DP10 空间类 violation 二次验证。生成 Canny 边缘彩色叠图 + 半透明背景版 + 像素差异热图，连同原图共 5 张发给模型，用固定背景结构线确认偏移是否真实存在。只能降级（violation→plausible/no_change），不能升级，失败静默保留原 verdict。

8. **Phase D — Aggregator**（`orchestrator/aggregator.py`，纯逻辑无模型调用）
   每个 DP category 起始分 10，按 ROI 的 verdict×certainty 查表扣分，建立一个 DP→分数的表格，取所有 DP 里的**最低分**作为整案分数，再按阈值和最短板判断最终 pass/fail。

一句话概括模块分工：**Detector 找区域 → Classifier 定"该不该变" → Judge 看"变没变/变得对不对" → Router 把标签和判断拼成结论 → Classifier(文本)/Arbiter/Spatial Verifier 三层纠偏 → Aggregator 汇总打分**。

---

## 2. 表1：各 DP 关注角度

| DP | 关注角度 |
|---|---|
| DP1_execution | 指令是否被执行 |
| DP2_position | 定位对象是否指代准确（改的是不是"那一个"） |
| DP3_scope | 范围外同类对象是否被误改 |
| DP4_preserve | 未提及区域是否被误改 |
| DP5_body_skin | 身体比例/肤色/五官是否被误改 |
| DP6_spatial | 主体尺寸/构图/位置(zoom)是否合理 |
| DP7_world_knowledge | 是否违反常识/解剖/物理规律 |
| DP8_stylize | 风格化范围是否越界 |
| DP9_local_texture | 局部纹理/材质/光泽是否被误改 |
| DP10_perspective | 透视/几何结构是否一致 |
| DP13_aspect | 画布长宽比是否变化 |

（DP11_hallucination / DP12_zoom_local / DP14_uncertainty_band 是规划中的架构，v6 尚未实现启用，见 `V6_FUTURE_ARCHITECTURE_PLAN.md`）

---

## 3. 表2：最终分数段含义

每个 DP 单独打分（10 分起，按 verdict×certainty 扣分），取所有 DP 中的**最低分**作为整案分数，再按下表映射成最终判定：

| 分数段 | 判定 | 含义 |
|---|---|---|
| 8-10 | pass · clean | 明确通过，无争议 |
| 7 | pass · borderline | 通过，但接近临界 |
| 5-6 | border-pass | 偏乐观的临界通过 |
| =5 且存在 certain violation | border-fail | 临界但有确定性违规，判失败 |
| 3-4 | fail · moderate | 明确失败，中等严重 |
| 1-2 | fail · severe | 明确失败，严重 |

补充扣分规则：
- DP1_execution 的 `no_change`（该动没动）是重罚 -6
- DP3_scope 每多一个范围外受影响实例额外 -1
- 其余 DP 统一按 certain -4 / plausible -2 / speculative -1 扣分

---

## 4. 架构图 Prompt（用于 nano-banana / GPT-image 或人工画图参考）

Create a clean, academic-paper-style architecture diagram (vector flat illustration, white background, sans-serif labels, CVPR/ICLR figure aesthetic, top-to-bottom flow, one continuous pipeline with clearly labeled stages and arrows).

**Inputs (top row, 3 icons converging into stage 1):**
"Source image", "Edit instruction", "Generated (target) image" — three small labeled boxes with arrows merging downward.

**Stage 1 — ROI Detector (Phase A):**
Box labeled "ROI Detector (MLLM)". Subtext: "src + tgt + instruction → candidate ROIs (bbox, hypothesis, dp_category)". Small icon showing 3 overlapping dashed boxes merging into one solid box, labeled "N=3 sampling → IoU union merge (stability)".

**Stage 2 — M/P/F Classifier (Phase A.5):**
Box labeled "M/P/F Classifier (MLLM, src-only)". Output fans into 3 color-coded tags: "M — must-change" (orange), "P — must-preserve" (blue), "F — free" (grey, dashed exit arrow labeled "skip"). Subtext: "per-ROI label + optional sub-ROI split".

**Stage 3 — cv2 Measurer (Phase B):**
Small gear/ruler icon box labeled "cv2 Measurer (pure CV, no model)". Subtext: "crop + baseline stats feed into Judge".

**Stage 4 — Per-ROI Judge (Phase C):**
Central large box labeled "Per-ROI Judge (MLLM, dimension-aware mini-SOP)". Below it, a row of 11 small tabs labeled DP1_execution, DP2_position, DP3_scope, DP4_preserve, DP5_body_skin, DP6_spatial, DP7_world_knowledge, DP8_stylize, DP9_local_texture, DP10_perspective, DP13_aspect — each routes into the same Judge box (dispatcher arrows converging). Output labeled: "verdict (no_change / violation / authorized / unverifiable) × certainty (certain / plausible / speculative)".

**Stage 5 — Router + Change-type Classifier (Phase C.5):**
Diamond decision node labeled "Router (rule-based, 3 buckets: EXECUTION / PRESERVE / SANITY)". Feeding into it from the side, a small box "Change-type Classifier (text-only LLM)" labeled "classifies Judge's observation into 8 change types → informs override". Output: "routed_outcome (pass / fail / skipped)".

**Stage 6 — Authorization Arbiter (Phase C.6):**
Box with dashed border (conditional stage) labeled "Authorization Arbiter (MLLM, strong model)". Small annotation: "only runs on driving violations (certain + fail)". Arrow labeled "post-hoc causal-necessity check" with two exits: "authorize → flip to pass" (solid) and "deny → stays fail" (dashed back to main line).

**Stage 7 — Spatial Geometry Verifier (Phase C.7):**
Box with dashed border labeled "Spatial Geometry Verifier (MLLM + CV overlays)". Small annotation: "only for DP2/DP6/DP10 violations". Icon showing Canny edge overlay + heatmap thumbnails feeding into the MLLM call. Arrow labeled "downgrade-only (violation → plausible/no_change)".

**Stage 8 — Aggregator (Phase D):**
Large box labeled "Aggregator (pure logic, no model)". Inside/below it, draw a small table: columns = DP1...DP13 (11 columns), one row "score" with each cell showing "10 − Σ deductions" clamped [0,10]. Arrow from table to a final decision diamond labeled "min(DP scores) vs. threshold". Two exit arrows: green checkmark "✓ pass (min ≥ 7, or 5–6 border-pass)" and red X "✗ fail (min ≤ 4, or =5 with certain violation)".

**Overall style notes:** use consistent color coding — solid arrows for the default path, dashed arrows for conditional/verification-only branches; MLLM-call stages tinted light purple, pure-logic/CV stages tinted light grey; keep the whole thing in a single vertical column with side annotations, not a sprawling graph.
