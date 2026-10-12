# 新窗口检查提示词：V8 Atomic Check 框架全面性评审

你好！我需要你帮我审查 rubric_learning_v8 项目中新实现的 Atomic Check 框架设计是否全面。

## 背景

我们刚完成了 v8 架构的重构，核心变化是：
- **v7**: 使用 DP 分类（DP4/DP5/DP15 等）作为评分单位
- **v8**: 使用原子检查项（atomic checks）作为评分单位，通过隐式框架确保覆盖全面

## 你需要做什么

请按以下步骤进行全面性评审：

### 第 1 步：阅读框架设计文档

先阅读这些关键文档，理解设计思路：

1. **框架设计**
   - `docs/ATOMIC_CHECK_FRAMEWORK_DESIGN.md` - 6 维度隐式框架的完整设计
   - `docs/FRAMEWORK_INTEGRATION_SUMMARY.md` - 框架集成总结

2. **架构文档**
   - `docs/V8_ATOMIC_CHECK_ARCHITECTURE.md` - v8 整体架构
   - `docs/README_V8_ATOMIC.md` - v8 快速开始指南

3. **早期设计参考**
   - `DP_TAXONOMY_ARCHITECTURE.svg` - 早期 DP 分类体系
   - `DP_WORKFLOW_ARCHITECTURE.svg` - 早期工作流设计

### 第 2 步：检查代码实现

查看实际代码中的框架应用：

1. **SOP 文档**
   - `src/sop/atomic_check_determination.md` - Phase 0 的 SOP（包含 6 维度框架）
   - `src/sop/atomic_check_judging.md` - Phase D 的 SOP

2. **核心代码**
   - `src/atomic_checks/manager.py` - Phase 0 和 Phase D 的实现
     - 重点看 `_DETERMINE_CHECKS_PROMPT` 中的维度框架描述
   - `src/orchestrator/hep_aggregator.py` - Phase E 的 H/E/P 聚合
   - `src/orchestrator/judge_one.py` - 主编排器（v7/v8 双模式）

3. **测试**
   - `tests/test_atomic_checks.py` - 测试用例

### 第 3 步：评审维度

从以下角度评估框架的**全面性**：

#### A. 检查维度是否足够覆盖
当前的 6 个维度是：
1. 指令执行（Instruction Execution）
2. 人物自身（Person Attributes）
3. 其他实体（Other Entities）
4. 场景关系与构图（Spatial & Composition）
5. 成像质量与融合（Image Quality & Blending）
6. 输出规格（Output Specifications）

**评审问题**：
- 是否有遗漏的检查方面？
- 这 6 个维度能否覆盖图像编辑任务的所有关键质量指标？
- 维度之间是否有重叠或边界不清？

#### B. 每个维度的细分是否充分
针对每个维度，检查：
- 维度下的"检查方向"是否详尽？
- 典型检查项是否具有代表性？
- M/K/F 和 H/E/P 的配置建议是否合理？

#### C. 覆盖策略是否完整
检查 `ATOMIC_CHECK_FRAMEWORK_DESIGN.md` 中的"生成策略"部分：
- 不同指令类型的必查/可选维度是否合理？
- 是否有遗漏的常见编辑类型？
- 3-10 个检查项的数量建议是否合理？

#### D. 与早期 DP 设计的对比
对比 `DP_TAXONOMY_ARCHITECTURE.svg` 和 `DP_WORKFLOW_ARCHITECTURE.svg`：
- v8 的 6 维度是否覆盖了早期 DP 分类的所有关注点？
- 早期设计中的 DP4/DP5/DP6/DP9/DP13 能否映射到新框架？
- 是否有早期 DP 覆盖但新框架遗漏的检查点？

#### E. Prompt 的引导效果
检查 `src/atomic_checks/manager.py` 中的 `_DETERMINE_CHECKS_PROMPT`：
- 维度框架的描述是否清晰易懂？
- 覆盖策略的说明是否足够具体？
- LLM 能否根据 prompt 生成全面的检查项？

#### F. 实际场景的适应性
想象以下常见编辑场景，评估框架是否能充分覆盖：
- 添加物体（如"给人戴帽子"）
- 修改属性（如"让人微笑"、"改变衣服颜色"）
- 替换对象（如"将骑士替换为小丑"）
- 更换背景（如"替换为海滩场景"）
- 调整姿态（如"抬起手臂"）
- 多重编辑（如"加帽子 + 换背景 + 微笑"）

### 第 4 步：输出评审报告

请提供一份结构化的评审报告，包含：

1. **总体评价**（1-2 段）
   - 框架的全面性如何？
   - 是否足以支持图像编辑质量评测？

2. **发现的问题**（如有）
   - 遗漏的检查维度或检查点
   - 维度定义不清晰的地方
   - 覆盖策略的缺陷
   - Prompt 描述的改进空间

3. **具体建议**（针对每个问题）
   - 需要添加什么？
   - 需要修改什么？
   - 需要澄清什么？

4. **优先级排序**
   - 哪些问题必须立即修复？
   - 哪些可以后续优化？

## 评审标准

**"全面"的定义**：
- ✅ 能覆盖图像编辑的所有关键质量维度
- ✅ 能适应不同类型的编辑指令
- ✅ 能防止关键检查点被遗漏
- ✅ 维度边界清晰，不重叠不遗漏
- ✅ Prompt 能有效引导 LLM 生成全面的检查项

## 输出格式

请以 Markdown 格式输出评审报告，保存为 `docs/FRAMEWORK_COMPLETENESS_REVIEW.md`。

---

**项目路径**: `/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v8`

**核心问题**: 当前的 6 维度隐式框架是否足够全面，能否覆盖图像编辑质量评测的所有关键方面？

开始你的评审吧！感谢！
