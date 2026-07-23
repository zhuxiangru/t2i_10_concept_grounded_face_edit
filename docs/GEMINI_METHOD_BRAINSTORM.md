# Gemini Method Brainstorm Notes

This note records Gemini's suggestions on multi-round editing, trajectory distillation, and grounding improvements, plus our interpretation of how they relate to the current project.

## Context

The project studies concept-grounded face makeup editing. The current direction is moving from ordinary makeup editing toward **knowledge-rich makeup concept editing**, where concepts may come from historical eras, performance traditions, role systems, or subcultures.

The key motivation is:

```text
Existing models can often produce visually appealing makeup, but they collapse knowledge-rich concepts into generic styles such as ancient costume drama, studio Hanfu, generic stage makeup, cosplay, or face masks.
```

Gemini's comments focus more on **method design**, especially multi-round editing and distillation. These are useful, but they should be framed as a method response to the knowledge-grounding problem, not as the main motivation by themselves.

## Gemini's Diagnosis

### 1. Structured Prompt Is Still Black-Box Text

Current `structured` prompts mostly serialize YAML attributes into text. For a black-box image editor, this is still only text. The model must internally decide where regions such as forehead, lips, brows, or huadian are located.

Implication:

- current structured prompting may not guarantee real grounding;
- the model can still rely on pretrained style priors;
- stronger grounding may require spatial anchors, masks, landmarks, or explicit region-level controls.

### 2. Identity vs. Concept Fidelity Tradeoff

Current model behavior shows a tradeoff:

- some models preserve identity but make conservative edits;
- some models realize concepts strongly but drift identity or redraw the face.

Implication:

- identity preservation should not be treated only as a final metric;
- a method may need explicit identity constraints, filtering, or correction during editing.

### 3. Knowledge-Rich Concepts Are Flattened

Historical or cultural makeup concepts are often flattened into generic ancient-style, studio-style, or costume-drama makeup.

Implication:

- model failure is not simply low image quality;
- the key failure is loss of concept specificity and confuser leakage.

## Strategic Calibration: Knowledge-Grounded Trajectory Distillation

Following a more nuanced review of the 2025-2026 literature, we refine our strategic positioning. While the March 2026 papers (*Editing on the Generative Manifold* [2603.29736] and *Agentic Planning for Styling* [2603.07148]) are **concurrent works** that do not scoop us, the mid-2025 "Agentic Editing" wave (X-Planner, MIRA, Identity-GRPO) represents the primary baselines we must surpass.

### 1. Refined Contribution Hierarchy

We maintain a balanced story where discovery and method reinforce each other:

1.  **Discovery: The "Concept-Collapse" Phenomenon**: Quantitative proof that SOTA models collapse precise cultural concepts into generic priors. This is the **Problem Definition**.
2.  **Ontology: Cultural Makeup Knowledge Representation**: The expert-curated schema (attributes + constraints + confusers) that provides the grounding source. This is the **Knowledge Base**.
3.  **Method: Knowledge-Grounded Trajectory Distillation (KGTD)**: Our specific solution for distilling *semantic agentic trajectories* into a single-pass model. We differentiate from *Single Trajectory Distillation* [2412.18945] by aligning **semantic edit features** rather than raw denoising steps.

### 2. Theoretical Positioning (Mathematical Formalism)

The **Bayesian MAP** and **Markovian Trajectory** formulations (Section 8) are retained as the **Mathematical Background**. While concurrent work [2603.29736] systemizes manifold transport, our application to the **Identity-Manifold Anchoring** in the makeup domain provides the necessary theoretical grounding for our specific problem.

### 3. Novelty Defense (The "Baseline Matrix")

| Baseline | Overlap | Our Key Differentiator |
| :--- | :--- | :--- |
| **X-Planner** (2025) | LLM CoT decomposition + identity preservation. | Focus on **Semantic Trajectory Distillation** (not just multi-step execution) and **Cultural Makeup Grounding**. |
| **MIRA** (2025) | Iterative editing + GRPO. | MIRA is an iterative agent; we distill that logic into a **Single-Pass Editor** optimized for the **Face Identity Manifold**. |
| **Identity-GRPO** (2025) | Identity reward for video. | We use identity as a **Manifold Anchor** for trajectory generation and a constraint for distillation, specifically for fine-grained makeup. |
| **Concurrent (2026)** | Planning/Theory. | We cite these as concurrent formalisms and focus on our unique domain and the **Concept-Collapse** finding. |

### 4. The "Do-or-Die" Experiment (KGTR Validation)

To validate the KGTD method, we must perform a four-way ablation on the Cultural-Makeup Confuser Benchmark:

1.  **Endpoint-only student**: Simple $(X_0, p, Y_{final})$ imitation.
2.  **Vanilla STD**: Distilling raw denoising trajectories [2412.18945].
3.  **Our KGTD**: Using semantic Trajectory Alignment Loss + Identity Anchoring.
4.  **Multi-step teacher**: The oracle ceiling.

**Success Condition**: KGTD must strictly outperform #1 and #2 on *confuser accuracy* and *confuser leakage*. This experiment is the absolute priority for the next phase.

---

### Previous Brainstorming Notes (Retained for Context)

#### Direction D: Multi-Round Editing and Trajectory Distillation (Deep Dive)
*(These sections define the KGTD baseline method)*

#### 1. Scientific Rationale: The "Path Knowledge" Hypothesis
... (rest of the file remains unchanged)

Gemini suggested improving grounding by adding spatial determinacy.

Possible forms:

- ROI tokens such as `<ROI_LIPS>` or `<ROI_FOREHEAD>`;
- face parsing masks for lips, brows, eyes, cheeks, forehead;
- landmark-based control maps;
- region-level prompts aligned with face regions.

Potential benefit:

- makes "where to edit" explicit;
- reduces accidental edits to identity-critical regions;
- helps localize concept attributes such as huadian, lip shape, blush, or brows.

Current assessment:

- useful, but not the first implementation priority;
- many current baselines are API-based black boxes and cannot accept masks directly;
- adding spatial control too early may shift the project from concept grounding to face parsing/control engineering.

Recommended role:

```text
Optional method enhancement or future extension.
```

## Direction B: Identity Preservation Program

Gemini suggested making "what not to change" explicit.

Possible forms:

- explicit `PROTECT` fields in the program;
- protected attributes such as eye shape, nose bridge, jawline contour, face shape, pose, hair, clothing, and background;
- ArcFace/AdaFace identity similarity checks;
- identity-risk estimation before or after each edit step.

Potential benefit:

- reduces identity drift;
- gives the method a way to reject or adjust over-aggressive edits;
- supports the identity-preserving face editing claim.

Current assessment:

- highly relevant;
- should be implemented in a lightweight way first.

Recommended simple version:

```text
Identity-aware trajectory filtering
```

Instead of complex online rollback, generate or execute candidate trajectories and filter out those with large identity drift using face similarity metrics.

## Direction C: Discriminative Evaluation

Gemini suggested evaluating knowledge-rich concepts with confuser-based tests rather than generic concept-match scores.

Possible forms:

- multiple-choice concept identification by human or VLM;
- show output and ask whether it is Tang huadian, Northern-Southern Dynasties ehuang/huahuang, or generic studio Hanfu;
- ask a VLM to act as a makeup historian and inspect specific details;
- report confuser leakage separately from visual quality.

Current assessment:

- this is central to the project;
- it directly supports the knowledge-rich grounding motivation.

Recommended role:

```text
Core evaluation design.
```

This should be prioritized over generic beauty or realism scores.

## Direction D: Multi-Round Editing and Trajectory Distillation (Deep Dive)

This direction addresses the challenge of "Composite Instruction Collapse" by decomposing a high-entropy, complex edit into a sequence of low-entropy, manageable transitions.

### 1. Scientific Rationale: The "Path Knowledge" Hypothesis

**The Problem**: A complex concept like "Tang-dynasty Huadian" ($C$) is a high-dimensional point in the concept space. Direct mapping from a source image ($X_0$) to the target ($Y$) via a single-step instruction $i$ is difficult because:
1.  **Semantic Overload**: The model's attention must simultaneously handle skin texture, forehead geometry (Huadian), brow shaping, and lip color while keeping the identity $ID$ invariant.
2.  **Latent Drift**: Large steps in the latent space often veer away from the "Identity Manifold," leading to a person who looks like the concept but is no longer the same individual.

**The Solution**: We decompose the edit into a trajectory $\mathcal{T} = \{X_0, X_1, \dots, X_n\}$, where each transition $X_{t-1} \to X_t$ is governed by a sub-instruction $i_t \in p$ (the structured program).

*   **Path Knowledge**: This refers to the implicit logic of *how* to reach a complex state from a base state without losing critical features. By following a path, we maintain $X_t$ close to the identity manifold at every step.
*   **Latent Composition**: The Student model, during distillation, is not just learning the pair $(X_0, Y_{final})$. It is learning to internalize the composition of operations $\mathcal{F} = f_n \circ f_{n-1} \circ \dots \circ f_1$. This allows the student to perform the complex edit in one latent pass while benefiting from the high-fidelity results of the multi-step "Teacher" process.

### 2. Implementation Workflow: The Teacher-Student Paradigm

#### Phase 1: Knowledge-Guided Decomposition (Teacher Planning)
Utilize an LLM (e.g., GPT-4o) to act as a "Makeup Architect." It transforms a concept $C$ into an ordered `Structured Edit Program` $p$.
*   **Ordering Logic**: Follows a "Physical Layering" or "Visual Dependency" heuristic (e.g., Cleanse/Base $\to$ Structural Contouring $\to$ Detailed Pigment $\to$ Global Tone).

#### Phase 2: High-Fidelity Sequence Generation (Teacher Execution)
A base image-editing model (the Teacher) executes the program $p$ step-by-step.
*   **Identity Anchoring (Identity Critic)**: Between steps $X_{t-1} \to X_t$, an "Identity Critic" (e.g., ArcFace-based similarity check) monitors the drift. If $Sim(X_t, X_0) < \tau$, the step is either rejected, or the edit strength is attenuated to "pull" the image back toward the identity manifold.
*   **Result**: A high-quality image $Y_{final}$ that realizes all attributes of $C$ while rigorously preserving $ID$.

#### Phase 3: Trajectory-Aware Distillation (Student Training)
The single-step Student model is trained on the synthesized $(X_0, p, Y_{final})$ triplets.
*   **Addressing Error Accumulation**: While the Teacher's multi-step process might introduce cumulative artifacts (blurring/noise), the Student learns to map $X_0 \to Y_{final}$ directly. This eliminates the intermediate artifacts while retaining the *semantic correctness* achieved by the Teacher's careful path.

### 3. Comparison of Paradigms

| Feature | Single-Step (Naive) | Multi-Step (Teacher) | Distilled (Student - Our Goal) |
| :--- | :--- | :--- | :--- |
| **Concept Fidelity** | Low (Semantic collapse) | High (Step-by-step) | **High** (Learned Path Knowledge) |
| **Identity Preservation** | Low (Latent drift) | High (Identity anchoring) | **High** (Mimics Anchored Target) |
| **Inference Efficiency** | High | Low ($n$ passes) | **High** (1 pass) |
| **Image Quality** | High | Low (Error accumulation) | **High** (Single-pass reconstruction) |
| **Interpretability** | None | High (Intermediate states) | **Medium** (Grounded via Program $p$) |

### 4. The Synergy: Why Trajectory Distillation is Domain-Essential for Makeup

It is critical to understand that Trajectory Distillation is not a generic "plug-in" but a direct response to the unique challenges of **Knowledge-Rich Makeup Editing**.

#### A. Handling "Attribute Explosion" in Cultural Concepts
Ordinary makeup (e.g., "red lips") is low-entropy. However, a concept like *Tang-dynasty Huadian* or *Model-Opera Stage Makeup* involves an **attribute explosion**: simultaneous changes to skin texture, brow geometry, eye definition, and specific ornamental placement.
*   **The Domain Link**: Single-step models suffer from "Attention Diffusion" when facing composite cultural instructions. The trajectory approach (Teacher Phase) forces the model to respect the **logical layering of makeup** (e.g., Base $\to$ Brows $\to$ Pigment), ensuring no cultural detail is lost in the "flattening" process.

#### B. Identity as the "Red Line" of Face Editing
In face editing, identity preservation is the non-negotiable "Red Line." Knowledge-rich edits are inherently "heavy" (large visual changes), making them high-risk for identity drift.
*   **The Domain Link**: Trajectory Distillation allows us to use an **Identity-Aware Teacher**. By filtering the multi-round paths using face-recognition metrics (ArcFace), we synthesize training data that has already "solved" the identity-vs-fidelity conflict. The Student then learns to perform heavy cultural edits while being "pushed" to stay within the identity manifold.

#### C. The Structured Program as a "Knowledge Manifest"
The distillation process is guided by the **Structured Edit Program**, which acts as the bridge between abstract culture and pixels.
*   **The Domain Link**: The program is not just a list of tokens; it is a **Grounded Knowledge Manifest** derived from the `CONCEPT_ONTOLOGY`. Distillation is the process of internalizing this domain-specific expert knowledge into the model's weights. Without the makeup-specific ontology, the trajectory would have no "navigation map."

### 5. Summary of the Integrated Thesis

> "Knowledge-rich makeup concepts require explicit, verifiable grounding into visual attributes and negative constraints. **Trajectory Distillation** provides the mechanism to discover and compress these high-fidelity, identity-preserving paths—originally found through multi-round expert planning—into a robust, single-step inference engine."

### 6. From CoT to Trajectories: Evaluating the "Invisible Process"

In NLP, Chain-of-Thought (CoT) is explicit and textual. In image editing, the single-step Student model does not output intermediate images. However, we can treat the **Structured Program $p$ as the image-domain CoT**.

*   **Implicit Execution**: While the model generates pixels in one pass, it is internally resolving the dependencies defined in the program.
*   **Feature-Level Alignment**: During distillation, we can enforce that the Student's latent features at specific diffusion timesteps $t$ align with the Teacher's intermediate states $X_k$. For example, the mid-stage denoising features should represent the "Base/Skin" attributes before the final "Ornament" attributes are resolved.

### 7. Group Relative Policy Optimization (GRPO) for Image Alignment

To refine the Student model beyond simple SFT, we can adopt a **GRPO-style reinforcement learning** approach. This allows the model to find the optimal balance between conflicting rewards without a separate Critic model.

#### A. Group Sampling
For a single source $X_0$ and program $p$, sample a group of $G$ candidate outputs $\{y_1, y_2, \dots, y_G\}$ using different seeds or slight noise perturbations.

#### B. The Multi-Dimensional Reward Panel
Instead of a single scalar, evaluate each candidate across three orthogonal "Red Lines":
1.  **Reward: Concept Fidelity (VLM-based)**: Use a VLM (e.g., GPT-4o) to check attribute coverage. Did the model execute every step in the program? (The "Execution Accuracy").
2.  **Reward: Identity Preservation (Metric-based)**: Use ArcFace/AdaFace to calculate the cosine similarity between $y_g$ and $X_0$.
3.  **Reward: Naturalness/Artifacts (Scorer-based)**: Use an aesthetic or artifact detection model to penalize "unrealistic" results (e.g., color bleeding, distorted features).

#### C. Optimization Goal
The GRPO objective encourages the model to prefer candidates that maximize the **Group Relative Reward**. It learns that the "best path" is the one that achieves the full makeup concept while remaining strictly within the identity manifold and maintaining photographic realism.

### 8. Probabilistic and Markovian Formulation (Theoretical Depth)

To rigorously justify the trajectory approach, we formulate concept-grounded face editing as a conditional inference problem.

#### A. Bayesian Perspective: MAP Estimation
The task is to find the optimal edited image $y^*$ given source $x_0$ and concept $C$:
$$y^* = \arg \max_y P(y | x_0, C)$$
Applying Bayes' Rule:
$$P(y | x_0, C) \propto \underbrace{P(C | y)}_{\text{Concept Likelihood}} \cdot \underbrace{P(y | x_0)}_{\text{Identity Prior}}$$
*   **Concept Likelihood $P(C | y)$**: Measures how well the output $y$ matches the knowledge-rich concept $C$.
*   **Identity Prior $P(y | x_0)$**: Measures the preservation of identity and naturalness relative to the source.
*   **The Problem**: In single-step models, the high-dimensional complexity of $P(C | y)$ for cultural concepts leads to a search failure, where the model drifts away from the Identity Prior to satisfy the concept.

#### B. Markovian Perspective: Non-homogeneous Markov Chains
We model the multi-round editing trajectory $\mathcal{T} = \{x_0, x_1, \dots, x_n\}$ as a Markov process. Each transition $x_{k-1} \to x_k$ depends only on the previous state and the sub-instruction $i_k$:
$$P(x_n | x_0, p) = \prod_{k=1}^n P(x_k | x_{k-1}, i_k)$$
*   **Low-Entropy Transitions**: Since each $i_k$ focuses on a local/specific attribute, the entropy of $P(x_k | x_{k-1}, i_k)$ is significantly lower than the global $P(y | x_0, C)$.
*   **Path Search**: This process effectively searches for a path through the latent space that incrementally approaches the concept $C$ while remaining anchored to the identity manifold at every step.

#### C. Trajectory Distillation: Distribution Collapse
Distillation is the mathematical process of collapsing this long-chain Markovian probability into an efficient end-to-end conditional distribution learned by the Student model $F_\phi$:
$$F_\phi(x_0, p) \approx \mathbb{E} \left[ \prod_{k=1}^n P(x_k | x_{k-1}, i_k) \right]$$
By learning the **momentum of the trajectory**, the Student model internalizes the "divide-and-conquer" logic of the Teacher without requiring multiple inference passes.

---

## Key Difference Between Gemini's Framing and Our Framing
... (rest of the file)
... (rest of the file)

Gemini's framing:

```text
Multi-round editing improves complex makeup generation.
```

Our preferred framing:

```text
Knowledge-rich makeup concepts require explicit, verifiable grounding into visual attributes, negative constraints, and confuser suppression. Multi-round editing is a training-time mechanism to discover high-fidelity "identity-preserving edit paths" in a data-scarce domain; Trajectory Distillation then compresses these paths into a robust, single-step inference engine.
```

The difference matters because ordinary makeup editing may already be handled well by existing models. The motivation should not be "multi-round is better" by itself. The motivation should be:

```text
Knowledge-rich concepts are flattened by single-step black-box editing, so we need explicit concept-to-trajectory grounding.
```

## Proposed Unified Method Story

A possible method name:

```text
Knowledge-Grounded Edit Trajectory
```

or:

```text
Concept-to-Trajectory Grounding
```

### Pipeline

```text
1. Concept grounding
   concept -> knowledge tags, visible attributes, negative constraints, confusers

2. Source diagnosis
   identify whether the source is bare face, modern makeup, heavy glam, or contains conflicting attributes

3. Edit trajectory planning
   order the changes according to visual dependency and diagnostic importance

4. Multi-round execution
   execute one or a few local/semantic changes per step

5. Trajectory verification
   check identity, attribute coverage, naturalness, and confuser leakage

6. Single-step distillation
   train a student editor to map source + full program to final image
```

### Example: Tang Huadian Makeup

```text
Concept grounding:
- Tang-dynasty huadian makeup
- forehead floral decoration
- warm rouge
- vivid red lips
- softly powdered historical finish
- avoid generic studio Hanfu, xianxia, modern costume-drama makeup

Trajectory:
1. preserve identity and source geometry;
2. adjust base finish and rouge;
3. add small floral huadian on forehead;
4. adjust lips to vivid red;
5. verify that the result is not generic xianxia or studio Hanfu makeup.
```

### Example: Model-Opera Stage Makeup

```text
Concept grounding:
- post-1949 model-opera stage makeup
- strong lifted theatrical brows
- pronounced eyeliner
- high-saturation red blush
- clear red lips
- stage-ready contrast
- avoid full Peking-opera face paint or symbolic opera mask

Trajectory:
1. preserve real portrait identity;
2. increase stage-ready base contrast;
3. strengthen lifted brows and eyeliner;
4. add red blush and red lips;
5. verify that the output remains a portrait and not a full opera mask.
```

### Example: Takarazuka Otokoyaku Makeup

```text
Concept grounding:
- Takarazuka otokoyaku stage makeup
- sharp heroic brows
- elongated dramatic eyes
- stronger nose bridge and facial contouring
- theatrical polished stage base
- avoid realistic male face, drag king, visual kei, generic cosplay

Trajectory:
1. preserve source identity and do not masculinize the face structure;
2. sharpen heroic brows;
3. elongate stage eye makeup;
4. add nose/contour emphasis;
5. verify that it is otokoyaku-style stage coding, not a male-face swap or visual-kei makeup.
```

## Recommended Near-Term Actions

### 1. Keep Knowledge-Rich Concepts as the Main Motivation

Do not make the paper only about multi-round editing. Multi-round editing is the method, not the problem.

### 2. Prioritize Confuser-Based Evaluation

Build evaluation around questions such as:

```text
Is this Tang huadian makeup, Northern-Southern Dynasties ehuang/huahuang makeup, or generic studio Hanfu makeup?
```

This better tests knowledge grounding than generic quality scoring.

### 3. Implement a Lightweight Trajectory Prototype

Start with a rule-based planner from concept cards:

```text
base / source cleanup -> diagnostic region edits -> global harmonization -> confuser check
```

Do not start with complex ROI tokens or control maps unless black-box API limitations are resolved.

### 4. Add Identity-Aware Filtering

Use ArcFace or a similar metric to filter multi-round trajectories. This is simpler than full dynamic rollback and sufficient for a first paper prototype.

### 5. Treat Spatial Anchors as Optional

Spatial masks and landmarks are promising but should not be allowed to overtake the core story.

## Short Summary

Gemini's suggestions are compatible with our plan. The main adjustment is framing:

```text
Not: multi-round editing for better makeup quality.

But: knowledge-rich makeup concepts require concept-to-trajectory grounding; multi-round editing and trajectory distillation are mechanisms for executing and learning that grounding.
```
