# Related Work Synthesis: Decoupling and Challenging Self-Evolving and General-Purpose Verification Paradigms (SEED, LLM-as-a-Verifier, Resource2Skill)

This document records the theoretical review, comparative analysis, and integration strategies of three recent state-of-the-art frameworks in agentic reinforcement learning, general-purpose LLM verification, and executable skill distillation. It establishes the foundations for Paper 1's scientific positioning.

---

## 1. Literature Analysis & Strategic Alignment

### 1.1 SEED: Self-Evolving On-Policy Distillation for Agentic Reinforcement Learning (arXiv:2607.14777, July 2026)
*   **Methodology Overview**: SEED addresses the "supervision gap" in LLM agent reinforcement learning. Outcome-level rewards (success/failure) are too sparse to guide token-level actions. SEED utilizes the policy network in a dual-role: as an **actor** generating trajectories, and as a **coach/analyzer** analyzing completed trajectories to extract natural-language "hindsight skills" (rules to avoid failure, decisive observations). Using On-Policy Distillation (OPD), it measures the token-level probability shift between ordinary and hindsight-augmented contexts and distills this dense supervision directly into the model's weights.
*   **Key Claims**: Achieve a **91.8% success rate** on ALFWorld using Qwen2.5-3B-Instruct with 60% of the training data, outperforming standard GRPO by +15.3%. Zero inference overhead since hindsight skills are internalized.
*   **The Unstated Assumptions**: SEED assumes the existence of a deterministic, code-defined simulator environment (like ALFWorld or WebShop) that provides a noise-free, objective ground truth success/failure signal. 
*   **Our Refutation (The Automated Epistemic Ceiling)**:
    1.  **Environment Feedback Loop Divergence**: In fine-grained visual alignment (e.g., cultural makeup editing, face preservation), there is no deterministic simulator. Visual evaluations are inherently subjective and noisy.
    2.  **Representation Manifold Collapse**: Due to shortcut learning on web-scale datasets, pre-trained visual encoders suffer from severe representation collapse. Long-tail target features (e.g., historical makeup) and common style attractors (e.g., Pekin Opera masks) map to identical low-dimensional spaces. 
    3.  **Null Space Trap**: Any micro-defect $\Delta x$ (e.g., 5% facial feature change, collateral background shift) is projected directly into the model's **visual null space**. When the "actor" cannot perceive the defect and the "coach/analyzer" is equally blind due to sharing the same pre-trained visual backbone, SEED's self-evolving loop degenerates. Instead of evolving, the policy enters limit-cycle oscillations, overfitting to representation noise.
    4.  **Conclusion**: Self-evolving loops hit a strict **Epistemic Ceiling** ($\text{Ceiling}_M < 1$) in fine-grained visual domains. Human-in-the-loop active dimension expansion (introducing localized operators) is a mathematical necessity to bypass this ceiling.

---

### 1.2 LLM-as-a-Verifier: A General-Purpose Verification Framework (arXiv:2607.05391, July 2026)
*   **Methodology Overview**: This framework proposes that evaluating LLM outputs using one-shot global scalar scoring (e.g., "rate this response from 1-10") is highly noisy. It introduces a structured verification framework that decomposes the verification goal into a list of explicit "sub-claims" or "sub-criteria" that are verified pointwise.
*   **Key Claims**: Pointwise sub-criteria verification significantly outperforms holistic prompts and aligns better with human consensus.
*   **Our Refutation & Beyond (Three Visual-Domain Failures)**:
    1.  **Text-Only vs. Visual Projection**: `LLM-as-a-Verifier` assumes that text-based sub-criteria are sufficient. In visual edit verification, simply prompt-decomposing ("check face identity", "check makeup") is useless if the image is fed globally. Without **Local Spatial Projectors $\Phi$** (e.g., cropping coordinates, SAM foreground extraction), the sub-criteria still query the collapsed global visual representation, failing to detect micro-defects.
    2.  **Compensatory vs. Non-Compensatory Aggregation**: General verifiers typically aggregate sub-criteria verdicts using soft voting, average scores, or weighted sums. Mathematically, this is **Compensatory Aggregation**. In visual editing, a high score in one dimension (e.g., excellent makeup application) can "buy out" or compensate for a failure in a critical preservation dimension (e.g., changing the user's face shape). This leads to catastrophic silent leaks of bad edits. We resolve this by proving the **Non-compensatory Theorem** and enforcing an **Axis-Guarded Gate** (conjunctive MIN gating).
    3.  **Double-Sided Perceptual Thresholding**: Text verifiers check for completion ($M_{\min}$: "did the model do X?"). Visual editing UX, however, is heavily degraded by **Over-edit / Excess ($M_{\max}$)** and **Collateral Damage (Preservation Breach)**. Our framework introduces double-sided thresholding ($M_{\min}$ and $M_{\max}$) coupled with a strict Must-Preserve gate.

---

### 1.3 Resource2Skill: Distilling Executable Agent Skills from Human-Created Multimodal Resources (arXiv:2606.29538, June/July 2026)
*   **Methodology Overview**: Microsoft Research introduces a pipeline that distills scattered, high-dimensional human tutorial content (video clips, documentation, code repositories) into a **Hierarchical Multimodal Skill Wiki** containing structured text instructions, visual targets, and executable code.
*   **MCP Integration**: Exposes these distilled skills as discoverable, reusable tools using the **Model Context Protocol (MCP)**, allowing AI agents to call these tools to perform tasks in CAD, PowerPoint, Blender, UE5, etc.
*   **Our Adaptation (Executable Perceptual Skill Library)**:
    *   Instead of hardcoding a static evaluation prompt, we model the verifier as an **Executable Perceptual Skill Library** running over MCP.
    *   The skills include spatial alignment ($\Phi_{\text{ROI}}$), foreground masking ($\Phi_{\text{SAM}}$), local VLM semantic validation ($V_d$), and CV2 deterministic metric checks ($M_d$).
    *   A Host Agent (running on Codex, Claude Code, or a custom wrapper) uses a Semantic Planner to compose these tools dynamically based on the edit instruction, executing a sequential **Perceptual Trajectory ($\tau$)**.
    *   This standardized protocol enables clean trace logging of the evaluation reasoning path, directly collecting high-fidelity diagnostic trajectories to fuel downstream training.

---

## 2. Theoretical Paradigm Shift: Verifier Test-Time Compute

To explain why our method achieves state-of-the-art verification without massive training sets, we propose the **Verifier Test-Time Compute Scaling Law**:

1.  **Holistic Size Scaling (Traditional)**: EditReward and PickScore attempt to improve evaluation by scaling model parameters ($N$) and preference datasets ($D$), mapping global inputs directly to a scalar score. The epistemic ceiling is bounded by the visual encoder's representation.
2.  **Granularity Scaling (Ours)**: We scale the **test-time perceptual steps** (compute budget at inference) by executing a sequence of localized, tool-augmented perceptual skills. 
3.  **Error Decay**: By partitioning the global image manifold into local subspaces $\Phi_k(X)$, the measurement noise $\epsilon$ decays exponentially with the granularity of the spatial and semantic decomposition:
    $$\lim_{\text{depth}(\tau) \to \infty} \text{Var}(\eta_d) = 0$$
    Verification accuracy is scaled not by model weight parameters, but by the density of the composed skill trajectories at test time.

---

## 3. Implementation and Trajectory Collection Strategy

```
  Human Expert
      │
      ▼ (Supervision Escalation & Orthogonalization)
  [Executable Perceptual Skill Library] (Registered in MCP)
      ├── Φ_ROI (Facial Landmarks, Bounding Box Crops)
      ├── Φ_SAM (Object Segmentation Masks)
      ├── V_d   (State-less Local VLM Prompts / Micro-SOPs)
      └── M_d   (Deterministic OpenCV Edge/Color Calculators)
      │
      ▼ (MCP Tool Binding)
  [Claude / Codex Agent]
      │
      ├── Reading (Src, Tgt, Edit Prompt)
      ├── Plan: Compose Skills into Trajectory τ
      ├── Execute: Perform Local Crops & Metrics
      └── Compile: Run Axis-Guarded Conjunction Gating
      │
      ▼
  [Trajectory Log Archive]
      └── Format: (Prompt, Src, Tgt, Trace logs of τ, Gated Verdict)
          (Directly feeds Paper 2's On-Policy Distillation Loop)
```

By packaging our Verifier as an MCP server, the Codex/Claude Agent execution naturally creates a structured diagnostic history. This resolves the reproducibility challenge by decoupling the static human-designed skill creation from the automated, auditable skill execution tracing.
