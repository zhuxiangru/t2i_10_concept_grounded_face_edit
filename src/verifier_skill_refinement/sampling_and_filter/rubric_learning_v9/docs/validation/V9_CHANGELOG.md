# V9 Changelog: Q-H-E-P Layered Selection Method
**Date**: 2026-09-15  
**Status**: 🚧 In Development  
**Priority**: P0 CRITICAL

---

## What's New in V9

### Core Feature: Q-H-E-P Layered Selection

V9 adds a **Q (Quality baseline) layer** to the existing H-E-P framework for training data selection.

**New Priority**: `Q (baseline) > H (critical) > E (edit quality) > P (preserve quality)`

---

## Changes from V8

### 1. Aggregation Layer (`src/orchestrator/hep_aggregator.py`)

**Added**:
- `compute_Q_layer()` function
- Q layer validation: ALL atomic checks must score ≥ Q_threshold (default: 6.0)

**Updated aggregated structure**:
```python
aggregated = {
    "verdict": "pass" | "fail",
    "Q": {
        "qualified": bool,
        "failed_checks": [...],
        "threshold": 6.0,
    },
    "H": {...},
    "E": {...},
    "P": {...},
    "_aggregation_mode": "v9_qhep_layered",
}
```

---

### 2. Data Selection Module (`src/data_selection/selector.py`) [NEW]

**New file** implementing:
- `select_for_training_data_v2()` - Four-layer lexicographic selection
- `compute_epsilon_E()` - Dynamic tolerance based on score distribution
- Selection logging utilities

**Key algorithm**:
```python
C_Q = filter by: all checks >= 6.0
C_H = filter by: H_qualified = True
C_E = filter by: E >= E_max - ε_E (dynamic)
winner = argmax P in C_E
```

**Strict rejection policy**: Returns `None` if C_Q or C_H is empty

---

### 3. Judge One Output (`src/orchestrator/judge_one.py`)

**Updated**:
- Calls `aggregate_hep()` with Q layer computation
- Returns Q layer in result dict
- Compatible with both single-candidate and multi-candidate judging

---

## Motivation: Why Q Layer?

### Problem in V8

**Case**: `pico_sft_229964_v0`

| Candidate | Background Score | H-Marking | P Score | V8 Verdict |
|-----------|-----------------|-----------|---------|------------|
| gen1 | 3/10 | [H+P] | 0.60 | FAIL ✓ |
| gen3 | 3/10 | [P only] | 0.65 | PASS ✗ |

**Root Cause**: Phase 0 non-determinism → Inconsistent H-marking → Catastrophic failures can pass

---

### Solution in V9

**Q layer rejects BOTH gen1 and gen3**:
- Q layer checks: "Does ANY atomic check score < 6.0?"
- Both gen1 and gen3 have background=3/10 → Fail at Q layer
- H-marking inconsistency becomes irrelevant

**Safety Net Principle**: Q layer provides uniform minimum standard independent of H-marking

---

## Theoretical Foundation

See: `REQUIRED_READING_PAPERS_20260915_P0_CRITICAL.md`

**Must read before finalizing implementation**:
1. Lexicographic Multi-Objective RL (IJCAI 2023)
2. Thresholded Lexicographic RL (2024)
3. Constrained GRPO (Feb 2026)

**Related concepts**:
- Conjunctive screening rule (MCDA)
- Lexicographic optimization
- Non-compensatory decision making
- Satisficing with dynamic thresholds

---

## Implementation Status

### ✅ Completed
- [x] Design documentation (QHEP_LAYERED_SELECTION)
- [x] Discussion notes (DISCUSSION_NOTES)
- [x] Literature review list (REQUIRED_READING_PAPERS)
- [x] V9 directory created

### 🚧 In Progress
- [ ] Add Q layer to `hep_aggregator.py`
- [ ] Create `src/data_selection/selector.py`
- [ ] Update `judge_one.py` output
- [ ] Update tests to cover Q layer
- [ ] Validate on 29 test cases

### 📋 Planned
- [ ] Compare V9 vs V8 winners on validation set
- [ ] Generate HTML comparison report
- [ ] Measure selection rate and quality metrics
- [ ] Tune Q_threshold empirically (test 5.0, 6.0, 7.0)

---

## Migration Guide

### For Existing Users

**V8 remains available** - V9 is additive, not breaking

**To use V9 selection**:
```python
from src.data_selection.selector import select_for_training_data_v2

# Judge all candidates
candidates = [judge_one(img, prompt) for img in images]

# Select winner using Q-H-E-P
winner = select_for_training_data_v2(
    candidates, 
    prompt,
    Q_threshold=6.0,
    H_threshold=7.0,
    alpha_E=0.1
)

if winner is None:
    # No usable candidates - skip this training sample
    pass
else:
    # Use winner for training
    pass
```

### For Developers

**Key files to modify**:
1. `src/orchestrator/hep_aggregator.py` - Add Q layer computation
2. `src/data_selection/selector.py` - Implement selection logic (new file)
3. `src/orchestrator/judge_one.py` - Return Q layer in result
4. `tests/test_atomic_checks.py` - Add Q layer test cases

---

## Open Questions

See: `DISCUSSION_NOTES_20260915_P0_CRITICAL.md`

**Critical questions**:
1. Should Q_threshold be dimension-specific? (Currently uniform)
2. Should P layer also use dynamic ε_P? (Currently single max)
3. How to handle all-fail edge cases? (Currently return None)

---

## References

### Internal Docs
- `QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md` - Full specification
- `DISCUSSION_NOTES_20260915_P0_CRITICAL.md` - Design decisions
- `REQUIRED_READING_PAPERS_20260915_P0_CRITICAL.md` - Theoretical foundations
- `V8_PURE_REFACTOR_COMPLETE.md` - V8 architecture baseline

### Related Work
- Lexicographic optimization (MO-RL)
- Conjunctive screening (MCDA)
- Constrained GRPO (RL training)

---

## Changelog

| Date | Change | Status |
|------|--------|--------|
| 2026-09-15 | V9 created from V8 baseline | 🚧 In Progress |
| 2026-09-15 | Q-H-E-P design finalized | ✅ Complete |
| 2026-09-15 | Literature review compiled | ✅ Complete |

---

**Next Step**: Implement Q layer in `hep_aggregator.py`  
**Blocker**: None (can proceed with implementation)  
**Owner**: Development Team
