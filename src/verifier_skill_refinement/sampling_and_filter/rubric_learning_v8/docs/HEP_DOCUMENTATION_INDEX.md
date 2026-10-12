# H/E/P 方法论文档索引

更新日期：2026-09-15。

本索引列出 H/E/P 分层评分方法的所有核心文档，按阅读顺序推荐。

---

## 📚 文档阅读路线图

### 第一步：理解基础框架（必读）

1. **[RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md](RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md)**
   - **内容**：H/E/P 方法的完整说明，用一个例子讲清楚
   - **关键内容**：
     - 为什么现有方案不够（第3节）
     - H→E→P 的统一主线（第5节）
     - 用同一张 DP 成绩单算完整（第5.6节）
   - **优先级**：🔴 P0 必读
   - **阅读时间**：30 分钟

### 第二步：理解理论基础（推荐）

2. **[THEORETICAL_FOUNDATION_HEP_GRPO_20260915_P0_CRITICAL.md](THEORETICAL_FOUNDATION_HEP_GRPO_20260915_P0_CRITICAL.md)**
   - **内容**：H/E/P 的理论定位与 GRPO 接入
   - **关键内容**：
     - Conjunctive feasibility + ε-lexicographic selection（第1节）
     - H/E/P 与 GRPO 的关系（第2节）
     - Constrained GRPO、MO-GRPO、GDPO 的作用（第3节）
   - **优先级**：🟡 推荐
   - **阅读时间**：20 分钟

### 第三步：理解优先级决策（核心）

3. **[PRIORITY_ANALYSIS_E_VS_P_20260915_P0_CRITICAL.md](PRIORITY_ANALYSIS_E_VS_P_20260915_P0_CRITICAL.md)** ⭐ **NEW**
   - **内容**：E vs P 优先级分析，为什么选择 E > P
   - **关键内容**：
     - 本项目的明确答案：E > P（第2节）
     - 三种可能的优先级关系对比（第3节）
     - Lexicographic Optimization 理论依据（第4节）
     - 任务类型的适配性判断（第5节）
   - **优先级**：🔴 P0 核心决策
   - **阅读时间**：25 分钟

### 第四步：理解应用场景（实施指南）

4. **[TWO_SCENARIO_USAGE_HEP_20260915_P0_CRITICAL.md](TWO_SCENARIO_USAGE_HEP_20260915_P0_CRITICAL.md)** ⭐ **NEW**
   - **内容**：H/E/P 在两种场景下的算法设计
   - **关键内容**：
     - 场景1：训练数据筛选（离线，简单）（第3节）
     - 场景2：GRPO Reward Model（在线，复杂）（第4节）
     - 防止 Reward Hacking 的关键机制（第5节）
     - 实施路线图（第6节）
   - **优先级**：🔴 P0 实施必读
   - **阅读时间**：40 分钟

### 第五步：完整设计方案（可选）

5. **[RL_RUBRIC_REDESIGN_PLAN_20260915_P0_CRITICAL.md](RL_RUBRIC_REDESIGN_PLAN_20260915_P0_CRITICAL.md)**
   - **内容**：完整的 Rubric 重设计方案
   - **优先级**：🟢 可选参考
   - **阅读时间**：60 分钟

---

## 🎯 按角色推荐阅读

### 角色1：算法工程师（实施者）

**必读**：
1. RL_RUBRIC_EXPLAINED（理解方法）
2. TWO_SCENARIO_USAGE_HEP（实施指南）
3. PRIORITY_ANALYSIS_E_VS_P（理解决策）

**可选**：
- THEORETICAL_FOUNDATION_HEP_GRPO（理论深化）

**关注重点**：
- 场景1 的代码实现（第3节）
- 场景2 的算法选择（第4.3节）
- Reward Hacking 防御（第5节）

---

### 角色2：研究员（理论验证）

**必读**：
1. THEORETICAL_FOUNDATION_HEP_GRPO（理论框架）
2. PRIORITY_ANALYSIS_E_VS_P（理论依据）
3. TWO_SCENARIO_USAGE_HEP（方法对比）

**可选**：
- RL_RUBRIC_EXPLAINED（应用背景）

**关注重点**：
- Lexicographic vs Weighted Sum（附录B）
- 实验验证方法（第7节）
- 文献引用（第7节参考文献）

---

### 角色3：产品经理（决策者）

**必读**：
1. PRIORITY_ANALYSIS_E_VS_P（核心决策）
2. RL_RUBRIC_EXPLAINED（方法说明）

**可选**：
- TWO_SCENARIO_USAGE_HEP（实施路线）

**关注重点**：
- E > P 的业务理由（第2节）
- 任务适配性判断（第5节）
- 用户验证方法（第7节）

---

## 📖 核心概念速查

| 概念 | 定义 | 详见文档 |
|------|------|---------|
| **H (Hard Gate)** | 硬性约束，一票否决 | RL_RUBRIC_EXPLAINED 第5.3节 |
| **E (Edit Quality)** | 编辑质量，主要目标 | RL_RUBRIC_EXPLAINED 第5.4节 |
| **P (Preserve Quality)** | 保持质量，次要目标 | RL_RUBRIC_EXPLAINED 第5.5节 |
| **ε_E（容差）** | E 的近优容差，建议0.5 | PRIORITY_ANALYSIS 第4.2节 |
| **Lexicographic** | 字典序优化，E优先于P | PRIORITY_ANALYSIS 第4.1节 |
| **Conjunctive Rule** | 合取规则，所有维度达标 | THEORETICAL_FOUNDATION 第1.1节 |
| **Constrained GRPO** | 约束式GRPO，处理H层 | TWO_SCENARIO_USAGE 第4.2.1节 |
| **MO-GRPO** | 多目标GRPO，解耦E和P | TWO_SCENARIO_USAGE 第4.2.2节 |
| **Reward Hacking** | 模型欺骗reward model | TWO_SCENARIO_USAGE 第5节 |

---

## 🔗 文档关系图

```
RL_RUBRIC_EXPLAINED (基础方法)
    ↓
    ├─→ THEORETICAL_FOUNDATION (理论定位)
    │       ↓
    │       └─→ Lexicographic + Conjunctive 理论
    │
    ├─→ PRIORITY_ANALYSIS_E_VS_P (优先级决策)
    │       ↓
    │       └─→ 为什么 E > P？
    │
    └─→ TWO_SCENARIO_USAGE_HEP (实施指南)
            ↓
            ├─→ 场景1：数据筛选（简单）
            └─→ 场景2：GRPO Reward（复杂）
                    ↓
                    └─→ Constrained GRPO + MO-GRPO
```

---

## 📝 关键决策记录

| 决策 | 结论 | 依据文档 |
|------|------|---------|
| **E vs P 优先级** | **E > P** | PRIORITY_ANALYSIS 第2节 |
| **ε_E 数值** | **0.5**（10分制的5%） | PRIORITY_ANALYSIS 第4.2节 |
| **场景1 方法** | **直接 Lexicographic** | TWO_SCENARIO_USAGE 第3.2节 |
| **场景2 方法（短期）** | **方案A：Lexicographic Reward** | TWO_SCENARIO_USAGE 第4.3节 |
| **场景2 方法（长期）** | **方案B：MO-GRPO** | TWO_SCENARIO_USAGE 第4.3节 |
| **H层处理** | **Cost function（Constrained GRPO）** | TWO_SCENARIO_USAGE 第5.1节 |

---

## 🚀 快速开始

**如果你只有30分钟**：
1. 读 RL_RUBRIC_EXPLAINED 第5节（H→E→P主线）
2. 读 TWO_SCENARIO_USAGE 第1节（场景区分）
3. 读 PRIORITY_ANALYSIS 第2节（E > P 理由）

**如果你只有10分钟**：
1. 读 PRIORITY_ANALYSIS 第2节（E > P 理由）
2. 读 TWO_SCENARIO_USAGE 第1.1节（场景对比表）

**如果你要实施**：
1. 场景1：读 TWO_SCENARIO_USAGE 第3节，直接用代码
2. 场景2：读 TWO_SCENARIO_USAGE 第4节，选择方案A或B

---

## ❓ 常见问题

### Q1: 为什么不用简单的加权平均？

**A**: 加权平均允许高P补偿低E，违背"编辑成功是首要"的原则。详见 PRIORITY_ANALYSIS 附录B。

### Q2: ε_E = 0.5 是怎么定的？

**A**: 基于测量误差、人类感知阈值（JND）、Pareto局部优化三个理论依据。详见 PRIORITY_ANALYSIS 第4.2节。

### Q3: 场景1和场景2能用同一套代码吗？

**A**: 不能。场景1可以任意复杂，场景2需要防御reward hacking。详见 TWO_SCENARIO_USAGE 第1.1节。

### Q4: 如果任务需要P > E怎么办？

**A**: 本项目不涉及。如果确实需要，参考 PRIORITY_ANALYSIS 第5.3节的判断标准。

### Q5: Constrained GRPO 和 MO-GRPO 有什么区别？

**A**: 
- Constrained GRPO：处理硬约束（H层）
- MO-GRPO：处理多目标（E和P）
- 两者可以组合使用

详见 TWO_SCENARIO_USAGE 第4.2节。

---

## 📊 文档统计

| 文档 | 字数 | 章节数 | 代码示例 | 优先级 |
|------|------|--------|---------|--------|
| RL_RUBRIC_EXPLAINED | ~8k | 8 | 5 | P0 |
| THEORETICAL_FOUNDATION | ~3k | 5 | 3 | P1 |
| PRIORITY_ANALYSIS | ~7k | 7 | 8 | P0 |
| TWO_SCENARIO_USAGE | ~12k | 7 | 15+ | P0 |
| **总计** | **~30k** | **27** | **31+** | - |

---

## 🔄 文档更新记录

| 日期 | 文档 | 更新内容 |
|------|------|---------|
| 2026-09-15 | PRIORITY_ANALYSIS | ⭐ 新增：E vs P 完整分析 |
| 2026-09-15 | TWO_SCENARIO_USAGE | ⭐ 新增：两场景算法设计 |
| 2026-09-15 | THEORETICAL_FOUNDATION | 初版完成 |
| 2026-09-15 | RL_RUBRIC_EXPLAINED | 初版完成 |

---

**维护者**：Rubric Learning 团队  
**联系方式**：[项目仓库](rubric_learning_v8/)  
**最后更新**：2026-09-15
