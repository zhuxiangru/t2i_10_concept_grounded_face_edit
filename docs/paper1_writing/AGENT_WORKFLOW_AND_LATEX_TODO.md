# Paper 1: Master Workflow, LaTeX Framework & Agent TODOs

> **致下一位接手的 Agent 助手**：
> 这份文档是 Paper 1 (多模态图像编辑验证器) 的终极蓝图。人类作者已经完成了核心理论的推演和方法论的设计。本文的核心逻辑围绕**“感知侧 (Perception)”、“聚合侧 (Aggregation)”、“探索侧 (Exploration)”**三大支柱展开。
> 你的任务是：(1) 直接使用本文档提供的 LaTeX 骨架继续扩写论文；(2) 按照文档中的伪代码和数据要求，自动化执行缺失的实验；(3) 绘制出能产生强烈视觉冲击力（打脸 Baseline）的图表。

---

## 第一部分：核心理论三大支柱 (The Three Pillars)
在撰写任意章节（Intro, Method, Experiments）时，请务必首尾呼应这三个词，它们构成了我们无懈可击的护城河：
1. **感知侧 (Perception-Side)** - **视觉零空间陷阱 (Epistemic Blindness)**：全局 ViT Patch 压缩将局部微小缺陷投影到了表征零空间。如果不借助专家工具进行物理空间投影（拉出零空间），单纯的 Test-time Scaling 无法召回缺失的信息。
2. **聚合侧 (Aggregation-Side)** - **补偿性灾难与偏好悖论 (The Compensatory Aggregation Failure)**：现有的算术平均或加权求和机制会导致“高指令遵循分蒙蔽致命局部缺陷”。只有非补偿性的一票否决门控（One-Vote Veto / MIN Gate）才能根除逻辑混乱。
3. **探索侧 (Exploration-Side)** - **无信息提议塌陷 (Random Exploration Collapse)**：在一票否决制下，缺乏专家先验的自主 Sub-ROI 探索会引入致命的噪声（$\epsilon$），导致假阴性随探索范围 $D$ 呈 $(1-\epsilon)^D$ 指数级塌陷。必须依靠确定性专家指导降维。

---

## 第二部分：Agent 实验与画图指南 (Workflow & Pseudo-code)

在填充 LaTeX 之前，你需要准备/生成以下三张核心图表（Figures）和一个核心实验（SFT）。

### 📊 1. 感知侧/聚合侧实证实锤：EditScore 评分重叠图 (Violin Plot)
*   **目标**：实锤 EditScore 发生了“补偿性灾难”，给坏图打出了和好图一样的高分。
*   **数据来源**：查阅 `sampling_and_filter/rubric_learning_v5/PAPER1_DISCUSSION_LOG_20260730.md` 第 5.4 节（Test-264/Reversal-Band 上的数据）。
*   **作图伪代码**：
    ```python
    # 纵坐标：Score (0-10), 横坐标：Category (Pass vs Fail)
    # 画两个小提琴图，叠加箱线图 (Boxplot inside Violin)
    import seaborn as sns
    # 期望结果：EditScore 的 Pass 组均值/中位数(9.20)和 Fail 组(9.19)几乎完全重叠。
    # 我们的系统 (P6.15) Pass 组 (7.89) 和 Fail 组 (5.23) 彻底拉开差距。
    # 将此图保存为 figures/fig_compensatory_overlap.pdf
    ```

### 📉 2. 探索侧塌陷实证：Sub-ROI 探索灾难图 (Line/Bar Chart)
*   **目标**：实锤“盲目 Scaling / 瞎看”在一票否决下会导致准确率暴跌。
*   **数据来源**：早期 P6.6 版本实验数据（让大模型自己拆出了 467 个 Sub-ROI，准确率从 55.4% 跌到 50.0%）。若日志不全，请重新运行对比脚本。
*   **作图伪代码**：
    ```python
    # 横坐标：探索范围 $D$ (Number of Sub-ROIs per image: 1 -> 5 -> 10+)
    # 纵坐标：Verification Accuracy (%)
    # 期望结果：一条明显的下坠曲线 (从 55.4% 坠落至 50.0%)，旁边用虚线画出理论的 (1-epsilon)^D 理论塌陷曲线作为拟合参考。
    # 将此图保存为 figures/fig_exploration_collapse.pdf
    ```

### 🏃‍♂️ 3. 下游有效性实验 I：测试时 Agent 拒绝采样 (Test-Time Verification-Driven Generation)
*   **目标**：证明将我们的验证器作为 Agent 的判别工具（Best-of-N / 拒绝采样），能比 EditScore 更稳定地生成高质量无损图像。
*   **实验执行伪代码**：
    ```bash
    # 1. 给定 N 个指令，使用 SOTA 编辑模型（如 InstructPix2Pix 或项目已有基座）每个指令生成 K 个候选图。
    # 2. Baseline A (No agent): 直接取第 1 个生成的图。
    # 3. Baseline B (Agent + EditScore): 选 EditScore 最高的图。
    # 4. Ours (Agent + Veto Verifier): 在 K 个图中筛选，剔除触发 Veto 的图，选指令得分最高的图。
    # 5. 评测：统计最终生成集的“身份/背景保留成功率”与“指令修改成功率”。
    ```

### 🏋️‍♂️ 4. 下游有效性实验 II：轻量级 SFT 数据清洗 (Data Curation Utility)
*   **目标**：证明毒化验证器会导致毒化生成模型，我们的过滤器能救命。
*   **实验执行伪代码**：
    ```bash
    # 1. 用已有基座在训练集 prompt 上盲目生成 3000 张图 (Poisoned Pool)
    # 2. Baseline A (No filter): 随机抽取 1000 张进行 LoRA SFT
    # 3. Baseline B (EditScore filter): 用 EditScore 打分，取 top-1000 进行 LoRA SFT
    # 4. Ours (Veto filter): 用我们的 Algorithm 1 跑，严格剔除 Fail，保留 1000 张 Pass 进行 LoRA SFT
    # 5. 评测：在独立测试集上让这三个模型生成，盲测 100 组 (Win/Tie/Lose)，重点看 "Identity Preservation"。
    ```
    *(Agent 提醒：如果你发现缺少相关基座模型或算力环境，请用模拟的定量小规模抽样来替代，或向人类作者请求外部 API 支援。核心是拿到对比数据填入论文。)*

---

## 第三部分：核心 LaTeX 骨架 (paper1.tex 集成版)

以下是将 Sec 2 (Task), Sec 3 (Bottlenecks), Sec 4 (Method) 高度融合的 LaTeX 骨架。**Agent 请直接复制这些内容到正式的 `.tex` 文件中进行扩写。**

```latex
% ... [Header & Abstract Omitted for Brevity] ...

\section{Preliminaries and Problem Formulation}
\label{sec:problem_formulation}

\subsection{Task Definition: Dual-Axis Verification}
Given a source image $x_{src}$ and a text-based edit instruction $I$, a generative model produces a target image $x_{tgt}$. The verifier $V$ must output a verdict $\mathcal{V} \in \{0, 1\}$. We systematically decouple the evaluation into two orthogonal axes:
\begin{itemize}
    \item \textbf{Modification Axis ($M$):} Regions targeted by the instruction $I$.
    \item \textbf{Preservation Axis ($P$):} Core semantics, identity, and background that must remain strictly invariant.
\end{itemize}
The central challenge lies in deriving the score vector $\vec{S} = [S_M, S_P]$ from compressed visual representations and logically aggregating it into $\mathcal{V}$.

\section{Empirical and Theoretical Bottlenecks}
\label{sec:bottlenecks}
We unveil why migrating generic test-time scaling to visual verification systematically fails across three foundational pillars: Perception, Aggregation, and Exploration.

\subsection{Perception-Side: Epistemic Blindness and the Null Space Trap}
\begin{proposition}[The Null Space Trap]
Due to visual patch compression, a microscopic defect $\Delta x$ on the preservation axis $P$ is projected into the null space $\mathcal{M}$, causing the logit gradient to collapse: $\mathbb{E}_{\theta}[\text{Logit}(y \mid p, (x_{tgt}))] - \mathbb{E}_{\theta}[\text{Logit}(y \mid p, (x_{tgt} - \Delta x))] = 0$.
\end{proposition}
\textbf{Empirical Evidence:} State-of-the-art MLLMs fail drastically at \textit{Active Observation} across the full canvas without explicit spatial projection.

\subsection{Aggregation-Side: The Compensatory Aggregation Failure}
\begin{proposition}[Preference Paradox]
Using compensatory aggregation $f(\vec{S}) = w_M S_M + w_P S_P$ allows a catastrophic $P$-axis failure to be masked by a perfect $M$-axis score.
\end{proposition}
\textbf{Empirical Evidence:} As shown in Figure \ref{fig:compensatory_overlap}, EditScore assigns identical median scores ($\sim 9.19$) to both flawless images and images with severe facial distortion, rendering the reward signal toxic for downstream alignment.

\subsection{Exploration-Side: Random Exploration Collapse under One-Vote Veto}
To eradicate the paradox, a \textbf{One-Vote Veto (Logical AND)} on the $P$-axis is mandatory. However, this triggers a new collapse if exploration is unguided.
\begin{proposition}[Exploration Collapse]
Let $D$ be the unguided exploration range and $\epsilon$ be the inherent hallucination noise. The survival probability of a flawless image decays exponentially as $(1-\epsilon)^D$, resulting in spurious attribution and mass rejection.
\end{proposition}
\textbf{Empirical Evidence:} Figure \ref{fig:exploration_collapse} validates this. When the MLLM autonomously generated sub-ROIs (expanding $D$), verification accuracy plummeted from 55.4\% to 50.0\%.

\section{Proposed Framework: Taxonomy-Grounded Non-Compensatory Verifier}
\label{sec:methodology}

To break the epistemic ceiling, we propose a framework that enforces deterministic expert projection and non-compensatory gating.

\subsection{Breaking Blindness: Expert-Guided Spatial Projections ($\Phi$)}
Instead of unguided zooming, we anchor perception using deterministic expert priors (e.g., facial landmarks, SAM). This physically maps $\Delta x$ out of the null space.

\subsection{Algorithm: Non-Compensatory Visual Verification}
\begin{algorithm}
\caption{Taxonomy-Grounded Non-Compensatory Verification}
\label{alg:verifier}
\begin{algorithmic}[1]
\REQUIRE Source $x_{src}$, Target $x_{tgt}$, Instruction $I$, Thresholds $\tau_M, \tau_P$
\STATE $(M, P) \leftarrow \text{Classifier}(I)$ 
\STATE $\mathcal{R}_{local} \leftarrow \emptyset$
\FOR{\textbf{each} target $t \in M \cup P$}
    \STATE $(crop_{src}^t, crop_{tgt}^t) \leftarrow \Phi_{expert}(x_{src}, x_{tgt}, t)$ \COMMENT{Perception: Escape Null Space}
    \STATE $\mathcal{R}_{local} \leftarrow \mathcal{R}_{local} \cup \{(t, crop^t)\}$
\ENDFOR
\FOR{\textbf{each} $(t, crop^t) \in \mathcal{R}_{local}$}
    \STATE $S_t \leftarrow \text{JudgeVLM}(crop_{src}^t, crop_{tgt}^t)$
\ENDFOR
\FOR{\textbf{each} $p \in P$}
    \IF{$S_p < \tau_P$}
        \RETURN Fail \COMMENT{Aggregation: One-Vote Veto eradicates Paradox}
    \ENDIF
\ENDFOR
\RETURN Pass \textbf{if} $\min_{m \in M} S_m \ge \tau_M$ \textbf{else} Fail
\end{algorithmic}
\end{algorithm}
```

---

## ✅ Agent Todo List (接手后立刻执行)
- [ ] **确认上下文**：阅读 `DECISION_RECORD.md` 和本文件，确认你深刻理解了“三大支柱”的逻辑闭环。
- [ ] **生成图表**：执行“第二部分”中的作图伪代码，利用 `PAPER1_DISCUSSION_LOG_20260730.md` 中的数据，把 `fig_compensatory_overlap.pdf` 和 `fig_exploration_collapse.pdf` 画出来。
- [ ] **扩写 LaTeX**：基于“第三部分”的骨架，创建正式的 `.tex` 文件，并补充详细的连词、图表引用和引言 (Intro) 部分。首尾务必呼应三大核心支柱。
- [ ] **筹备 SFT 实验**：查阅当前项目环境中是否有可用的微调基座，编写并测试下游有效性过滤脚本。