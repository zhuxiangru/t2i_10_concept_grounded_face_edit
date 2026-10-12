# Section 3: Proposed Framework: Taxonomy-Grounded Non-Compensatory Verifier

> 状态: Draft v1 (2026-07-31)
> 目标: 承上启下。在明确了现有方法“看不见（表征压缩）”和“算不对（补偿聚合）”的痛点后，系统性地展开我们的解决方案：如何通过专家投影打破失明，如何通过否决门控建立严格的判别逻辑。

为了克服第 4 章中理论证实的视觉表征塌陷与极限环震荡问题，我们提出了一种专为人类中心图像编辑（Human-Centric Image Editing）设计的**细粒度、非补偿性视觉验证框架**。本框架不再试图训练一个端到端的“全能打分黑盒”，而是将验证过程解构为一条可执行的、受专家先验严格引导的评估流（Evaluation Pipeline）。

我们的系统由四个核心模块流水线（Pipeline）组成：分类体系定义（Taxonomy）、专家空间投影（Spatial Projection）、局部微研判（Local Scrutiny）与非补偿性否决门控（Non-Compensatory Gating）。

---

## 3.1 验证维度的基石：Taxonomy-Grounded 分类体系

在解决“怎么看”之前，必须先明确“看什么”。现有的全局验证器往往只区分模糊的“指令遵循”与“视觉质量”。我们引入了一套针对图像编辑的细粒度分类体系（Taxonomy）。

我们将图像编辑的验证强制拆分为两大正交的主轴：
1. **修改轴（Modification, M）**：图像中根据用户指令**必须改变**的区域（如换装、改变发色）。
2. **保留轴（Preservation, P）**：图像中**绝对不被允许波及**的关键属性（如面部特征的同一性、背景布局、光影逻辑、未提及的配饰）。

这套分类体系将极其复杂的“好坏之分”具象化为离散的检查清单（Checklist）。后续所有的局部观察和分数计算，都将严格锚定在这些具体的分类维度上进行。

---

## 3.2 打破视觉失明：专家引导的空间投影算子 $\Phi$ (The Detector)

正如我们在理论部分所指出的，盲目的无先验 Zoom-in 会引发严重的幻觉和指数级的错误塌陷。因此，我们的核心干预手段是**受控的专家空间投影（Expert-Guided Spatial Projection）**。

在我们的系统中，这一步由**检测器（Detector）模块**执行。它充当验证器的“导盲杖”：
*   **确定性特征提取**：我们放弃让大模型自己去“找”瑕疵，而是调用确定性的专家工具（如精确的五官关键点提取、人体姿态骨架提取、SAM 目标分割掩码）。
*   **层级重定位（Tiered Relocation）**：根据指令的干预范围，动态调整裁剪区域。例如，针对“面部微调”，系统会自动锁定并裁剪出高分辨率的局部面孔特征图；针对“换装”，系统会屏蔽面部，仅输出躯干和背景的掩码图。

**理论映射**：这正是公式中投影算子 $\Phi$ 的物理实现。通过从像素层面强制截取高频局部图，我们将那些微小但致命的瑕疵（如 5% 的面部形变）从 VLM 的全局“零空间”中强行拉扯出来，恢复了模型的视觉梯度和判断能力。

---

## 3.3 算法形式化：非补偿性视觉验证算法 (Algorithm Formalization)

为了将上述模块整合为一个完全自动化、可复用的框架，我们提出了 **Algorithm 1**。该算法清晰地展示了如何利用专家算子（Detector）提取局部特征，并利用非补偿性门控（Axis-Guarded Gate）得出最终结论。

```latex
**Algorithm 1:** Taxonomy-Grounded Non-Compensatory Visual Verification
**Require:** Source image $x_{src}$, Target image $x_{tgt}$, Edit Instruction $I$
**Require:** Pre-trained VLM $p_\theta$; Spatial Projector Library $\Phi$; Micro-SOP Prompts $J$
**Require:** Strict gating threshold $\tau_{min}$
**Ensure:** Final Verification Verdict $\mathcal{V} \in \{0, 1\}$, Fine-grained Scores $S$
---
<!-- Phase 1: Taxonomy-Grounded Classification -->
1. $(M, P) \leftarrow \text{Classifier}(p_\theta, I)$  // Parse targets into Modification (M) and Preservation (P) axes

<!-- Phase 2: Expert-Guided Spatial Projection (Detector) -->
2. $\mathcal{R}_{local} \leftarrow \emptyset$
3. **for each** target $t \in M \cup P$ **do**
4.      $\Phi_t \leftarrow \text{SelectProjector}(t)$ // e.g., Facial Landmarks, SAM masks
5.      $(crop_{src}^t, crop_{tgt}^t) \leftarrow \Phi_t(x_{src}, x_{tgt})$ // Force mapping out of null space
6.      $\mathcal{R}_{local} \leftarrow \mathcal{R}_{local} \cup \{(t, crop_{src}^t, crop_{tgt}^t)\}$
7. **end for**

<!-- Phase 3: Local Scrutiny via Micro-SOPs (Judge) -->
8. Initialize score vector $S \leftarrow \emptyset$
9. **for each** tuple $(t, crop_{src}^t, crop_{tgt}^t) \in \mathcal{R}_{local}$ **do**
10.     $s_t \leftarrow p_\theta(J_t \mid crop_{src}^t, crop_{tgt}^t)$ // Stateless local VLM evaluation
11.     $S \leftarrow S \cup \{ (t, s_t) \}$
12. **end for**

<!-- Phase 4: Non-Compensatory Axis-Guarded Gating -->
13. **for each** target $t \in P$ **do**
14.     **if** $s_t < \tau_{min}$ **then**
15.         **return** $\mathcal{V} \leftarrow 0$, $S$  // Immediate rejection for severe preservation defect
16.     **end if**
17. **end for**
18. // If all preservation checks pass, evaluate modification threshold
19. $\mathcal{V} \leftarrow \mathbb{I}(\min_{t \in M} s_t \ge \tau_{mod})$
20. **return** $\mathcal{V}, S$
```

---

## 3.4 局部微研判：微型标准作业程序 (Local Scrutiny via Micro-SOPs)

在完成了专家降维和局部提取后，我们将局部的图像（如单独裁剪出的一只眼睛或一件衣服）连同全局图像一起送入**裁判（Judge）模块**。

与让模型在全局图像上写长篇大论不同，我们的裁判模块执行的是极度聚焦的**微型标准作业程序（Micro-SOPs）**：
*   **无状态的独立研判**：每个微型判断只回答一个极端具体的问题。例如，对于面部保留维度，SOP 仅要求比较源图裁剪面部与目标图裁剪面部之间的“同一性损失（Identity Drift）”。
*   **目标物物理覆盖规则**：为了防止模型误杀合理的编辑副作用，我们显式地在 SOP 中注入了物理常识先验。例如，“当指令要求增加一个物理配饰（如眼镜）时，其必然产生遮挡的区域免于保留审查”。

通过这种方式，我们避免了模型在多任务并发时的注意力涣散，将 VLM 的认知能力 100% 倾注在局部特征的比对上。

---

## 3.5 根除偏好悖论：非补偿性否决门控 (Non-Compensatory Axis-Guarded Gate)

这是本框架在逻辑层面的最终收束模块。在所有局部微研判（Micro-SOPs）得出结论后，系统需要输出最终的验证裁决。

为了彻底根除第 4.2 节中指出的“算术平均灾难”和“极限环震荡”，我们的聚合器（Aggregator）**完全废弃了基于加权或平均的标量计算**。

我们采用的是**严格的一票否决机制（Axis-Guarded MIN Gate）**：
$$ R_{final} = \min_{c \in C} \mathbb{I} \left( S_c \ge \tau_c \right) \cdot S_c $$
*   **短板决定成败**：任何一条保留轴（Preservation Axis）上的严重违规（如人脸被轻微扭曲），都会立刻触发逻辑门控，将该图像的总体评价直接归为致命失败（Severe Fail）。
*   **切断补偿回路**：极致的指令执行表现绝对无法弥补破坏性编辑带来的惩罚。

这一门控机制在物理上切断了模型“拆东墙补西墙”的奖励回环，为下游的强化学习或数据过滤提供了真正高纯度、无逻辑悖论的对齐信号。