# GEMINI_METHOD_BRAINSTORM_V2.md

> V2 brainstorm, consolidated on 2026-05-08 after:
> - Novelty-check run #1 on KGTR v1 (score 4/10).
> - Revised KGTR v2 (trajectory alignment + Bayesian framing), novelty-check run #2 (score 5/10).
> - User rebuttal: 发布的 SOTA editors (Longcat / Stepfun Edit 2 / Qwen Edit 2025-11) 全都复现 concept-collapse → agentic-editing framing 仍站不住脚，但 motivation 比预想更硬。
> - Pilot labeling of 12 generated images (H001 Tang huadian × suyan1 × 6 models × {raw, expanded}) via Codex gpt-5.4 xhigh.
> - User's hard constraints on paper scope (see §1.3).
>
> V1 file: `GEMINI_METHOD_BRAINSTORM.md` (kept, not overwritten).

---

## 1. Scope and constraints

### 1.1 Domain

Face editing with **knowledge-rich cultural / historical makeup concepts**, e.g.:
- 唐代花钿妆 (Tang huadian, H001)
- 唐代额黄妆 (Tang forehead-yellow, H002)
- 清代小唇妆 (Qing small-lip, H004)
- 汉代愁眉啼妆 (Han choumei-tizhuang, H006)
- 南北朝额黄花黄妆 (Northern-Southern ehuang huahuang, H007)
- 武周浓阔眉红妆 (Wu-Zhou broad-brow red, H009)
- 晚唐桂叶眉妆 (Late-Tang guiye-brow, H010)
- 样板戏舞台妆 (Model-Opera stage, M001)
- (extensible to Takarazuka otokoyaku, kabuki keshō, etc.)

Ontology file: `data/cultural_makeup_concepts.yaml` — each concept carries
(name, family, confuser_id, attributes[region × attribute × value], negative_style).

### 1.2 Motivation — the crystallised failure

Three user-observed failure facts, corroborated by pilot labels:

1. **Published 2025 Q4 SOTA editors all fail**: Longcat image-edit, Stepfun image-edit 2, Qwen image-edit 2025-11 — agentic editing + RLHF + thinking — still collapse Tang huadian into Peking-opera face paint / studio-Hanfu photoshoot / xianxia drama makeup / generic "ancient oriental" glamour.
2. **Expanded natural-language prompt does not fix it**: the user's `expanded` mode pre-decomposes the concept into literal visual cues ("small petal ornament pasted between the brows, warm rouge, vivid red lip, matte powdered skin, avoid Peking opera") and the models still collapse.
3. **The model "knows" but cannot "retrieve"**: the same base model, when prompted as a chat LLM, can *describe* Tang huadian correctly. But when asked to *generate* it, it falls back to the nearest training-distribution mode.

→ Diagnosis (user): **"没见过就不会分析"** — models do not reason from textual descriptions of unseen visual categories toward the correct pixel distribution. The long-tail concept is not merely under-trained; it is **replaced** by a high-density neighbour at inference time.

Pilot evidence (12 images, H001 × suyan1, F0–F7 labels via Codex):
- F0 Faithful: 2/12 (qwen expanded, firered_zoo expanded)
- F1 Opera-mask: 1/12 (step raw — 红黑白完整京剧脸谱)
- F2 Studio-Hanfu glam: 1/12 (bagel expanded)
- F3 Generic-Oriental: 4/12 dominant
- F5 Identity drift: 2/12 (bagel raw, longcat expanded)
- F6 Minimal edit: 1/12 (qwen raw)
- F7 Wrong specific concept: 1/12 (firered_zoo raw)
- The `raw → expanded` transition is **non-monotone across models** (some improve, some re-collapse to a different mode, some degrade). This is a second-order finding: even prompt decomposition does not provide a reliable fix, it merely *redirects* the collapse.

### 1.3 Hard constraints from the user (non-negotiable)

1. **Method paper, not benchmark paper.** User is saturated on benchmark-centric work.
2. **Fine-tuning required.** No training-free pipeline as the paper's main contribution. Test-time-only tricks also rejected.
3. **Natural-language prompt must be preserved.** The structured ontology augments / guides text, it does **not** replace text. Reason: the pretrained NL→image alignment is too valuable to discard.
4. **Ontology is automatically derived**, not manually hard-coded — expert enumeration is infeasible at concept-count scale. A harness agent may be written, but it must still autonomously explore.
5. **Local per-step execution, not inpainting.** Each step runs the editor only inside a region mask; the rest is copied from the previous step to keep identity stable. Inpainting semantics (hole + regenerate) are explicitly out.
6. **Frame as "standing on shoulders of giants".** Do not relitigate X-Planner / MIRA / EditThinker; inherit their planning / closed-loop / reasoning backbone, replace the component where the user's method contributes.

---

## 2. Working title

> **OGEF: Ontology-Guided Edit Finetuning for Long-Tail Cultural Concepts**
> (placeholder name — final name to be chosen after method is stable.)

One-line pitch (user's own framing, ratified):

> We propose the first systematic **ontology-guided fine-tuning framework** for long-tail cultural concept editing. Given a concept C, a cultural-domain ontology automatically yields a dependency-constrained edit program; an agentic harness explores orderings under closed-loop visual feedback; each step executes as **region-masked local editing with copy-outside preservation**; and the full agentic trajectory is distilled into a fine-tuned student editor that consumes ontology-structured natural-language prompts.

---

## 3. The real diff vs prior work

Prior art that V1 was pinned to (and their 2025 dates):

| Prior | What it does | What it does NOT do |
|---|---|---|
| X-Planner (2507.05259) | MLLM free-form planner → sub-instructions + masks | Planner is *model-knowledge-based*; no domain ontology; no finetune |
| MIRA (2511.21087) | Iterative perception-reason-act with SFT + GRPO | Atomic edits proposed by LLM; no ontology; general editing, no domain prior |
| EditThinker (2512.05965) | Think-while-Edit RL-aligned reasoner wrapping any editor | No ontology; no local region execution |
| Draw-In-Mind (2509.01986) | GPT-4o CoT design blueprints → unified editor | Blueprints are free-form CoT, not ontology-constrained |
| Identity-GRPO (2510.14256) | GRPO identity reward for multi-human video | Not editing, not long-tail concept, no ontology |
| Single Trajectory Distillation (2412.18945) | Teacher ODE trajectory → student intermediate-state alignment | Denoising-trajectory distillation, not *semantic-edit-trajectory* distillation |
| Editing on Generative Manifold (2603.29736) | Analysis paper: manifold transport formalism | No domain; no method; concurrent |
| Agentic Planning for Styling (2603.07148) | Agentic CoT + offline RL on trajectories | Styling, not face; no distillation to single pass; no ontology |
| DreamMakeup / FLUX-Makeup / Stable-Makeup | Diffusion-based makeup customization | No cultural / historical concept; style transfer only |
| Peking-opera facial makeup gen (Sci. Reports 2025-11) | Cultural-makeup generative AI, single style | Not editing; one style, no ontology |

### 3.1 The actual delta of OGEF (per-component audit)

Every claim below is written against prior art so a reviewer cannot just swap one line.

**(A) Ontology as planner-prior, not free-form planning.**
- X-Planner / MIRA / EditThinker plan with **model knowledge**. In the long-tail, model knowledge *is* the confuser — the planner's own "Tang huadian" understanding is the Peking-opera prior. User's pilot evidence: expanded prompts don't help, because expansion happens *inside the same broken concept space*.
- OGEF constrains the plan space with a **cultural-domain ontology** maintained outside the model. The harness agent chooses an ordering over ontology nodes, not free-form sub-instructions. This is a qualitatively different prior from LLM-as-planner.
- Residual novelty: first ontology-constrained planner for cultural makeup editing.

**(B) Atomic edit unit = ontology attribute node (not LLM-proposed atomic edit).**
- MIRA / EditThinker atomic edits are LLM-proposed on the fly. OGEF atomic edits are ontology-defined: each node is `(region, attribute, value)` with a `primary_marker` flag distinguishing discriminative attributes from style attributes.
- Residual novelty: first edit atoms that are *concept-discriminative by construction* rather than *surface-verbal atomic*.

**(C) Automatically-derived execution order via ontology dependency graph.**
- V1 used a hand-coded "physical layering" (base → contour → pigment → global tone). Reviewers rightly called this ad-hoc.
- V2 derives order from a **region × attribute dependency graph** automatically. Edges are typed: `spatial_overlap`, `layer_under`, `must_precede_for_visibility`. Topological sort over the DAG yields a set of valid orderings; the harness agent explores within this set.
- Dependency graph is constructed by an *ontology-writer LLM* using a **fixed meta-schema** (global dependency templates, not per-concept). The writer is prompted over attribute descriptions, not raw concept names, so "花钿" brittleness is reduced.
- Residual novelty: first auto-derived edit-order DAG for face editing; first use of meta-schema abstraction to keep LLM on safe ground.

**(D) Region-masked local execution with copy-outside preservation.**
- Not inpainting. The base editor is called on the full image, but the output is **composited only inside the region mask**; everything outside is copied from the previous step's image.
- Reason (user): inpainting's hole-and-regenerate semantics cause boundary incoherence and identity drift. Copy-outside preserves the identity manifold by construction, not by reward signal.
- Residual novelty: explicit execution-time operator with guaranteed identity-preservation for regions outside the mask — this is not in X-Planner / MIRA.

**(E) Closed-loop visual feedback at each step.**
- MIRA has closed-loop feedback. OGEF inherits this. The difference is the **feedback rubric**: MIRA uses a VLM to score generic quality. OGEF uses a VLM to score (i) target attribute realisation against the current ontology node, (ii) confuser-attribute presence, (iii) identity preservation, (iv) over-edit (did region-mask leak outside). Step is rolled back or re-sampled if any of (i)-(iv) fails.
- Residual novelty: ontology-grounded step-level critic with confuser suppression as an explicit axis.

**(F) Fine-tuning target: distill the agentic trajectory into a single-pass student.**
- Teacher = the harness (planner + executor + critic).
- Student = a fine-tuned editor (LoRA on a unified editor such as BAGEL / Flux-Kontext / Qwen-Edit) that consumes an **ontology-structured natural-language prompt** — not raw structured JSON.
- Training data = (source_image, structured_NL_prompt, final_edited_image, per-step mask-and-attribute trace, identity similarity).
- Training objectives (cascaded, see §6):
  1. Endpoint imitation: `Y_final` reconstruction.
  2. **Attribute-path loss**: student's cross-attention at timestep t_k aligns with the ontology attribute active at teacher's step k.
  3. Identity integral: ArcFace similarity bound over the whole trajectory, not only at the endpoint.
  4. Confuser-suppression: negative-prompt contrastive loss using ontology-derived confuser set.
- Residual novelty vs KGTR v1: (i) student consumes NL prompts, not structured schemas — preserves pretrained NL→image alignment. (ii) attribute-path loss replaces hand-chosen "physical layering" timestep alignment. (iii) confuser-suppression is an explicit training loss, not only a reward term. (iv) ontology-constrained, auto-derived order replaces hand-coded order.

### 3.2 "Shoulders of giants" map — exactly what OGEF keeps and what it replaces

| Component | Kept from | Replaced by OGEF with |
|---|---|---|
| Iterative plan-execute-critic loop | MIRA | — (kept as is) |
| Multi-step reasoning | EditThinker | — (kept as is) |
| Planner | X-Planner / MIRA (LLM free-form planning) | Ontology-constrained planner over a typed dependency DAG |
| Atomic edit unit | MIRA (LLM-proposed) | Ontology attribute node with `primary_marker` |
| Execution-layer operator | X-Planner (edit + auto mask) | Region-masked editor + copy-outside preservation |
| Step critic | MIRA (VLM quality) | Ontology-grounded 4-axis critic with confuser axis |
| Distillation | STD (2412.18945) (denoising trajectory) | Semantic-edit trajectory with attribute-path loss |
| Student interface | Draw-In-Mind (free CoT) | Ontology-structured natural-language prompt |
| Identity | Identity-GRPO (reward) | Identity integral across trajectory + ArcFace gate during teacher rollouts |
| Confuser handling | None | Ontology-derived hard negatives for suppression loss |

This table is the skeleton of the paper's "Method differences with prior art" subsection.

### 3.3 Formal framing — reuse the theory, swap the grounding

The probabilistic framework below is **inherited, not invented**. V1 (KGTR) already wrote it; "Editing on the Generative Manifold" (arXiv:2603.29736) systematises the manifold-transport view of editing. Our contribution is not the formalism; it is **what substitutes for each symbol**. We state the framework explicitly so the paper has a precise object to reason about in §6 and §8.

**(i) MAP objective — unchanged from V1.**

For source image `x₀`, concept `C`, and target image `y`, editing is:

```
y* = argmax_y P(C | y) · P(y | x₀)
```

- `P(C | y)` = concept fidelity (via VLM / CLIP / human).
- `P(y | x₀)` = identity/semantic consistency (ArcFace + structural metrics).

**(ii) Non-homogeneous Markov decomposition — unchanged from V1.**

A multi-step edit trajectory from `x₀` to `x_n` under edit program `p = (i_1, …, i_n)` factors as:

```
P(x_n | x₀, p) = ∏_{k=1}^n P(x_k | x_{k-1}, i_k)
```

Each `i_k` is a **low-entropy local sub-instruction** — a single atomic edit — so `P(x_k | x_{k-1}, i_k)` is much sharper than a one-shot `P(y | x₀, C)`.

**(iii) What V1 left open, and what V2 closes.**

| Symbol | V1 (KGTR) | V2 (OGEF) |
|---|---|---|
| `p` | LLM / "Makeup Architect" writes a structured program | `p = TopologicalSort(DAG(O, C))`, where `O` is the ontology and `DAG(O, C)` is the dependency DAG induced on `C` |
| `i_k` | Free-form NL sub-instruction with a "physical layering" heuristic | `i_k = render(node_k, M_k, confuser_k)`: NL expansion of ontology node `node_k ∈ O`, a region mask `M_k`, and an ontology-derived negative constraint |
| `P(x_k | x_{k-1}, i_k)` | Base editor on the whole image | Region-masked editor + copy-outside: `x_k = M_k ⊙ editor(x_{k-1}, i_k) + (1−M_k) ⊙ x_{k-1}` |
| Teacher→Student distillation target | Endpoint `Y_final` + optional trajectory features | `L_endpoint + L_attr_path + L_id_integral + L_confuser` (see §6.2) |

The decomposition `P(x_n | x₀, p) = ∏ P(x_k | x_{k-1}, i_k)` is standard; our claim is that **when `p` is drawn from an ontology-induced DAG rather than from LLM free generation, each factor `P(x_k | x_{k-1}, i_k)` has a lower effective entropy and is less susceptible to confuser-mode collapse**. This is the probabilistic restatement of §3.1(A)–(B).

**(iv) Distillation collapses the chain into a single step — unchanged from V1, re-indexed.**

Student `S` is trained so that a single forward pass approximates the full chain conditioned on a linearised NL prompt `π(p)`:

```
S(x₀, π(p))  ≈  ∫ ∏_{k=1}^n P(x_k | x_{k-1}, i_k) dx_{1:n-1}
```

This is the same distillation objective V1 stated. What changed in V2:

- `π(p)` is **a natural-language linearisation of the ontology ordering**, not raw structured JSON (§1.3 constraint 3).
- The trajectory-alignment loss is indexed by **ontology attribute steps**, not by diffusion timesteps. Formally, V1's alignment loss was

    `L_align^V1 = Σ_k ||Φ_S(t_k) − Φ_T(X_k)||²`   where `t_k` are diffusion timesteps.

  V2 re-indexes it as

    `L_attr_path^V2 = Σ_k ||Φ_S(x₀, π(p), τ(k)) − Φ_T(x_{k-1} → x_k | node_k)||²`

  where `τ : ontology_step → diffusion_timestep` is a schedule map (fixed or learnt). The shape of the loss is V1's; the alignment anchor is semantic (node `k`) rather than numeric (timestep). This is the formal restatement of §3.1(F)(ii).

### 3.4 Why this formal reuse is principled

The V1 probabilistic framing and Single-Trajectory-Distillation (arXiv:2412.18945) / Generative-Manifold (arXiv:2603.29736) share a common structure: trajectory-factored MAP + teacher-to-student distillation. V2 does **not** attempt to out-theory these works. Instead:

1. **Same objective, different condition distribution.** `P(x_k | x_{k-1}, i_k)` stays; `i_k`'s generating distribution changes from "LLM-proposal" to "ontology-node-rendered". MIRA / X-Planner / KGTR v1 all sample `i_k ~ π_LLM(· | C)` — and the user's pilot shows `π_LLM(· | "Tang huadian")` puts most mass on Peking-opera imagery. OGEF replaces that with `i_k ~ π_O(· | node_k ∈ DAG(O, C))`, which by construction avoids the confuser support.

2. **Same distillation objective, different alignment index.** `L_align`'s form stays; its index runs over semantically-meaningful attribute steps rather than numerically-arbitrary denoising timesteps. STD-style alignment over denoising ODE (as in 2412.18945) is preserved as a special case when the schedule `τ` maps one ontology step to one timestep.

3. **Generative-manifold framing is compatible, not competing.** 2603.29736 models editing as transport on an image manifold with desiderata (controllability / faithfulness / identity / locality / quality). OGEF instantiates that view: the ontology DAG defines a *structured sequence of transport operators*, each of which satisfies locality by construction (region mask + copy-outside) and identity by construction (L_id_integral).

The paper's theoretical section will therefore be short: **1–1.5 pages** stating (i)–(iv) above, citing V1-style decomposition + STD + Generative-Manifold as the framework, and positioning OGEF's novelty as in §3.1. The theorem-proof density should be low; the formalism exists to give §6 and §8 something precise to refer to, not to be an independent contribution.


---

## 4. Pipeline — end-to-end

```
  ┌──────────────────────────────────────────────────────────────────────────┐
  │  Offline (one-time per domain)                                           │
  │  ----------------------------------------------------------------------  │
  │  (P0) Cultural Makeup Ontology O                                         │
  │         = nodes: (region, attribute, value, primary_marker?)             │
  │         + typed edges: spatial_overlap | layer_under | must_precede      │
  │         + per-concept confuser_set                                       │
  │         Constructed by ontology-writer LLM against a fixed meta-schema.  │
  │                                                                          │
  │  (P1) Dependency-DAG induction per concept C                             │
  │         Input: O, C                                                      │
  │         Output: DAG_C whose nodes are O-attributes relevant to C         │
  │         → valid topological orders = plan candidates                     │
  └──────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
  ┌──────────────────────────────────────────────────────────────────────────┐
  │  Teacher rollout (per training sample)                                   │
  │  ----------------------------------------------------------------------  │
  │  (T1) Harness agent selects order π over DAG_C.                          │
  │        Budget = B_steps (e.g., 6–10).                                    │
  │                                                                          │
  │  (T2) Per-step k:                                                        │
  │        (a) Render region-mask M_k from node.region                       │
  │        (b) Generate step-local NL instruction i_k from node template    │
  │             + ontology-derived negative ("not like <confuser>")          │
  │        (c) Run BASE_EDITOR on (X_{k-1}, i_k) → candidate Z_k             │
  │        (d) Composite: X_k = M_k ⊙ Z_k + (1-M_k) ⊙ X_{k-1}                 │
  │        (e) Critic V scores 4 axes: attr_realised / confuser_leak /       │
  │             id_similarity / mask_overflow                                │
  │        (f) If any axis fails: rollback, re-sample, or re-order           │
  │                                                                          │
  │  (T3) Termination: all primary_marker nodes satisfied OR B_steps hit.    │
  │        Emit trajectory τ = (X_0, (M_k, i_k, Z_k, X_k, v_k)_{k=1..K},     │
  │                             X_final).                                    │
  │                                                                          │
  │  (T4) Filter: keep τ with id_integral ≥ θ_id AND endpoint_F0 ≥ θ_F0.     │
  │        Filtered trajectories form DATA_T.                                │
  └──────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
  ┌──────────────────────────────────────────────────────────────────────────┐
  │  Student distillation (LoRA / adapter on unified editor)                 │
  │  ----------------------------------------------------------------------  │
  │  (S1) For each τ in DATA_T, form paired training sample:                 │
  │         (X_0, structured_NL_prompt_π, X_final, attribute-path-trace)     │
  │       where structured_NL_prompt_π is a human-readable NL text that      │
  │       linearises the ontology order π with attribute descriptions and    │
  │       negative constraints — it is NL, not JSON.                         │
  │                                                                          │
  │  (S2) Train student S with:                                              │
  │       L_endpoint = reconstruction loss on X_final                        │
  │       L_attr_path = ∑_k ‖ Φ_S(X_0, prompt, t_k) − Φ_T(X_{k-1}→X_k) ‖²    │
  │                    where t_k are student timesteps mapped to attribute k │
  │       L_id_integral = ArcFace similarity bound across denoising steps    │
  │       L_confuser = margin loss pushing student output away from confuser │
  │                    direction in CLIP/DINOv2 space                        │
  │       L_total = λ_1 L_endpoint + λ_2 L_attr_path + λ_3 L_id_integral +   │
  │                 λ_4 L_confuser                                           │
  │                                                                          │
  │  (S3) Student inference is single-pass: user gives NL prompt, student    │
  │       produces edited image. No harness at inference.                    │
  └──────────────────────────────────────────────────────────────────────────┘
```

### 4.1 What each stage replaces in prior work

- P0/P1 replace X-Planner's MLLM planner and Draw-In-Mind's GPT-4o CoT.
- T1–T3 are MIRA-style closed loop but gated by ontology and confuser-aware critic.
- T2(d) copy-outside composite is OGEF-specific — prior art does global diffusion.
- T4 identity-integral filter tightens teacher data, instead of relying on RL reward at student time.
- S1 structured_NL_prompt_π is a new interface — neither raw text nor raw JSON, but a linearised NL form of the ontology ordering.
- S2 is distillation but with attribute-path alignment, not denoising-ODE alignment.

---

## 5. Ontology construction — details

### 5.1 Schema (meta-level, concept-agnostic)

```yaml
# meta_schema.yaml  — global, written once, used for all concepts
regions:
  forehead:  { spatial_above: [brow_centre, between_brows] }
  between_brows: { spatial_between: [brow_left_inner, brow_right_inner] }
  cheeks:   { spatial_relation: below(under_eye) }
  under_eye: { ... }
  brows:    { ... }
  eyes:     { ... }
  lips:     { ... }
  skin_global: { covers: all_face }

attribute_types:
  color:        { modality: pigment, layer_rank: 3 }
  decoration:   { modality: applied_ornament, layer_rank: 4 }
  shape:        { modality: geometry, layer_rank: 2 }
  finish:       { modality: texture, layer_rank: 1 }
  definition:   { modality: contrast, layer_rank: 2 }
  impression:   { modality: overall_read, layer_rank: 5 }

edge_rules:
  must_precede_for_visibility:
    - { src.attr_type: finish, dst.attr_type: color }      # 底妆在颜料之前
    - { src.attr_type: color, dst.attr_type: decoration }  # 颊红在贴饰之前
    - { src.region: forehead, dst.region: between_brows, rule: spatial_overlap_resolve }
  layer_under:
    - { src.layer_rank: low, dst.layer_rank: high }
  spatial_overlap:
    - { auto: overlap(region_mask_src, region_mask_dst) > τ }
```

Meta-schema is **hand-written once** by the authors. It encodes generic makeup-layer logic (finish → color → decoration → impression). It is NOT concept-specific. It does not depend on "knowing Tang huadian" — it only encodes physics/order-of-application rules.

### 5.2 Per-concept instantiation (automated)

An ontology-writer LLM (e.g., Claude-Opus / GPT-5.4) is prompted with:

- The meta-schema (§5.1).
- A text description of concept C from a cultural-domain corpus (Baidu Baike, Wikipedia, academic papers — NOT the base editor).
- A list of known confuser concepts (derived by ontology-nearest-neighbour in the embedding space of corpus descriptions).

Output (structured):

```yaml
# auto-generated: ontology/H001_tang_huadian.yaml
concept_id: H001
name_en: Tang huadian makeup
name_cn: 唐代花钿妆
primary_markers:
  - node: forehead_decoration_small_floral_huadian
attributes:
  - id: skin_finish
    region: skin_global
    attr_type: finish
    value: softly_powdered_historical
    primary_marker: false
  - id: cheek_color
    region: cheeks
    attr_type: color
    value: warm_rouge
    primary_marker: false
  - id: lip_color
    region: lips
    attr_type: color
    value: vivid_red_small_centered
    primary_marker: false
  - id: forehead_decoration
    region: between_brows
    attr_type: decoration
    value: small_floral_huadian_petal_shape
    primary_marker: true      # <- discriminative attribute for H001
confuser_set:
  - concept_id: H007
    shared_attrs: [forehead_decoration]
    distinctive_attr: {forehead_decoration.value: yellow_patch_no_petal}
  - concept_id: "generic_peking_opera"
    shared_attrs: [cheek_color]
    distinctive_attr: {face_paint: full_mask_red_black_white}
derived_edges:
  - {src: skin_finish, dst: cheek_color, rule: must_precede_for_visibility}
  - {src: cheek_color, dst: forehead_decoration, rule: layer_under}
  - {src: skin_finish, dst: lip_color, rule: must_precede_for_visibility}
```

### 5.3 Why this is not "just an LLM rewriting the YAML"

Three structural guarantees:

1. **Meta-schema is the same for every concept** — the LLM is prompted over generic layer-rank rules, not over "what does Tang huadian look like". The LLM's broken visual knowledge of long-tail concepts is not relied upon.
2. **Primary markers are flagged** — discriminative nodes are treated specially by the student loss (they get higher weight in L_attr_path) and by the critic (step must satisfy them before termination).
3. **Confusers are typed, not strings** — a confuser is `(shared_attrs, distinctive_attr)`, enabling the negative-prompt generator to produce targeted suppression text ("not a yellow forehead patch without petal shape") rather than generic "not Peking opera".

### 5.4 Failure mode of the ontology writer

If the LLM writes a wrong ontology (e.g., misses huadian petal shape), the downstream pipeline fails cleanly — the critic won't be able to verify `primary_marker`, so the trajectory is filtered out. This means ontology quality bounds teacher data quality but does not corrupt training data. The paper should include an ontology-quality ablation.

### 5.5 Discriminative Cultural Concept VLM (D-VLM) — the scene-specific scoring function

OGEF's critic, student loss, and evaluation metric all need to answer the same question: given an edited image and a concept label `C`, how confidently does the image depict `C` as opposed to its ontology-derived confusers. Generic scoring functions cannot answer this: CLIP cannot tell Tang huadian from a Peking-opera forehead mark, because both map to nearby CLIP-text regions for "Chinese traditional makeup"; a pretrained general VLM scores aesthetic quality, not cultural disambiguation; ArcFace scores identity, not concept. OGEF therefore needs a **scene-specific scoring function** that plays the same role for cultural-concept fidelity that ArcFace plays for identity. We call this the Discriminative Cultural Concept VLM (D-VLM).

**Training data.** For each concept `C` and its `confuser_set`, triplets `(image, C_label, verdict)` are assembled from:
- **Positives**: authentic reference images from the cultural corpus used in §5.2 (museum photographs, academic reconstructions, verified historical sources).
- **Hard negatives**: confuser images from public web sources (modern Hanfu photoshoots, Peking-opera stage photos, xianxia drama stills, cosplay).
- **Failure-mode negatives**: outputs from frontier editors that collapsed to confusers (recycling the F1–F7-labelled smoke-test pool as hard negatives).
- **Ambiguous middle band**: expert-annotated "partial success" samples to calibrate score distribution (optional but recommended for forced-choice consistency).

**Training objective.** Multi-task: concept classification over `{C, confuser_1, ..., confuser_k, none}`, plus an attribute-presence head that predicts each node in `DAG(O, C)` ("does this image show `small_floral_huadian` at region `between_brows`?"). The attribute head is what lets the D-VLM drive per-step critic axes in §4 T2(e); the classification head is what defines the Confuser Rejection Accuracy metric in §7.

**Base model.** Initialise from a pretrained VLM (e.g., Qwen2.5-VL-7B or SigLIP-ViT-L paired with a small adapter head). Finetune with LoRA on the cultural-positive / confuser / failure-mode corpus.

**Three roles in OGEF — one D-VLM, used three times for consistency.**

1. **Critic during teacher rollout (§4 T2(e))**. The 4-axis critic derives `attr_realised` from the D-VLM's attribute head (is the active `node_k` visible?) and `confuser_leak` from its classification head (does the classifier assign mass to any `confuser_i`?).
2. **Training signal for the student (§6.2 `L_confuser`)**. The distillation loss uses the D-VLM's log-odds margin between target and top-1 confuser, not a CLIP distance — see §6.2.
3. **Evaluation metric (§7.1 CRA)**. The final benchmark metric is forced-choice accuracy as judged by the D-VLM (with a human-calibration subset).

Using a single scorer across these three roles is engineering consistency (the same yardstick supervises, trains, and evaluates), not a novelty claim — it mirrors how ArcFace is commonly used as both training signal and identity metric in face-editing work.

**Relation to prior work.** Generic VLM critics (MIRA, EditThinker, RefineEdit-Agent) supervise on generic edit quality. Identity-GRPO (arXiv:2510.14256) uses ArcFace — identity, not concept disambiguation. RAVEL (arXiv:2412.09614) uses a graph-RAG self-check but not a concept-disambiguating classifier trained on ontology-derived hard negatives. The D-VLM is positioned as a cultural-makeup analogue of ArcFace — a domain scorer the rest of the method consumes.


---

## 6. Training recipe — details

### 6.1 Base model candidates

Ranked by fit to the method:

1. **BAGEL-7B (unified understanding + generation)** — already validated to run in this project (see memory: `project_bagel_status.md`). Unified architecture lets us access both LLM side (for planning) and diffusion side (for generation) in a single weight space. **Primary candidate for the student.**
2. **Flux.1-Kontext** — strong editing quality, widely used as MIRA / Step1X executor. Backup / comparison.
3. **Qwen-Image-Edit 2025-11** — pilot shows it is the best "raw → expanded → F0" mover, meaning its NL interface is already partly working. Could be the teacher-executor, but closed weights may restrict finetuning.
4. **Step1X-Edit / Longcat-Edit** — included as frozen baselines (no finetune).

Decision rule: **student = BAGEL LoRA**, **teacher-executor = BAGEL (same arch, so trajectory alignment is tractable) with optional Qwen-Edit pseudo-labels for concepts BAGEL fails at**.

### 6.2 Loss details

**L_endpoint**: standard diffusion reconstruction loss on teacher's `X_final`.
- ε-prediction or v-prediction, depending on base architecture.
- Weighted by `primary_marker` region mask: loss inside primary_marker regions is weighted 2-4×.

**L_attr_path**: trajectory-alignment loss, re-indexed from V1 / STD (see §3.3(iv)).

*Theoretical basis*: this is V1's `L_align = Σ_k ||Φ_S(t_k) − Φ_T(X_k)||²`, inherited unchanged in form. The only modification is **the alignment index** — instead of running over diffusion timesteps, it runs over ontology attribute steps. Formally:

```
L_attr_path = Σ_{k=1}^K w_k · ||Φ_S(x₀, π(p), τ(k)) − Φ_T(x_{k-1} → x_k | node_k)||²
```

- `K` = number of attribute nodes in the teacher ordering `π`.
- `τ(k)` = schedule map sending attribute step `k` to a student diffusion timestep (fixed: evenly partition the student's denoising schedule among the `K` attributes).
- `Φ_S(x₀, π(p), τ(k))` = student's internal feature map (cross-attention over prompt-token span mentioning node `k` × spatial tokens inside `M_k`) at timestep `τ(k)`.
- `Φ_T(x_{k-1} → x_k | node_k)` = teacher's step-`k` supervision: binary mask `M_k` plus (optionally) teacher's latent delta `x_k − x_{k-1}` restricted to `M_k`.
- `w_k ∈ {1, w_primary}` with `w_primary = 2–4` if `node_k.primary_marker == true` — discriminative attributes are weighted up, following §5.3(2).

*Concrete instantiation* (training-time realisation of the loss):
- Take student's cross-attention map from the prompt-token span mentioning node `k` (e.g., "small floral huadian on the forehead") to the spatial features at timestep `τ(k)`.
- Supervise with BCE against the binary mask `M_k`: BCE(student_cross_attention_in_M_k, 1) + BCE(student_cross_attention_outside_M_k, 0), with per-token Gaussian smoothing.
- This teaches the student that *the prompt token for node k produces pixels inside M_k*, even in a single forward pass.

*Why this is not STD*: when the schedule `τ` collapses one ontology step per timestep, `L_attr_path` reduces to the STD trajectory loss. When the ontology has multiple attributes per region and typed edges, `τ` is non-trivial and the alignment anchor is semantic. The A6 ablation (drop `L_attr_path`) and A9 ablation (raw JSON student) together isolate this contribution.

**L_id_integral**: identity preservation across the denoising trajectory.
- At s=5 intermediate denoising timesteps, decode `x_t` to pixel via one-step DDIM approximation, run ArcFace on the decoded face, compute similarity to source.
- L_id = max(0, θ_id - mean(similarities)). Encourages identity to stay high throughout, not only at the endpoint.
- Cheap compared to naïve per-step full decoding: reuse the diffusion model's own `x0_pred` at each timestep, which is free.

**L_confuser**: D-VLM log-odds margin.

*Source of signal.* The D-VLM (§5.5) is the scene-specific scoring function, finetuned on ontology-typed positives, confusers, and failure-mode negatives. It exposes a concept classification head `p_φ(· | image)` over `{C, confuser_1, ..., confuser_k, none}`.

*Loss formulation.* Let `ĉ = top-1 confuser of concept C` under the ontology. For a generated image `ŷ = S(x₀, π(p))`:

```
L_confuser = λ · max( 0,  m − [ log p_φ(C | ŷ) − log p_φ(ĉ | ŷ) ] )
```

where `m` is a desired margin. This penalises outputs whose D-VLM log-odds for `C` does not exceed the strongest confuser by at least `m`. Using D-VLM rather than frozen CLIP is a consequence of §5.5 — the scorer was trained specifically to separate `C` from its hard negatives, which CLIP cannot do on culturally adjacent concepts.

*Optional extension (GRPO-style).* The same D-VLM can be lifted from a static loss term to an online reward model: sample `G` student outputs per `(x₀, C)`, compute `reward_φ = log p_φ(C | ŷ) − log p_φ(ĉ | ŷ)`, and perform group-relative policy optimisation. This turns V1's GRPO section (which relied on generic VLM + ArcFace rewards) into a domain-grounded reward model. Implementation as an optional §6.2.6, not mandatory for the main method.

*Negative-prompt usage at inference.* Independently of the training loss, the student uses classifier-free guidance with (positive = structured_NL_prompt, negative = confuser NL descriptor, unconditional) at inference — same as V1. This is orthogonal to `L_confuser` and adds no training novelty; it is retained because it is a zero-cost inference-time win.

### 6.3 Data scale and budget

Expected training data scale:

- Teacher rollouts: 8–20 concepts × 20–40 identities × 3–5 orderings × filter acceptance ~30% → ~2K–8K high-quality trajectories. More rollouts can be generated as compute allows.
- Each trajectory = 6–10 steps, each step is one BASE_EDITOR call (~30–90 s on A100 depending on editor).
- Teacher compute: a few hundred to ~1K A100 hours.
- Student LoRA finetune: a few hundred A100 hours with the usual LoRA-on-diffusion recipe.

### 6.4 Identity source data

- `data/source_faces_12/` — the project already has 12 curated suyan-level sources. Scale to ~50–100 by mining public face datasets (FFHQ, CelebA-HQ) and filtering to clean, makeup-light portraits.
- Authentic cultural reference images are NOT required as training targets. Targets come from teacher rollouts. Cultural references are used only for (i) ontology construction (§5.2) and (ii) evaluation visualisation.

### 6.5 Test-time

- Single forward pass of student S with a structured_NL_prompt.
- No harness, no critic, no rollback at inference — that's the whole point of distillation.
- Optional: guidance scale tuned separately for positive/negative prompt halves.

---

## 7. Evaluation (method paper posture — benchmark is secondary)

### 7.1 Primary metrics

- **CRA — Confuser Rejection Accuracy** (headline metric). Given a generated image `ŷ` and the concept label `C` along with its ontology-derived top-`k` confusers `{ĉ_1, ..., ĉ_k}`, let the D-VLM (§5.5) perform a forced-choice classification over `{C, ĉ_1, ..., ĉ_k}`. CRA = fraction of generations where the D-VLM ranks the target concept `C` first. Calibrated against a blinded human cultural-expert subset (~10% of test set) to quantify D-VLM reliability. Report overall CRA, per-concept CRA, and per-model CRA across all baseline editors.
- **OCU — Ontology Causal Utility** (method-novelty metric, **vector-valued**). Given an ontology `O` and a set of defined *invalid interventions* on it (§8 A13–A17: drop primary_marker, swap DAG order, delete must_precede edges, replace typed confuser negatives with generic negatives, randomise node-region binding), train student variants `{S_valid, S_drop, S_swap, S_delete, S_untyped, S_random}` on the *same* teacher rollouts but with perturbed ontology. For each intervention `j ∈ {drop, swap, delete, untyped, random}`, define `OCU_j = (CRA_valid − CRA_j,  F0_valid − F0_j)` — a per-intervention vector in the (CRA, F0) plane. **Report the full vector `OCU = [OCU_drop, OCU_swap, OCU_delete, OCU_untyped, OCU_random]` together with the aggregate `OCU_avg` and its 95% bootstrap CI across concepts and identities — never a single scalar.** A statistically significant positive `OCU_j` for *every* `j` shows that each typed property of the ontology (marker-weighting, topological order, visibility edges, confuser typing, node-region binding) *causally* shapes the learned trajectory, not just one property carrying all the weight. Identity preservation is reported separately as a guardrail (bullet 5 below) and is **not** folded into OCU, so a student cannot 'win' OCU by silently trading identity for concept fidelity.
- **Alternative-structure robustness** (method-novelty guardrail, paired with OCU). OCU alone only shows that a *corrupted* ontology hurts — it cannot rule out the reviewer objection 'any structured prior is as good as typed ontology'. To close that gap we also report performance gaps against the plausible non-typed alternatives defined in §7.2 (B1–B5: MLLM-planned order, unordered attribute list, generic face-parsing regions, untyped description, related-concept graph without typed edges). OGEF-valid must beat **both** the A13–A17 corrupted-ontology variants *and* the B1–B5 plausible-alternative baselines; only the intersection supports the claim that *typed* ontology is causally necessary, not merely *any* structure.
- **Confuser leakage rate**: fraction of outputs labelled F1/F2/F3/F4/F7 (any collapse).
- **F0 rate**: fraction of outputs that pass primary_marker + identity + no-confuser critic.
- **Identity preservation**: mean ArcFace similarity to source.
- **Pass@K with critic**: using the same step critic (now applied post-hoc), how many of K=4 samples pass all 4 axes.

### 7.2 Baselines (method-paper posture)

**Standard baselines** (do we beat the prior art on this task at all?):
- **Vanilla base editor** (BAGEL / Flux-Kontext / Qwen-Edit) with `raw` prompt.
- **Same + `expanded` prompt** (user's LLM-rewrite baseline).
- **X-Planner-style**: LLM decomposer on top of base editor, no ontology.
- **MIRA-style**: iterative closed-loop, no ontology.
- **KGTR v1** (our V1 proposal): planner + trajectory + distill + GRPO without ontology.
- **OGEF-ablations** (see §8, A1–A12).

**Alternative-structure baselines** (is the *typed* ontology actually necessary, vs. any plausible structured prior?). These are **positive** comparisons — each uses a reasonable non-typed alternative in place of OGEF's typed ontology — and they are paired with the A13–A17 interventions to complete the OCU causal argument (§7.1). OGEF-valid must beat *all* of them on CRA and F0 rate.

- **B1. MLLM-planned order** — replace `DAG(O, C)` with an LLM-proposed plan order (X-Planner-style but using the *same* ontology nodes as the atomic units). Tests whether typed `must_precede_for_visibility` / `layer_under` edges beat LLM-inferred order.
- **B2. Unordered attribute list** — feed a human-written unordered list of attributes for the concept (no DAG, no typing, no marker weights). Tests whether decomposition + ordering + typing together matter, vs. decomposition alone.
- **B3. Generic face-parsing regions** — replace ontology `node.region` assignments with generic face-parsing regions (e.g., BiSeNet labels: cheek / forehead / eye / lip) shared across concepts. Tests whether concept-specific region binding matters beyond generic parsing.
- **B4. Untyped concept descriptions** — keep the LLM-written concept description text but strip all typed metadata (`primary_marker`, `confuser_set`, edge types). Tests whether the *typed* structure is necessary beyond natural-language description.
- **B5. Related-concept graph without typed edges** — a RAVEL-like graph linking concepts to related concepts, but without typed visibility / order / confuser edges inside a single concept. Tests whether inter-concept relations are sufficient or intra-concept typed structure is needed.

### 7.3 Generalisation tests

- **Held-out concept**: train on 8 concepts, test on 4 unseen ones. Ontology writer generates their ontologies at test time.
- **Held-out identity**: train on 40 identities, test on 20 unseen ones.
- **Cross-family**: train on Chinese historical concepts, test on Takarazuka / kabuki.

### 7.4 Public-benchmark sanity

- Report 1–2 numbers on EditBench or ICE-Bench to demonstrate no catastrophic regression on general editing capability. Not a main result — a sanity check.

### 7.5 Benchmark buildout protocol (prerequisite for §8 A13–A17)

The 12-image pilot (H001 × suyan1 × 6 editors × {raw, expanded}) was used to validate F0–F7 labelling and is insufficient for publication-grade claims. The full benchmark on which CRA / OCU / F0 rate are reported expands along four axes:

- **Concept coverage**: ≥ 8 concepts spanning at least 2 cultural families (Chinese historical dynasties + stage-makeup traditions). Current YAML has 8; on the 4 held-out concepts in §7.3 generalisation tests, add 4 more during benchmark buildout.
- **Identity coverage**: ≥ 50 identities spanning gender, age bracket (young / middle / older), skin tone quartile, and face geometry (raised from 30 after reviewer feedback — 30 sits at the minimum edge of demographic-coverage adequacy; 50 gives enough per-cell counts to report per-demographic CRA). Sourced from the existing `data/source_faces_12/` plus filtered FFHQ / CelebA-HQ with makeup-light portraits.
- **Editor coverage**: the 6 tested (BAGEL, Longcat, Stepfun 2, Qwen-Edit 2025-11, Flux-Kontext, FireRed) plus 2 frontier closed editors (Nano-Banana, GPT-Image) for completeness, plus 2 fully open-source editors (InstructPix2Pix and a public makeup/face-editing checkpoint — e.g., SDXL-InstructPix2Pix or a public LoRA-based face editor) for reproducibility: closed-editor reviewers will rightly complain that results that rely only on proprietary models cannot be replicated, so the open-source tier is a reproducibility requirement, not a completeness nicety. OGEF-student uses BAGEL as the primary base.
- **Prompt-mode coverage**: all 3 modes (raw / expanded / structured), re-running the 5/6 structured configurations that failed in pilot.

Expected total: 8 concepts × 50 identities × 10 editors × 3 modes ≈ 12,000 generated images.

**Labelling protocol**:
- D-VLM labels every image (cheap, fast).
- Blinded cultural-expert labels on a 10% stratified subset (~1,200 images), one expert per concept family, with a second expert for inter-annotator agreement on 20% of the stratified subset.
- Inter-annotator agreement reported (Cohen's κ target ≥ 0.7); D-VLM / expert agreement reported on the calibration subset.
- Per-failure-mode statistics (F0–F7) reported per editor × concept × prompt-mode.

**Release**: the benchmark itself (concept ontology + confuser_set + source identities + per-image expert labels + D-VLM checkpoint + evaluation script) is released as `CulturalMakeupBench`. This is a secondary contribution but raises the paper's reproducibility and citation surface.


---

## 8. Ablation matrix

| Ablation | What's changed | Tests which claim |
|---|---|---|
| A1. No ontology, LLM free-form planner | Replace P0/P1 with X-Planner-style planner | Claim 3.1(A) — ontology prior beats model prior |
| A2. LLM-proposed atomic edits | Replace ontology nodes with LLM-proposed sub-instructions | Claim 3.1(B) — ontology atoms are better |
| A3. Hand-coded order | Replace auto-derived DAG with hand-coded physical layering | Claim 3.1(C) — auto order ≥ hand order |
| A4. Global diffusion (no copy-outside) | Replace region-masked-with-copy-outside by full-image regen | Claim 3.1(D) — copy-outside preserves identity |
| A5. Critic with generic quality VLM | Replace 4-axis ontology critic with "is this good?" VLM | Claim 3.1(E) — ontology-grounded critic is needed |
| A6. No attribute-path loss | Drop L_attr_path, keep endpoint | Claim 3.1(F)(ii) — path loss matters |
| A7. No confuser loss | Drop L_confuser | Claim 3.1(F)(iii) — suppression matters |
| A8. No identity integral | Drop L_id_integral, keep endpoint id | Claim 3.1(F)(iii) — integral matters |
| A9. Student consumes raw JSON | Replace structured_NL with raw ontology JSON | Claim 3.1(F)(i) — NL interface matters |
| A10. Non-primary markers treated equal | Drop primary_marker weighting | Claim 5.3(2) — marker asymmetry helps |
| A11. Replace D-VLM with CLIP score | Replace D-VLM (§5.5) with frozen CLIP across critic, L_confuser, and CRA metric | D-VLM is non-trivial — the confuser axis requires an ontology-trained discriminator, not a generic image-text matcher |
| A12. Replace D-VLM with a generic pretrained VLM (Qwen2.5-VL / GPT-4V) | Same roles, but without ontology-positives/negatives finetuning | Finetuning the D-VLM on cultural confuser pairs is what enables CRA; generic VLM is not enough |
| A13. Drop primary_marker nodes from ontology | Remove `primary_marker: true` flags; train student on teacher trajectories where primary nodes are treated as ordinary attributes | OCU — discriminative nodes causally matter, not just weighted |
| A14. Randomise DAG topological order | Shuffle the sort of `DAG(O, C)` so edit order is random within valid-edge constraints | OCU — typed order (not just decomposition) causally matters |
| A15. Delete must_precede_for_visibility edges | Drop visibility-ordering edges from `DAG(O, C)`; retain only spatial_overlap and layer_under | OCU — visibility typing is load-bearing, not decorative |
| A16. Replace typed confuser_set with generic negatives | Swap ontology-derived confusers for generic "bad edit" negatives (mis-aligned Hanfu photos irrespective of concept) | OCU — typed confusers causally shape disambiguation, not just any negatives |
| A17. Randomise node-region binding | For each concept, randomly reassign `node.region` assignments (e.g., huadian → cheek instead of between_brows) | OCU — spatial grounding of nodes causally matters |

Each ablation is a single point on the confuser-leakage / F0-rate plot. Target: OGEF beats each ablation, proving every component carries weight.

---

## 9. Risk register and reviewer kill-arguments

### 9.1 Kill-argument simulations (to address in paper pre-emptively)

**Reviewer A: "This is X-Planner + MIRA with a hand-picked domain."**
- Rebuttal: planner input is different (ontology vs LLM knowledge), atomic edits are different (ontology nodes vs LLM proposals), execution operator is different (copy-outside vs global regen), student is different (NL-structured distillation vs none). A6-A10 ablations quantify each delta.

**Reviewer B: "The ontology is just a prompt template."**
- Rebuttal: A1 ablation. When ontology is replaced by LLM free-form planner, performance drops to baseline. The DAG + primary_marker + confuser typing cannot be collapsed into a single prompt — it drives (i) plan order, (ii) per-step mask selection, (iii) critic axes, (iv) student loss weighting.

**Reviewer C: "Your results will only work on your 8 concepts."**
- Rebuttal: held-out concept test (§7.3) covers 4 unseen concepts, ontology-writer generalises. Cross-family test (Takarazuka / kabuki) pushes further.

**Reviewer D: "Distillation of agentic trajectory is Single-Trajectory-Distillation."**
- Rebuttal: STD aligns denoising ODE timesteps. OGEF aligns *semantic attribute steps*, which are not a function of timestep but of ontology order. A6 ablation shows attribute-path loss beats timestep alignment.

**Reviewer E: "Concept-collapse is just data-scarcity; this is a training-set problem."**
- Rebuttal: the user's pilot shows that even the LLM side of unified editors, which demonstrably *knows* Tang huadian, still fails to generate it. The paper's motivation is precisely that knowledge exists but does not route to pixels; OGEF routes it.

**Reviewer F: "Why not just fine-tune on expert-curated cultural images directly?"**
- Rebuttal: that approach is evaluated as a baseline (§7.2 vanilla finetune on cultural set). Expert-curated data is bottlenecked by collection cost; OGEF uses the ontology to *synthesise* high-quality trajectories from generic identities, making the approach scalable to new concepts without new expert labelling per concept.

### 9.2 Risks that could kill the method

- **R1. Ontology-writer LLM systematically miscodes long-tail concepts**. Mitigation: meta-schema is per-concept concept-agnostic; primary_marker is verified by a second independent LLM + optional spot-check by one human; trajectories that fail critic get filtered.
- **R2. Teacher rollouts with BAGEL are not good enough to be a teacher**. Mitigation: mix teachers (BAGEL + Qwen-Edit + Flux-Kontext) via best-of-N filtered by critic. This is an engineering knob, not a conceptual one.
- **R3. Region-masked copy-outside produces boundary artifacts**. Mitigation: standard dilated-mask blending + Poisson composition; if still not enough, train a tiny blending adapter.
- **R4. Student can't learn attribute-path alignment in a few thousand trajectories**. Mitigation: start with per-attribute LoRA modules, compose them; only attempt monolithic student once the per-attribute version works.
- **R5. No positive transfer across concept families** (Chinese historical → Japanese stage). Mitigation: if §7.3 cross-family fails, reframe as "domain-specific ontology-driven editing", still publishable, but narrower.

### 9.3 Known hard cases observed in pilot

- step (Stepfun) raw H001 collapses to F1 opera-mask at confidence 1.0. Any framework-level claim that "OGEF prevents F1" must beat this case.
- bagel raw H001 suffers F5 identity drift at confidence 0.98. The identity integral is explicitly there to address this.
- longcat expanded H001 still collapses to F5. Shows that adding prompt-level detail alone worsens identity in some models; OGEF's copy-outside operator must fix this.

---

## 10. What this document is NOT

- Not a commitment to every design choice above — it is a consolidated map to take to `/novelty-check` and `/research-refine`.
- Not a ready-to-run experiment plan — that is for `/experiment-plan` after novelty-check passes.
- Not a replacement for V1 — the V1 file (`GEMINI_METHOD_BRAINSTORM.md`) stays as the historical record.

## 11. Next actions

1. **Re-run `/novelty-check` on V2** with this document as input. Target: score ≥ 7/10 before committing.
2. If novelty-check surfaces new concurrent work: update §3 table, possibly revise §3.1 residual-novelty claims, and re-score.
3. If score ≥ 7: run `/research-refine-pipeline` to turn V2 into FINAL_PROPOSAL.md + EXPERIMENT_PLAN.md.
4. If score < 7: identify the weakest per-component claim, design a new differentiator, and iterate §3.1.

