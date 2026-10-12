# H/E/P Rubric 的理论定位与 GRPO 接入

更新日期：2026-09-15。优先级：P0（最高）。

本文记录 H/E/P 分层评分规则与强化学习训练之间的理论关系。它用于指导后续 rubric、reward 和 GRPO 设计，不表示当前实现已经完成或已经得到实证证明。

## 1. 先区分三个层次

### 1.1 Rubric 与候选选择规则

H/E/P 首先是一种候选评价和选择规则，不是 RL 算法本身。对候选图 (j)，先用 Q/H 检查项定义可行域：

\[
C=\{j:\text{所有适用的 Q/H 硬约束均满足}\}.
\]

然后计算编辑质量和保持质量：

\[
E_j=\operatorname{mean}_{k\in G_E}s_{j,k},\qquad
P_j=\operatorname{mean}_{k\in G_P}s_{j,k}.
\]

在可行候选中，先保留编辑质量接近最大值的候选：

\[
C_E=\{j\in C:E_j\geq E_{\max}-\epsilon_E\},
\]

最后选择保持质量最高者：

\[
W=\operatorname*{arg\,max}_{j\in C_E}P_j.
\]

因此，最准确的名称是：

> **合取式可行性约束下的带容差字典序多准则选择**（conjunctive feasibility screening + ε-lexicographic multi-criteria selection）。

其中：

- Q/H 是硬约束、可行性条件或最低可接受水平；
- E/P 是可行域内的质量目标；
- E 优先于 P；
- ε_E 是 E 的近优容差。

当 ε_E=0 时，这是可行域内的严格字典序最大化；当 ε_E>0 时，是带容差的近似字典序选择。它不是普通加权平均，也不是 Pareto 前沿计算。E/P 各自内部的等权平均，只是层内的补偿性聚合。

### 1.2 RL 的数学 formulation

只有当上述规则被用于训练生成策略时，才进入 constrained MDP、Lagrangian policy optimization 或 constrained multi-objective RL 的范畴。可以定义：

\[
c_Q=\mathbf{1}[Q\text{ 层失败}],\qquad
c_H=\mathbf{1}[H\text{ 层失败}],\qquad
r_E=E,\qquad r_P=P.
\]

一种约束多目标 formulation 是：

\[
\max_\pi \;\mathbb{E}_\pi[r_E+\alpha r_P]
\]

满足：

\[
\mathbb{E}_\pi[c_Q]\leq\delta_Q,\qquad
\mathbb{E}_\pi[c_H]\leq\delta_H.
\]

这可以称为：

> **带字典序偏好的约束多目标强化学习**（constrained multi-objective RL with lexicographic preferences），或 **constrained MDP with lexicographic preferences**。

但需要注意：Lagrangian 通常约束的是策略分布下的期望成本。它不能自动保证每一张生成图都满足 H/Q。最终评估和选图仍应保留逐项硬门槛；如果需要严格的逐样本约束，还要结合拒绝采样、奖励屏蔽、分阶段训练或其他安全机制。

## 2. 与 GRPO 的关系

GRPO 是策略更新算法，不是 H/E/P 聚合理论。对同一 prompt 采样一组候选 (y_1,\ldots,y_G)，GRPO 通常需要每个候选的标量 reward (r_i)，再计算组内相对优势：

\[
A_i=\frac{r_i-\operatorname{mean}(r)}{\operatorname{std}(r)}.
\]

标准 GRPO 不会自动理解 `(H,E,P)` 三元组，也不会自动执行 H→E→P 的字典序。因此：

> H/E/P 是奖励构造和候选排序原则；GRPO 是利用最终训练信号更新策略的算法。

直接使用 (0.5E+0.5P) 不能保持 E 优先于 P，因为高 P 可能补偿低 E。更稳妥的方案包括：

1. **可行性过滤或奖励屏蔽**：Q/H 不通过的样本不进入质量比较，或获得明确的约束成本。
2. **分层标量编码**：用足够大的系数把 H/Q、E、P 编码为保持字典序的标量；系数必须超过所有低层收益的可能范围。
3. **组内字典序排序或 rank reward**：按 `(Q/H 可行性, E, P)` 排序，再转换为组内奖励。
4. **分阶段训练**：先降低 Q/H 违约，再优化 E，最后在 E 接近最优时优化 P。
5. **约束 RL / Lagrangian**：将 Q/H 作为 cost，将 E/P 作为主奖励；同时单独监控逐样本违约率。

如果一个 GRPO group 中所有样本都失败或都通过，二值 H/Q indicator 可能产生零方差，导致优势信号很弱。因此训练中可以使用失败项数量、严重程度或距离阈值的连续 cost 作为较密集的约束信号；最终 pass/fail 仍使用严格的原子检查。

## 3. 三篇近邻论文的作用

以下对应以项目当前采用的参考题名和版本为准，具体实现细节应在正式引用前核对论文正文。

### 3.1 Constrained GRPO（arXiv:2602.05863）

主要参考价值是约束训练：将约束违约表示为 indicator cost 或其他 cost，用 Lagrangian 等方法把 Q/H 接入 GRPO。对本项目的映射是：

- Q/H：约束成本或可行性信号；
- E/P：主奖励或多目标质量信号。

它解决的是“如何在策略更新中处理约束”，不替代你们对 Q/H 检查项和门槛的定义。Lagrangian 的软约束性质也意味着必须单独报告 H/Q 的逐样本违约率。

### 3.2 MO-GRPO（arXiv:2509.22047）

主要参考价值是多目标 GRPO：研究多个质量目标如何共同提供训练信号，以及如何避免模型只优化其中一个目标。对本项目主要对应 E 与 P。

但“多目标”不等于“字典序”。如果项目要求 E 严格优先于 P，仍需显式实现字典序、近优容差、分层 rank 或其他保序机制，不能假设一般的多目标合成会自动保留该优先级。

### 3.3 GDPO（arXiv:2601.05242）

主要参考价值是多奖励的分解、归一化和组内优势计算。它提醒我们不要未经验证地把 H/E/P 直接相加，再进行统一 group normalization；这种做法可能造成奖励尺度主导、目标优先级改变或某些维度的学习信号塌缩。

这里不应把结论写成“任何归一化都不能使用”。需要根据各奖励的尺度、方差、相关性和 group composition，比较分奖励归一化、向量优势、rank reward 和分阶段训练。

## 4. 当前项目的方法论问题

后续实验应分别回答：

1. Q/H 约束是否降低严重失败和误放行，而不是只提高平均 reward；
2. E 是否始终优先于 P，避免用高 P 换低 E；
3. 多奖励处理后，各维度是否仍有有效学习信号；
4. 全失败或全通过的 group 如何避免零方差；
5. reward 提升是否对应人工质量、合格率和严重违规率的改善。

阈值、\(\epsilon_E\)、E/P 权重和 reward 系数不能由上述理论直接推出。它们仍需通过人工锚定样例、重复评分、阈值敏感性分析、source-disjoint 验证集和训练后人工复查进行校准。

此外，0–10 分可能主要是有序等级，而非严格区间尺度。H 的阈值判断只依赖顺序关系；E/P 的算术平均则隐含近似区间尺度和等距分数的假设，也需要通过标注和重复评分检验。

## 5. 推荐术语

项目文档中建议使用以下表述：

> H/E/P rubric 是一种合取式硬约束筛选加 ε-字典序多准则选择方法。将其用于策略训练时，问题可表述为带字典序偏好的约束多目标强化学习，或 constrained MDP with lexicographic preferences。Constrained GRPO 主要指导 Q/H 约束接入，MO-GRPO 主要指导 E/P 多目标训练，GDPO 主要指导多奖励分解与归一化稳定性。三者共同指导 reward 设计，但都不能替代任务级 rubric 定义、评分校准和人工验证。
