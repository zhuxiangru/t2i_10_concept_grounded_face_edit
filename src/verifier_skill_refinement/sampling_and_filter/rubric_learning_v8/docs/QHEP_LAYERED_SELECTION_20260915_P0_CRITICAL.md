# Q-H-E-P Layered Selection Method for Training Data
**Date**: 2026-09-15  
**Status**: ✅ Design Finalized  
**Priority**: P0 CRITICAL

---

## Executive Summary

This document defines the **Q-H-E-P layered selection method** for choosing training data from multiple candidate images. The method introduces a **Q (Quality baseline) layer** as a safety net to prevent candidates with catastrophic failures in any dimension from being selected, regardless of their average scores.

**Core Principle**: Lexicographic optimization with dynamic tolerances
**Priority**: `Q (baseline) > H (critical) > E (edit quality) > P (preserve quality)`

---

## Problem Statement

### Observed Issue: Inconsistent H-Marking Leads to Bad Selections

**Case Study: pico_sft_229964_v0**

Two candidates judged on the same instruction:

| Candidate | Background Preservation Score | H-Marking | P Score | Current v8 Verdict |
|-----------|------------------------------|-----------|---------|-------------------|
| gen1 | 3/10 | [H+P] | 0.60 | FAIL ✓ |
| gen3 | 3/10 | [P only] | 0.65 | PASS ✗ |

**Root Cause**: Phase 0 (determine_atomic_checks) generates different hep_usage labels across runs due to LLM non-determinism.

**Consequence**: 
- gen3's catastrophic background failure (3/10) is averaged into P score
- P=0.65 masks the 3/10 failure
- gen3 could be incorrectly selected if it has highest E score in tolerance range

---

## The Q-H-E-P Framework

### Four-Layer Decision Hierarchy

```
Layer 0: Quality Baseline (Q)
  ├─ ALL atomic checks must score ≥ Q_threshold (default: 6.0)
  ├─ Purpose: Prevent catastrophic failures in ANY dimension
  └─ If empty: No candidates are usable → skip this training sample
       ↓ PASS Q
       
Layer 1: Hard Gate (H)
  ├─ Checks marked [H] must score ≥ H_threshold (default: 7.0)
  ├─ Purpose: Ensure critical requirements are met
  └─ If empty: No candidates are usable → skip this training sample
       ↓ PASS H
       
Layer 2: Edit Quality (E)
  ├─ Select near-optimal set: E_score ≥ E_max - ε_E
  ├─ ε_E is dynamic: ε_E = α · (E_max - E_min), clamped to [0.02, 0.1]
  └─ Purpose: Allow slight E variations to maximize P
       ↓ PASS E
       
Layer 3: Preserve Quality (P)
  └─ Select candidate with maximum P_score
```

### Rationale for Q Layer

**Why not rely on H-marking alone?**

1. **H-marking is unstable**: Phase 0 LLM calls produce different hep_usage across runs
2. **Non-H checks can still be critical**: A 3/10 background preservation failure is catastrophic, regardless of H-marking
3. **Safety net principle**: Q layer provides a uniform minimum standard independent of labeling inconsistencies

**Theoretical Foundation**:
- **Conjunctive screening rule** (MCDA): All criteria must meet minimum threshold before compensatory aggregation
- **Minimum acceptable quality** (Quality Control): No dimension should fall below "unacceptable" level
- **Non-compensatory decision making**: High scores in some dimensions cannot compensate for catastrophic failures in others

---

## Algorithm Specification

### Main Selection Function

```python
def select_for_training_data_v2(candidates, prompt, 
                                 Q_threshold=6.0,
                                 H_threshold=7.0,
                                 alpha_E=0.1,
                                 return_all_tied=False):
    """
    Four-layer Lexicographic selection with dynamic tolerance
    
    Priority: Q > H > E > P
    
    Args:
        candidates: List of judged candidate records
        prompt: Original instruction (for logging)
        Q_threshold: Baseline quality threshold for ALL checks (default: 6.0)
        H_threshold: Hard gate threshold for [H] checks (default: 7.0)
        alpha_E: E tolerance coefficient (default: 0.1 = 10% of range)
        return_all_tied: If True, return all P-near-optimal candidates
    
    Returns:
        winner: Single candidate record (or None if no usable candidates)
        winners: List of tied candidates (if return_all_tied=True)
    """
    if not candidates:
        return None
    
    # Layer 0: Quality Baseline (Q)
    C_Q = []
    for c in candidates:
        all_checks_pass = all(
            check['quality_score'] >= Q_threshold 
            for check in c['atomic_check_results']
        )
        if all_checks_pass:
            C_Q.append(c)
    
    if not C_Q:
        # Q layer fails → No usable candidates
        return None
    
    # Layer 1: Hard Gate (H)
    C_H = [c for c in C_Q if c['aggregated']['H']['qualified']]
    
    if not C_H:
        # H layer fails → No usable candidates
        return None
    
    # Layer 2: Edit Quality (E) - Near-optimal set
    E_scores = [c['aggregated']['E']['score'] for c in C_H]
    E_max = max(E_scores)
    E_range = max(E_scores) - min(E_scores)
    
    # Dynamic tolerance: ε_E = α · range, clamped to [2%, 10%]
    epsilon_E = alpha_E * E_range
    epsilon_E = max(0.02, min(epsilon_E, 0.1))
    
    C_E = [c for c in C_H if c['aggregated']['E']['score'] >= E_max - epsilon_E]
    
    # Layer 3: Preserve Quality (P) - Maximize
    P_scores = [c['aggregated']['P']['score'] for c in C_E]
    P_max = max(P_scores)
    
    if return_all_tied:
        # Return all P-near-optimal candidates (for random sampling)
        epsilon_P = 0.02  # Fixed 2% tolerance for P
        winners = [c for c in C_E 
                   if c['aggregated']['P']['score'] >= P_max - epsilon_P]
        return winners
    else:
        # Return single P-maximal candidate
        winner = max(C_E, key=lambda c: c['aggregated']['P']['score'])
        return winner
```

### Dynamic ε_E Computation

**Rationale**: 
- Wide E score distribution → Larger tolerance → More candidates enter P layer
- Narrow E score distribution → Smaller tolerance → Precise selection

**Formula**:
```
ε_E = α · (E_max - E_min)
ε_E = clamp(ε_E, 0.02, 0.1)
```

**Default**: `α = 0.1` (10% of score range)

**Examples**:
- If E scores range [0.70, 0.90], ε_E = 0.1 · 0.2 = 0.02 (hits lower bound)
- If E scores range [0.50, 0.90], ε_E = 0.1 · 0.4 = 0.04
- If E scores range [0.30, 0.90], ε_E = 0.1 · 0.6 = 0.06

---

## Comparison with Current v8

| Aspect | Current v8 | Q-H-E-P Method |
|--------|-----------|----------------|
| **Layers** | H → E → P | Q → H → E → P |
| **Q layer** | ❌ None | ✅ All checks ≥ 6.0 |
| **H dependency** | ✅ Critical | ✅ Critical |
| **Tolerance** | Fixed ε | Dynamic ε_E |
| **Failure handling** | gen3 can pass with 3/10 non-H check | gen3 rejected at Q layer |
| **Safety** | Relies on consistent H-marking | Independent safety net |

### Example: pico_sft_229964_v0

**10 candidates judged**:

| Candidate | Min Check Score | Q Layer | H Layer | E Score | P Score | Current v8 | Q-H-E-P |
|-----------|----------------|---------|---------|---------|---------|------------|---------|
| gen1 | 3/10 | ❌ FAIL | - | - | 0.60 | FAIL | FAIL (Q) |
| gen2 | 3/10 | ❌ FAIL | - | - | 0.57 | FAIL | FAIL (Q) |
| gen3 | 3/10 | ❌ FAIL | - | - | 0.65 | PASS ✗ | FAIL (Q) ✓ |
| gen4 | 7/10 | ✅ PASS | ✅ PASS | 0.77 | 0.88 | PASS | PASS (winner) |
| gen5 | 6/10 | ❌ FAIL | - | - | 0.67 | FAIL | FAIL (Q) |
| gen6 | 7/10 | ✅ PASS | ✅ PASS | 0.75 | 0.80 | PASS | PASS |
| gen7 | 7/10 | ✅ PASS | ✅ PASS | 0.76 | 0.82 | PASS | PASS |
| gen8 | 7/10 | ✅ PASS | ✅ PASS | 0.78 | 0.84 | PASS | PASS |
| gen9 | 7/10 | ✅ PASS | ✅ PASS | 0.86 | 0.85 | PASS | PASS |
| gen10 | 7/10 | ✅ PASS | ✅ PASS | 0.79 | 0.87 | PASS | PASS |

**Selection process (Q-H-E-P)**:
```
10 candidates
  ↓ Q layer (≥6 all checks)
7 candidates (gen1, gen2, gen3, gen5 rejected)
  ↓ H layer (H qualified)
7 candidates (all pass)
  ↓ E layer (E ≥ E_max - ε_E)
  E_max = 0.86 (gen9)
  ε_E ≈ 0.1 · (0.86-0.75) = 0.011 → clamped to 0.02
  Threshold: 0.86 - 0.02 = 0.84
  → gen8 (0.78), gen9 (0.86) pass
  ↓ P layer (max P)
Winner: gen9 (P=0.85) OR gen10 (P=0.87) depending on exact ε
```

**Key Improvement**: gen3 (background 3/10) is rejected at Q layer, regardless of H-marking inconsistency.

---

## Threshold Selection

### Q_threshold = 6.0 (Baseline Quality)

**Rationale**:
- 6/10 = 60% = "Barely acceptable"
- Below 6/10 = "Failure" or "Serious defect"
- Aligns with common grading scales (60% = passing grade)

**Empirical Validation Needed**:
- Test Q ∈ {5.0, 6.0, 7.0} on validation set
- Measure: Selection rate, human preference alignment

### H_threshold = 7.0 (Critical Requirements)

**Rationale**:
- 7/10 = 70% = "Good"
- Critical dimensions must be "good", not just "acceptable"
- Inherited from current v8 design

### α_E = 0.1 (E Tolerance Coefficient)

**Rationale**:
- 10% of E score range
- Balances precision (small α) vs robustness (large α)
- Clamping [0.02, 0.1] prevents extreme behaviors

**Tuning Suggestion**:
- If selections are too conservative: increase α to 0.15
- If selections are too lenient: decrease α to 0.05

---

## Relationship to Existing Methods

### Lexicographic Optimization

The Q-H-E-P method is a **lexicographic optimization** with conjunctive screening:

1. **Conjunctive screening** (Q, H): Eliminate candidates failing thresholds
2. **Lexicographic ordering** (E > P): Optimize E first, then P

**Mathematical Formulation**:
```
maximize (E, P)
subject to:
  ∀ check: quality_score ≥ Q_threshold     (Q layer)
  ∀ check ∈ H: quality_score ≥ H_threshold (H layer)
  E ≥ E_max - ε_E                           (E layer)
```

This is equivalent to:
```
argmax_{c ∈ C_E} P(c)
where C_E = {c ∈ C_H : E(c) ≥ E_max - ε_E}
      C_H = {c ∈ C_Q : H_qualified(c)}
      C_Q = {c ∈ C : all_checks(c) ≥ Q_threshold}
```

### Comparison to Multi-Criteria Decision Analysis (MCDA)

| Method | Q-H-E-P Equivalent |
|--------|-------------------|
| **Conjunctive rule** | Q layer + H layer |
| **Lexicographic ordering** | E > P priority |
| **Satisficing** | ε_E tolerance (near-optimal set) |
| **Outranking (ELECTRE)** | Not used (we use absolute thresholds) |
| **Weighted sum** | Not used (non-compensatory) |

**Key Insight**: Q-H-E-P is a **non-compensatory** method. High E scores cannot compensate for catastrophic failures in any dimension.

---

## Implementation Plan

### Phase 1: Add Q Layer to Aggregation

**File**: `src/orchestrator/hep_aggregator.py`

**Changes**:
1. Add `compute_Q_layer()` function
2. Include Q result in `aggregated` dict
3. Update `format_hep_summary()` to show Q

**New aggregated structure**:
```python
aggregated = {
    "verdict": "pass" | "fail",
    "Q": {
        "qualified": bool,
        "failed_checks": [...],  # checks < Q_threshold
        "threshold": 6.0,
    },
    "H": {...},
    "E": {...},
    "P": {...},
    "_aggregation_mode": "v8_atomic_checks_with_Q",
}
```

### Phase 2: Implement Selection Logic

**File**: `src/data_selection/selector.py` (new)

**Functions**:
- `select_for_training_data_v2()`
- `compute_epsilon_E()`
- Helper functions for logging selection process

### Phase 3: Update judge_one Output

**File**: `src/orchestrator/judge_one.py`

**Changes**:
- Call updated `aggregate_hep()` with Q layer
- Return Q layer in result dict

### Phase 4: Validation

**File**: `tests/validate_selection_with_Q.py` (new)

**Tests**:
1. Verify gen3 is rejected at Q layer
2. Verify selection on all 29 cases
3. Compare selected winners vs current v8

---

## Open Questions

### 1. Should Q_threshold be dimension-specific?

**Current**: All checks use same Q_threshold = 6.0

**Alternative**: Different thresholds for different check types
```python
Q_thresholds = {
    "modify": 6.0,  # Edit checks
    "keep": 7.0,    # Preserve checks (stricter?)
    "flexible": 5.0,
}
```

**Decision**: Start with uniform threshold, revisit after empirical validation

### 2. Should P layer also use dynamic ε_P?

**Current**: P layer selects single max (no tolerance)

**Alternative**: Return all candidates within ε_P of P_max
```python
ε_P = 0.02  # Fixed 2%
winners = [c for c in C_E if c.P_score >= P_max - ε_P]
# Randomly sample from winners for data augmentation
```

**Decision**: Implement `return_all_tied` option for this use case

### 3. How to handle edge cases?

**Case A**: All candidates fail Q layer
- **Current design**: Return None (skip training sample)
- **Alternative**: Return best-effort candidate with logging

**Case B**: All candidates fail H layer
- **Current design**: Return None (skip training sample)
- **Alternative**: Use separate "low-quality pool" for negative examples

**Decision**: Strict rejection (return None) for data selection. Alternative flows can be implemented separately for analysis.

---

## References

### Internal Documents
- `RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md` - Original H/E/P framework
- `THEORETICAL_FOUNDATION_HEP_GRPO_20260915_P0_CRITICAL.md` - GRPO integration
- `TWO_SCENARIO_USAGE_HEP_20260915_P0_CRITICAL.md` - Online vs offline usage
- `PRIORITY_ANALYSIS_E_VS_P_20260915_P0_CRITICAL.md` - E vs P priority analysis

### Theoretical Foundations
- **Multi-Criteria Decision Analysis (MCDA)**: Conjunctive screening rules
- **Quality Control**: Minimum acceptable quality thresholds
- **Lexicographic Optimization**: Sequential priority-based optimization
- **Non-compensatory Decision Making**: Low scores cannot be compensated by high scores

---

## Changelog

| Date | Change | Author |
|------|--------|--------|
| 2026-09-15 | Initial design document | Development Team |

---

**Status**: Ready for implementation  
**Next Step**: Implement Q layer in `hep_aggregator.py`  
**Blocker**: None
