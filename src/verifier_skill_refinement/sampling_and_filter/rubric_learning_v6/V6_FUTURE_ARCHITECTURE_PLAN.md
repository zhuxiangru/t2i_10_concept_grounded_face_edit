# DP11/12/14 架构规划 — 未来工作参考

**创建时间**：2026-08-17  
**状态**：规划阶段，暂不实施  
**决策依据**：v6 已补全 11 个 per-ROI 维度检查，先测试 v6 效果，根据实测问题模式决定是否需要这些架构改动

---

## 执行摘要

DP11/12/14 不是 per-ROI 维度检查，而是流程机制和输出格式的架构改动：
- **DP11**: 元层校验，在所有 DP 判完之后复核视觉幻觉
- **DP12**: 前置增强，在 Judge 之前对小物件做局部放大
- **DP14**: 输出格式改动，增加不确定区间 score_band: [min, max]

这些改动需要修改 orchestrator 流程，不是简单的 SOP 补充。

---

## DP11: Agent Hallucination Self-Check

### 性质与目的
- 性质：元层校验模块，在 Aggregator 之前运行
- 目的：复验前面 DP1-10/13 的存在性/缺失性判断，治疗 Judge 的视觉幻觉
- 用户反馈的问题：agent 说海报文字丢了但实际没丢；agent 说原图没找到叶子但原图有

### 工作量评估
- 代码量：中（约 500 行）
- 测试量：中
- 延迟影响：+1 次 MLLM 调用
- 优先级：中（治疗症状，但不是根本问题）

### 何时需要？
v6 实测发现 Judge 幻觉率高（FN/FP 案例中多个是存在性/缺失性判断错误）

---

## DP12: Zoom-In Local Detail

### 性质与目的
- 性质：前置增强模块，在 Judge 之前运行（可选）
- 目的：对小物件/细节做局部裁剪放大，提升 Judge 判断准确率
- 用户反馈：agent 模型在判分的时候需要 zoom in 进行细节观察

### 工作量评估
- 代码量：中（约 300 行）
- 测试量：低
- 延迟影响：几乎无（只是改变 crop，不增加 MLLM 调用）
- 优先级：中（增强功能，可选开关）

### 何时需要？
v6 实测发现小物件判断准确率低（特别是 accessory_edit / face_edit / hair_edit ops）

---

## DP14: Uncertainty Band

### 性质与目的
- 性质：输出格式和汇总逻辑改动
- 目的：让 Judge 输出不确定区间，Aggregator 用区间做 border case 决策
- 用户反馈：多次表达 "3-4, 5-6 都可以" 这种打分模糊区

### 工作量评估
- 代码量：高（约 500 行，影响全流程）
- 测试量：高
- 延迟影响：无
- 优先级：高（影响全局打分逻辑）

### 何时需要？
v6 实测发现 border case（min_score = 5 或 6）判断不稳定，重跑结果经常翻盘

---

## 实施优先级

1. **DP14（影响全局）** > DP12（可选增强）> DP11（治疗症状）
2. 建议逐个实施，每次实施后重新测试 train96，对比改进效果
3. 不建议同时实施（难以隔离问题）

---

## 参考资料

完整版 DP11/12/14 文档位置：
- rubric_learning_archive/RULES_V4/DP11_agent_hallucination.md (33KB)
- rubric_learning_archive/RULES_V4/DP12_zoom_local.md (5KB)
- rubric_learning_archive/RULES_V4/DP14_uncertainty_band.md (6KB)

v6 相关文档：
- V6_COMPLETE_CHANGELOG.md: v6 完整改动记录
- VERSION_RATIONALE.md: v6 版本说明（简版）

---

**文档作者**：Claude Code (claude-fable-5)  
**创建时间**：2026-08-17  
**状态**：规划阶段，等待 v6 实测结果
