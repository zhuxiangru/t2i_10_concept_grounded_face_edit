# 课题拆解战略规划与定位审计 (Project Deconstruction & Strategic Planning Log)

> **文档用途**：完整记录本项目（打分器、数据过滤、下游 GRPO 微调图像编辑模型）如何从单一庞大课题拆解为两篇阶段性顶会论文的战略决策与定位审计全貌。
> **保留原则**：事无巨细记录路径 A 与路径 B 的主线叙事、候选标题、贡献分布、利弊审计、以及面向二阶段（GRPO 终极模型）的前后联动关系。

---

## 目录
1. [背景：宏大计划与当前交付压力的冲突](#1-背景宏大计划与当前交付压力的冲突)
2. [第一阶段拆解：路径 A（数据中心与下游 SFT 路线）](#2-第一阶段拆解路径-a数据中心与下游-sft-路线)
3. [第二阶段拆解：路径 B（评估方法论与理论机制路线）](#3-第二阶段拆解路径-b评估方法论与理论机制路线)
4. [战略对比矩阵（A vs B 决策审计）](#4-战略对比矩阵a-vs-b-决策审计)
5. [两阶段课题联动关系设计 (The Sequential Strategy)](#5-两阶段课题联动关系设计-the-sequential-strategy)
6. [落地行动项 (Action Items)](#6-落地行动项-action-items)

---

## 1. 背景：宏大计划与当前交付压力的冲突

用户的终极研究计划是一套完整的数据中心强化学习对齐闭环：
```
[一阶段：打分器设计与数据过滤] ──> [二阶段：训练 Reward Model] ──> [三阶段：用 GRPO/RLHF 微调编辑模型打败 SOTA]
```

### 遇到的现实瓶颈
在实际执行中，仅在**一阶段（打分器设计与数据清洗过滤）**，由于细粒度文化妆容等概念极具挑战，用户就花费了海量的精力和时间。如果强行把“打分器构建”、“数据过滤”、“下游 SFT 训练”以及“终极 GRPO 对齐”全部塞进同一篇论文：
1. **工作量过载**：需要同时处理打分系统构建与大模型分布式强化学习微调，极易发生延期。
2. **故事线混乱**：既要讲评估器的神经符号设计与数学收敛，又要讲 RLHF 的训练技巧，论文的核心贡献会被极大地稀释，反被审稿人认为“面面俱到却两边做浅”。
3. **决策**：必须将当前工作一拆为二，使 Paper 1 迅速成文脱战，并为 Paper 2（基于强化学习的终极编辑模型）预留充足的 novelty 弹药。

---

## 2. 第一阶段拆解：路径 A（数据中心与下游 SFT 路线）

*   **定位**：将当前打分器直接作为 Data Filter 用来做 SFT（有监督微调）数据清洗，验证下游模型生成质量的涨点。
*   **目标 Venue**：CVPR / ICCV / ICLR Main Track (传统的 CV/ML 主会)

### 2.1 主线叙事 (Narrative Arc)
*   **Intro (Motivation)**: 细粒度图像编辑严重依赖高质量数据集。但现有的主流 Filter（CLIP/PickScore/VIEScore）只看粗粒度文本相关性，完全漏掉微缺陷（身份漂移、边缘渗色、概念混淆）。
*   **Method (The Filter)**: 提出紧凑充分的神经符号评分器（Neuro-Symbolic Scorer），用 Axis-Guarded Gate 防止多维指标折损，以极低人工成本蒸馏出高保真 SOP 规则。
*   **Data Selection (The Action)**: 拿该 Scorer 去过滤未清洗的海量数据集（如 10 万条 OmniEdit 原始图对），筛选出高质量子集。
*   **Downstream SFT (The Proof)**: 用此数据微调下游编辑模型（如 SDXL-LoRA），证明用我清洗的数据训出来的模型，效果在客观指标与人类盲判上全面击败用传统 Filter 过滤的对照组。

### 2.2 候选标题 (Candidate Titles)
*   **Option A1 (突出数据筛选行为)**: 
    *   *English*: **Axis-Guarded Data Selection for Fine-Grained Image Editing**
    *   *中文*: 基于轴门控细粒度数据过滤的图像编辑微调
*   **Option A2 (突出低成本与高保真过滤)**: 
    *   *English*: **High-Fidelity Edit Filtering via Human-Efficient Rubric Distillation**
    *   *中文*: 基于低人工规范蒸馏的高保真图像编辑过滤
*   **Option A3 (端到端数据中心叙事)**: 
    *   *English*: **Filtering for Precision: Unlocking Downstream Fine-Grained Editing via Neuro-Symbolic Data Selection**
    *   *中文*: 精准过滤：基于神经符号数据筛选解除下游细粒度编辑瓶颈

### 2.3 路径 A 的利弊审计
*   **优势**：主会通杀，故事极其符合当前工业界“Data-Centric AI”的浪潮，审稿人极易理解，无需费力解释评估学理论。
*   **劣势**：用户目前不得不立刻投入微调大模型的跑数和多维生成指标测试中，实验量大，存在延期风险；且如果 SFT 效果过于完美，会大幅稀释下一篇论文中 GRPO 微调的必要性（造成 Story Overlap）。

---

## 3. 第二阶段拆解：路径 B（评估方法论与理论机制路线）

*   **定位**：彻底放弃下游模型微调，将重心放在“评估方法论”的建立上，利用前人未发现的“特征流形塌陷与极限环振荡”科学发现，以及严格的高维收敛理论撑起论文。
*   **目标 Venue**：NeurIPS (Datasets & Benchmarks Track) / ICLR (Benchmark & Eval Track)

### 3.1 主线叙事 (Narrative Arc)
*   **Intro (The Discovery)**: 揭示 LLM-as-Judge 评估高维感知任务的缺陷——标量聚合门控（只看整体平均分）会导致多维度间的静默退化（Limit-Cycle Oscillation，拆东墙补西墙），导致微缺陷信号掉入机器特征流形的零空间（Null Space）。
*   **Theory (The Formalization)**: 
    1.  证明在 $D$ 维约束下无监督盲搜成功率呈 $2^{-D}$ 几何指数塌陷（引理 1）。
    2.  证明人类错误归因与 ROI Grounding 是一种“维度膨胀算子 $\Phi_H$”，是帮助系统逃逸低维鞍点、继续向上攀登的必要途径。
    3.  建立 Axis-Guarded 门控的多维单调收敛定理（Monotonic Convergence）。
*   **Architecture & Method (The System)**: 介绍 v5 神经符号分层架构（Micro-SOPs + cv2 引擎 + ROI Detector + 监督升级阶梯）。
*   **Experiments (The Verification)**:
    1.  **Level-1 Alignment**: 在 EditVal, PieBench 等数据集上证明与人类专家一致率全面超越 GPT-4V 和 VIEScore。
    2.  **RQ1 验证**: 对比实验复现“只看平均分”时，Preservation 维度发生的极限环振荡退化。
    3.  **RQ2 验证**: 画出 L0$\to$L3 升维过程中工时与保真度的 Pareto 前沿，证明“按需升级”的效率。

### 3.2 候选标题 (Candidate Titles)
*   **Option B1 (突出门控机制与神经符号架构 - 强烈推荐)**: 
    *   *English*: **Beyond Scalar Consensus: Axis-Guarded Neuro-Symbolic Rubric Distillation for Fine-Grained Image Evaluation**
    *   *中文*: 超越标量共识：基于轴门控神经符号规范蒸馏的细粒度图像评估
*   **Option B2 (突出低维死锁与维度膨胀理论)**: 
    *   *English*: **Escaping Low-Dimensional Deadlocks in MLLM Evaluators via Human-Efficient Dimensional Expansion**
    *   *中文*: 基于极少人工维度膨胀逃逸 MLLM 评估器低维死锁
*   **Option B3 (仿前作 Ratchet/GrowLoop 风格)**: 
    *   *English*: **Axis-Guarded Rubrics: Monotonic Convergence for High-Dimensional Perceptual Evaluation**
    *   *中文*: 轴门控规范：高维感知评估的单调收敛方法学

### 3.3 路径 B 的利弊审计
*   **优势**：无需跑任何大模型微调实验，完美消化了当前写 SOP、找 ROI 的“折磨”，化为一阶反思和维度膨胀理论；在学术定位上自洽且高级。
*   **劣势**：如果投递到传统主会，容易被审稿人以“So What（只是个打分器，又不能生成图）”为由拒稿，因此必须在公开 Benchmark 的对比实验和人工一致性上做到极度详尽与严谨，并精准投递评测赛道。

---

## 4. 战略对比矩阵（A vs B 决策审计）

| 比较维度 | 路径 A（下游 SFT / 赋能路线） | 路径 B（评估方法论 / 理论路线） |
|---|---|---|
| **第一作者工作量** | 极重（需兼顾 Scorer 调优与下游 Diffusion 训练评测） | 适中（集中精力将 Scorer 打分对比、人工一致性做到极致） |
| **理论深度要求** | 较低（偏工程实践，容易被常识理解） | 极高（需依靠高维几何、流形塌陷、正交基注入等理论支撑） |
| **硬件/算力依赖** | 强依赖（需微调 SDXL / FLUX 等大模型） | 无依赖（只需调用 MLLM 打分、cv2 计算与统计分析） |
| **对 Paper 2 (GRPO) 的影响** | 有透支风险（SFT 效果如果太好，GRPO 的增量价值会被质疑） | 完美铺路（第一篇夯实打分理论，第二篇理直气壮用作 Reward） |
| **推荐决策** | **若显卡充裕且急需在 CV 主会证明应用价值** | **【首选】若目前深陷数据处理，希望迅速交付，且偏爱理论深度** |

---

## 5. 两阶段课题联动关系设计 (The Sequential Strategy)

将课题一拆为二后，两篇论文将形成极强的学术互补关系，不再是两篇孤立的文章，而是组合拳：

### Paper 1: Evaluation & Data Framework (路径 B)
*   **主要任务**：发现并数学证明机器在多维细粒度感知任务上的“流形塌陷与盲区退化（Null Space Projection）”，提出轴门控（Axis-Guarded Gate）与人工反思正交化机制，构建高保真 Scorer。
*   **学术贡献**：为细粒度图像任务提供一双能看清微缺陷的“火眼金睛”。

### Paper 2: RLHF/GRPO Fine-tuned Editor (二阶段)
*   **主要任务**：调用 Paper 1 中已被理论和人类实验验证无偏的 Scorer 作为 Reward Model，通过 GRPO 算法对图像编辑模型进行强化学习偏好对齐，解决 SFT 无法攻克的微小生成瑕疵，打败 SOTA 图像编辑器。
*   **学术贡献**：利用 Paper 1 的“火眼金睛”来给大模型提供高频、高精度 Reward，从而实现完美的细粒度人脸/化妆编辑。

---

## 6. 落地行动项 (Action Items)

为了确保“路径 B”能够以最快速度达到 NeurIPS D&B Track 的 clear accept 水平，必须执行以下建设项：

1.  **【核心命门】盲标多专家一致性 (Level-1 Scorer Alignment)**：
    *   不要只在 264 个 case 的自建数据上验证。
    *   必须在 **EditVal, PieBench** 等第三方公开数据集上运行我们的 Scorer，并计算其与人类 Ground Truth 的 **Spearman/Pearson 秩相关系数**。
    *   证明一致性显著击败 GPT-4V 和 VIEScore。
2.  **【消融实验 1】极限环振荡对比 (Limit-Cycle Verification)**：
    *   对比“Scalar Gate（看整体平均分）”与“Axis-Guarded Gate（看多维独立门控）”。
    *   统计并证明在 Scalar Gate 下，虽然整体一致率在上升，但 Must-preserve FPR 发生了静默退化。
3.  **【消融实验 2】工具集随机子集平均曲线 (H4 Cover's Theorem Proof)**：
    *   按照 $k=1 \dots N$ 随机挑选工具子集，跑 benchmark 覆盖率，计算均值和误差棒（Error Bar），证明超线性涌现段。
4.  **【消融实验 3】人工工时 Pareto 前沿图 (Supervision Escalation Proof)**：
    *   对比“全程 L0（最粗）”、“全程 L3（最细）”与“按需升级（Ours）”三条累计工时-性能曲线，证明按需升级在 Pareto 平面上的绝对支配地位。

---

*（本规划由 Gemini CLI 战略引擎协助构建，供后续课题推进与写作时一键重启上下文使用。）*
