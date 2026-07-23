# Idea Discovery Report — Paradigm-Escape from Agentic Editing

**Direction**: Concept-grounded face makeup editing for knowledge-rich cultural/historical concepts (Tang Huadian, Model-Opera, Takarazuka). Escape the agentic-editing paradigm (X-Planner / MIRA / EditThinker / KGTR).
**Date**: 2026-05-08
**Target venue**: CVPR 2027 / ICCV 2027
**Pipeline**: research-lit (web search) → idea-creator (5 candidates + 1 reviewer-added) → novelty-check → research-review via gpt-5.4 xhigh
**Baseline to beat**: KGTR v2 at 5/10 novelty
**Test model**: BAGEL (4-card confirmed, thinking is shallow for cultural concepts)

## Executive Summary

After examining 6 paradigm-escape directions, **D2 (Data Contamination Audit + Targeted De-Collapsing)** is the only path to 8+/10 novelty. It transforms the observation of concept-collapse into a **causal story**: web-scale training data contamination → the concept IS the confuser in the model's prior → ontology-guided targeted de-collapsing fixes it. This is a data-centric contribution that agentic-editing papers do not touch.

D1 (Mechanistic Representation Analysis) and D5 (Activation Steering) are MEDIUM novelty with real publication risk: without a strong intervention they collapse into "diagnostic work + steering hack."

D4 (Region-LoRA composition) is dead — DreamMakeup / FLUX-Makeup / CLoRA cover it.

## Literature Landscape (new papers found in Phase 1)

Papers that delimit each direction's novelty budget:

| Paper | arXiv ID | Date | Relevance |
|---|---|---|---|
| [Concept Reachability](https://arxiv.org/abs/2505.19313) | 2505.19313 | 2025-05 | Activation steering for scarce/underspecified/tied concepts — D1 + D5 ceiling |
| [Dominating vs Dominated (DvD)](https://arxiv.org/abs/2512.20666) | 2512.20666 | 2025-12 | A different "generative collapse" (multi-concept interference) — take the word with care |
| [Concept Cones](https://arxiv.org/abs/2512.07355) | 2512.07355 | 2025-12 | Unifies CBM + SAE in concept cones geometry — D1 formal language |
| [PAIA Concept Auditing](https://arxiv.org/abs/2504.14815) | 2504.14815 | 2025-04 | Audits what concepts a DM has learned — D2 toolkit |
| [Meta-Unlearning on Diffusion](https://iccv.thecvf.com/virtual/2025/poster/2472) | — | ICCV 2025 | Prevents relearning unlearned concepts — D2 baseline |
| [SAeUron](https://arxiv.org/abs/2501.18052) | 2501.18052 | 2025-01 | SAE-based concept unlearning for diffusion |
| [SAEmnesia](https://arxiv.org/abs/2509.21379) | 2509.21379 | 2025-09 | Concept erasure via SAEs — D5 alternative |
| [Adaptive-DPO](https://arxiv.org/abs/2503.16921) | 2503.16921 | 2025-03 | Minority-aware DPO — D3 |
| [Diffusion-SDPO](https://arxiv.org/abs/2511.03317) | 2511.03317 | 2025-11 | Safeguarded DPO for diffusion — D3 |
| [Diffusion-KTO](https://arxiv.org/abs/2404.04465) | 2404.04465 | 2024-04 | KTO for diffusion — D3 |
| [DreamMakeup](https://arxiv.org/abs/2510.10918) | 2510.10918 | 2025-10 | Training-free DDIM-inversion makeup customization — D4 killer |
| [CLoRA Multi-LoRA Composition](https://openaccess.thecvf.com/content/ICCV2025/papers/Meral_Contrastive_Test-Time_Composition_of_Multiple_LoRA_Models_for_Image_Generation_ICCV_2025_paper.pdf) | — | ICCV 2025 | Compositional multi-LoRA — D4 killer |

## Ranked Ideas

### 🏆 D2 — Data Contamination Audit + Targeted De-Collapsing — **RECOMMENDED**

**Core claim**: The cultural concept *is* the confuser in the training distribution. Modern cosplay/xianxia images mislabeled as "Tang huadian" dominate the web; the model inherits this bias. Concept-collapse is a *training-data geometry problem*, not an *editing-planner problem*.

**Method sketch**:
1. Build cultural makeup ontology with expert confuser pairs.
2. Audit web/LAION/pretraining caption subsets matching the concept vocabulary. Classify each image as "authentic" vs. "confuser" via expert-labeled classifier. Report contamination rates.
3. Construct a small curated correction set (500-2000 expert-validated authentic images per concept).
4. Propose **ontology-guided targeted de-collapsing**: unlearn the *direction* "target concept → confuser subspace" (using SAE-based unlearning à la SAeUron, but directed by ontology rather than safety policy).
5. Evaluate on the Cultural-Makeup Confuser Benchmark.

**Novelty**: HIGH. Closest prior ([PAIA 2504.14815](https://arxiv.org/abs/2504.14815), [Meta-Unlearning ICCV 2025](https://iccv.thecvf.com/virtual/2025/poster/2472), [SAeUron 2501.18052](https://arxiv.org/abs/2501.18052)) does *safety-motivated* concept removal. None tackles **long-tail cultural concept contamination** or frames unlearning as **de-collapsing from confusers**.

**Residual delta**:
- First to quantify cultural-concept contamination in web-scale captions using an expert ontology
- First to frame concept collapse as *learned confusion from captions* rather than as an *editor attention failure*
- De-collapsing = unlearning *a direction in the confuser subspace*, not a concept itself

**Biggest risk**: Can't access BAGEL's actual pretraining mix, so "contamination" must be inferred from (a) public web data with the same vocabulary, (b) behavioral probes. Reviewers will push on this.

**Minimum viable experiment**:
Pick 3 concepts (Tang huadian, Model-Opera, Takarazuka otokoyaku). For each:
1. Scrape ~1000 captioned web images matching the concept vocabulary.
2. Expert-label authentic vs. confuser. Report contamination rate.
3. Probe BAGEL: show that generation output class distribution for each concept **matches the web contamination distribution** — i.e., contamination predicts behavior.
4. Apply the targeted de-collapsing correction. Show confuser leakage drops at matched ArcFace identity.

If step 3's correlation is strong (r > 0.7), the paper has a causal story.

**Publishable**: Full CVPR/ICCV paper if step 3 lands.

---

### 🥈 D6 — Confuser-Contrastive Concept Binding — **NEWLY ADDED BY REVIEWER**

**Core claim**: Learn a lightweight concept adapter (or text-image alignment head) where **each cultural concept is bound tightly to authentic visual references and pushed explicitly away from its ontology-defined hard confusers**. Not DPO (which needs pair preferences), not RL (which needs a reward model). Just metric learning with hard-negative confusers.

**Method sketch**:
1. Cultural ontology defines confuser sets per concept.
2. Triplet / contrastive loss: anchor=concept prompt, positive=authentic images, negative=confuser images from ontology.
3. Optionally inject into BAGEL's text encoder or as a small adapter on image tokens.

**Novelty**: MEDIUM-HIGH. The reviewer surfaced this as an implicitly superior alternative to D3 because confuser structure is *given by the ontology*, avoiding expensive pairwise human preference collection.

**Residual delta**:
- Ontology-derived hard negatives are a signal the agentic-editing papers do not use
- Much cleaner experiment than RL-based approaches

**Biggest risk**: Metric learning with hard negatives is not a method contribution by itself — the contribution is the *ontology-derived confuser structure* and the empirical finding that generators respond to it.

**Publishable**: Short paper or strong ablation in a D2 full paper. Combine with D2 rather than compete.

---

### 🥉 D1 — Concept-Collapse Mechanistic Analysis

**Novelty**: MEDIUM. [Concept Reachability (2505.19313)](https://arxiv.org/abs/2505.19313) already did representation-steering analysis for scarce/tied concepts; [Concept Cones (2512.07355)](https://arxiv.org/abs/2512.07355) formalized the geometry.

**Residual delta**: Proving that *culturally adjacent face concepts* collapse into the same internal region in a *real editor (BAGEL/Flux-Kontext)*, then undoing that collapse with a targeted intervention.

**Biggest risk**: Produces pretty plots + weak intervention → reviewers call it diagnostic + steering hack.

**Publishable**: Full paper if intervention materially reduces confuser leakage; otherwise workshop/short.

**Recommendation**: Merge with D2 as the mechanistic half of the story, not a standalone paper.

---

### D5 — Knowledge-Conditioned Diffusion Prior Surgery (Activation Steering)

**Novelty**: MEDIUM. [Concept Reachability (2505.19313)](https://arxiv.org/abs/2505.19313), [SAeUron (2501.18052)](https://arxiv.org/abs/2501.18052), [SAEmnesia (2509.21379)](https://arxiv.org/abs/2509.21379) already transplant SAE-style steering to diffusion.

**Residual delta**: Confuser-aware *positive + negative* steering vectors (amplify authentic direction, suppress generic-cosplay direction) derived from the cultural ontology.

**Biggest risk**: Can collapse into "rebranded activation steering."

**Publishable**: Full paper only if the bidirectional steering + ontology grounding shows a clear gain over single-direction steering; otherwise short/workshop.

---

### D3 — Cultural Expert Preference Alignment

**Novelty**: MEDIUM. Applying DPO/KTO to a new domain is not a method contribution.

**Residual delta**: Empirical claim that auto-rewards (VLM + ArcFace) are systematically wrong for knowledge-rich concepts, and expert preferences fix it.

**Publishable**: Yes, but as a "benchmark + alignment" paper, not a CVPR/ICCV flagship.

---

### D4 — Compositional Region-LoRA — **ELIMINATED**

[DreamMakeup (2510.10918)](https://arxiv.org/abs/2510.10918), [FLUX-Makeup (2508.05069)](https://arxiv.org/abs/2508.05069), [Stable-Makeup (2403.07764)](https://arxiv.org/abs/2403.07764), plus [CLoRA (ICCV 2025)](https://openaccess.thecvf.com/content/ICCV2025/papers/Meral_Contrastive_Test-Time_Composition_of_Multiple_LoRA_Models_for_Image_Generation_ICCV_2025_paper.pdf) and [Facial_Region-Aware_Makeup](https://github.com/zaczgao/Facial_Region-Aware_Makeup) cover this. Reviewer will call it "modular makeup transfer with finer labels."

## Recommended Strategy

**Write one paper titled around concept-collapse causality, combining:**

1. **Cultural Makeup Ontology + Confuser Benchmark** (the existing unique contribution, unchanged from KGTR pivot)
2. **Concept-Collapse Discovery** with mechanistic evidence (D1, as diagnosis section)
3. **Causal claim: training-data contamination predicts collapse** (D2 step 1-3, the empirical heart)
4. **Targeted ontology-guided de-collapsing** (D2 step 4, the method contribution)
5. Optional ablation: **Confuser-Contrastive Concept Binding** (D6, as a simpler baseline inside the same paper)

This composition hits 8+/10 because:
- The **causal bridge** (contamination → behavior → intervention) is not in any current paper
- Ontology-guided unlearning of *confuser directions* is distinct from safety unlearning of *concept tokens*
- The agentic-editing literature cannot touch this story because it operates at the planner/controller level, not at data/prior level

## Eliminated Ideas

| Idea | Reason |
|---|---|
| D4 Region-LoRA | Covered by DreamMakeup + FLUX-Makeup + CLoRA |
| KGTR v2 (previous proposal) | 5/10 novelty — agentic-editing space is saturated |

## Next Steps

1. Run the D2 minimum viable experiment (~2 weeks for 3 concepts, scraping + expert labeling + behavioral probe on BAGEL).
2. If contamination ↔ behavior correlation is strong, invoke `/research-refine-pipeline` to design the full CVPR/ICCV submission.
3. Decide BAGEL vs. Flux-Kontext as primary testbed — BAGEL for controlled analysis, Flux-Kontext for competitive comparison.
4. Pre-register the hypothesis and confuser benchmark before the full expert labeling round to avoid post-hoc fitting.

## Honest Summary

The 5/10 KGTR verdict was right about the method layer — that layer is crowded. But the **data-and-prior layer** is wide open for cultural/long-tail concepts. Move the contribution there.

Sources: [X-Planner](https://arxiv.org/abs/2507.05259) · [MIRA](https://arxiv.org/abs/2511.21087) · [Identity-GRPO](https://arxiv.org/abs/2510.14256) · [Single Trajectory Distillation](https://arxiv.org/abs/2412.18945) · [Concept Reachability](https://arxiv.org/abs/2505.19313) · [Dominating vs Dominated](https://arxiv.org/abs/2512.20666) · [Concept Cones](https://arxiv.org/abs/2512.07355) · [PAIA](https://arxiv.org/abs/2504.14815) · [SAeUron](https://arxiv.org/abs/2501.18052) · [SAEmnesia](https://arxiv.org/abs/2509.21379) · [Adaptive-DPO](https://arxiv.org/abs/2503.16921) · [Diffusion-KTO](https://arxiv.org/abs/2404.04465) · [DreamMakeup](https://arxiv.org/abs/2510.10918) · [FLUX-Makeup](https://arxiv.org/abs/2508.05069) · [Stable-Makeup](https://arxiv.org/abs/2403.07764) · [CLoRA (ICCV 2025)](https://openaccess.thecvf.com/content/ICCV2025/papers/Meral_Contrastive_Test-Time_Composition_of_Multiple_LoRA_Models_for_Image_Generation_ICCV_2025_paper.pdf)
