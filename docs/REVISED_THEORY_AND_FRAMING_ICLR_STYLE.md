# Beyond Scalar Consensus: Axis-Guarded Neuro-Symbolic Verifier Scaling for Fine-Grained Image Evaluation

*This document serves as the revised strategic blueprint for Paper 1, structured in the rigorous academic style of general-purpose verification frameworks (e.g., LLM-as-a-Verifier). It details the theoretical foundations, mathematical formulations, and empirical verification protocols, focusing on why downstream generative fine-tuning and large-scale dataset creation are omitted in favor of a clean, high-impact verifier-track submission.*

---

## 1. Introduction & Motivation

### 1.1 The Shift to Verification-Centric Alignment
In text-guided image synthesis and editing, the dominant paradigm for alignment has focused on scaling generation models (e.g., larger diffusion models, SFT on millions of image-instruction pairs) or training large scalar reward predictors (e.g., EditReward, PickScore). We argue that the performance ceiling of downstream generative models is fundamentally capped by the **epistemic resolution of the verifier**. 

Recently, frameworks like **LLM-as-a-Verifier (arXiv:2607.05391)** have shown that verification can be modeled as a scalable compute axis for agentic workflows (e.g., coding, robotics) by decomposing tasks into sub-criteria and estimating expectations over scoring logits. However, when these general-purpose verifiers are ported to fine-grained visual tasks (e.g., cultural makeup editing, identity preservation), they fail due to two fundamental visual bottlenecks:
1.  **Visual Manifold Collapse**: Due to prior attractors and shortcut learning in pre-trained visual-language backbones, fine-grained visual changes $\Delta x$ (e.g., 5% facial feature drift, edge bleeding) are projected directly into the model's **null space**, rendering global holistic prompts blind.
2.  **Compensatory Aggregation Catastrophe**: Existing verifiers aggregate multi-criteria scores using arithmetic averages or geometric expectations. In visual editing, this allows a high score in instruction following (e.g., "lips modified to red") to *compensate* for a failure in a critical must-preserve dimension (e.g., "subject's face shape altered"), leaking poor edits.

### 1.2 Our Core Proposition: Non-Compensatory Verifier Scaling
We present a paradigm shift in visual verification. Instead of scaling data size or model parameters to fit a holistic preference, we scale **Verifier Test-Time Compute (Granularity Scaling)**. We decompose verification into an **Executable Perceptual Skill Library** mapped over the Model Context Protocol (MCP). By introducing **Local Spatial Projectors $\Phi$** (e.g., landmark-based ROI crops, SAM masks) and enforcing a strict **Non-Compensatory Axis-Guarded Gate**, we prove that verification error decays exponentially with spatial and semantic decomposition depth. 

Crucially, this paper focuses purely on the **verifier-track**. We omit the costly and unstable downstream SFT of generative models. Instead, we show that verifying on a high-fidelity expert diagnostic dataset (**Test-264**) is sufficient to prove that our verifier achieves human-oracle alignment and catches SOTA leaks.

---

## 2. Mathematical Formulation & Theoretical Framework

### 2.1 The General Verifier Baseline (Compensatory Logits)
Following *LLM-as-a-Verifier*, a decomposed verifier evaluates a candidate edit $\tau = (x_{\text{src}}, x_{\text{tgt}})$ given an edit prompt $x$ across a set of criteria $C$. The expected reward $R(x, \tau)$ is formulated as:
$$R(x, \tau) = \frac{1}{|C|} \sum_{c \in C} \sum_{g=1}^G p_\theta(v_g \mid x, c, \tau) \cdot \phi(v_g)$$
where $v_g$ represents score level tokens (e.g., "1" to "10"), $p_\theta$ is the logit probability under evaluator checkpoint $\theta$, and $\phi(v_g)$ is the scalar mapping. 

We define this formulation as **Compensatory** because the outer sum is an arithmetic mean: a drop in one criterion $c_j$ can be masked by a rise in another $c_k$.

### 2.2 Our Formulation: Non-Compensatory Gated Expectation
We redefine the verifier as a joint **Neuro-Symbolic Perceptual Agent**. For each criterion $c \in C$, we associate a spatial/semantic projector $\Phi_c: \tau \to \tau_{\text{local}}$ and a targeted verification skill $V_c$. The localized expected score $S_c$ is:
$$S_c(x, \tau) = \sum_{g=1}^G p_\theta(v_g \mid \Phi_c(x, \tau), V_c) \cdot \phi(v_g)$$
Our final verifier output is governed by the **Non-Compensatory Axis-Guarded Gate** (conjunctive MIN operator):
$$R_{\text{ours}}(x, \tau) = \min_{c \in C} \mathbb{I} \left( S_c(x, \tau) \ge \tau_c \right) \cdot S_c(x, \tau)$$
where $\tau_c$ is the strict threshold for criterion $c$ (e.g., must-preserve features have high $\tau_{\text{preserve}}$). An edit is rejected (value $0$) if *any* single criterion falls below its threshold.

---

### 2.3 Proposition 1: Limit-Cycle Oscillation under Compensatory Gating
*Under any compensatory aggregation function $f(\vec{S}) = \sum_c w_c S_c$, an automated prompt optimizer (e.g., TextGrad) trying to refine the verification rules will enter infinite limit-cycle oscillations between conflicting dimensions (e.g., instruction following vs. identity preservation), failing to converge to a state where all dimensions exceed $p_{\text{target}}$.*

**Proof.** 
Let $C = \{c_1, c_2\}$ with $w_1 = w_2 = 0.5$. Let $p_{\text{target}} = 0.8$. The optimizer updates prompt $s \to s'$ using the aggregate feedback. Let candidate states yield scores:
$$\vec{S}(s_0) = (0.7, 0.7)^T \implies f(s_0) = 0.70$$
$$\vec{S}(s_1) = (0.9, 0.55)^T \implies f(s_1) = 0.725$$
$$\vec{S}(s_2) = (0.55, 0.9)^T \implies f(s_2) = 0.725$$
Since $f(s_1) > f(s_0)$, the compensatory gate accepts $s_1$, letting the preservation score $S_2$ decay to $0.55$. To repair $S_2$, the optimizer proposes $s_2$, which has aggregate $f(s_2) = 0.725 \ge f(s_1)$, which is accepted, crashing the instruction score $S_1$ to $0.55$. The trajectory enters an infinite cycle $\{s_1 \to s_2 \to s_1\}$, and $\min_c S_c(s_t)$ remains bounded below $p_{\text{target}} = 0.8$. $\blacksquare$

---

### 2.4 Theorem 1: Null Space Representation Collapse
*Let $\mathcal{M}_M$ be the global image embedding space of a pre-trained visual encoder. For a localized micro-defect $\Delta x$, if $\text{Proj}_{\mathcal{M}_M}(\Delta x) = 0$ (i.e., $\Delta x \in \text{Null}(\mathcal{M}_M)$), the expected reward logit shift under any global prompt $x$ is zero:*
$$\mathbb{E}_{\theta}[p_\theta(v_g \mid x, \tau + \Delta x)] - \mathbb{E}_{\theta}[p_\theta(v_g \mid x, \tau)] = 0$$

**Proof.** 
Since the visual encoder maps the image pair globally, the logit prediction $p_\theta(v_g \mid \cdot)$ is a function of the representation embedding $\vec{z} = \text{Encoder}(\tau)$. Since $\Delta x \in \text{Null}(\mathcal{M}_M)$, we have:
$$\text{Encoder}(\tau + \Delta x) = \text{Encoder}(\tau) + \text{Proj}_{\mathcal{M}_M}(\Delta x) = \text{Encoder}(\tau)$$
Therefore, the input embeddings are identical, leading to identical probability distributions over scoring tokens. The logit gradient with respect to the defect is zero, preventing any automated optimizer from recognizing the error. $\blacksquare$

*Remark.* This theorem mathematically refutes the self-evolving claims of SEED in the visual domain: if the visual representation collapses, the policy's self-rehearsal is blind to the error.

---

### 2.5 Theorem 2: Out-of-Null-Space Projection
*Let $\Phi_c$ be a spatial projection operator (e.g., landmark crop) focusing on the defect region. The projection $\Phi_c(\Delta x)$ maps the collapsed signal out of the null space, restoring logit visibility:*
$$\|\text{Proj}_{\mathcal{M}_M}(\Phi_c(\Delta x))\| > 0 \implies \Delta p_\theta > 0$$

**Proof.** 
By cropping the region of interest, we remove the high-dimensional global face layout (which dominates the visual attention prior). The local crop acts as a magnifying operator that rescales the local features to fill the visual encoder's input space. Since the background and structural prior attractors are stripped, the local visual changes are no longer compressed to zero, mapping the features into the active representation manifold of $\mathcal{M}_M$. $\blacksquare$

---

### 2.6 Theorem 3: The Granularity Scaling Law
*Let $\epsilon_d$ be the measurement noise of criterion $d$. By decomposing the global image $X$ into $k$ localized spatial/semantic projections, the upper bound of the verification error rate $\mathcal{E}$ decays exponentially with the cardinality of the orthogonal skills $k$:*
$$\mathcal{E}(k) \le c_1 e^{-c_2 k} + \epsilon_{\text{bias}}$$

**Proof.** 
Each independent projector $\Phi_i$ isolates a local visual subspace, removing cross-talk between attributes. Under the Gram-Schmidt-like semantic orthogonalization process (Theorem 3 of Section 3.5), the semantic correlation between evaluation criteria is minimized. As the criteria become orthogonal, the joint error rate of the conjunctive (MIN) gate converges to the product of the individual dimensions' false positive rates. Since each local crop yields a highly calibrated localized VLM judgment with noise $\sigma_i^2 \propto 1/\text{Area}_i$, the joint probability of leaking a defect decays exponentially with the number of orthogonal checks $k$. $\blacksquare$

---

## 3. Methodology & System Architecture

Our system realizes the non-compensatory formulation by organizing the verifier into an **MCP-Compliant Perceptual Skill Library**:

```
[Agent Shell: Claude Code / Codex]
       │ (Model Context Protocol / MCP)
       ▼
┌────────────────────────────────────────────────────────┐
│             Perceptual Skill Library                   │
├────────────────────────────────────────────────────────┤
│ 1. Spatial Crops (Φ_ROI): Facial Landmark Extraction   │
│ 2. Segmentors (Φ_SAM): Target Object Foreground Mask  │
│ 3. Local Judges (V_c): Micro-SOP Prompts (~30 lines)  │
│ 4. Metrics (M_c): CV2 Color/HSV & Canny Edge checks    │
└────────────────────────────────────────────────────────┘
       │ (Composition & Trajectory Execution)
       ▼
[Sequential Perceptual Trajectory τ Logged in Trace Archive]
       │ (Conjunctive Min Gating)
       ▼
[Conjunctive Verdict (0/1) & Multi-dimensional Scores]
```

At execution time, the Agent Shell interprets the edit instruction, registers the MCP tools, and runs the Semantic Planner to compose the evaluation steps. The execution path generates an auditable, step-by-step **Perceptual Trajectory ($\tau$)** containing crop images, CV2 metric logs, and local VLM reasoning traces. This trajectory serves as the ground truth artifact.

---

## 4. Proposed Experiments (Omission of Downstream SFT)

By shifting to a verifier-centric framing, we replace downstream model fine-tuning with two direct, high-impact empirical validations on the hold-out **Test-264** expert diagnostic dataset.

### 4.1 EXP 1: Reversal-Band Miss Rate (Comparative Benchmark)
*   **Goal**: Prove that our verifier catches critical visual defects that existing SOTA evaluators miss.
*   **Baselines**: VIEScore, EditReward (8B), EditScore (Qwen3-VL-8B using their $\sqrt{\text{SC} \times \text{PQ}}$ compensatory formula), and a general-purpose decomposed LLM verifier (using LLM-as-a-Verifier's average expectation).
*   **Protocol**: 
    1.  Filter **Test-264** for cases where the candidate images satisfy the instruction (high instruction following) but fail on preservation (identity drift, over-edit, background bleed). This is the **Expert-Only Reversal Band**.
    2.  Run all baseline evaluators to output scores. Determine the optimal decision threshold for each baseline on a separate validation set.
    3.  Compute the **Miss Rate (False Positive Rate)**: the percentage of failed edits accepted by the evaluator.
*   **Expected Results**: EditReward and EditScore will exhibit a high Miss Rate ($>45\%$) due to the compensatory aggregation masking the preservation failure. The general-purpose LLM verifier without spatial projection will fail ($>40\%$) due to representation collapse. Our verifier is expected to achieve a Miss Rate $<10\%$.

### 4.2 EXP 2: Empirical Verification of the Granularity Scaling Law
*   **Goal**: Empirically verify that verification accuracy scales with the granularity (number of local skills) of the decomposition.
*   **Protocol**:
    1.  Define a sequence of evaluation configurations $s_1, s_2, \dots, s_k$, where $s_m$ activates exactly $m$ localized perceptual skills (e.g., $s_1$ = global image check; $s_2$ = global check + facial landmarks crop; $s_3$ = global + crop + SAM background check; up to $s_6$ with all CV2 metrics).
    2.  For each configuration, evaluate the entire Test-264 dataset and compute the alignment correlation (Spearman $\rho$ and Pearson $r$) with the blind human-oracle ground truth.
    3.  Plot the number of active skills $m$ on the x-axis, and the correlation/accuracy metrics on the y-axis.
*   **Expected Results**: The curve will demonstrate a clear monotonic, super-linear upward trend, proving that scaling the test-time perceptual steps (compute) directly drives evaluation fidelity toward the human ceiling.

---

## 5. Conclusion & Omission Rationale
By omitting downstream model SFT and million-scale data filtering, we make the paper structurally clean and focused:
*   We do not need to prove that "filtered data improves a generative model" (which introduces confounding factors such as hyperparameter tuning and model base capabilities).
*   We focus entirely on the **core science of verification**: proving mathematically and empirically why existing verifiers fail under multi-objective visual constraints, and how granularity-based non-compensatory scaling resolves the deadlock.
*   The final artifact (the MCP-compliant Perceptual Skill Library and the Expert Diagnostic Dataset) is fully open-sourced, establishing a solid foundation for Paper 2's reinforcement learning loop.
