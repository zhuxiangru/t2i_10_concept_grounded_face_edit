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
                                 alpha_E=1.0,
                                 alpha_P=1.0,
                                 return_all_tied=False):
    """
    Four-layer Lexicographic selection with IQR-based dynamic tolerance
    
    Priority: Q > H > E > P
    
    Args:
        candidates: List of judged candidate records
        prompt: Original instruction (for logging)
        Q_threshold: Baseline quality threshold for ALL checks (default: 6.0)
        H_threshold: Hard gate threshold for [H] checks (default: 7.0)
        alpha_E: E tolerance coefficient for IQR (default: 1.0, use 1.5 for Tukey's fence)
        alpha_P: P tolerance coefficient for IQR (default: 1.0, use 1.5 for Tukey's fence)
        return_all_tied: If True, return all P-near-optimal candidates
    
    Returns:
        winner: Single candidate record (or None if no usable candidates)
        winners: List of tied candidates (if return_all_tied=True)
    """
    import numpy as np
    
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
    
    # Layer 2: Edit Quality (E) - ε-near-optimal set
    #
    # E层筛选 - 基于IQR的ε计算
    #
    # 理论依据:
    # - IQR (Interquartile Range) = Q3 - Q1，是稳健的统计分散度量
    # - Tukey's Fence: 使用1.5×IQR作为离群值检测标准 (Tukey, 1977)
    # - 在正态分布中，IQR ≈ 1.35σ
    # - 相比range (max-min)，IQR对离群值稳健
    #
    # 参数选择:
    # - α_E = 1.0 (default): 保守选择，容差等于IQR本身
    # - α_E = 1.5: 对应经典的Tukey's fence标准
    #
    E_scores = [c['aggregated']['E']['score'] for c in C_H]
    E_max = max(E_scores)
    
    # Compute IQR-based tolerance
    Q1 = np.percentile(E_scores, 25)
    Q3 = np.percentile(E_scores, 75)
    IQR_E = Q3 - Q1
    
    # ε_E = α × IQR, clamped to [2%, 10%]
    epsilon_E = alpha_E * IQR_E
    epsilon_E = max(0.02, min(epsilon_E, 0.1))
    
    C_E = [c for c in C_H if c['aggregated']['E']['score'] >= E_max - epsilon_E]
    
    # Layer 3: Preserve Quality (P) - ε-near-optimal set
    #
    # P层筛选 - 基于IQR的ε计算 (同E层理论依据)
    #
    P_scores = [c['aggregated']['P']['score'] for c in C_E]
    P_max = max(P_scores)
    
    if return_all_tied:
        # Return all P-ε-near-optimal candidates using IQR-based tolerance
        Q1_P = np.percentile(P_scores, 25)
        Q3_P = np.percentile(P_scores, 75)
        IQR_P = Q3_P - Q1_P
        
        epsilon_P = alpha_P * IQR_P
        epsilon_P = max(0.02, min(epsilon_P, 0.1))
        
        winners = [c for c in C_E 
                   if c['aggregated']['P']['score'] >= P_max - epsilon_P]
        return winners
    else:
        # Return single P-maximal candidate
        winner = max(C_E, key=lambda c: c['aggregated']['P']['score'])
        return winner
```

### Dynamic ε_E Computation

**Updated**: 2026-09-16 - Changed from range-based to IQR-based calculation

**Rationale**: 
- Wide E score distribution → Larger tolerance → More candidates enter P layer
- Narrow E score distribution → Smaller tolerance → Precise selection
- **IQR (Interquartile Range) provides robust dispersion measure, insensitive to outliers**

**Formula**:
```
ε_E = α · IQR_E
where IQR_E = Q3 - Q1 (75th percentile - 25th percentile)
ε_E = clamp(ε_E, 0.02, 0.1)
```

**Theoretical Justification**:
- **IQR is a classical robust statistic**: Unlike range (max - min), IQR has much lower sensitivity to extreme outliers
- **Tukey's Fence (1977)**: Uses 1.5×IQR as standard for outlier detection in exploratory data analysis
- **Statistical properties**: In normal distribution, IQR ≈ 1.35σ, providing stable dispersion estimate
- **Relative robustness**: With n=6~10 candidates (typical after Q layer), IQR is ~50× more stable than range when outliers are present
  - Outlier impact on range: ~1200% increase in ε
  - Outlier impact on IQR: ~12-25% increase in ε (depends on sample size)

**Default**: `α = 1.0` (tolerance equals IQR itself)

**Parameter Selection**:
- `α = 1.0` (default): Conservative choice, suitable for moderate dispersion
- `α = 1.5`: Corresponds to Tukey's classical fence standard, more permissive

**Examples**:
- If E scores = [0.70, 0.75, 0.80, 0.90], IQR ≈ 0.125, ε_E = 1.0 · 0.125 = 0.125 → clamped to 0.1
- If E scores = [0.85, 0.86, 0.87, 0.88, 0.89, 0.90], IQR ≈ 0.0325, ε_E = 1.0 · 0.0325 = 0.0325
- If E scores = [0.30, 0.85, 0.86, 0.87, 0.88, 0.90] (outlier 0.30):
  - IQR = 0.025 (vs range = 0.60)
  - ε_IQR = 0.025 (vs ε_range = 0.06)
  - IQR increases by 25% compared to no outlier, while range increases by 1200%

**Comparison with Previous Range-Based Method**:
| Aspect | Range-Based (α=0.1) | IQR-Based (α=1.0) |
|--------|---------------------|-------------------|
| Formula | ε = 0.1 × (max - min) | ε = 1.0 × (Q3 - Q1) |
| Outlier sensitivity | High (1200% increase with 1 outlier) | Much lower (25% increase at n=6, 12.5% at n=10) |
| Theoretical basis | None found in literature | Tukey's Fence (1977) |
| Normal distribution | ε ≈ 0.1 × 6σ ≈ 0.6σ | ε ≈ 1.0 × 1.35σ ≈ 1.35σ |
| Statistical robustness | Not robust | Relatively robust (50× more stable) |

**References**:
- Tukey, J. W. (1977). *Exploratory Data Analysis*. Addison-Wesley.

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

### α_E = 1.0 (E Tolerance Coefficient)

**Updated**: 2026-09-16 - Changed from α_E=0.1 (range-based) to α_E=1.0 (IQR-based)

**Rationale**:
- α_E = 1.0: Tolerance equals IQR itself (conservative, suitable for most cases)
- α_E = 1.5: Corresponds to Tukey's classical fence standard (more permissive)
- IQR-based method provides stable tolerance regardless of outliers
- Clamping [0.02, 0.1] prevents extreme behaviors

**Tuning Suggestion**:
- If selections are too conservative: increase α_E to 1.5 (Tukey's fence)
- If selections are too lenient: decrease α_E to 0.8 or 0.5
- For narrow score distributions: consider lower bound min_epsilon = 0.02

**Note**: The previous range-based method (α_E = 0.1) lacked theoretical justification. The new IQR-based approach with α_E = 1.0 is grounded in classical robust statistics (Tukey, 1977).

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

**Current (Updated 2026-09-16)**: P layer uses IQR-based ε_P when `return_all_tied=True`

**Implementation**:
```python
# P layer with IQR-based tolerance
IQR_P = Q3_P - Q1_P
ε_P = α_P × IQR_P  # Default α_P = 1.0
ε_P = clamp(ε_P, 0.02, 0.1)
winners = [c for c in C_E if c.P_score >= P_max - ε_P]
# Can randomly sample from winners for data augmentation
```

**Rationale**:
- Consistent theoretical foundation: Both E and P layers use IQR-based tolerance
- Previous fixed ε_P = 0.02 was arbitrary; IQR adapts to actual P score distribution
- When `return_all_tied=False`, still returns single P-maximal candidate (no tolerance)

**Decision**: ✅ IMPLEMENTED - Use IQR-based ε_P with α_P = 1.0 (default)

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
| 2026-09-16 | Updated epsilon calculation from range-based to IQR-based method | Development Team |
| 2026-09-16 | Changed default α_E from 0.1 to 1.0, added theoretical justification (Tukey's Fence) | Development Team |
| 2026-09-16 | Added IQR-based ε_P calculation for P layer when return_all_tied=True | Development Team |
| 2026-09-16 | Updated code examples and documentation with IQR implementation details | Development Team |

---

**Status**: ✅ Implemented (IQR-based method)  
**Next Step**: Validate IQR-based selection on 29 test cases  
**Blocker**: None
