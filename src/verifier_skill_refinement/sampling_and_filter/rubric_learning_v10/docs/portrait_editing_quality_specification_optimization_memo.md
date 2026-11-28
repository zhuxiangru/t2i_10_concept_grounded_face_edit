# 高质量人像编辑中的评价约束定义与优化：研究备忘录

> **用途**：后续论文的研究定位、方法设计、Related Work、实验计划与英文写作。  
> **研究选择**：创新重点是 **准确确定与验证质量目标和约束（Quality Specification）**，不是把新GRPO优化器作为主贡献。  
> **状态**：研究假设和候选方法，尚未获得最终实验验证。  
> **整理日期**：2026-10-22

## 1. 核心研究判断

**高质量人像编辑的优化瓶颈，可能首先来自评价标准定义不准确，而不完全来自优化算法本身。**

> The optimization of high-fidelity portrait editing may be bottlenecked by misspecified or incomplete evaluation criteria, rather than by the optimization algorithm alone.

这是核心**假设**，不是已经证明的事实。需要比较“固定优化器、改变Rubric质量”和“固定Rubric、改变优化过程”的收益，检验其成立范围。

研究目标不是让Rubrics数量更多，而是让它们**抓住关键、粒度恰当、可观察、可验证、能够泛化**。初步观察到自由self-evolution效果不好：可能发生规则漂移、局部要点遗漏或对反复使用的样本过拟合；这应作为待验证的经验现象。

### 人像编辑的范围

包含面部精修、肤质与妆容、表情、年龄、头发与发型、服饰、人体姿态、背景、光照等广义Portrait Editing，并不局限于Face Retouching。

| 编辑指令 | 指令遵循 | 内容保持 | 感知自然性 |
|---|---|---|---|
| 淡化法令纹 | 法令纹明显减轻 | 原人物核心身份特征 | 保留自然肤质，避免塑料皮肤 |
| 长发改短发 | 发型长度、形状正确 | 五官、无关服饰及背景 | 发际线、发丝、遮挡自然 |
| 改成微笑 | 微笑真实可见 | 不应无故变脸 | 嘴、脸颊及眼周联动协调 |
| 更换服饰 | 服饰符合指令 | 不改变身份和不相关场景 | 人体比例、衣物形变、融合合理 |
| 调整姿态 | 目标姿态正确 | 非目标属性合理保持 | 关节、支撑与三维遮挡合理 |

**高质量不等于“越漂亮越好”“改得越少越好”。** 关键是“恰当地改变必须改变的内容，同时保持不应改变的内容，并符合指令情境下的人类自然性偏好”。

---

## 2. 问题定义：评价规范错误 vs. 优化不充分

令任务输入为 $x=(I_s,t)$：原始图像 $I_s$ 和编辑指令 $t$。编辑模型为 $y\sim\pi_\theta(\cdot\mid x)$。

期望得到高人类偏好的编辑图像，但真实偏好 $U_h(x,y)$ 难以直接计算，只能用人类偏好对、局部缺陷标注和专家审核近似评价。

自动Rubric集合为 $\mathcal R(x)=\{r_1,\ldots,r_m\}$，MLLM给出规则得分 $s_j(x,y)$。

直接优化代理奖励：

$$
\max_\theta\;\mathbb E_{x,y\sim\pi_\theta}[R_{\mathcal R}(x,y)]
$$

**核心风险：$R_{\mathcal R}$ 不一定忠实于 $U_h$。** 即使优化器成功提高代理奖励，也可能没有相应提高真实人类偏好。

应区分两种错误：

1. **Rubric Misspecification（规范定义错误）**：规则过粗、遗漏关键检查点、错误惩罚合理编辑、错误偏好因素。
2. **Judge Error（执行评价错误）**：规则本身正确，但MLLM看错图像、理解错问题或给错分。

同时区分：在开发/校准样本上泛化不足是过拟合；只有直接反复使用最终测试集调整规则，才是测试集泄漏。

### 三类质量目标与世界知识的关系

- **Instruction Following**：用户要求的编辑是否充分完成？
- **Content / Identity Preservation**：应保持的人物、身份及无关场景内容是否保持？
- **Perceptual Naturalness**：是否融合自然、不过度修饰、符合用户对编辑幅度的预期？

**World Knowledge不是整项工作的唯一目标或第四个必要目标**：它是部分Rubric需要的知识依据，如解剖、几何、物理、人–物交互、文化历史。先前讨论的“生物/物理/社会→七个候选子维度”仅作为这一部分的辅助组织工具。

自然性并非完全客观：创意、戏剧化表达或浓妆在用户明确要求时也可能正确。

---

## 3. 三个研究问题：一个主要创新、两个训练落地环节

| 研究问题 | 学术角色 | 预期回答 |
|---|---|---|
| **RQ1：Rubric Definition & Verification** | **核心方法贡献** | 如何找到并验证真正关键的细粒度检查点，而不是被笼统或错误的Rubrics误导？ |
| **RQ2：Rubric-guided Data Curation** | 训练数据选择 | 如何用准确的Rubrics筛选高质量人像编辑训练对，避免高整体评分掩盖局部缺陷？ |
| **RQ3：Rubric-based Constrained GRPO** | 奖励与策略更新 | 如何利用这些Rubrics奖励部分完成，又阻止身份漂移、畸形、过度修饰？ |

三者共享同一研究逻辑：

```text
Human Preference + Portrait Editing Requirements
                    |
                    v
  RQ1: Fine-grained Rubric Determination
        + Evidence-based Verification
                    |
              Verified Rubrics
                 /       \
                v         v
     RQ2: strict data   RQ3: graded
         selection       GRPO reward
                \         /
                 v       v
        Faithful, Consistent, Natural Editing
```

### 3.1 RQ1：正确的Rubric如何产生？

> **How can we specify and verify fine-grained quality criteria that faithfully capture critical portrait-editing requirements?**

核心问题不是“MLLM能否生成十条规则”，而是**生成的规则是否准确揭示人类关注的关键因素**。

自动Rubric面临的可检验失效类型：

- **Coarse Criteria**：如“整张图是否自然”，无法定位错误；
- **Missing Critical Points**：没有检查发际线、局部肤质、身份细节；
- **Spurious Criteria**：把“皮肤越平滑越好”当作规则；
- **Incorrect Scope**：严格要求所有非目标像素不变，误伤合理关联变化；
- **Redundant / Contradictory Rules**：同义规则重复，或变化与保持规则冲突；
- **Evaluation Overfitting**：规则在重复使用的偏好样本上有效，但在未见任务、人像或模型上失效。

#### 候选技术路线：生成—判断—证据评审

```text
Input: Original Portrait + Instruction
                   |
                   v
           Rubric Generator
                   |
                   v
     Judge scores a calibration set
                   |
                   v
      Reviewer checks concrete errors
       Keep / Split / Refine / Reject
                   |
                   v
          Verified Atomic Rubrics
```

Reviewer应该对**规则本身**进行审查：适用性、原子性、关键性、视觉可判定性、错误方向、漏检类型。其修订需要独立的缺陷标注或偏好证据，而不是让两个模型无依据地反复自我确认。

**不应将Judge–Reviewer loop本身宣称为新的学术算法。** 真正可能有贡献的是**如何发现并修正人像编辑质量规范的错误指定**。

#### 一个实际例子：“长发改短发，人物外貌不变”

| 初始Rubric | 错误或不足 | 处理 |
|---|---|---|
| 图像是否好看？ | 过于主观宽泛，指令关联弱 | 删除或限定为具体视觉要素 |
| 发型有没有改变？ | 必要但粒度不足 | 细化目标长度、形状、轮廓 |
| 除头发外所有像素都不变？ | 合理遮挡变化也会被处罚 | 约束人物身份与无关属性 |
| 发际线是否自然过渡？ | 具体、可观察 | 保留 |
| 发丝是否断裂、粘连或出现伪影？ | 具体、可观察 | 保留 |

每个Rubric至少应明确：

```yaml
criterion: "发际线与皮肤之间是否存在自然的视觉过渡？"
dimension: "Perceptual Naturalness"
applicability: "当发型编辑影响可见发际线时"
region: "hairline"
failure_definition: "可见边缘断裂、异常贴片或不连续纹理"
priority: "task-dependent"
judgment: "Pass / Fail / Unknown"
evidence: "可定位图像区域与人工校准规则"
```

**评价Rubric质量**时重点是：
1. 关键缺陷覆盖率（Critical Issue Coverage）；
2. 规则正确率与错误检查点率；
3. 局部缺陷检测F1/Recall；
4. Judge跨模型/多次判断一致性；
5. 未见人像、指令及编辑模型上的泛化；
6. 独立人类偏好一致性。

Reviewer针对规则的审查，不应将纯自我解释当作真值。你初步发现的Self-evolution效果差，需要使用相同推理预算的控制实验复现。

### 3.2 RQ2：正确Rubric如何支撑训练数据选择？

> **How can verified rubrics support high-precision data curation for high-fidelity portrait editing?**

**SFT数据筛选**重在成品必须达到高质量准入线，不允许被“总体好看”掩盖关键缺陷；还要兼顾编辑类型、难度与人像分布覆盖。

**GRPO训练任务选择**重在当前模型是否还有值得学习的质量差异。它不等于“只有完美样本才有训练价值”，也不等于只按奖励组内方差排序。

假设关键Rubric集合为 $\mathcal H(x)$，阈值为 $\tau_j(x)$，自动评估出的高质量**估计**可行集是：

$$
\widehat{\mathcal F}(x)=
\{y:s_j(x,y)\ge\tau_j(x),\;\forall j\in\mathcal H(x)\}.
$$

SFT数据的一个候选准入函数：

$$
\operatorname{Accept}(x,y)=
\mathbf 1\!\left[y\in\widehat{\mathcal F}(x)
\;\land\;
Q_{\mathrm{soft}}(x,y)\ge\tau_Q(x)\right].
$$

这里“估计”尤其重要：MLLM给出的合格集合不是完美的Ground Truth，必须用人工标注估计假阳性和假阴性。

RQ2的主要实验不是展示筛选后的照片更好看，而是**固定数据数量与SFT训练预算**，比较整体评分筛选、通用Rubric筛选和Verified Rubric筛选后的最终模型表现。

### 3.3 RQ3：准确Rubric如何用于部分完成度与保真约束的GRPO？

> **How can verified rubrics provide graded progress rewards without encouraging distortion, over-retouching, or identity drift?**

**数据筛选和GRPO共享质量标准，但行动不同：**

- 数据准入：满足全部关键质量门槛后才允许进入高质量训练集；
- GRPO：即使尚未达到准入门槛，也需要根据距离目标的进展提供不同奖励。

例如“祛痘但保持真实肤质”：

| 编辑结果 | 数据筛选 | GRPO所需反馈 |
|---|---|---|
| 祛痘充分、纹理自然、身份保持 | 接受 | 高奖励 |
| 祛痘完成一半、纹理自然 | 淘汰 | 部分完成度奖励 |
| 痘痘完全没变化 | 淘汰 | 低完成度 |
| 痘痘去掉但皮肤塑料感强 | 淘汰 | 自然性扣分 |
| 痘痘去掉但面部身份严重漂移 | 淘汰 | 关键保真处罚 |

候选分级奖励：

$$
R_{\mathrm{progress}}(x,y)
=
\sum_{j\in\mathcal S(x)}w_j(x)\,u_j\bigl(s_j(x,y)\bigr),
$$

$$
R(x,y)
=
R_{\mathrm{progress}}(x,y)
-
\sum_{j\in\mathcal H(x)}
\lambda_j\,[\tau_j(x)-s_j(x,y)]_+,
$$

其中 $[z]_+=\max(z,0)$，$\mathcal S$ 为可分级打分的准则，$\mathcal H$ 为高优先级保持与关键质量约束。这是**候选奖励设计**，不是已验证的最优解。

风险：如果严重违规产生相同的低分，整组Rollout会失去区分信号；如果奖励所有维度简单平均，局部严重失真又可能被其他高分抵消。

如声称**形式上的违规概率控制**，还需要另行定义约束成本、可接受阈值及相应的约束优化过程；以上惩罚式奖励并不自带这种保证。针对Diffusion/Flow编辑模型，应使用合适的GRPO变体或相关训练实现，不能照搬文本序列的更新式。


---

## 4. 如何把三个RQ统一为一个优化问题？

本工作可以用**从人类偏好推断评价规范，再利用该规范约束策略优化**来组织整篇论文，而不必追求纯优化理论的新定理。

### 4.1 概念性的多目标约束优化

定义：

- $F(x,y)$：指令完成度；
- $P(x,y)$：应保持内容的保真度；
- $N(x,y)$：感知自然性；
- $V_I(x,y)$：严重身份/内容保持违规；
- $V_C(x,y)$：关键质量/真实性约束违规。

考虑：

$$
\begin{aligned}
\max_\theta\quad&
\mathbb E_{x,y\sim\pi_\theta}
\left[F(x,y)+\beta N(x,y)\right]\\
\text{s.t.}\quad&
\Pr_\theta(V_I(x,y)=1)\le\epsilon_I,\\
&\Pr_\theta(V_C(x,y)=1)\le\epsilon_C.
\end{aligned}
$$

**关键不在公式复杂，而在 $F,N,V_I,V_C$ 到底如何被可靠、任务相关的Rubrics定义。**

注意：

1. 这些是**分布级概率约束**，并不意味着单张图必然没有错误。
2. 保真约束依赖指令。例如换姿态时不应要求像素级位置不变。
3. “自然性”同时包含视觉可核验缺陷与具有多解的人类主观偏好；不应全部当成硬约束。
4. Rubric的真实性、适用性以及Judge误差会影响估计的可行域：**规范本身也是待学习的对象**。
5. 简单写一个Lagrangian、加权和或罚函数**不构成优化理论创新**。算法贡献需对应真实的误差传播、约束失效或训练不稳定问题。

### 4.2 两阶段问题：先确定规范，再优化模型

可以将其表述成：

$$
\mathcal R^*(x)
\approx
\operatorname{Verify}\bigl(
\operatorname{GenerateRubrics}(x),
\mathcal D_{\mathrm{cal}}
\bigr)
$$

以及

$$
\theta^*
\approx
\arg\max_\theta
\mathbb E_{x,y\sim\pi_\theta}\!
\left[R_{\mathcal R^*}(x,y)\right].
$$

这里 $\mathcal D_{\mathrm{cal}}$ 是与最终测试集隔离的偏好/缺陷校准样本。符号“$^*$”表示我们想得到尽可能好的近似，并**不代表全局最优或真实无误差规范已经找到**。

**科学问题**不是“如何优化一个已知且完全正确的约束问题”，而是：

> **How do errors in automatically specified evaluation criteria affect downstream preference optimization, and can targeted verification reduce this specification error?**

这正适合你观察到的“self-evolution不稳、检查点常常找错、规则粒度偏粗”。

---

## 5. 最关键的受控实验：评价瓶颈 vs 优化瓶颈

### 5.1 建议优先做一个2×2对照

| 训练奖励来源 | 原始或固定的GRPO设置 | 另一种可比较的优化设置 |
|---|---|---|
| 原始AutoRubric/通用Rubric | A：标准基线 | C：只改变优化设置 |
| **经验证的细粒度Rubric** | **B：只改变评价质量** | D：评价+优化共同改变 |

保持基础编辑模型、训练数据分布、采样数量、训练预算以及评测协议尽可能一致。

- **B vs A**：可以检验在不改优化器时，**改正Rubric**是否带来提升；
- **C vs A**：检验单独改变优化方法或设置的收益；
- **D vs C**：检验Rubric改进是否跨优化设置成立；
- **B vs D**：检验额外优化器改动是否仍必要。

如果 B 的独立真人偏好提升明显且稳定，而 C 提升有限，才能在当前实验条件下支持“质量评价指定是一个重要瓶颈”。

**不能仅凭训练奖励上升证明方法成功。**

### 5.2 区分三个层次的效果

| 层次 | 问什么 | 主要评价 |
|---|---|---|
| Rubric Specification | 规则有没有抓到正确且关键的问题？ | 人工缺陷检出F1、关键问题覆盖率、错误检查点率 |
| Judge Reliability | 同一规则是否被准确执行？ | 人工标准答案一致性、跨Judge一致性、无法判定覆盖率 |
| Downstream Reward Utility | 规则是否真的指导模型向人类偏好的方向优化？ | 未见人像/任务上的人类偏好胜率、身份漂移率、过度修饰率 |

额外要检查**代理奖励提升 vs 人类偏好提升**的差距，以观察潜在Reward Hacking或漏检问题。

### 5.3 RQ1：Reviewer和Self-evolution的对比

建议在同等调用预算、模型能力、候选Rubric数量下比较：

1. Direct MLLM Judge（不使用Rubrics）；
2. One-shot Rubric Generation；
3. AutoRubric式规则生成/选择；
4. Free-form Self-evolution；
5. Text-only Judge–Reviewer；
6. **Evidence-calibrated Judge–Reviewer**（你的候选方法）；
7. 如资源允许，加Human-verified Rubrics作为人工参考上限。

对Rubric的评分**不能只用它在同一批偏好样本上的准确率**，否则Reviewer可能只是更善于拟合这些数据。测试必须使用独立任务、独立人物和未见的编辑结果。

### 5.4 RQ2：高质量数据筛选

固定SFT样本量和训练预算，比较：

- 随机/原始数据；
- 整体Scalar Reward筛选；
- 通用AutoRubric筛选；
- **Verified Atomic Rubric筛选**；
- 可选：人工核验的质量筛选参考上限。

除最终偏好胜率，还要报告被选数据的：关键缺陷率、身份保持、任务难度覆盖、编辑类型覆盖。

### 5.5 RQ3：GRPO奖励

固定编辑模型、Rollout数量、训练步数及人类评测预算，比较：

- 单一Scalar Reward；
- 全量粗粒度Rubrics的加权求和；
- 验证Rubrics但仅二元评分；
- 验证Rubrics + 分级部分完成度奖励；
- 验证Rubrics + 分级奖励 + 关键保真处罚/约束。

关注两件事：**给未完成但方向正确的结果有效反馈**，以及**不因奖励高指令完成度而容忍明显失真或身份漂移**。

### 5.6 数据隔离与过拟合控制

建议把数据至少区分为：

1. **Rubric Discovery / Training**：生成候选Rubrics；
2. **Reviewer Calibration / Development**：挑选、修订、验证Rubrics与阈值；
3. **Policy Training**：SFT和GRPO训练数据；
4. **Final Blind Test**：任何Rubric修订和调参均不可使用的独立测试集。

此外还要按人物身份、编辑指令模板、编辑类型、基础编辑模型来源等适当去重或划分，检验跨分布泛化。

这里尤其要避免把“在反复用的开发集上表现提升”写成“不会对测试集过拟合”。

---

## 6. 现有工作的准确位置：创新边界

| 工作 | 已有做法 | 对你研究的提醒 |
|---|---|---|
| [Deep Research as Rubric for Reinforcement Learning](https://arxiv.org/abs/2606.01091)（2026） | 外部多轮检索，发现隐含事实与约束，转化成原子Rubrics，用于GRPO | 可借鉴“正确**发现评价依据**”的思想，但你的方法**不依赖在线工具检索** |
| [AutoRubric-T2I](https://arxiv.org/abs/2605.17602)（2026） | 偏好对→候选Rubrics→稀疏判别式规则选择，应用于文生图奖励和RL | “从偏好中产生/筛选Rubric”不是首次；你需突出**关键质量规范的正确性** |
| [RubricRM](https://arxiv.org/abs/2608.26956)（2026） | 图像生成/编辑的动态Rubrics、维度权重和评分标准；用SFT+GRPO优化奖励模型 | 动态Rubric本身不新；注意区分**奖励模型**的GRPO和**编辑生成模型**的GRPO |
| [Leveraging Verifier-Based Reinforcement Learning in Image Editing（Edit-R1）](https://arxiv.org/abs/2604.27505)（2026） | 拆解编辑原则形成推理式奖励，并用于编辑生成模型的GRPO | “分项检查+GRPO”已经出现，你要强调质量规范误指定和验证 |
| [HP-Edit](https://arxiv.org/abs/2604.19406)（CVPR 2026） | 人类偏好评分器既用于偏好数据构建，也用于编辑模型后训练 | “同一打分系统服务数据与RL”不是独立创新 |
| [BeautyGRPO](https://arxiv.org/abs/2603.01163)（CVPR 2026） | 人脸精修的人类偏好、细粒度奖励和高保真RL | 人像编辑更广，但仍需与人脸精修强基线对比 |
| [KRIS-Bench](https://arxiv.org/abs/2505.16707)（NeurIPS 2025） | Factual、Conceptual、Procedural知识驱动图像编辑评测 | 可为World Knowledge子模块提供理论依据，不是主创新 |
| [Constrained Group Relative Policy Optimization](https://arxiv.org/abs/2602.05863)（2026） | 约束GRPO与归一化对约束信号的影响 | 多目标/约束GRPO并不是一个可以直接宣称首次的方向 |

**关键学术边界**：

- 论文不应说“现有AutoRubric均无法产生细粒度规则”，因为已有规则细化工作；应通过实际人像编辑错误分析证明它们在哪些关键质量因子上失效。
- 不应说“GRPO的部分完成度奖励首次被提出”；重点应放在**正确评价规范如何避免低质量优化方向**。
- 世界知识的“生物/物理/社会→七维”只是候选辅助分类，不能代替完整偏好建模。
- 当前假设不能提前写成成功结论。


---

## 7. 可直接用于论文的英文写作草案

> 以下为**提案式写法**，可用于后续Introduction、Problem Formulation或Proposal。尚未取得实验结果时，应使用 *we hypothesize / we investigate / we propose*，不要用 *we demonstrate*。

### 7.1 Working Title（候选标题）

- **Getting the Reward Right: Quality Specification for High-Fidelity Portrait Editing**
- **Beyond Reward Optimization: Verifying Quality Criteria for Portrait Editing**
- **From Human Preferences to Verified Constraints for High-Fidelity Portrait Editing**
- **Fine-Grained Quality Specification for Faithful and Natural Portrait Editing**

推荐先用第一个作为工作标题，清楚体现**正确的评价标准比更复杂的优化器更先决**的动机。

### 7.2 Problem Statement

> High-fidelity portrait editing requires a model to faithfully execute user instructions while preserving task-irrelevant identity and scene characteristics and producing perceptually natural results. These requirements are subtle, task-dependent, and often only implicitly reflected in human preferences. Consequently, coarse or misspecified evaluation criteria may overlook critical local defects, penalize legitimate edits, or reward excessive modifications. Such errors can propagate through both training data curation and reward-based post-training, causing improvements in surrogate reward without corresponding gains in human-perceived editing quality.

### 7.3 Main Hypothesis

> We hypothesize that accurate quality specification is a critical bottleneck in preference-aligned portrait editing. In particular, the reliability and coverage of task-specific evaluation rubrics may matter as much as, or more than, the sophistication of the downstream optimizer.

不要将“may matter more”不加限定地写为已证明事实。

### 7.4 Research Questions

> **RQ1 — Rubric Specification:** How can we identify and verify fine-grained, critical evaluation criteria that reflect human preferences over high-fidelity portrait edits, while avoiding spurious, overly coarse, or overfitted rubrics?

> **RQ2 — Data Curation:** How can verified quality criteria support high-precision selection of training examples without collapsing edit-task coverage and diversity?

> **RQ3 — Constrained Reward Optimization:** How can verified rubrics be translated into graded rewards that recognize partial instruction completion while penalizing identity drift, visual artifacts, and excessive retouching?

### 7.5 Candidate Contributions（如果实验支持再改成正式贡献）

> 1. **Understanding rubric misspecification.** We systematically analyze the failure modes of automatically generated evaluation rubrics for portrait editing, including missing critical details, incorrect checkpoints, and limited cross-task generalization.
>
> 2. **Verification-driven quality specification.** We propose a fine-grained, task-conditioned rubric verification approach that corrects misleading criteria and grounds quality judgments in observable defects and calibrated human preferences.
>
> 3. **Reliable downstream supervision.** We investigate how verified criteria can be instantiated as strict data-acceptance conditions and graded reinforcement-learning rewards, and evaluate their effects under controlled training configurations.

如果将来发现Reviewer效果不佳或某一RQ未取得足够增益，应诚实调整相应贡献，不必凑齐三个对称的创新点。

### 7.6 One-sentence Summary

> We study how to **specify the right quality constraints before optimizing them**, enabling preference-aligned, faithful, and natural portrait editing.

---

## 8. 必须守住的几个方法论边界

### 8.1 不要把Rubric越细越多当作目标

一条高质量Rubric应抓住重要、可判断、与任务有关的属性。冗余、多解问题硬化、错误绝对约束等，都会损伤奖励质量。

### 8.2 审核Loop不自动产生Ground Truth

Judge和Reviewer都可能出错；“两模型达成一致”不等于人类一定认同。要有少量独立人工偏好和缺陷校准集，明确证据来源。

### 8.3 “自然”要服从用户意图

人像编辑常偏好写实、不过度修饰，但超现实摄影、舞台妆、夸张表情等任务有不同合理标准。不能把单一审美强加到所有任务。

### 8.4 多目标优化不是自动具有理论贡献

可以将研究严谨表述为*constrained optimization with learned/verified quality specifications*。但如果最终只是固定权重加罚分函数，数学形式只是方法的组织工具，创新证明依赖Rubric误差的校正机制和受控实验。

### 8.5 不能用同一批样本既发现规则又证明泛化

Rubric discovery、Reviewer calibration、Policy training和Final blind test必须隔离。尤其是研究已观察到“规则会对反复使用的样本过拟合”，数据治理本身就是必要的评测条件。

---

## 9. 最近的优先行动顺序

**第一优先**：在人像编辑上建立“Rubric规范错误”的证据，而不是立刻训练大模型。先以多个编辑类别的少量样本，人工确认关键局部错误，量化 AutoRubric / Dynamic Rubric 是否抓到真正关键检查点。

**第二优先**：固定同一个MLLM Judge，比较 One-shot、Self-evolution 和 Evidence-based Reviewer，证明是**规则定义质量**提升，而不是额外调用次数带来收益。

**第三优先**：用已验证Rubrics做等量数据筛选，检验训练后质量；并用固定GRPO设置比较分级奖励与关键保真约束。

**最后一步**：若受控实验证明“改正质量规范”带来稳定增益，再将其凝练为主要学术贡献，并决定是否需要增加更复杂的约束RL机制。

---

## 10. 本次讨论确定的最终研究定位

> **核心问题：** 高质量人像编辑的优化为什么会被错误的评价目标和约束误导？能否从人类偏好中确定可靠、细粒度、可审核的Rubrics，让数据选择和GRPO真正朝指令准确、身份一致、效果自然的方向优化？

> **主要创新倾向：** **Verified Fine-Grained Quality Specification**（经验证的细粒度质量规范确定）。

> **下游作用：** **严格数据筛选**和**允许部分完成度的GRPO奖励**。

> **辅助组件：** 世界知识的候选分类，用于支持部分生物、物理、社会文化相关检查点；它不是研究的全部，更不是主线。

> **最重要的验证命题：** 在优化器、基础模型与训练预算不变的情况下，**改变Rubric的正确性和关键细节覆盖，能否比仅增加Rubric数量或进行无界自进化，更有效地改善人类感知的人像编辑质量？**

---

### 参考论文入口

1. [Mei et al., Deep Research as Rubric for Reinforcement Learning (2026)](https://arxiv.org/abs/2606.01091)
2. [Kao et al., AutoRubric-T2I: Robust Rule-Based Reward Model for Text-to-Image Alignment (2026)](https://arxiv.org/abs/2605.17602)
3. [Kan et al., RubricRM: Generative Reward Modeling via Dynamic Rubrics for Image Generation and Editing (2026)](https://arxiv.org/abs/2608.26956)
4. [Guo et al., Leveraging Verifier-Based Reinforcement Learning in Image Editing / Edit-R1 (2026)](https://arxiv.org/abs/2604.27505)
5. [Li et al., HP-Edit: A Human-Preference Post-Training Framework for Image Editing (CVPR 2026)](https://arxiv.org/abs/2604.19406)
6. [Yang et al., BeautyGRPO: Aesthetic Alignment for Face Retouching via Dynamic Path Guidance and Fine-Grained Preference Modeling (CVPR 2026)](https://arxiv.org/abs/2603.01163)
7. [Wu et al., KRIS-Bench: Benchmarking Next-Level Intelligent Image Editing Models (NeurIPS 2025)](https://arxiv.org/abs/2505.16707)
8. [Girgis et al., Constrained Group Relative Policy Optimization (2026)](https://arxiv.org/abs/2602.05863)

> 引文只是帮助定位最直接的相关工作，不意味着上述论文已证明本研究假设；正式投稿时请进一步核对论文版本、公式及实验细节。
