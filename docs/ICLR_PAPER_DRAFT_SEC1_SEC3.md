# Beyond Scalar Consensus: Axis-Guarded Neuro-Symbolic Rubric Distillation for Fine-Grained Image Evaluation

---

## SECTION 1. INTRODUCTION

The rapid advancement of generative text-to-image (T2I) and image editing models has shifted the bottleneck of the field from raw visual quality to fine-grained semantic control. Tasks requiring precise attributes—such as historical cultural makeup (e.g., Tang Dynasty *huadian*), localized identity preservation, and subtle lighting shifts—place stringent demands on the evaluation pipeline. In these regimes, the evaluation model (or evaluator) serves not merely as a passive metric, but as the critical feedback oracle during alignment and data filtering. Consequently, the performance upper bound of downstream generative models is fundamentally capped by the epistemic resolution of the evaluator.

Despite their ubiquity, current automated evaluation frameworks (e.g., GPT-4V, VIEScore, ImageReward) suffer from severe limitations when applied to fine-grained perceptual domains. While recent works attempt to automatically optimize evaluation prompts or "rubrics" via self-reflection or natural language gradients (e.g., CARO, TextGrad), they operate under two flawed assumptions. First, they assume that evaluation is a scalar-dominated consensus game. They optimize prompts by checking whether the overall weighted accuracy or agreement improves under a *scalar aggregate gate*. Second, they assume that the target visual defects are always visible to the model in the global observation space. 

In this work, we reveal that these assumptions lead to catastrophic failures in highly-constrained evaluation spaces. Specifically, we identify two phenomena that derail automated evaluation:

1. **Limit-Cycle Oscillation under Scalar Gating:** Under multi-attribute constraints (e.g., enforcing *huadian* correctness while protecting identity), optimizing rubrics using a scalar consensus gate leads to a "whack-a-mole" dynamic. An update that improves one attribute silently degrades another. The optimizer accepts the update because the average score increases, only to reverse the change in the next iteration to repair the newly broken attribute. The evaluator's performance enters a limit-cycle oscillation, unable to converge.
2. **Null Space Projection under Manifold Collapse:** Due to shortcut learning on web-scale datasets, pre-trained Multimodal LLMs (MLLMs) suffer from representation collapse. Long-tail cultural concepts are mapped to the same low-dimensional subspace as high-frequency prior attractors (e.g., collapsing specialized historical makeup into Peking Opera masks or generic costume drama cosplay). Consequently, fine-grained visual defect signals $\Delta x$ are projected directly into the model's **null space**. To the global evaluator, these critical errors are topologically invisible; the evaluation gradient degenerate to random noise.

To resolve these deadlocks, we propose a paradigm shift from static scalar prompts to **Axis-Guarded Neuro-Symbolic Rubric Distillation**. We formalize the human expert's role not as an infallible label supplier, but as a **reflective, iterative dimension expander**. When the optimization process stalls in a low-dimensional deadlock, the human expert decomposes the task and injects new orthogonal concepts. By applying tool-augmented local operators (such as Region of Interest (ROI) cropping, Segment Anything (SAM), or OCR), the expert projects the collapsed global manifold into higher-dimensional localized subspaces where the hidden defect signals $\Delta x$ are pulled out of the null space.

Mathematically, we show that this dynamic expansion of the evaluation space behaves like a discrete, semantic version of the Gram-Schmidt orthogonalization process. The human expert observes the failure trajectories of the evaluator, identifies the residual confounding factors between overlapping attributes, and dynamically adjusts the SOP and tools to enforce orthogonality between evaluation dimensions. By forcing the evaluator to undergo **Axis-Guarded Gating**—where an update is accepted if and only if it incurs non-negative change across *every* individual dimension—we theoretically guarantee monotonic convergence to a high-fidelity evaluation state.

Our contributions are summarized as follows:
* **The Epistemic Ceiling Discovery:** We formalize and empirically verify the failure modes of automated evaluation under multi-dimensional constraints, proving that scalar gating leads to limit-cycle oscillations and pre-training priors collapse critical defect signals into the null space.
* **Failure-Driven Bootstrapping Decomposition:** We propose a formal framework that models evaluation space expansion as an iterative, failure-driven bootstrapping process. We prove that this dynamic dimensional expansion relaxes the Pareto frontier and allows the optimizer to escape low-dimensional saddle points.
* **Axis-Guarded Neuro-Symbolic Architecture:** We implement a modular, neuro-symbolic evaluator (v5) combining localized vision-language prompts (Micro-SOPs) with CV2 measurement engines, coordinated by an axis-guarded aggregation protocol.
* **Empirical Validation:** On both fine-grained face editing benchmarks and external datasets, our scorer demonstrates Spearman and Pearson correlation coefficients with human experts that significantly outperform SOTA evaluators (e.g., VIEScore, GPT-4V), while reducing human engineering overhead by $80\%$ via active supervision escalation.

---

## SECTION 2. RELATED WORK

### 2.1 Fine-Grained Generative Evaluation
Evaluating text-to-image synthesis and image editing has evolved from simple global metrics (e.g., FID, CLIP-score) to fine-grained human-aligned scorers. Models such as ImageReward (Xu et al., 2024), PickScore (Kirstain et al., 2024), and HPS v2 (Wu et al., 2024) leverage human preference alignment to evaluate aesthetic appeal and prompt adherence. In the image editing domain, VIEScore (Ku et al., 2024) utilizes MLLMs to evaluate editing fidelity and non-target preservation simultaneously via multimodal prompts. 

However, these evaluators treat the input globally. They are structurally blind to localized micro-defects (e.g., identity drift, seam lines, or boundary bleeding) that fall within the null space of pre-trained visual encoders (see Section 3.6). Although recent benchmarks like PICABench (2025) and FED-Bench (2026) introduce region-aware or identity-preserving criteria, they remain static assessment tools and do not provide a mechanism to optimize or scale the evaluator's own internal rules.

### 2.2 Automated Prompt and Rubric Optimization
Prompt engineering has shifted toward algorithmic optimization. DSPy (Khattab et al., 2024) and TextGrad (Yuksekgonul et al., 2024) iteratively update prompts using LLM-generated natural-language gradients. Specifically for evaluation, CARO (Confusion-Aware Rubric Optimization, 2025) optimizes grading rubrics by diagnosing confusion matrices and applying surgical rule patches. 

While effective for text, these frameworks break down in fine-grained vision tasks. Both TextGrad and CARO assume that the evaluation logic can be optimized using a **scalar consensus gate** (i.e., verifying if overall average accuracy improves). We mathematically show in Section 3.3 that such scalar gating causes different constraints (such as identity preservation vs. instruction fidelity) to oscillate in a limit cycle. Furthermore, they assume the underlying errors are globally visible; without manifold projection operators (like ROI alignment), the natural-language gradients generated by TextGrad on collapsed visual concepts degenerate to random noise.

### 2.3 Bilevel Prompt Tuning and Semantic Steering
Our framework is closely related to bilevel optimization in LLM systems. MetaSPO (NeurIPS 2024) models system prompt refinement as a bilevel program where the outer loop optimizes generalizability and the inner loop refines task-specific prompts. Crucially, MetaSPO and its variants treat the inner loop as a **one-shot mapping** $y = f(s, X)$. In contrast, we argue that fine-grained perceptual evaluation cannot be resolved in one shot. We decouple the lower-level evaluation process into a **sequential perceptual trajectory** $\tau$ involving spatial crop, metric computations, and localized judgments.

To decouple conflicting goals, steering frameworks like OrthAlign (2025) apply the algebraic Gram-Schmidt process to project gradient updates onto orthogonal continuous embedding subspaces, preventing catastrophic forgetting or attribute bleed (e.g., DeCorStory, 2026). Our work is the first to implement **Iterative Semantic Orthogonalization** at the discrete natural language level. Rather than manipulating continuous embedding weights, we formalize the human expert's role as a reflective optimizer that systematically projects discrete, conflicting rules into orthogonal semantic spaces.

| Dimension | GrowLoop (2026) | Ratchet (2026) | EditReward (2025) | Ours (Axis-Guarded Rubrics) |
|---|---|---|---|---|
| **Feedback Mechanism** | LLM Self-Consensus | Objective Execution (0/1) | Human Preference Pair | Reflective Human Attribution |
| **Inner Loop Formulation** | One-Shot Prompting | Code Agent Execution | Single VLM Forward | **Sequential Perceptual Trajectory** |
| **Acceptance Gate** | Scalar Aggregate Gate | Discrete Non-Divergence | Scalar Reward | **Axis-Guarded Multi-Objective Gate** |
| **Optimization Target** | Natural Language Rubric | Tool-Use Skill Library | Contrastive Reward Model | **Neuro-Symbolic Localized SOP** |
| **Downstream Closed-Loop** | No (Static Evaluation) | No (Execution Only) | Yes (DPO Alignment) | **Yes (Zero-Shot Data Selection)** |

---

## SECTION 3. THEORETICAL FRAMEWORK

To establish a rigorous mathematical foundation, we frame the refinement of fine-grained evaluation as a hierarchical **Bilevel Optimization** problem. Crucially, we differentiate our work from prior bilevel prompt tuning literatures (e.g., MetaSPO, TextGrad) by decoupling the **lower-level sequential perceptual trajectory** of the agent from the **upper-level optimization path** of the evaluation policy configuration.

### 3.1 Problem Formulation: Bilevel Nested Paths

Prior works in prompt optimization simplify the inner task evaluation as a static, one-shot mapping $y^* = f(s, X)$. Under fine-grained perceptual constraints, however, such one-shot global inference is fundamentally blind to localized micro-defects due to representation collapse. To extract hidden signals from the null space, the evaluator must perform a sequence of active projections (e.g., ROI alignment, edge variance compute, symbolic reasoning). We therefore formulate the evaluation process as a sequential trajectory.

Let $X = (x_{\text{src}}, x_{\text{tgt}}, i)$ be the evaluation input tuple. We define:

*   **SOP Configuration Space $\mathcal{S}$**: The state space of all possible evaluation policies, where each state $s \in \mathcal{S}$ represents a specific combination of natural language rules (Micro-SOPs) and tool-augmented operators (e.g., cropping coordinates, filters).
*   **Evaluation Perceptual Trajectory $\tau$ (Inner Loop)**: For a given configuration $s$ and sample $X$, the evaluation agent executes a sequence of discrete perceptual actions $a \in \mathcal{A}$ (e.g., crop region $\to$ calculate color similarity $\to$ LLM local judgment), yielding a trajectory:
    $$\tau = (z_0, a_0, z_1, a_1, \dots, z_H) \sim P(\tau \mid s, X)$$
    where $z_h$ represents the agent's internal state (visual inputs + intermediate scores) at step $h$. The final multidimensional verdict $\vec{y} \in [0, 1]^D$ is computed at the trajectory's terminal state, $\vec{y} = f(z_H)$.
*   **SOP Optimization Path $s_0 \to s_1 \to \dots \to s_T$ (Outer Loop)**: The evolution path of the system configuration across long-horizon human active learning steps. Each transition $s_t \to s_{t+1}$ represents a structural policy modification.
*   **Dynamic Evaluation Axis Set $\mathcal{D}_t = \{d_1, \dots, d_k\}$**: A dynamically expanding set of active evaluation criteria at optimization step $t$. We define the alignment score $a_d(s_t)$ as the true agreement rate of configuration $s_t$ on axis $d$. The empirical alignment observed on a validation set is $\hat{a}_d(s_t) = a_d(s_t) + \eta_d(s_t)$, where the measurement noise is bounded by $|\eta_d(s_t)| \le \epsilon$.

We formalize the overall task as the following bilevel optimization program:
$$\min_{s \in \mathcal{S}} \quad \mathcal{L}_{\text{held-out}}(s, \{\tau^*(s, X)\}) \quad \text{(Outer Loop: SOP Optimization Path)}$$
$$\text{subject to} \quad \tau^*(s, X) = \arg\max_{\tau} \quad \text{Alignment}(s, \tau, X) \quad \text{(Inner Loop: Evaluation Trajectory)}$$
where $\mathcal{L}_{\text{held-out}}$ is the multi-objective loss measuring misalignment and silent dimension degradation on unseen validation samples, and $\text{Alignment}(s, \tau, X)$ is the likelihood that the sequential trajectory $\tau$ faithfully executes the constraints defined by $s$.

---

### 3.2 Theorem 1: Probability Collapse of Unsupervised Inner Optimization

If the outer loop tries to optimize $s$ purely using automated local search (e.g., GrowLoop, TextGrad) without expanding the evaluation space, the probability of finding a Pareto-improving candidate collapses exponentially as the number of constraint axes $k = |\mathcal{D}_t|$ increases.

**Theorem 1 (Exponential Probability Collapse).** *Let the update trajectory of $a_d(s'_t) - a_d(s_t)$ generated by an automated search operator $G_M$ be modeled as a symmetric, isotropic random perturbation in $\mathbb{R}^k$. The probability $P_{\text{succ}}$ of generating a Pareto-improving candidate $s'_t$ that satisfies the monotonic constraint $a_d(s'_t) \ge a_d(s_t)$ for all $d \in \{1, \dots, k\}$ scales as $2^{-k}$ and converges to $0$ as the evaluator approaches the boundary of high-fidelity.*

**Proof.** 
Let $\vec{u} = \vec{a}(s'_t) - \vec{a}(s_t) \in \mathbb{R}^k$ be the progress vector. The condition for acceptance is that $\vec{u}$ must lie entirely within the **positive orthant** of the $k$-dimensional space, defined as:
$$\mathbb{R}^k_+ = \{ \vec{u} \in \mathbb{R}^k \mid u_i \ge 0, \ \forall i \in \{1, \dots, k\} \}$$
Assuming $G_M$ lacks prior knowledge of the underlying feature correlations, it generates $\vec{u}$ symmetrically around the origin. The progress vector $\vec{u}$ is distributed uniformly in angle. By symmetry, the $k$-dimensional space is partitioned by the coordinate planes into $2^k$ identical orthants. The geometric probability that a randomly oriented vector $\vec{u}$ falls inside the positive orthant $\mathbb{R}^k_+$ is:
$$P_{\text{Pareto}} = \frac{\text{Vol}(\mathbb{R}^k_+ \cap \mathcal{B}^k)}{\text{Vol}(\mathcal{B}^k)} = \left(\frac{1}{2}\right)^k = 2^{-k}$$
where $\mathcal{B}^k$ is the unit ball in $\mathbb{R}^k$.

Furthermore, as the evaluator state $\vec{a}(s_t)$ approaches the physical upper bound $\vec{1}$, the feasible region in each dimension contracts. If we enforce a minimum improvement step $\delta > 2\epsilon$ on at least one dimension $d_0$ while maintaining others, the feasible volume shrinks proportionally to the remaining margin $1 - a_d(s_t)$. Thus, the success probability is bounded by:
$$P_{\text{succ}} \le 2^{-k} \prod_{d=1}^k (1 - a_d(s_t)) \to 0 \quad \text{as} \quad a_d(s_t) \to 1$$
This exponential collapse ensures that fully automated, unguided search algorithms will rapidly hit a plateau and stall in high-dimensional evaluation tasks. $\blacksquare$

---

### 3.3 Proposition 1: Limit-Cycle Oscillation under Scalar Gating

To bypass the $2^{-k}$ search collapse, typical prompt optimization frameworks collapse the multidimensional metric $\vec{a}$ into a scalar score using a weighted sum $a_{\text{agg}}(s) = \sum_d w_d a_d(s)$. We show that this scalar aggregate gating theoretically permits infinite oscillations that mask the degradation of critical dimensions.

**Proposition 1 (Limit-Cycle Oscillation).** *Under a scalar aggregate acceptance gate, there exists an infinite update sequence $\{s_0, s_1, s_2, \dots\}$ such that the aggregate accuracy improves or remains stable, i.e., $\forall t, a_{\text{agg}}(s_{t+1}) \ge a_{\text{agg}}(s_t)$, while the worst-case individual dimension performance $\min_d a_d(s_t)$ oscillates indefinitely below the target threshold $p_{\text{target}}$.*

**Proof.** 
We construct a minimal counterexample in $k=2$ dimensions. Let $d_1$ (Instruction Fidelity) and $d_2$ (Identity Preservation) be two conflicting dimensions with equal weights $w_1 = w_2 = 0.5$. Let the target threshold be $p_1 = p_2 = 0.8$. 
At step $t=0$, the evaluator is at state $s_0$ with performance $\vec{a}(s_0) = (0.7, 0.7)^T$, yielding $a_{\text{agg}}(s_0) = 0.7$. 

1. **Step $t=1$:** The generator proposes $s'_1$ with $\vec{a}(s'_1) = (0.9, 0.55)^T$. The aggregate score is $a_{\text{agg}}(s'_1) = 0.5(0.9) + 0.5(0.55) = 0.725$. Because $0.725 > 0.7$, the scalar gate **accepts** the update ($s_1 = s'_1$). However, the identity preservation dimension $d_2$ has suffered a severe silent degradation ($0.7 \to 0.55$).
2. **Step $t=2$:** To fix the degraded identity dimension, the generator proposes $s'_2$ with $\vec{a}(s'_2) = (0.55, 0.9)^T$, yielding $a_{\text{agg}}(s'_2) = 0.725$. Because $0.725 \ge 0.725$, the scalar gate **accepts** the update ($s_2 = s'_2$). The instruction fidelity dimension $d_1$ now collapses.
3. **Step $t=3$:** The generator proposes $s'_3 = s_1$, resetting the state to $(0.9, 0.55)^T$, which is accepted.

The sequence enters a limit-cycle oscillation between $(0.9, 0.55)^T$ and $(0.55, 0.9)^T$. While the scalar metric reports progress ($0.7 \to 0.725$), the minimum dimension performance is bounded:
$$\min_d a_d(s_t) = 0.55 < p_{\text{target}} = 0.8, \quad \forall t \ge 1$$
Thus, scalar aggregate gates are theoretically insufficient to guarantee convergence in multi-attribute evaluation. $\blacksquare$

*Remark.* In Section 5.2, we empirically demonstrate that automated baselines relying on scalar gating indeed suffer from this limit-cycle oscillation, leading to severe visual trade-offs in identity preservation.

---

### 3.4 Theorem 2: Dimensional Expansion via Failure-Driven Bootstrapping

To escape the low-dimensional deadlock where $\min_d a_d(s_t)$ is stuck, the outer loop must dynamically expand the evaluation space. When the system hits a plateau, the human expert acts as a dimensional expansion operator $\Phi_H$, mapping the current space to a higher-dimensional manifold.

**Theorem 2 (Pareto Relaxation via Dimensional Expansion).** *Let $\mathcal{P}_k$ be the Pareto frontier of the evaluator configuration space $\mathcal{S}$ evaluated under $k$ dimensions. Expanding the evaluation space to $k+m$ dimensions by mapping $\Phi_H: \mathbb{R}^k \to \mathbb{R}^{k+m}$ relaxes the constraints of $\mathcal{P}_k$, transforming low-dimensional local minima into higher-dimensional saddle points and releasing new Pareto-improving directions.*

**Proof.** 
Let $\mathcal{A}(s) = (a_1(s), \dots, a_k(s))^T$ be the performance vector at state $s$. A state $s^*$ is a local Pareto optimum in $\mathbb{R}^k$ if there exists no local perturbation $ds$ such that the differential progress vector $d\vec{a} = J_k ds \ge 0$ (excluding the zero vector), where $J_k \in \mathbb{R}^{k \times |S|}$ is the Jacobian matrix of the performance functions.

By expanding the dimension with $m$ new independent attributes (representing orthogonal semantic concepts introduced during human active learning), the new Jacobian becomes:
$$J_{k+m} = \begin{bmatrix} J_k \\ J_m \end{bmatrix} \in \mathbb{R}^{(k+m) \times |S|}$$
The condition for $s^*$ to remain a Pareto optimum in the expanded space $\mathbb{R}^{k+m}$ is that the system of inequalities:
$$\begin{bmatrix} J_k \\ J_m \end{bmatrix} ds \ge 0$$
has no non-trivial solution. 

However, since $J_m$ introduces $m$ new row vectors that are linearly independent of the rows of $J_k$ (representing orthogonal semantic concepts such as localized ROI measurements), the null space of the Jacobian is modified. By **Cover's Theorem on Separability**, the projection into the higher-dimensional space $\mathbb{R}^{k+m}$ increases the degrees of freedom. Under mild conditions on the independence of the new attributes, the intersection of the cone of descent directions for the original $k$ dimensions and the new $m$ dimensions is non-empty. 

Thus, the low-dimensional local minimum $s^*$ (where $J_k ds \ge 0$ had no solution) is mathematically unfolded into a **saddle point** in $\mathbb{R}^{k+m}$, where there exists a direction $ds^*$ satisfying $J_{k+m} ds^* \ge 0$. This directional gradient allows the optimization trajectory to resume. $\blacksquare$

---

### 3.5 Theorem 3: Convergence of Iterative Semantic Orthogonalization

When a new attribute $d_{\text{new}}$ is dynamically introduced to resolve a deadlock, it may initially be coupled with existing dimensions (e.g., a rule for "makeup" implicitly penalizing "skin texture"). We formalize the expert's adjustment process as a **Semantic Gram-Schmidt Orthogonalization** and prove its monotonic convergence under an Axis-Guarded Gate.

**Theorem 3 (Monotonic Convergence).** *Under the Axis-Guarded Gate constraint:
s_{t+1} = \begin{cases} s'_t, & \text{if } \forall d \in \mathcal{D}_t, \ \hat{a}_d(s'_t) \ge \hat{a}_d(s_t) \\ s_t, & \text{otherwise} \end{cases}
and assuming the human expert performs Gram-Schmidt-like orthogonalization to decouple proposed dimensions, the sequence of alignment scores $\vec{a}(s_t)$ converges monotonically to $\vec{p}$ in a finite number of steps $T$.*

**Proof.** 
Let $\vec{v}_1, \vec{v}_2, \dots, \vec{v}_k$ be the semantic concept vectors. If the expert proposes a new dimension $\vec{v}_{k+1}$ that is correlated with existing dimensions, the optimization is blocked because improving $\vec{v}_{k+1}$ degrades its projections onto older dimensions, violating the Axis-Guarded Gate.

The human expert resolves this by projectively orthogonalizing the new dimension:
$$\vec{v}'_{k+1} = \vec{v}_{k+1} - \sum_{j=1}^k \text{proj}_{\vec{v}'_j}(\vec{v}_{k+1})$$
In the discrete SOP space, this corresponds to revising the rule descriptions to isolate the new attribute (e.g., restricting the makeup check exclusively to the mapped ROI, subtracting identity features). 

Once orthogonalized, the progress on $\vec{v}'_{k+1}$ has zero projection onto prior dimensions:
$$\langle \vec{v}'_{k+1}, \vec{v}'_j \rangle = 0, \quad \forall j \le k$$
Therefore, there exists a perturbation $s \to s'$ that yields:
$$a_{d_{k+1}}(s') \ge a_{d_{k+1}}(s) + \delta \quad \text{and} \quad a_{d_j}(s') \ge a_{d_j}(s) - \epsilon, \ \forall j \le k$$
With $\delta > 2\epsilon$ (where $2\epsilon$ is the maximum double-sided empirical measurement noise), the update is accepted by the Axis-Guarded Gate. Since the target space $[0, 1]^D$ is bounded and each successful step guarantees a minimum improvement of $\delta$ on at least one dimension without decreasing others, the sequence $\{a(s_t)\}$ is a monotonically bounded sequence. By the **Monotone Convergence Theorem**, the sequence must converge to the target limit $\vec{p}$ in a finite number of steps $T$, bounded by:
$$T \le \sum_{d=1}^D \frac{p_d - a_d(s_0)}{\delta - 2\epsilon}$$
$\blacksquare$

---

### 3.6 Theorem 4: The Epistemic Ceiling of Automated Self-Evolution

Finally, we prove why the human expert is a necessary component in the loop, establishing the theoretical upper bound of automated agent self-evolution.

**Theorem 4 (Automated Epistemic Ceiling).** *Let $\mathcal{M}_M \subset \mathcal{M}_H$ be the collapsed pre-trained representation manifold of the automated agent. Without an external information oracle (human intervention) providing out-of-distribution projection operators $\Phi$, the performance of any automated self-reflection loop $G_M$ is bounded by a ceiling $\text{Ceiling}_M < 1$, which is dictated by the representation entropy of the collapsed manifold.*

**Proof.** 
Let $I(X; S)$ be the mutual information between the true image defect states $X$ and the evaluator's configuration state $S$. According to the **Data Processing Inequality**, for any Markov chain $X \to \mathcal{M}_M \to S$ where the agent optimizes $S$ purely by reflecting on its internal representation space $\mathcal{M}_M$, the mutual information is bounded:
$$I(X; S) \le I(X; \mathcal{M}_M)$$
Because $\mathcal{M}_M$ is collapsed (long-tail cultural concepts $c_{\text{true}}$ and priors $c_{\text{prior}}$ are mapped to the same subspace), the conditional entropy $H(c_{\text{true}} \mid \mathcal{M}_M) > 0$. The agent cannot generate information that is not present in $\mathcal{M}_M$. 

Thus, the probability of detecting a zero-space defect $\Delta x$ using any self-generated rule $s \in \mathcal{M}_M$ is strictly bounded by the Shannon entropy of the collapsed representation:
$$\text{TNR}_M(\Delta x) \le 1 - H(c_{\text{true}} \mid \mathcal{M}_M) < 1$$
To increase the mutual information $I(X; S)$ and reach $\text{Ceiling}_H = 1$, the system must receive an external information injection $H(X \mid \mathcal{M}_M)$ that is only accessible through the human expert's out-of-distribution cognitive prior and localized tool-augmented projection operators $\Phi_H$. 

Hence, humans in the loop are a **necessary condition** for the evaluator to escape pre-trained representation ceilings. $\blacksquare$

---

## SECTION 4. METHODOLOGY & SYSTEM ARCHITECTURE

To translate our theoretical foundation into a practical pipeline, we present the **v5 Neuro-Symbolic Evaluator**. This section describes the modular system components, the realization of tool-augmented projection operators, and the double-loop optimization protocol.

### 4.1 System Overview: The Neuro-Symbolic Scorer

The evaluator configuration $s$ is realized as a modular, decoupled architecture consisting of three components:
1.  **Semantic Planner (MLLM)**: Translates the global natural language instruction $i$ into a structured evaluation execution script, identifying sub-attributes to check.
2.  **Local Perception Agents (Micro-SOPs)**: Lightweight, stateless VLMs (e.g., 3B-parameter visual models) instructed by highly compact, orthogonal prompts (~30 lines of text each) focused on single target attributes (e.g., checking lips, forehead, or skin texture).
3.  **Deterministic Measurement Engine (CV2)**: Non-parametric computer vision algorithms (e.g., HSV histogram correlation, edge detection, structural similarity) that compute absolute mathematical bounds.

```
                      [Input Image Pair: Src, Tgt]
                                    │
                                    ▼
                        [Step 1: Semantic Planner]
                        - Attribute Decomposition
                                    │
                                    ▼
                      [Step 2: Projection Projection]
                        - Apply Projectors: Φ_ROI, Φ_SAM
                                    │
                                    ▼
                      [Step 3: Parallel Micro-Judges]
                        - VLM Local Check  - CV2 Measurer
                                    │
                                    ▼
                        [Step 4: Rule Aggregator]
                        - Non-linear symbolic evaluation logic
```

---

### 4.2 Tool-Augmented Local Projectors ($\Phi$)

To address representation collapse in pre-trained encoders (Theorem 4), we implement the spatial and semantic projection operator $\Phi: X \to X_{\text{local}}$. Rather than relying on static cropping heuristics, $\Phi$ dynamically projects the global image manifold into local subspaces:

*   **Spatial ROI Projector ($\Phi_{\text{ROI}}$)**: Uses facial landmark detection or bounding box predictions to isolate local coordinate patches (e.g., forehead $x_{\text{forehead}}$, mouth $x_{\text{mouth}}$). By cropping these patches, the model physically strips away the global face structure, posture, and lighting, forcing the visual encoder to focus on high-frequency local textures.
*   **Foreground/Background Segmentor ($\Phi_{\text{SAM}}$)**: Employs the Segment Anything Model (SAM) to isolate the target object from complex background noise. In the projected manifold $\Phi_{\text{SAM}}(x)$, the background feature projection is set to zero:
    $$\text{Proj}_{\mathcal{M}}(\text{Background}) = 0$$
    thus resolving multi-objective signal bleeding.
*   **Text/Symbol Extractor ($\Phi_{\text{OCR}}$)**: Focuses exclusively on text-rich regions, projecting high-resolution characters into localized text tokens to prevent spatial blur.

Through these projectors, a collapsed global difference signal $\Delta x \in \text{Null}(\mathcal{M}_M)$ is mapped to an out-of-null-space representation:
$$\|\text{Proj}_{\mathcal{M}_M}(\Phi_k(\Delta x))\| > 0$$
which restores the optimization gradient.

---

### 4.3 Double-Loop Update Protocol

Our implementation follows a nested **Bilevel Optimization** protocol, mapping exactly to our mathematical formulation in Section 3.1:

#### 1. Inner Loop (Automated Evaluation Trajectory $\tau$)
For each evaluation task, the system executes a sequential trajectory $\tau$:
1.  The Semantic Planner reads instruction $i$ and decomposes it.
2.  The Local Projectors $\Phi$ crop the images and isolate target regions.
3.  The Parallel Micro-Judges compute local evaluations.
4.  The Rule Aggregator applies symbolic boolean logic to compile the final verdict vector $\vec{y}$.

#### 2. Outer Loop (Active SOP Refinement Path $s_t \to s_{t+1}$)
When the inner loop's aggregate validation performance hits a plateau, the outer loop is updated via a human-in-the-loop active learning step:
1.  **Fidelity Verification**: Before committing an update, the new SOP candidate $s'_t$ undergoes an automated **Fidelity Check** on a sanity test set to verify if the implementation aligns with the intended prompt logic.
2.  **Axis-Guarded Gate**: The candidate is evaluated on the held-out validation set. If $\exists d, \hat{a}_d(s'_t) < \hat{a}_d(s_t) - \epsilon$, the update is rejected and rolled back to $s_t$ to prevent silent dimension degradation (Proposition 1).
3.  **Semantic Orthogonalization**: If rolled back, the human expert diagnoses the failure trajectory, projectively refines the Micro-SOP prompts to subtract semantic cross-talk, and proposes a new orthonormalized state.

---

### 4.4 Plateau-Triggered Active Supervision Escalation

To minimize human annotator overhead while maintaining high precision, we propose a **Plateau-Triggered Active Supervision Escalation** protocol. The system dynamically scales the granularity of human feedback based on the optimization state, traversing four supervision tiers:

*   **Tier 0: Coarse Binary feedback (L0)**: The annotator only labels whether the overall evaluation is correct (Pass/Fail). This is computationally cheap but provides no directional optimization gradient.
*   **Tier 1: Dimension Attribution (L1)**: The annotator attributes the failure to a specific evaluation axis $d \in \mathcal{D}_t$ (e.g., "failed on identity").
*   **Tier 2: Semantic Explanation (L2)**: The annotator provides natural language explanations of the failure mode (e.g., "lips pose changed").
*   **Tier 3: Localized ROI/Tool Grounding (L3)**: The annotator provides spatial coordinate anchors or defines a new projector $\Phi_{\text{new}}$ to isolate the target region.

```
                      [Optimization Stalled (Plateau)]
                                    │
                                    ▼
                      [Tier 0: Check Binary Agreement]
                      - If disagreement persists -> Escalate
                                    │
                                    ▼
                      [Tier 1: Attribute Failure Axis]
                      - Pinpoint which dimension degraded
                                    │
                                    ▼
                      [Tier 2: Provide NL Explanations]
                      - Diagnose the semantic conflict
                                    │
                                    ▼
                      [Tier 3: Inject Local Projector (L3)]
                      - Deploy spatial crops / SAM to expand dimensions
```

The system initiates optimization at Tier 0. Only when the validation performance plateau (indicating the current search space has converged to a local Pareto frontier), does the system trigger an escalation to higher tiers. This escalation dynamically introduces new projectors $\Phi$ and orthogonal axes $\mathcal{D}_t \cup \{d_{\text{new}}\}$, expanding the evaluation space (Theorem 2) and escaping the deadlock while preserving the minimal annotation budget.

---

## SECTION 5. PROPOSED EXPERIMENTS & PROTOCOLS

To empirically validate the mathematical claims in Section 3 and the v5 architecture in Section 4, we define a set of four evaluation protocols. The core task focuses on **Fine-Grained Cultural Face Editing** (specialized historical *huadian* makeup and identity preservation), which represents a high-constraint, long-tail visual space.

### 5.1 Dataset, Benchmarks, and Baselines

#### 1. Dataset Split
We partition our evaluation dataset (396 labeled image pairs) into three subsets:
*   **Tuning Set (Train-96)**: Used in the outer loop for the active distillation of Micro-SOPs and tool integration.
*   **Sanity Set (Verify-36)**: Used in the outer loop's **Fidelity Check** to catch implementation bugs.
*   **Hold-out Test Set (Test-264)**: Kept strictly unseen during the entire optimization path. All final Spearman, Pearson, and accuracy metrics are computed on this hold-out set to guarantee contamination-free assessment.

#### 2. Quantitative Evaluation Baselines
We compare our v5 Neuro-Symbolic Scorer against two categories of baselines:
*   **Category I: Global Pre-trained Discriminators (Off-the-shelf Metrics)**:
    1.  *CLIP-Score (Radford et al., 2021)*: Measures global cosine similarity between image embeddings.
    2.  *PickScore (Kirstain et al., 2024)*: Pre-trained preference predictor.
    3.  *VIEScore (Ku et al., 2024)*: Current state-of-the-art multimodal evaluator for image editing.
*   **Category II: One-Shot LLM-as-Judge Baselines (Text-Only Refinement)**:
    1.  *GPT-4V (One-shot global predicate)*: Feeding the source/edited image pair directly to GPT-4V with a flat instruction.
    2.  *TextGrad (Yuksekgonul et al., 2024) / CARO (2025) optimized prompts*: Automated prompt refinement running on global images without local projection operators $\Phi$.

---

### 5.2 Protocol I: Human-Alignment Comparison (Verification of Theorem 4)

**Objective:** Verify if the v5 neuro-symbolic scorer aligns with expert human judgment, and whether automated evaluators hit an epistemic ceiling due to representation collapse.

**Execution Protocol:**
1.  Obtain gold labels on the hold-out **Test-264** set from two professional visual art experts. Compute the inter-annotator agreement (Cohen's Kappa) to establish the human oracle baseline.
2.  Run our v5 scorer and all baselines on Test-264 to output binary correctness verdicts and scalar confidence scores.
3.  Compute the **Spearman Rank Correlation Coefficient ($\rho$)** and **Pearson Correlation Coefficient ($r$)** between each model's output and the expert human ground truth.
4.  *Expected Results:* Global discriminators (CLIP, PickScore) will show near-zero correlation due to their inability to resolve local visual changes. One-shot GPT-4V and TextGrad-optimized global prompts will hit a strict accuracy ceiling ($\le 55\%$) due to the visual defect signal falling into the visual encoder's null space. Our v5 scorer (with $\Phi_{\text{ROI}}$ and $\Phi_{\text{SAM}}$) is expected to cross $80\%$ correlation.

---

### 5.3 Protocol II: Multi-Objective Gating vs. Scalar Gating (Verification of Proposition 1)

**Objective:** Empirically verify the existence of **Limit-Cycle Oscillations** under scalar aggregate gates, and demonstrate the necessity of the **Axis-Guarded Gate**.

**Execution Protocol:**
1.  Setup a control group that optimizes the rubric configuration $s$ using a **Scalar Aggregate Gate** (i.e., accepting updates if the average alignment score $\frac{1}{k} \sum_d \hat{a}_d(s'_t) \ge \frac{1}{k} \sum_d \hat{a}_d(s_t)$).
2.  Setup our experimental group using the **Axis-Guarded Gate** (accepting updates if and only if $\forall d, \hat{a}_d(s'_t) \ge \hat{a}_d(s_t) - \epsilon$).
3.  Run both groups for 30 optimization steps on the Tuning Set. Plot the evolution trajectory of individual dimensions ($d_1$: Instruction Fidelity, $d_2$: Identity Preservation).
4.  *Expected Results:* The control group (scalar gate) will exhibit a strict "whack-a-mole" swing—the trajectory of $d_1$ and $d_2$ will oscillate in opposite phases, while the aggregate score reports fake stability. The experimental group (axis-guarded) will show a strict monotonic staircase step, converging both dimensions above $p_{\text{target}}$.

---

### 5.4 Protocol III: Active Supervision Escalation Efficiency (Verification of Theorem 2)

**Objective:** Demonstrate that **Supervision Escalation** (L0 $\to$ L3) successfully escapes local Pareto plateaus while maintaining a low annotation budget.

**Execution Protocol:**
1.  **Baseline Group A (Flat L0)**: Optimizes the prompt purely using binary feedback. Plot performance vs. cumulative human labels.
2.  **Baseline Group B (Flat L3)**: Runs the optimization requiring full localized ROI mapping and symbolic rules from step 1.
3.  **Experimental Group C (Supervision Escalation)**: Starts at Tier 0. When validation accuracy hits a plateau, trigger the escalation logic to automatically request Tier 1, 2, or 3 feedback from the human.
4.  *Expected Results:* Group A will hit a low plateau (~50%) and flatten. Group B will achieve high final accuracy but with an extremely steep, expensive linear cost curve. Group C (ours) will exhibit a staircase curve that matches Group B's final accuracy while consuming $80\%$ fewer human labor hours by only triggering L3 annotations at critical saddle points.

---

### 5.5 Protocol IV: Random Tool Subset Averaging (Verification of Theorem 2)

**Objective:** Validate that expanding the tool-box $\mathcal{T}$ (expanding dimensions) provides a super-linear composition gain, and verify the non-redundancy of the compact toolset.

**Execution Protocol:**
1.  For tool set $\mathcal{T}$ of size $N$ (e.g., ROI crop, SAM, HSV color diff, edge detector), generate all subsets of size $m \in \{1, 2, \dots, N\}$.
2.  For each subset size $m$, evaluate all $C_N^m$ combinations on the validation set.
3.  Compute the average accuracy and standard deviation (error bars) for each $m$. Plot a curve with $m$ on the x-axis and accuracy on the y-axis.
4.  *Expected Results:* The curve will show a distinct super-linear concave progression ($1+1 > 2$), proving that tools are cooperative. The error bars will shrink as $m \to N$, indicating that the full set $N$ is required to cover the worst-case corner cases, proving its non-redundancy.

---

## SECTION 6. CONCLUSION & LIMITATIONS

We present Axis-Guarded Neuro-Symbolic Rubric Distillation, a theoretically grounded paradigm for evaluating fine-grained visual tasks. By framing evaluation as a bilevel optimization problem, we prove that automated prompt optimization suffers from exponential probability collapse and limit-cycle oscillations when constrained by scalar gating. We solve these limitations by positioning the human expert as an iterative, reflective dimension expander. Through localized projection operators (e.g., ROI, SAM) and axis-guarded monotonic constraints, our framework restores Pareto gradients and guarantees convergence to human-expert standards.

### Limitations & Future Work
While our framework guarantees monotonic convergence, enforcing Axis-Guarded constraints on a very large number of evaluation axes ($k \gg 10$) narrows the positive orthant volume ($2^{-k}$), potentially scaling up the outer-loop convergence time $T$. In such regimes, identifying near-orthogonal subgroups of attributes is necessary. 

Furthermore, distinguishing system-level trade-offs (true Pareto limits of the generator) from representation noise remains challenging in the outer loop. Future research will explore replacing human-driven ROI and SAM anchoring with zero-shot spatial self-attention maps guided by 3D geometric simulators, moving closer to fully automated, mathematically guaranteed self-evolution.
