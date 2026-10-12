# Paper 1: Final Structural Outline (v3) - 2026-07-31

> **核心论文定位**：一篇通过发现现有大模型“主动观察失明”与“聚合计算悖论”，从而提出“专家强引导+非补偿性门控”的验证器架构文章。附带发布一个极具对抗性的专家诊断测试集（Test-264），并通过 SFT 证明我们筛选的数据确实避免了模型毒化。

## 📜 论文结构规划 (ICLR Style)

### Section 1: Introduction
*   **引子**：现有多模态模型在整体图像打分上表现良好，但在细粒度编辑中频繁漏判微小缺陷。
*   **立靶子 (Thesis Statement)**：现有工作试图通过堆算力（Test-time scaling）、自进化或加权聚合来解决此问题，其隐含假设是“模型能看见，只是缺算力/数据”。
*   **核心发现 (Finding)**：我们指出这是错的。模型面临的是物理上的认知失明（看不见）和逻辑上的偏好悖论（算不对）。
*   **本文贡献**：
    1. 理论与实证揭示了 VLM 验证的三个理论瓶颈。
    2. 提出了基于 Taxonomy 的专家门控验证框架（Algorithm 1）。
    3. 构建了零容忍专家诊断测试集（Test-264）。
    4. SFT 下游实验证明了非补偿性过滤的科学必要性。

### Section 2: Problem Formulation
*   **2.1 Task Definition: Dual-Axis Verification**：定义源图、目标图、指令。将评价体系严格正交化为：修改轴（Modification, M）和保留轴（Preservation, P）。引出分数向量 $\vec{S} = [S_M, S_P]$。
*   *[对应文件：`sec2_problem_formulation.tex`]*

### Section 3: Empirical and Theoretical Bottlenecks
*   *核心逻辑：每个理论命题紧跟一个打脸的实证数据。*
*   **3.1 Epistemic Blindness in Active Observation**：
    *   理论 (Prop 1)：表征压缩导致零空间陷阱。
    *   实证：MLLM 在 Active Observation 任务中的极低准确率。
*   **3.2 The Compensatory Aggregation Failure**：
    *   理论 (Prop 2)：偏好悖论与极限环震荡（算术平均的灾难）。
    *   实证：EditScore 给坏图打 9.19 高分的分布重叠表。
*   **3.3 Random Exploration Collapse under One-Vote Veto**：
    *   理论 (Prop 3)：由于必须一票否决，盲目扩大探索范围 $D$ 导致成功率呈 $(1-\epsilon)^D$ 指数级塌陷。
    *   实证：早期实验中模型自动拆分 sub-ROI 导致准确率暴跌 5.4% 的灾难。
*   **3.4 Summary**：推导出结论——必须引入确定性专家先验。
*   *[对应文件：`sec3_bottlenecks.tex`]*

### Section 4: Proposed Methodology
*   **4.1 Taxonomy-Grounded Classification**：明确列出 12 种原子操作清单。
*   **4.2 Expert-Guided Spatial Projection (Detector)**：呼应 3.1 节，使用面部关键点、SAM 等物理手段把瑕疵拉出零空间。
*   **4.3 Local Scrutiny via Micro-SOPs (Judge)**：无状态、防涣散的聚焦提问。
*   **4.4 Non-Compensatory Axis-Guarded Gating**：呼应 3.2 节，彻底抛弃加减法，使用严格的一票否决（MIN Gate）。
*   **Algorithm 1 伪代码块**：将上述流程形式化。
*   *[对应草稿：`SEC_3_METHOD_v1.md`]*

### Section 5: The Expert Diagnostic Benchmark
*   **5.1 Targeting the Hard Negatives**：摒弃长尾平凡样本，专打“高危反转带（Reversal-Band）”。
*   **5.2 Taxonomy-Grounded Generation**：用 SOTA 模型生成极具欺骗性的对抗样本。
*   **5.3 Expert Annotation Protocol**：放弃模糊的李克特 1-5 分，采用“基于一票否决的二元强制选择”与交叉仲裁机制。
*   *[对应草稿：`SEC_4_BENCHMARK_v1.md`]*

### Section 6: Experimental Evaluation
*   **6.1 Verification Performance**：展示我们的方法在 Test-264 上的 Acc, AUROC 等指标，击败 baseline。
*   **6.2 Ablation Study**：展示 P6.5 -> P6.11 -> P6.15 的专家组件堆叠如何带来精准度爬升。
*   **6.3 Downstream Utility Validation I: Verification-Driven Agentic Generation**：
    *   **Test-Time Compute Scaling / Rejection Sampling**: 将验证器作为一个 Agent 的 Tool（拒绝采样循环），证明使用 EditScore 作为奖励信号会引导 Agent 采纳“脸歪但衣服换成功”的毒药图，而我们的一票否决验证器能指导 Agent 稳定生成高质量结果。
*   **6.4 Downstream Utility Validation II: Lightweight SFT**：
    *   毒药池过滤实验：证明 Baseline B (EditScore 筛选) 的补偿漏洞会毒化训练集，导致模型毁容；而我们的门控过滤能训出稳定、强大的模型。
*   *[对应草稿：`SEC_5_EXPERIMENTS_v1.md`]*

### Section 7: Conclusion
*   总结全篇，重申专家先验在多模态对齐中的基石作用。