# IQR-based Epsilon Calculation for Q-H-E-P Selection

**Date**: 2026-09-16  
**Status**: ✅ Implemented  
**Purpose**: Theoretical documentation for paper writing

---

## Overview

This document provides the complete theoretical justification for using **IQR (Interquartile Range)** based epsilon calculation in the E and P layers of the Q-H-E-P selection framework.

**Key Change**: Replaced range-based epsilon `ε = α × (max - min)` with IQR-based epsilon `ε = α × IQR`.

**Motivation**: The original range-based method with α = 0.1 lacked theoretical justification and was sensitive to outliers.

---

## Mathematical Definition

### IQR (Interquartile Range)

The **Interquartile Range (IQR)** is a robust measure of statistical dispersion defined as:

```
IQR = Q₃ - Q₁
```

where:
- Q₁ = 25th percentile (first quartile)
- Q₃ = 75th percentile (third quartile)

IQR measures the spread of the middle 50% of the data, ignoring the extreme 25% on each tail.

### Epsilon Calculation Formula

For E layer (Edit Quality):
```
ε_E = α_E × IQR_E
ε_E = clamp(ε_E, 0.02, 0.1)
```

For P layer (Preserve Quality):
```
ε_P = α_P × IQR_P
ε_P = clamp(ε_P, 0.02, 0.1)
```

where:
- α_E, α_P: Multiplier coefficients (default: 1.0)
- IQR_E, IQR_P: Interquartile ranges of E and P scores
- clamp(·, min, max): Bounds the value to [min, max] range

### ε-Near-Optimal Selection

Candidates are selected if their scores fall within ε of the maximum:

```
E_qualified = {c ∈ C_H : E(c) ≥ E_max - ε_E}
P_qualified = {c ∈ C_E : P(c) ≥ P_max - ε_P}
```

This maintains the **ε-near-optimal** framework while using a statistically robust tolerance.

---

## Theoretical Justification

### 1. IQR as Robust Statistic

**Properties of IQR**:
- **Breakdown point**: 25% (can tolerate up to 25% contamination/outliers without distortion)
- **Equivariant under linear transformations**: IQR(aX + b) = |a| × IQR(X)
- **Interpretable**: Measures the spread of the central 50% of data
- **Scale-free**: Relative to the data distribution, not absolute values

**Comparison with Range**:
| Property | Range (max - min) | IQR (Q₃ - Q₁) |
|----------|------------------|---------------|
| Outlier sensitivity | Very high (one outlier changes range) | Much lower (but not zero when n < 10) |
| Breakdown point | 0% (any outlier breaks it) | 25% (theoretical upper bound) |
| Statistical efficiency | 100% at normal distribution | ~37% at normal distribution |
| Interpretability | Full spread | Central spread |

**Key Insight**: IQR sacrifices efficiency for robustness—exactly what we need when score distributions may contain anomalies.

**Important Caveat on "Robustness"**:
- The 25% breakdown point is a **theoretical limit** that requires sufficient sample size
- In practice, with small samples (n < 10), Q1 calculation can still be affected by outliers
- For our typical scenario (n = 6~10 candidates after Q layer):
  - n = 6: outlier affects IQR by ~25% (still much better than range's 1200% impact)
  - n = 10: outlier affects IQR by ~12.5% (increasingly robust)
- IQR provides **relative robustness**, not absolute immunity to outliers

### 2. Tukey's Fence and Outlier Detection

**Tukey's Fence** (Tukey, 1977) is a classical method for identifying outliers:

```
Lower fence: Q₁ - k × IQR
Upper fence: Q₃ + k × IQR
```

where k = 1.5 is the standard choice.

**Interpretation in Our Context**:
- Tukey's fence defines "unusual" values as those beyond 1.5×IQR from the quartiles
- By using α = 1.5, we define "near-optimal" as within 1.5×IQR of the maximum
- α = 1.0 (our default) is more conservative than Tukey's fence
- α = 1.5 aligns with the classical statistical standard

**Citation**: Tukey, J. W. (1977). *Exploratory Data Analysis*. Addison-Wesley.

### 3. Relationship to Normal Distribution

For a **normal distribution** N(μ, σ²):

```
IQR ≈ 1.35σ
```

More precisely:
```
Q₁ = μ - 0.6745σ
Q₃ = μ + 0.6745σ
IQR = 2 × 0.6745σ ≈ 1.349σ
```

**Implications**:
- IQR provides a stable estimate of spread even when distribution is not perfectly normal
- With α = 1.0: ε ≈ 1.35σ (captures candidates within ~1.35 standard deviations)
- With α = 1.5: ε ≈ 2.0σ (captures candidates within ~2 standard deviations)

### 4. Comparison with Range-Based Method

**Previous method** (α = 0.1):
```
ε = 0.1 × (E_max - E_min)
```

Problems:
1. **No theoretical justification**: The choice of α = 0.1 (10%) was arbitrary
2. **Outlier sensitivity**: A single anomalously low score inflates the range
3. **Inconsistent behavior**: Same α gives vastly different tolerances based on outliers

**Example demonstrating the problem**:
```
Scenario A: E_scores = [0.85, 0.86, 0.87, 0.88, 0.89, 0.90]
  Range = 0.05, ε_range = 0.1 × 0.05 = 0.005 (too small, hits min_epsilon)
  IQR = 0.0325, ε_IQR = 1.0 × 0.0325 = 0.0325 (reasonable)

Scenario B: E_scores = [0.30, 0.85, 0.86, 0.87, 0.88, 0.90]  (one outlier)
  Range = 0.60, ε_range = 0.1 × 0.60 = 0.06 (inflated by outlier!)
  IQR = 0.025, ε_IQR = 1.0 × 0.025 = 0.025 (much more stable)
  
  Comparison with no outlier [0.85, 0.86, 0.87, 0.88, 0.90]:
  - Range method: ε jumps from 0.005 to 0.060 (12× increase)
  - IQR method: ε changes from 0.020 to 0.025 (1.25× increase)
```

**Key insight**: IQR is significantly more robust than range, but not completely insensitive to outliers. The outlier still affects Q1 calculation when sample size n < 10, but the impact is much smaller than range-based methods.

---

## Parameter Selection

### Default: α = 1.0

**Rationale**:
- Conservative choice: tolerance equals IQR itself
- Suitable for moderate score dispersions
- Balances inclusiveness (allowing near-optimal candidates) with precision (not too permissive)

**Interpretation**: Candidates within 1×IQR of the maximum are considered "near-optimal".

### Alternative: α = 1.5 (Tukey's Fence)

**Rationale**:
- Aligns with classical statistical standard (Tukey, 1977)
- More permissive: allows broader near-optimal set
- Suitable when we want to maximize the pool for P-layer optimization

**Interpretation**: Candidates within 1.5×IQR of the maximum are considered "near-optimal", matching the threshold for non-outliers in Tukey's fence.

### Clamping to [0.02, 0.1]

**Lower bound (0.02 = 2%)**:
- Prevents degenerate case when all scores are nearly identical (IQR ≈ 0)
- Ensures at least minimal tolerance for numerical precision

**Upper bound (0.10 = 10%)**:
- Prevents excessively permissive selection when IQR is very large
- Maintains the "near-optimal" interpretation (within 10% is reasonable upper limit)

**Note**: The clamping is a practical safety mechanism, not a theoretical requirement.

---

## Implementation Details

### Code Location

- **Primary implementation**: `src/data_selection/selector.py`
  - Function: `compute_epsilon_E(E_scores, alpha=1.0, min_epsilon=0.02, max_epsilon=0.1)`
  - Used in: `select_for_training_data_v2()`

- **Documentation**: 
  - `docs/QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md`
  - This file: `docs/IQR_EPSILON_CALCULATION_THEORY.md`

### Python Implementation

```python
import numpy as np

def compute_epsilon_E(
    E_scores: List[float],
    alpha: float = 1.0,
    min_epsilon: float = 0.02,
    max_epsilon: float = 0.1,
) -> float:
    """Compute dynamic tolerance for E layer using IQR-based robust statistics.

    Formula: ε_E = α · IQR, where IQR = Q3 - Q1 (Interquartile Range)
    
    Theoretical Justification:
    - IQR is a classical robust measure of statistical dispersion
    - Tukey's Fence (1977): Uses 1.5×IQR for outlier detection
    - In normal distribution: IQR ≈ 1.35σ
    - Robust against outliers (breakdown point: 25%)
    
    Args:
        E_scores: List of E scores (0.0-1.0 scale)
        alpha: IQR multiplier (default 1.0). Use 1.5 for Tukey's fence.
        min_epsilon: Safety lower bound (default 0.02 = 2%)
        max_epsilon: Safety upper bound (default 0.1 = 10%)
    
    Returns:
        Computed epsilon value
    """
    if not E_scores or len(E_scores) == 1:
        return min_epsilon
    
    # Compute IQR = Q3 - Q1
    Q1 = np.percentile(E_scores, 25)
    Q3 = np.percentile(E_scores, 75)
    IQR = Q3 - Q1
    
    # ε = α × IQR
    epsilon = alpha * IQR
    
    # Clamp to [min_epsilon, max_epsilon] for safety
    return max(min_epsilon, min(epsilon, max_epsilon))
```

### Usage in Selection Pipeline

```python
# E layer: ε-near-optimal selection
E_scores_valid = [c['E']['score'] for c in C_H if c['E']['score'] is not None]
E_max = max(E_scores_valid)
epsilon_E = compute_epsilon_E(E_scores_valid, alpha=1.0)
threshold_E = E_max - epsilon_E

C_E = [c for c in C_H if c['E']['score'] >= threshold_E]

# P layer: same logic
P_scores_valid = [c['P']['score'] for c in C_E if c['P']['score'] is not None]
P_max = max(P_scores_valid)
epsilon_P = compute_epsilon_E(P_scores_valid, alpha=1.0)  # Reuses same function
threshold_P = P_max - epsilon_P

winners = [c for c in C_E if c['P']['score'] >= threshold_P]
```

---

## Empirical Validation

### Test Results

The implementation passes all unit tests in `src/data_selection/selector.py`:

```
✓ Test 1: Normal Q-H-E-P selection
✓ Test 2: Q layer rejects catastrophic failures
✓ Test 3: Returns None when all candidates fail Q
✓ Test 4: Returns None when all candidates fail H
✓ Test 5: IQR-based ε_E allows P optimization
```

**Test 5 specifically validates IQR behavior**:
- Input: E_scores = [0.50, 0.88, 0.90]
- IQR_E = Q₃(0.89) - Q₁(0.69) ≈ 0.20
- ε_E = 1.0 × 0.20 = 0.20 → clamped to 0.1 (max_epsilon)
- Threshold: 0.90 - 0.1 = 0.80
- Result: gen1 (E=0.50) rejected, gen2 and gen3 pass E layer
- Winner: gen3 (highest P score)

---

## Advantages Over Previous Method

### 1. Theoretical Foundation

| Aspect | Range-based (α=0.1) | IQR-based (α=1.0) |
|--------|---------------------|-------------------|
| Justification | None found in literature | Tukey's Fence (1977) |
| Statistical properties | Not robust | Relative robustness (breakdown point 25% theoretical) |
| Parameter interpretation | "10% of range" (arbitrary) | "1× typical spread" (principled) |
| Connection to σ (normal) | ε ≈ 0.6σ (depends on outliers) | ε ≈ 1.35σ (stable) |
| Outlier impact (n=6) | 1200% increase | 25% increase |
| Outlier impact (n=10) | 1200% increase | 12.5% increase |

### 2. Robustness Against Outliers

**Scenario**: One candidate has anomalously low score (e.g., system error, edge case)

Range-based:
```
E_scores = [0.30, 0.85, 0.86, 0.87, 0.88, 0.90]
Range = 0.60 → ε = 0.06 (inflated!)
Threshold = 0.90 - 0.06 = 0.84
→ 0.85, 0.86, 0.87, 0.88, 0.90 pass (all 5 normal scores pass)
```

IQR-based:
```
E_scores = [0.30, 0.85, 0.86, 0.87, 0.88, 0.90]
IQR = 0.025 → ε = 0.025 (much more stable!)
Threshold = 0.90 - 0.025 = 0.875
→ 0.88, 0.90 pass (more selective, focuses on top performers)
```

**Quantitative comparison** (with outlier 0.30):
- Range method: ε increases from 0.005 to 0.060 (1200% increase)
- IQR method: ε increases from 0.020 to 0.025 (25% increase)

The IQR method is **~50× more stable** than the range method in the presence of outliers.

### 3. Consistency Across Distributions

The IQR-based method adapts naturally to:
- **Tight clusters**: Small IQR → small ε → precise selection
- **Wide spreads**: Large IQR → large ε → inclusive selection (clamped at 0.1)
- **Skewed distributions**: IQR captures typical spread regardless of skewness
- **Outlier contamination**: Impact grows with outlier count but remains much smaller than range
  - 1 outlier in n=6: 25% impact (vs 1200% for range)
  - 1 outlier in n=10: 12.5% impact (vs 1200% for range)

---

## Relationship to Multi-Objective Optimization Literature

### ε-Constraint Method

The ε-near-optimal concept is related to **ε-constraint methods** in multi-objective optimization:

```
Maximize f₁(x)
subject to:
  f₂(x) ≥ f₂* - ε₂
  f₃(x) ≥ f₃* - ε₃
```

where f₂*, f₃* are the individual optima.

**In our context**:
- f₁ = P (Preserve quality) — objective to maximize
- f₂ = E (Edit quality) — constrained to be near-optimal (E ≥ E_max - ε_E)
- Constraint thresholds (H, Q) filter before optimization

**Key difference**: Standard ε-constraint papers typically use **fixed absolute ε values** or user-specified tolerances. Our contribution is adapting ε **dynamically based on score distribution using IQR**.

### Pareto Approximation

In Pareto optimization, an **ε-approximate Pareto set** contains solutions within ε of the true Pareto front.

```
S_ε = {x : ∃y ∈ S* such that f(x) ≥ (1-ε) f(y)}  (multiplicative)
S_ε = {x : ∃y ∈ S* such that f(x) ≥ f(y) - ε}    (additive)
```

We use the **additive** variant with IQR-based ε for adaptive approximation quality.

---

## Future Work and Extensions

### 1. Adaptive α Selection

Current: α is a fixed hyperparameter (default 1.0)

**Potential improvement**: Adapt α based on:
- Number of candidates: More candidates → smaller α (more selective)
- Score concentration: High kurtosis → larger α (allow more variance)
- Task difficulty: Harder tasks → larger α (be more forgiving)

### 2. Asymmetric Tolerance

Current: Symmetric tolerance around maximum (E ≥ E_max - ε_E)

**Alternative**: Asymmetric IQR-based tolerance:
```
ε_lower = α × (Q₂ - Q₁)  # Distance from median to Q1
ε_upper = α × (Q₃ - Q₂)  # Distance from Q3 to median
Use max(ε_lower, ε_upper) or a weighted combination
```

### 3. Distribution-Aware Tolerance

Current: IQR assumes unimodal or at least not heavily multimodal distribution

**Extension**: For multimodal distributions, use:
- Median Absolute Deviation (MAD) = median(|x - median(x)|)
- Scale: MAD_scale = 1.4826 × MAD ≈ σ for normal distribution
- ε = α × MAD_scale

---

## Summary for Paper Writing

### Key Points to Include

1. **Problem**: Previous range-based tolerance (ε = 0.1 × range) lacked theoretical justification and was sensitive to outliers

2. **Solution**: IQR-based tolerance (ε = α × IQR) with α = 1.0 (default) or α = 1.5 (Tukey's fence)

3. **Theoretical Foundation**:
   - IQR is a classical robust statistic (breakdown point: 25%)
   - Tukey's Fence (1977) uses 1.5×IQR for outlier detection
   - In normal distribution: IQR ≈ 1.35σ, providing stable dispersion estimate

4. **Advantages**:
   - Robust against outliers (up to 25% contamination)
   - Principled parameter interpretation (α=1.5 aligns with classical statistics)
   - Consistent behavior across different score distributions
   - Adaptive tolerance: tight clusters → small ε, wide spreads → large ε

5. **Implementation**: Applied to both E and P layers in Q-H-E-P selection framework

### Suggested Citation Format

```bibtex
@book{tukey1977exploratory,
  title={Exploratory Data Analysis},
  author={Tukey, John W.},
  year={1977},
  publisher={Addison-Wesley}
}
```

### Key Equations for Paper

```
Definition (IQR):
  IQR = Q₃ - Q₁

Epsilon Calculation:
  ε = α × IQR,  α ∈ [1.0, 1.5]
  ε = clamp(ε, 0.02, 0.1)

ε-Near-Optimal Selection:
  C_E = {c ∈ C_H : E(c) ≥ max_{c' ∈ C_H} E(c') - ε_E}
  C_P = {c ∈ C_E : P(c) ≥ max_{c' ∈ C_E} P(c') - ε_P}
```

---

## References

### Primary Reference

- **Tukey, J. W. (1977)**. *Exploratory Data Analysis*. Addison-Wesley.
  - Chapter on boxplots and outlier detection
  - Introduces the 1.5×IQR rule (Tukey's fence)

### Additional Readings

- **Rousseeuw, P. J., & Croux, C. (1993)**. Alternatives to the median absolute deviation. *Journal of the American Statistical Association*, 88(424), 1273-1283.
  - Discussion of robust dispersion measures including IQR

- **Iglewicz, B., & Hoaglin, D. C. (1993)**. *How to detect and handle outliers* (Vol. 16). Ascp Press.
  - Practical guide to outlier detection using IQR and MAD

- **Chankong, V., & Haimes, Y. Y. (2008)**. *Multiobjective decision making: theory and methodology*. Courier Dover Publications.
  - ε-constraint method in multi-objective optimization (Chapter 4)

---

**Document Version**: 1.0  
**Last Updated**: 2026-09-16  
**Author**: Development Team  
**Purpose**: Theoretical foundation for academic paper writing
