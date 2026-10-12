# Required Reading: Theoretical Foundations for Q-H-E-P Method
**Date**: 2026-09-15  
**Status**: Literature Review Required  
**Priority**: P0 CRITICAL

---

## Executive Summary

This document lists papers that provide theoretical foundations for the Q-H-E-P layered selection method and its integration with reinforcement learning (specifically GRPO). These papers must be studied before finalizing the implementation to ensure alignment with established methods and to avoid reinventing existing solutions.

---

## Core Method Papers

### 1. Lexicographic Multi-Objective RL (IJCAI 2023)
**Relevance**: 🔴 **CRITICAL** - Direct correspondence to H→E→P priority

**Why it matters**:
- Lexicographic optimization is exactly what Q-H-E-P does: optimize objectives sequentially by strict priority
- May provide theoretical guarantees for convergence, optimality
- Could inform how to set thresholds and tolerances

**What to extract**:
- [ ] Mathematical formulation of lexicographic MO-RL
- [ ] How they handle threshold selection
- [ ] Convergence properties
- [ ] Whether they support "near-optimal sets" (like our ε_E)
- [ ] Implementation considerations for policy gradient methods

**Potential impact on our design**:
- Validation that H→E→P is theoretically sound
- Guidance on threshold tuning
- Insights on whether Q layer fits within lexicographic framework

---

### 2. Thresholded Lexicographic RL (2024)
**Relevance**: 🔴 **CRITICAL** - Direct support for ε_E tolerance

**Why it matters**:
- Our ε_E tolerance (E ≥ E_max - ε_E) is a "thresholded" variant of lexicographic optimization
- This paper may provide the exact theoretical framework we need

**What to extract**:
- [ ] How they define "near-optimal" sets with thresholds
- [ ] Whether thresholds are fixed or adaptive (we use adaptive ε_E)
- [ ] Theoretical properties: does thresholding preserve optimality?
- [ ] Connection to satisficing theory
- [ ] How to choose threshold values

**Potential impact on our design**:
- May justify or challenge our dynamic ε_E = α · (E_max - E_min)
- Could provide principled way to set α
- May reveal edge cases we haven't considered

---

### 3. Conjunctive Screening Model (Marketing Science 2011)
**Relevance**: 🟡 **HIGH** - Supports H layer screening (and potentially Q layer)

**Why it matters**:
- Conjunctive screening = "all criteria must meet threshold"
- This is exactly what Q layer does (all checks ≥ 6.0) and H layer does (all H-checks ≥ 7.0)
- May provide consumer choice theory justification

**What to extract**:
- [ ] Theoretical justification for conjunctive rules
- [ ] How to set screening thresholds
- [ ] When conjunctive rules outperform compensatory rules (weighted sum)
- [ ] Empirical evidence from consumer behavior
- [ ] Mathematical properties of conjunctive models

**Potential impact on our design**:
- Validates Q layer as "conjunctive screening" stage
- May provide guidance on Q_threshold selection
- Could inform whether all dimensions should use same threshold

---

## GRPO Integration Papers

### 4. Constrained GRPO (Feb 2026)
**Relevance**: 🔴 **CRITICAL** - Handles H layer hard constraints in RL training

**Why it matters**:
- H layer is a **hard constraint**: H_qualified must be True
- Standard GRPO doesn't handle hard constraints natively
- This paper may show how to integrate H into reward/loss

**What to extract**:
- [ ] How to formulate H as a constraint in GRPO objective
- [ ] Lagrangian methods vs penalty methods vs filtering
- [ ] Does constraint violation get zero reward, or negative penalty?
- [ ] Training stability considerations
- [ ] Whether constraints can be stochastic (our H-marking is inconsistent)

**Potential impact on our design**:
- May require modifying GRPO loss function
- Could inform whether to filter training data (our approach) vs constrain policy directly
- Might reveal that Q layer should also be a constraint, not just data filter

---

### 5. MO-GRPO (Sep 2025)
**Relevance**: 🔴 **CRITICAL** - Prevents reward hacking in multi-objective RL

**Why it matters**:
- E and P are two objectives that could conflict
- Model might learn to hack one reward while ignoring the other
- Lexicographic ordering (E > P) is one way to prevent this, but may not be sufficient

**What to extract**:
- [ ] What is "reward hacking" in multi-objective RL?
- [ ] How does MO-GRPO prevent it?
- [ ] Does lexicographic ordering prevent hacking, or is additional mechanism needed?
- [ ] Whether separate reward models for E and P are required
- [ ] Training dynamics: does model learn to satisfy E first, then P?

**Potential impact on our design**:
- May need separate E and P reward models (instead of single aggregated score)
- Could reveal that ε_E tolerance enables reward hacking
- Might require additional normalization or clipping

---

### 6. Understanding Reward Hacking in T2I RL (Jan 2026)
**Relevance**: 🟡 **HIGH** - Defense mechanisms specific to text-to-image RL

**Why it matters**:
- Text-to-image models have known failure modes (overfitting to reward model, mode collapse, etc.)
- Face editing is a specialized T2I task
- May provide T2I-specific insights not in general RL papers

**What to extract**:
- [ ] What reward hacking looks like in T2I (examples, failure modes)
- [ ] How P (preserve) and E (edit) interact in T2I fine-tuning
- [ ] Whether identity preservation has special challenges
- [ ] Defense mechanisms: data filtering, reward ensembling, regularization
- [ ] Whether lexicographic rewards are mentioned

**Potential impact on our design**:
- Validation that data filtering (Q-H layers) is a valid defense
- May reveal T2I-specific failure modes we should guard against
- Could inform additional metrics beyond Q-H-E-P

---

## Additional Reward Hacking Papers

### 7. GARDO: Reinforcing Diffusion Models without Reward Hacking
**Relevance**: 🟡 **HIGH** - Alternative approach to prevent reward hacking

**Why it matters**:
- If GARDO solves reward hacking without complex multi-objective setups, we should understand how
- May provide simpler alternative to our Q-H-E-P complexity

**What to extract**:
- [ ] What is GARDO's core mechanism?
- [ ] Does it eliminate need for H/E/P separation?
- [ ] Compatibility with GRPO (or is it a replacement?)
- [ ] Whether it handles hard constraints (like our H layer)
- [ ] Trade-offs vs MO-GRPO

**Potential impact on our design**:
- Could simplify architecture if GARDO is compatible
- May reveal that Q-H-E-P is over-engineered
- Or may confirm that multi-objective formulation is necessary

---

### 8. GDPO: Group Reward-Decoupled Normalization Policy Optimization for Multi-reward RL Optimization
**Relevance**: 🟡 **HIGH** - Normalization for multiple reward signals

**Why it matters**:
- E and P scores are on [0, 1] scale, but their distributions may differ
- Normalization matters for training stability
- "Group reward-decoupled" suggests they handle conflicting rewards

**What to extract**:
- [ ] How GDPO normalizes multiple reward signals
- [ ] Whether it supports lexicographic ordering or other priority schemes
- [ ] "Group" decoupling: what are groups? (could be our M/K/F categories?)
- [ ] Comparison to standard multi-objective RL methods
- [ ] Training stability improvements

**Potential impact on our design**:
- May need to normalize E and P separately before aggregation
- Could reveal that atomic checks should be grouped (by M/K/F or by dimension)
- Might inform how to handle cases where E and P have different variance

---

## Reading Priority

### Phase 1: Core Theory (Must read before implementation)
1. **Lexicographic Multi-Objective RL** (IJCAI 2023) - Foundation for H→E→P
2. **Thresholded Lexicographic RL** (2024) - Foundation for ε_E
3. **Constrained GRPO** (Feb 2026) - How to integrate H into training

**Outcome**: Validate or revise Q-H-E-P formulation

---

### Phase 2: Reward Hacking Prevention (Read before GRPO integration)
4. **MO-GRPO** (Sep 2025) - Multi-objective GRPO specifics
5. **Understanding Reward Hacking in T2I RL** (Jan 2026) - T2I failure modes
6. **GARDO** - Alternative approach

**Outcome**: Design defense mechanisms, decide on reward model architecture

---

### Phase 3: Implementation Details (Read during development)
7. **Conjunctive Screening Model** (Marketing Science 2011) - Q/H layer theory
8. **GDPO** - Normalization and training stability

**Outcome**: Implementation best practices, hyperparameter guidance

---

## Key Questions to Answer

### From Lexicographic Papers (1, 2)
- [ ] Is Q-H-E-P a valid lexicographic formulation, or should Q be treated differently?
- [ ] How should thresholds (Q=6, H=7) be set? Fixed vs adaptive?
- [ ] Does ε_E tolerance break theoretical properties of lexicographic optimization?
- [ ] What are convergence guarantees when using lexicographic rewards?

### From GRPO Papers (4, 5, 6, 7, 8)
- [ ] Should H be a hard constraint in loss function, or just data filtering?
- [ ] Do we need separate reward models for E and P, or can they share features?
- [ ] How to prevent model from hacking E at expense of P (or vice versa)?
- [ ] What normalization is needed for E and P scores?
- [ ] Is Q layer sufficient defense against reward hacking, or do we need additional mechanisms?

### From Conjunctive Screening (3)
- [ ] Should Q threshold be dimension-specific, or uniform across all checks?
- [ ] What is the theoretical justification for "no catastrophic failures" principle?
- [ ] How do humans actually make conjunctive decisions in image quality assessment?

---

## Impact on Current Design

### If papers validate current approach:
- ✅ Proceed with implementation as documented
- Add citations to theoretical foundations
- Use recommended hyperparameter ranges from papers

### If papers suggest modifications:
- 🔄 Revise Q-H-E-P formulation to align with established methods
- Update threshold selection strategy
- Modify GRPO integration plan

### If papers reveal fundamental issues:
- ⚠️ Reconsider architecture
- May need to adopt alternative method (e.g., GARDO instead of MO-GRPO)
- Consult with team before proceeding

---

## Action Items

### Immediate (Before Implementation)
- [ ] **Obtain papers**: Download all 8 papers (check internal library, arxiv, or request access)
- [ ] **Assign reading**: Distribute papers to team members
- [ ] **Set deadline**: Complete reading within 1 week
- [ ] **Schedule review meeting**: Discuss findings and impact on design

### After Reading
- [ ] **Update design docs**: Revise QHEP_LAYERED_SELECTION and related docs based on findings
- [ ] **Add citations**: Reference papers in implementation comments
- [ ] **Identify gaps**: Note any questions papers don't answer (may require experiments)
- [ ] **Plan validation**: Design experiments to test theoretical predictions

---

## Paper Summary Template

For each paper, document:

```markdown
### Paper: [Title]

**Core Contribution**:
- [What problem does it solve?]

**Relevance to Q-H-E-P**:
- [Direct connections to our method]

**Key Findings**:
- [Results that matter for our design]

**Actionable Insights**:
- [What we should change/add/validate]

**Open Questions**:
- [What the paper doesn't answer]
```

---

## References (To Be Completed)

1. **Lexicographic Multi-Objective RL**  
   Authors: [TBD]  
   Venue: IJCAI 2023  
   Link: [TBD]

2. **Thresholded Lexicographic RL**  
   Authors: [TBD]  
   Year: 2024  
   Link: [TBD]

3. **Conjunctive Screening Model**  
   Authors: [TBD]  
   Venue: Marketing Science 2011  
   Link: [TBD]

4. **Constrained GRPO**  
   Authors: [TBD]  
   Date: Feb 2026  
   Link: [TBD]

5. **MO-GRPO**  
   Authors: [TBD]  
   Date: Sep 2025  
   Link: [TBD]

6. **Understanding Reward Hacking in T2I RL**  
   Authors: [TBD]  
   Date: Jan 2026  
   Link: [TBD]

7. **GARDO: Reinforcing Diffusion Models without Reward Hacking**  
   Authors: [TBD]  
   Link: [TBD]

8. **GDPO: Group Reward-Decoupled Normalization Policy Optimization for Multi-reward RL Optimization**  
   Authors: [TBD]  
   Link: [TBD]

---

## Notes

**Why this matters**:

We are designing a method that combines:
- Lexicographic optimization (H→E→P)
- Thresholded satisficing (ε_E tolerance)
- Conjunctive screening (Q layer)
- Multi-objective RL (E vs P)
- Hard constraints (H layer)

This is a complex combination. These papers may reveal:
- That we're on the right track (validation)
- That we're reinventing existing solutions (can simplify)
- That we're missing critical components (need to add)
- That our approach has fundamental flaws (need to revise)

**Better to discover issues now** (from papers) **than later** (from failed experiments).

---

**Document Owner**: Development Team  
**Last Updated**: 2026-09-15  
**Status**: Papers identified, reading pending  
**Next Step**: Obtain and read Phase 1 papers (1, 2, 4)
