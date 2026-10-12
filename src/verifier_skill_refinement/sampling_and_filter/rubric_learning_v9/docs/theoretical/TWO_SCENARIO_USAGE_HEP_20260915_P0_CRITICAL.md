# H/E/P 方法的两种应用场景与算法设计

更新日期：2026-09-15。优先级：P0（最高）。

本文记录 H/E/P 分层评分规则在两种不同场景下的应用方式、算法设计差异、以及针对性的防御机制。这是指导实际实现的关键文档。

---

## 目录

1. [核心区分：两种场景的本质差异](#1-核心区分两种场景的本质差异)
2. [E > P 的理论依据与任务适配性](#2-e--p-的理论依据与任务适配性)
3. [场景1：训练数据合成与筛选](#3-场景1训练数据合成与筛选)
4. [场景2：GRPO Reward Model](#4-场景2grpo-reward-model)
5. [防止 Reward Hacking 的关键机制](#5-防止-reward-hacking-的关键机制)
6. [实施路线图](#6-实施路线图)
7. [参考文献](#7-参考文献)

---

## 1. 核心区分：两种场景的本质差异

H/E/P 评分聚合方法在本项目中有**两种截然不同的使用场景**，它们的算法要求和风险模式完全不同：

### 1.1 场景对比表

| 维度 | 场景1：数据筛选（Offline） | 场景2：GRPO Reward（Online） |
|------|---------------------------|----------------------------|
| **目标** | 从生成候选中选出最优图像作为训练数据 | 训练过程中为生成图打分，指导策略更新 |
| **执行时机** | 训练数据准备阶段（离线） | 模型训练循环内部（在线） |
| **输入** | 固定的 N 个候选图像 | 策略动态生成的图像 |
| **输出** | 1 个最优候选（或 top-K） | 标量 reward 或多维 reward 信号 |
| **规则复杂度** | ✅ 可以任意复杂（if-else 分支） | ⚠️ 需要转换为连续/可学习的信号 |
| **可微分要求** | ❌ 不需要 | ⚠️ 需要提供稳定的梯度信号 |
| **Reward Hacking** | ❌ 不存在（不在训练 loop） | ✅ **主要风险**！模型会主动优化 |
| **评估稳定性** | ✅ 可以多次评估、人工复核 | ⚠️ 必须实时计算，要求高效稳定 |
| **失败处理** | ✅ 可以直接丢弃 | ⚠️ 需要提供惩罚信号而非直接丢弃 |

### 1.2 为什么需要区分

**关键洞察**：场景1 是**使用 H/E/P 选择**，场景2 是**用 H/E/P 训练**。

- **场景1**：评估器不会被优化 → 规则可以任意复杂 → 直接用 Lexicographic
- **场景2**：生成器主动优化 reward → 模型会找漏洞 → 需要防御性设计

这类似于：
- 场景1 = 用考试选拔学生（考试规则固定）
- 场景2 = 用考试训练学生（学生会针对考试规则学习）

---

## 2. E > P 的理论依据与任务适配性

### 2.1 项目需求分析

**明确的业务需求**：
> "目前主要都是人像编辑，最重要的是要按照指令编辑成功，在这个基础上，要尽可能改动小。"

这直接决定了优先级顺序：

```
Priority 0: Q/H（底线约束）
Priority 1: E（编辑质量）← 最重要
Priority 2: P（保持质量）← 次要目标
```

### 2.2 理论框架：Lexicographic Optimization

这正是 **Lexicographic Multi-Objective Optimization** 的标准应用场景。

#### 定义（Lexicographic Ordering）

给定目标函数序列 \( (f_1, f_2, \ldots, f_k) \)，方案 \(x\) 优于 \(y\) 当且仅当：

\[
\exists i: f_i(x) > f_i(y) \land \forall j < i: f_j(x) = f_j(y)
\]

即：先比较 \(f_1\)，若相等再比较 \(f_2\)，依此类推。

#### 本项目的映射

\[
\begin{aligned}
f_0 &= \text{feasibility}(Q/H) \quad &\text{（可行性，二值）} \\
f_1 &= E \quad &\text{（编辑质量，主目标）} \\
f_2 &= P \quad &\text{（保持质量，次目标）}
\end{aligned}
\]

### 2.3 Thresholded Lexicographic Ordering

实际应用中使用带容差的变种（更实用）：

\[
\begin{aligned}
C_H &= \{j : \text{所有 H 约束满足}\} \\
E_{\max} &= \max_{j \in C_H} E_j \\
C_E &= \{j \in C_H : E_j \geq E_{\max} - \epsilon_E\} \\
W &= \arg\max_{j \in C_E} P_j
\end{aligned}
\]

**\(\epsilon_E\) 的理论依据**：

1. **测量误差**：评分噪声可能导致 \(E_j = 8.5\) 和 \(E_k = 8.49\) 的差异无意义
2. **人类感知阈值（JND）**：小于 Just Noticeable Difference 的差异人类无法分辨
3. **Pareto 局部优化**：避免因微小 E 差异而忽略明显更好的 P

**参考文献**：[Thresholded Lexicographic Ordered Multiobjective RL (2024)](https://arxiv.org/html/2408.13493v1)

### 2.4 为什么不是 P > E？

**P > E 适用的场景**（本项目**不属于**）：
- 证件照、身份验证：身份保持 >> 编辑效果
- 珍贵照片修复：保真性 >> 修复质量
- 医学图像：诊断准确性 >> 视觉美观

**E > P 适用的场景**（本项目**属于**）：
- 指令式创意编辑：用户期望看到明显改变
- 图像生成任务：生成效果 >> 参考图保持
- 用户主动发起编辑：编辑不到位 = 产品无用

**关键判断**：
```python
if user_initiates_edit():
    # 用户想要改变，编辑效果是首要期望
    return "E > P"
else:
    # 自动处理或保护场景
    return "P > E"
```

### 2.5 为什么不是 Pareto 前沿？

Pareto 方法适用于**目标可以相互权衡**的场景。但本项目明确：

> "编辑成功是必须的，保持质量是在此基础上的优化"

这是**不可比拟的优先级差异**（incomparable priority），不是可权衡的目标。

**反例**：如果用 Pareto，可能出现：
```
候选A: E=6.0, P=10.0 ← Pareto最优
候选B: E=9.0, P=8.0  ← Pareto最优

Pareto方法：A和B都是"最优"，无法选择
Lexicographic：B明显更优（E更重要）
```

---

## 3. 场景1：训练数据合成与筛选

### 3.1 场景描述

**工作流程**：
```python
# 伪代码
for prompt in prompts:
    # 1. 先进模型生成大量候选
    candidates = advanced_model.generate(prompt, n=100)
    
    # 2. 评估所有候选的 H/E/P
    scores = []
    for img in candidates:
        h_pass, e_score, p_score = evaluate_HEP(img, prompt)
        scores.append({'img': img, 'H': h_pass, 'E': e_score, 'P': p_score})
    
    # 3. 应用 H→E→P 选择规则
    winner = select_by_lexicographic(scores)
    
    # 4. 加入训练数据集
    training_data.append((prompt, winner))
```

**关键特点**：
- ✅ 评估发生在**训练数据准备阶段**，与模型训练解耦
- ✅ 评估器（H/E/P 规则）**不会被模型优化**
- ✅ 可以使用**任意复杂的规则**（if-else, 人工复核）
- ✅ **没有 reward hacking 风险**

### 3.2 算法设计：直接 Lexicographic

```python
def select_for_training_data(candidates: List[Image], 
                             prompt: str,
                             epsilon_E: float = 0.5) -> Image:
    """
    场景1：离线数据筛选
    
    直接使用 Thresholded Lexicographic 规则，无需考虑可微分性或 hacking
    """
    results = []
    for img in candidates:
        # 评估 H/E/P
        h_pass, e_score, p_score, details = evaluate_HEP(img, prompt)
        results.append({
            'image': img,
            'H': h_pass,
            'E': e_score,
            'P': p_score,
            'details': details
        })
    
    # Step 1: H 层筛选（硬约束）
    C_H = [r for r in results if r['H']]
    
    if not C_H:
        # 所有候选都不合格
        logger.warning(f"No feasible candidate for prompt: {prompt}")
        return None  # 或触发重新生成
    
    # Step 2: E 层筛选（主目标，带容差）
    E_max = max(r['E'] for r in C_H)
    C_E = [r for r in C_H if r['E'] >= E_max - epsilon_E]
    
    logger.info(f"E_max={E_max:.2f}, kept {len(C_E)}/{len(C_H)} candidates")
    
    # Step 3: P 层选择（次目标）
    winner = max(C_E, key=lambda r: r['P'])
    
    logger.info(f"Selected: E={winner['E']:.2f}, P={winner['P']:.2f}")
    
    return winner['image']
```

### 3.3 可选的增强策略

#### 3.3.1 Top-K 返回（多样性）

```python
def select_top_k(candidates, prompt, k=3, epsilon_E=0.5):
    """返回多个近优候选，增加训练数据多样性"""
    C_H = [r for r in results if r['H']]
    E_max = max(r['E'] for r in C_H)
    C_E = [r for r in C_H if r['E'] >= E_max - epsilon_E]
    
    # 按 P 排序，取 top-k
    C_E_sorted = sorted(C_E, key=lambda r: r['P'], reverse=True)
    return [r['image'] for r in C_E_sorted[:k]]
```

#### 3.3.2 人工审核触发

```python
def select_with_review(candidates, prompt, epsilon_E=0.5):
    """当结果不确定时触发人工审核"""
    winner = select_for_training_data(candidates, prompt, epsilon_E)
    
    # 触发条件
    if winner['E'] < 7.0 or winner['P'] < 7.0:
        # E 或 P 偏低，需要人工确认
        return manual_review([winner] + sample(C_E, k=2))
    
    return winner
```

#### 3.3.3 失败分析与重试

```python
def select_with_retry(candidates, prompt, max_retries=2):
    """当所有候选都不合格时，调整生成参数重试"""
    winner = select_for_training_data(candidates, prompt)
    
    if winner is None and max_retries > 0:
        # 分析失败原因
        failure_reasons = analyze_failures(candidates, prompt)
        
        # 调整生成参数
        adjusted_params = adjust_generation_params(failure_reasons)
        
        # 重新生成
        new_candidates = advanced_model.generate(
            prompt, 
            n=100, 
            **adjusted_params
        )
        
        return select_with_retry(new_candidates, prompt, max_retries-1)
    
    return winner
```

### 3.4 实施要点

**场景1 的关键**：
1. ✅ **直接使用你们现有的 H→E→P 规则**，无需修改
2. ✅ 可以使用**复杂判断逻辑**（人工规则、多模型投票）
3. ✅ 阈值可以**根据 prompt 类型动态调整**
4. ✅ 支持**人工审核和反馈循环**
5. ✅ **不用担心 reward hacking**

**不需要做的事**：
- ❌ 不需要转换为标量 reward
- ❌ 不需要考虑可微分性
- ❌ 不需要防御性设计
- ❌ 不需要 Lagrangian 或约束优化

**这个场景的实现已经足够好，无需大改。**

---

## 4. 场景2：GRPO Reward Model

### 4.1 场景描述

**工作流程**：
```python
# 伪代码
for iteration in range(training_iterations):
    # 1. 当前策略生成一组图像
    images = policy.generate(prompt, group_size=8)  # GRPO 需要 group
    
    # 2. Reward model 评分
    rewards = reward_model(images, prompt)  # 需要返回可学习的信号
    
    # 3. GRPO 计算 advantage 并更新策略
    advantages = compute_group_advantage(rewards)
    policy.update(advantages)
    
    # 4. 策略会主动优化 reward！
    # 如果 reward 设计不当，模型会找到"作弊"方法（reward hacking）
```

**关键挑战**：
- ⚠️ **Reward Hacking**：模型会学会欺骗 reward model
- ⚠️ **Constraint Violation**：H 层约束可能被忽略
- ⚠️ **Multi-Objective Conflict**：E 和 P 可能相互干扰
- ⚠️ **需要连续信号**：GRPO 需要可学习的 reward，不能只是 pass/fail

### 4.2 核心文献与理论基础

#### 4.2.1 Constrained GRPO

**[Constrained Group Relative Policy Optimization (Feb 2026)](https://arxiv.org/html/2602.05863v4)**

**核心贡献**：
- 将**约束**表示为 indicator cost function
- 通过 Lagrangian 方法优化 constraint violation rate
- 在保证约束的前提下最大化 reward

**本项目映射**：
```python
# H 层（硬约束）→ Cost function
def cost_function(image, prompt):
    h_checks = evaluate_hard_gate(image, prompt)
    # 返回二值：违反=1，满足=0
    return 1 if any(not check['pass'] for check in h_checks) else 0

# E/P → Reward function  
def reward_function(image, prompt):
    if cost_function(image, prompt) == 1:
        return -10.0  # 大幅惩罚（但不是-inf，保持可学习）
    else:
        e_score, p_score = evaluate_EP(image, prompt)
        return e_score + 0.01 * p_score  # E 主导，P 辅助
```

**Constrained GRPO 的数学形式**：

\[
\max_\pi \mathbb{E}_\pi[r(x)] \quad \text{s.t.} \quad \mathbb{E}_\pi[c(x)] \leq \delta
\]

其中：
- \(r(x)\)：reward（E/P 的组合）
- \(c(x)\)：cost（H 层违反）
- \(\delta\)：允许的最大违反率（如 5%）

**Lagrangian 方法**：

\[
\mathcal{L}(\pi, \lambda) = \mathbb{E}_\pi[r(x)] - \lambda (\mathbb{E}_\pi[c(x)] - \delta)
\]

在训练中动态调整 \(\lambda\)：
- 如果违反率 > \(\delta\)，增加 \(\lambda\)（增强惩罚）
- 如果违反率 < \(\delta\)，减少 \(\lambda\)（允许更多探索）

#### 4.2.2 MO-GRPO

**[MO-GRPO: Mitigating Reward Hacking on Multi-Objective Problems (Sep 2025)](https://arxiv.org/pdf/2509.22047.pdf)**

**核心贡献**：
- **分别计算 E 和 P 的 advantage**，不要 naive 地加权求和
- 通过**解耦 reward components**防止模型利用相关性 hack
- "evenly distributing correlations among reward components"

**关键洞察**：
```python
# ❌ 错误做法（易被 hack）
reward = w_E * E_score + w_P * P_score
# 问题：模型可能找到"同时提高 E 和 P 的捷径"，而不是真正改进

# ✅ MO-GRPO 做法
# 1. 分别对 E 和 P 计算 group advantage
adv_E = (E_i - mean(E_group)) / std(E_group)
adv_P = (P_i - mean(P_group)) / std(P_group)

# 2. 解耦更新或 Lexicographic 组合
combined_adv = lexicographic_combine(adv_E, adv_P)
```

**MO-GRPO 的优势**：
- ✅ E 和 P 的 improvement 不能互相"借用"
- ✅ 强制模型在 E 和 P 上都要改进
- ✅ 防止模型只优化其中一个维度

#### 4.2.3 Reward Hacking in T2I RL

**[Understanding Reward Hacking in Text-to-Image RL (Jan 2026)](https://arxiv.org/pdf/2601.03468v1)**

**关键发现**：
1. **Reward variance 是 hacking 的信号**：
   - 训练后期 reward 突然上升但质量下降 → hack 信号
   
2. **Common failure modes**：
   - Artifact-prone generation（生成伪影但 reward 高）
   - Overfitting to reward model's blind spots
   
3. **Prevention strategies**：
   - **Artifact reward model**：专门的伪影检测器
   - **Ensemble of reward models**：多个 model 投票
   - **Image-space constraints**：显式约束（对应 H 层）

### 4.3 算法设计：两种方案对比

#### 方案A：Lexicographic Reward（简单，推荐起步）

**核心思想**：将 Lexicographic H→E→P 转换为单一标量 reward，保持优先级。

```python
class LexicographicRewardModel:
    """
    方案A：将 H→E→P 转换为标量 reward
    
    理论依据：使用足够大的系数编码 Lexicographic 优先级
    """
    
    def __init__(self, 
                 penalty_H=-10.0,  # H 违反的惩罚
                 weight_P=0.01):   # P 的权重（远小于 E）
        self.penalty_H = penalty_H
        self.weight_P = weight_P
    
    def compute_reward(self, image, prompt):
        """计算标量 reward"""
        # 1. 评估 H/E/P
        h_pass, e_score, p_score, details = evaluate_HEP(image, prompt)
        
        # 归一化到 [0, 1]
        e_norm = e_score / 10.0
        p_norm = p_score / 10.0
        
        # 2. Lexicographic 编码
        if not h_pass:
            # H 违反：大幅惩罚
            return self.penalty_H
        else:
            # H 通过：E 为主，P 为辅
            # weight_P 足够小，确保 E 的差异总是主导
            return e_norm + self.weight_P * p_norm
    
    def compute_batch(self, images, prompts):
        """批量计算（GRPO 需要）"""
        return [self.compute_reward(img, p) for img, p in zip(images, prompts)]
```

**weight_P 的选择**：

关键约束：**P 的最大贡献 < E 的最小可分辨差异**

```python
# E 的最小可分辨差异（JND）
min_E_diff = 0.5 / 10.0  # 0.05

# P 的最大可能差异
max_P_diff = 1.0  # (10 - 0) / 10

# 因此 weight_P 应满足：
# weight_P * max_P_diff < min_E_diff
# weight_P * 1.0 < 0.05
# weight_P < 0.05

# 保守选择
weight_P = 0.01  # 1% 权重
```

**这保证了**：
- 即使 \(P_i = 10.0, P_j = 0.0\)（最大差异），贡献也只有 0.01
- 而 \(E_i = 8.0, E_j = 7.5\) 的差异是 0.05 > 0.01
- 因此 E 的优先级得到保证

#### 方案B：MO-GRPO（Robust，推荐长期）

**核心思想**：完全解耦 E 和 P，分别计算 advantage，然后 Lexicographic 组合。

```python
class MO_HEP_RewardModel:
    """
    方案B：MO-GRPO 风格，解耦 E 和 P
    
    理论依据：MO-GRPO (arXiv:2509.22047)
    """
    
    def compute_reward_and_cost(self, image, prompt):
        """返回 cost 和分离的 reward"""
        h_pass, e_score, p_score, details = evaluate_HEP(image, prompt)
        
        # Cost function（用于 Constrained GRPO）
        cost = 0 if h_pass else 1
        
        # Reward components（分离的）
        if not h_pass:
            # H 违反：两个 reward 都惩罚
            reward_E = -10.0
            reward_P = -10.0
        else:
            # H 通过：正常计算
            reward_E = e_score / 10.0  # [0, 1]
            reward_P = p_score / 10.0
        
        return {
            'cost': cost,
            'reward_E': reward_E,
            'reward_P': reward_P,
            'details': details,
        }
    
    def compute_mo_grpo_advantage(self, group_results):
        """
        MO-GRPO 风格的 advantage 计算
        
        关键：E 和 P 分别 normalize，然后 Lexicographic 组合
        """
        # 提取 cost 和 rewards
        costs = [r['cost'] for r in group_results]
        rewards_E = [r['reward_E'] for r in group_results]
        rewards_P = [r['reward_P'] for r in group_results]
        
        # 1. Constrained GRPO：处理 cost
        constraint_penalty = self._compute_constraint_penalty(costs)
        
        # 2. 分别计算 E 和 P 的 group advantage
        # 关键：不要混在一起！
        if np.std(rewards_E) > 1e-6:
            adv_E = (np.array(rewards_E) - np.mean(rewards_E)) / np.std(rewards_E)
        else:
            adv_E = np.zeros_like(rewards_E)  # 零方差，无信号
        
        if np.std(rewards_P) > 1e-6:
            adv_P = (np.array(rewards_P) - np.mean(rewards_P)) / np.std(rewards_P)
        else:
            adv_P = np.zeros_like(rewards_P)
        
        # 3. Lexicographic 组合 advantage
        combined_adv = []
        for i in range(len(group_results)):
            if costs[i] == 1:
                # H 违反：大幅负 advantage
                combined_adv.append(-10.0)
            elif abs(adv_E[i]) > 0.5:
                # E 的 advantage 明显：只用 E
                combined_adv.append(adv_E[i])
            else:
                # E 接近：考虑 P
                combined_adv.append(adv_E[i] + 0.1 * adv_P[i])
        
        return np.array(combined_adv), constraint_penalty
    
    def _compute_constraint_penalty(self, costs):
        """Lagrangian 约束惩罚"""
        violation_rate = np.mean(costs)
        target_rate = 0.05  # 允许 5% 违反率
        
        if violation_rate > target_rate:
            # 超出目标，增加惩罚
            return -10.0 * (violation_rate - target_rate)
        else:
            return 0.0
```

**MO-GRPO 的优势**：
1. ✅ **防止 reward hacking**：E 和 P 不能互相"借用"
2. ✅ **保持 Lexicographic 优先级**：通过组合 advantage 实现
3. ✅ **处理零方差**：当所有图都通过/失败时有 fallback
4. ✅ **显式约束**：Constrained GRPO 的 cost function

### 4.4 实施建议

#### 阶段1：基础版（方案A）

```python
# 1. 实现 Lexicographic Reward
reward_model = LexicographicRewardModel(
    penalty_H=-10.0,
    weight_P=0.01
)

# 2. 在 GRPO 中使用
for iteration in training:
    images = policy.generate(prompt, group_size=8)
    rewards = [reward_model.compute_reward(img, prompt) for img in images]
    policy.update_grpo(rewards)

# 3. 监控指标
monitor_metrics(iteration, rewards, images)
```

#### 阶段2：增强版（方案B）

```python
# 1. 实现 MO-GRPO
reward_model = MO_HEP_RewardModel()

# 2. 在 Constrained GRPO 中使用
for iteration in training:
    images = policy.generate(prompt, group_size=8)
    
    # 计算 cost 和 rewards
    results = [reward_model.compute_reward_and_cost(img, prompt) 
               for img in images]
    
    # MO-GRPO advantage 计算
    advantages, constraint_penalty = reward_model.compute_mo_grpo_advantage(results)
    
    # 更新策略
    policy.update_constrained_grpo(advantages, constraint_penalty)
    
    # 监控
    monitor_metrics_mo(iteration, results, images)
```

---

## 5. 防止 Reward Hacking 的关键机制

基于最新文献，以下是**必须实施**的防御机制：

### 5.1 H 层作为 Hard Constraint（最重要）

**原则**：不要只给负 reward，要用 Constrained GRPO 的 cost function。

```python
# ❌ 错误做法（易被 hack）
def reward(image):
    if violates_H(image):
        return -5.0  # 只是惩罚，模型可能学会权衡
    else:
        return compute_E_P(image)

# ✅ 正确做法（Constrained GRPO）
def reward_and_cost(image):
    cost = 1 if violates_H(image) else 0
    reward = compute_E_P(image) if cost == 0 else -10.0
    return reward, cost

# Lagrangian 优化：max reward s.t. E[cost] ≤ δ
```

**理论依据**：
- 简单惩罚：模型可能学会"用高 E/P 补偿 H 违反"
- Cost constraint：显式优化违反率，有理论保证

### 5.2 Artifact Detector（伪影检测器）

参考 [Understanding Reward Hacking in T2I RL](https://arxiv.org/pdf/2601.03468v1)：

```python
def enhanced_hard_gate(image, prompt):
    """增强的 H 层：加入伪影检测"""
    # 1. 原有的 H 检查
    h_checks = evaluate_identity_skincolor_etc(image, prompt)
    
    # 2. 新增：伪影检测（专门防 reward hacking）
    artifact_score = artifact_detector(image)
    if artifact_score > ARTIFACT_THRESHOLD:
        h_checks.append({
            'name': 'artifact_free',
            'pass': False,
            'reason': f'detected_artifacts_score={artifact_score:.2f}',
            'quality_score': 0,
        })
    
    # 3. 新增：reward model 置信度检查
    confidence = reward_model_confidence(image)
    if confidence < CONFIDENCE_THRESHOLD:
        h_checks.append({
            'name': 'high_confidence',
            'pass': False,
            'reason': f'low_confidence={confidence:.2f}',
            'quality_score': 0,
        })
    
    return all(check['pass'] for check in h_checks), h_checks
```

**Artifact Detector 的训练**：
```python
# 收集 training 过程中 reward 高但质量差的图像
artifact_dataset = collect_high_reward_low_quality_images(training_history)

# 训练专门的伪影检测器
artifact_detector = train_binary_classifier(
    positive_samples=artifact_dataset,  # 有伪影
    negative_samples=clean_dataset,     # 无伪影
)
```

### 5.3 Monitor Reward Variance（实时检测）

```python
class RewardHackingDetector:
    """实时检测 reward hacking 信号"""
    
    def __init__(self, window_size=100):
        self.reward_history = deque(maxlen=window_size)
        self.quality_history = deque(maxlen=window_size)
    
    def update(self, rewards, human_quality_scores):
        """每个 iteration 更新"""
        self.reward_history.extend(rewards)
        self.quality_history.extend(human_quality_scores)
    
    def detect_hacking(self, iteration):
        """检测是否出现 reward hacking"""
        if len(self.reward_history) < 50:
            return False  # 数据不足
        
        # 1. Reward 方差突然增大
        recent_var = np.var(list(self.reward_history)[-20:])
        baseline_var = np.var(list(self.reward_history)[:-20])
        
        if recent_var > 2 * baseline_var:
            logger.warning(f"Iter {iteration}: Reward variance spike! "
                          f"{baseline_var:.3f} -> {recent_var:.3f}")
            return True
        
        # 2. Reward 上升但 human quality 下降
        recent_reward = np.mean(list(self.reward_history)[-20:])
        recent_quality = np.mean(list(self.quality_history)[-20:])
        baseline_reward = np.mean(list(self.reward_history)[:-20])
        baseline_quality = np.mean(list(self.quality_history)[:-20])
        
        if recent_reward > baseline_reward and recent_quality < baseline_quality:
            logger.warning(f"Iter {iteration}: Reward↑ but quality↓! "
                          f"Possible hacking.")
            return True
        
        return False
```

### 5.4 Ensemble Reward Models

```python
class EnsembleRewardModel:
    """多个独立训练的 reward model 投票"""
    
    def __init__(self, models: List[RewardModel]):
        self.models = models
    
    def compute_reward(self, image, prompt):
        """使用 median 聚合（比 mean 更 robust）"""
        rewards = [model.compute_reward(image, prompt) for model in self.models]
        return np.median(rewards)  # Median 对异常值鲁棒
```

**为什么用 median 而不是 mean**：
- Mean：一个被 hack 的 model 会拉高平均值
- Median：需要多数 model 被 hack 才能影响结果

### 5.5 定期人工审核

```python
def periodic_human_evaluation(iteration, policy, n_samples=50):
    """定期人工评估，检测 reward hacking"""
    if iteration % 100 != 0:
        return
    
    # 1. 生成样本
    samples = []
    for _ in range(n_samples):
        prompt = sample_from_dataset()
        image = policy.generate(prompt)
        reward = reward_model.compute_reward(image, prompt)
        samples.append({'prompt': prompt, 'image': image, 'reward': reward})
    
    # 2. 人工打分
    human_scores = human_evaluation_interface(samples)
    
    # 3. 计算 reward-quality 相关性
    rewards = [s['reward'] for s in samples]
    correlation = np.corrcoef(rewards, human_scores)[0, 1]
    
    logger.info(f"Iter {iteration}: Reward-Quality correlation = {correlation:.3f}")
    
    if correlation < 0.7:
        logger.warning("Low correlation! Possible reward hacking.")
        # 触发 intervention：调整 reward model 或 constraints
```

---

## 6. 实施路线图

### Phase 1：场景1 基础实现（Week 1-2）

**目标**：完成数据筛选流程

```
✅ 实现 select_for_training_data() 函数
✅ 调优 Q/H 阈值和 ε_E
✅ 在小规模数据集上验证
✅ 人工审核 top 候选
```

**交付物**：
- 筛选后的训练数据集（1000+ samples）
- 阈值敏感性分析报告

### Phase 2：场景2 基础版（Week 3-4）

**目标**：实现简单的 GRPO reward

```
✅ 实现 LexicographicRewardModel（方案A）
✅ 在小规模 GRPO 训练上测试
✅ 监控 H 违反率、E/P 分数
✅ 检测是否出现 reward hacking
```

**交付物**：
- GRPO 训练脚本
- Reward 和质量监控 dashboard

### Phase 3：场景2 增强版（Week 5-6）

**目标**：实现 MO-GRPO 和防御机制

```
✅ 实现 MO_HEP_RewardModel（方案B）
✅ 实现 Artifact Detector
✅ 实现 RewardHackingDetector
✅ 对比方案A 和方案B 的效果
```

**交付物**：
- 完整的 Constrained MO-GRPO 实现
- Reward hacking 检测和防御系统

### Phase 4：验证与迭代（Week 7-8）

**目标**：验证方法有效性

```
✅ 大规模 GRPO 训练
✅ 人工评估生成质量
✅ 对比 baseline（无 H/E/P 的方法）
✅ 撰写技术报告
```

**交付物**：
- 训练好的策略模型
- 人工评估报告
- 方法对比分析

---

## 7. 参考文献

### 核心理论

1. **Lexicographic Optimization**
   - [Lexicographic Multi-Objective Reinforcement Learning (IJCAI 2023)](https://arxiv.org/html/2212.13769v1)
   - [Thresholded Lexicographic Ordered Multiobjective RL (2024)](https://arxiv.org/html/2408.13493v1)

2. **Conjunctive Screening**
   - [A Choice Model with Conjunctive, Disjunctive, and Compensatory Screening Rules](https://www.researchgate.net/publication/227442339_A_Choice_Model_with_Conjunctive_Disjunctive_and_Compensatory_Screening_Rules)
   - [Efficient Choice Designs for a Consider-Then-Choose Model](https://pubsonline.informs.org/doi/10.1287/mksc.1100.0629)

### GRPO 相关

3. **Constrained GRPO**
   - [Constrained Group Relative Policy Optimization (Feb 2026)](https://arxiv.org/html/2602.05863v4)

4. **MO-GRPO**
   - [MO-GRPO: Mitigating Reward Hacking on Multi-Objective Problems (Sep 2025)](https://arxiv.org/pdf/2509.22047.pdf)

5. **Reward Hacking in T2I**
   - [Understanding Reward Hacking in Text-to-Image RL (Jan 2026)](https://arxiv.org/pdf/2601.03468v1)
   - [Reinforcing Diffusion Models without Reward Hacking (Dec 2025)](https://arxiv.org/abs/2512.24138)

### 其他

6. **ELECTRE Veto Threshold**
   - [The ELECTRE family (member of the Outranking methods)](http://www1.aegean.gr/environment/energy/mcda/library/The%20ELECTRE%20family.pdf)

7. **Feasible-First Optimization**
   - [Feasible-First Exploration for Constrained ML Deployment](https://arxiv.org/html/2604.25073)

---

## 附录：符号表

| 符号 | 含义 |
|-----|------|
| \(H, E, P\) | Hard gate, Edit quality, Preserve quality |
| \(C_H, C_E\) | H 层通过的候选集，E 层通过的候选集 |
| \(\epsilon_E\) | E 的近优容差（建议 0.5） |
| \(c(x)\) | Cost function（H 违反=1，满足=0） |
| \(r(x)\) | Reward function（E 和 P 的组合） |
| \(\delta\) | 允许的最大 H 违反率（如 5%） |
| \(\lambda\) | Lagrangian 乘子（动态调整） |
| \(\text{adv}_E, \text{adv}_P\) | E 和 P 的 group advantage |

---

**文档版本**：v1.0  
**最后更新**：2026-09-15  
**审核状态**：待团队讨论  
**下一步行动**：实施 Phase 1（场景1 基础实现）
