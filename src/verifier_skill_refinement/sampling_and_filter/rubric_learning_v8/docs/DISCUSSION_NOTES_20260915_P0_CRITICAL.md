# Discussion Notes: Q Layer Design and Selection Method
**Date**: 2026-09-15  
**Participants**: Development Team  
**Status**: Design decisions finalized

---

## Key Questions Discussed

### 1. Why gen1 is [H+P] but gen3 is [P] for the same check?

**Context**: Both gen1 and gen3 had background preservation checks scoring 3/10, but:
- gen1: `ac_nonface_preservation` marked **[H+P]** → FAIL
- gen3: `ac_nonface_scene_preservation` marked **[P only]** → PASS

**Root Cause**: Phase 0 (determine_atomic_checks) uses LLM to generate checks each time, leading to:
- Different check IDs
- Different hep_usage labels
- Different number of total checks (gen1: 7, gen3: 8)

**Evidence**:
```
gen1's background check:
  ac_nonface_preservation
  H=True, E=False, P=True
  
gen3's background check:
  ac_nonface_scene_preservation
  H=False, E=False, P=True
```

**Implication**: Same instruction + same operation → **Non-deterministic judgment criteria**

---

### 2. Should we fix Phase 0 non-determinism or add Q layer?

**Options considered**:

#### Option A: Cache atomic checks
```python
cache_key = (instruction, op)
if cache_key in cache:
    return cache[cache_key]
```
- ✅ Ensures consistency
- ❌ First generation might be poor quality
- ❌ Requires persistent cache

#### Option B: Fixed templates
```python
FACE_EDIT_CHECKS = [
    {"id": "ac_edit", "hep": {"H": True, "E": True, "P": False}},
    {"id": "ac_background", "hep": {"H": True, "E": False, "P": True}},
    ...
]
```
- ✅ Fully deterministic
- ❌ Loses flexibility for new instruction types
- ❌ Requires manual maintenance

#### Option C: Multi-generation voting
```python
checks = [LLM_generate() for _ in range(3)]
# Vote on each check's hep_usage
```
- ✅ Reduces randomness
- ❌ 3× cost
- ❌ Still has uncertainty

#### **Option D: Q Layer (SELECTED)**
```python
# All checks must be ≥ Q_threshold, regardless of H marking
if all(check.score >= 6.0 for check in checks):
    # Continue to H layer
```
- ✅ Safety net independent of H marking
- ✅ Intuitive: "no catastrophic failures allowed"
- ✅ Doesn't require fixing Phase 0
- ✅ Can coexist with future Phase 0 improvements

**Decision**: Implement Q layer as immediate solution. Phase 0 caching/templates can be added later as optimization.

---

### 3. What's the theoretical justification for layered thresholds?

**Question**: Is the Q-H-E-P method just empirical, or does it have theoretical grounding?

**Answer**: Primarily empirical, with loose connections to existing frameworks:

#### Related Concepts:

**Multi-Criteria Decision Analysis (MCDA)**:
- **Conjunctive rule**: All criteria must meet threshold (like Q+H layers)
- **Lexicographic ordering**: Optimize criteria sequentially by priority (like E>P)
- **Satisficing**: Accept "good enough" rather than true optimum (like ε_E tolerance)

**Quality Control / Six Sigma**:
- **Critical-to-Quality (CTQ)**: Some dimensions are gates (like H)
- **Defect-free principle**: Zero tolerance for certain failures (like Q)
- **Acceptance sampling**: Threshold-based pass/fail (like our layers)

**Image Quality Assessment**:
- Most IQA methods use **compensatory aggregation** (weighted sum)
- Our method is **non-compensatory** (failures cannot be averaged out)
- This is closer to human perception: one catastrophic failure ruins the image

**Pareto Optimization**:
- Q-H layers define **feasible region**
- E-P layers perform **lexicographic Pareto optimization**
- Not classic Pareto (would find E-P tradeoff frontier), but sequential optimization

#### Key Insight:

The **Q layer is a safety net** that doesn't fit neatly into H/E/P's original design. It's an acknowledgment that:
1. Phase 0 is unreliable (H marking varies)
2. Averaged scores (E, P) can mask individual failures
3. Human perception has **absolute failure modes** (e.g., "background completely wrong = unacceptable")

**Theoretical gap**: We couldn't find literature on "base quality layer + critical layer + quality scores" specifically. This may be a novel combination.

---

### 4. Why is Q threshold 6.0, not 5.0 or 7.0?

**Honest answer**: Educated guess based on:
- 10-point scale conventions (6 = "acceptable", <6 = "failing")
- Educational grading (60% = passing)
- Inspection of gen1/gen3 (3/10 is obviously too low, 7/10 seems fine)

**This needs empirical validation**:
```python
# Sweep Q_threshold on validation set
for Q in [4.0, 5.0, 6.0, 7.0]:
    winners = select_with_Q_threshold(candidates, Q)
    agreement = compare_to_human_labels(winners)
    print(f"Q={Q}: {agreement:.1%} human agreement")
```

**Same applies to**:
- H_threshold = 7.0 (inherited from v8, not validated)
- α_E = 0.1 (10% tolerance, arbitrary)
- ε_P = 0.02 (2% tolerance, arbitrary)

**Action item**: Run threshold sweep on larger dataset before production deployment.

---

### 5. Selection method for training data

**Current method** (from discussion):
```python
def select_for_training_data(candidates, prompt):
    # Step 1: H layer
    C_H = [c for c in candidates if c.H_qualified]
    
    # Step 2: E layer (with tolerance)
    E_max = max(c.E_score for c in C_H)
    C_E = [c for c in C_H if c.E_score >= E_max - ε_E]
    
    # Step 3: P layer (maximize)
    winner = max(C_E, key=lambda c: c.P_score)
    return winner
```

**Key question**: What if C_H is empty?

**Original proposal**: Fallback to "best effort" candidate

**Final decision** (user clarification): 
```python
if not C_Q or not C_H:
    return None  # No usable candidates
```

**Rationale**:
- Training data quality matters more than quantity
- Including poor-quality samples hurts model performance
- Better to skip a training sample than force a bad selection

**Implication**: Some instruction groups will yield **zero training samples**. This is acceptable.

---

### 6. Dynamic vs Fixed ε_E

**Question**: Should ε_E be fixed (e.g., 0.05) or dynamic?

**Dynamic formula**:
```python
ε_E = α · (E_max - E_min)
ε_E = clamp(ε_E, 0.02, 0.1)
```

**Rationale for dynamic**:
- **Wide E distribution** (e.g., 0.5 to 0.9): Candidates are very different
  - Larger ε_E allows more candidates into P layer
  - Prioritizes P optimization over E precision
  
- **Narrow E distribution** (e.g., 0.85 to 0.88): Candidates are similar
  - Smaller ε_E (hits 0.02 lower bound)
  - More precise E selection

**Rationale against fixed**:
- Fixed ε_E = 0.05 is arbitrary
- Doesn't adapt to difficulty of the editing task
- Could be too strict (narrow range) or too loose (wide range)

**Decision**: Use dynamic ε_E with α=0.1 as default, allow override for experimentation.

---

### 7. E vs P priority (revisited)

**From previous document** (PRIORITY_ANALYSIS_E_VS_P_20260915_P0_CRITICAL.md):
- Offline selection (training data): E > P
- Online selection (user-facing): Context-dependent

**User confirmation**: E > P for training data is correct.

**Reasoning**:
- Training on high-E samples teaches the model to execute instructions well
- High-P (preservation) is also important, but secondary to instruction execution
- If E and P conflict, choose better instruction execution (hence E layer before P layer)

**Alternative considered**: P > E priority
- Would prioritize "safe" edits that preserve more
- Risk: Model learns to make minimal changes (high P, low E)
- Not desired for training

---

### 8. What about tie-breaking in P layer?

**Scenario**: Multiple candidates in C_E have very close P scores (e.g., 0.87, 0.88, 0.88)

**Options**:

#### A. Select single max P (current)
```python
winner = max(C_E, key=lambda c: c.P_score)
```
- Simple
- Deterministic (but arbitrary if tied)

#### B. Return all near-optimal
```python
ε_P = 0.02
winners = [c for c in C_E if c.P_score >= P_max - ε_P]
# Use all winners for data augmentation
```
- More training data
- Captures diversity at same quality level

**Decision**: Implement `return_all_tied` flag for flexibility.

**Use cases**:
- `return_all_tied=False`: Select single winner (default for training pipeline)
- `return_all_tied=True`: Get all near-optimal for analysis or augmentation

**Quote from discussion**:
> "如果E和P都接近，那么理论上满足ε_E和ε_P范围的应该都质量比较高，哪一张都行。"

---

## Decision Summary

| Question | Decision | Rationale |
|----------|----------|-----------|
| Fix Phase 0 non-determinism? | No, add Q layer instead | Q layer is simpler and more robust |
| Q threshold value? | 6.0 (pending validation) | Based on grading conventions, needs empirical validation |
| H threshold value? | 7.0 (inherited from v8) | Keep existing, validate later |
| ε_E: dynamic or fixed? | Dynamic with α=0.1 | Adapts to candidate quality distribution |
| E vs P priority? | E > P | Prioritize instruction execution in training data |
| Empty C_Q or C_H? | Return None (skip sample) | Quality over quantity |
| P tie-breaking? | Single max, with optional return_all_tied | Flexibility for different use cases |
| Q layer necessity? | **Required** | Safety net against catastrophic failures |

---

## Action Items

### Immediate (P0)
1. ✅ Document Q-H-E-P method (this file + QHEP_LAYERED_SELECTION doc)
2. ⏳ Implement Q layer in `hep_aggregator.py`
3. ⏳ Implement `select_for_training_data_v2()` in new `selector.py`
4. ⏳ Update `judge_one.py` to include Q layer in output
5. ⏳ Test on pico_sft_229964_v0 (verify gen3 rejection)

### Short-term (P1)
6. Run selection on all 29 validation cases
7. Compare Q-H-E-P winners vs current v8 winners
8. Generate HTML comparison for manual review

### Medium-term (P2)
9. Threshold sweep: Q ∈ {4, 5, 6, 7}, α ∈ {0.05, 0.1, 0.15, 0.2}
10. Measure human preference agreement
11. Tune thresholds based on validation results

### Future (P3)
12. Consider Phase 0 caching for consistency
13. Implement dimension-specific Q thresholds
14. Explore alternative E-P aggregation methods

---

## User Feedback to Remember

**Key quote (user message during discussion)**:
> "新优先级: Q (所有项基础线) > H (关键项高线) > E (质量) > P (质量)  
> 关键问题:  
> 1. ε_E的值是多少？如果ε_E很小（如0.01），几乎等于"选E最高的"；如果ε_E较大（如0.1），会保留更多候选进入P层  
> 2. 是否需要ε_P？当前方法直接选P最大，没有容差。如果E和P都接近，是否应该引入人工review？  
> 3. Q层是否必要？如果你的ε_E足够严格，且P聚合合理，Q层可能不必要。但Q层是一个safety net，防止极端失败项  
> 你们的ε_E设置是多少？以及这个选择方法是已经在用，还是计划要用的？"

**Response to user**:
- ε_E: Dynamic, default α=0.1 (10% of score range)
- ε_P: Optional via `return_all_tied` flag
- Q layer: **必须的 (Required)** as safety net
- Method status: **计划要用的 (Planned)** - currently in design phase

**User correction on empty C_Q/C_H**:
> "不，纠正一下。如果C_Q为空或者C_H为空，那么就不继续选了。相当于图片一张也没有可以用的。"

Confirmed: No fallback, return None if Q or H layer fails.

---

## Next Steps

**Priority**: Implement Q layer in aggregation logic
**Blocker**: None
**Timeline**: Ready to implement

See implementation plan in `QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md`

---

**Document Owner**: Development Team  
**Last Updated**: 2026-09-15  
**Status**: Finalized
