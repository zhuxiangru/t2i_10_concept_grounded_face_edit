# V9 Implementation Progress
**Date**: 2026-09-15  
**Status**: ✅ Phase 1 & 2 Complete  
**Next**: Phase 3 (judge_one integration)

---

## Completed Milestones

### ✅ Phase 1: Q Layer in Aggregation (DONE)

**File**: `src/orchestrator/hep_aggregator.py`

**Changes**:
- Updated `aggregate_hep()` to include Q_threshold parameter (default 6.0)
- Added Q layer computation: checks ALL atomic checks >= Q_threshold
- Updated return structure to include Q layer results
- Updated `format_hep_summary()` to display Q layer status
- Updated docstring and module header (v8 → v9)

**Tests**: ✅ 5 test cases pass
```
✓ Test 1: All checks pass (Q/H/E/P)
✓ Test 2: Q layer catches catastrophic failure
✓ Test 3: Q passes, H fails (layered thresholds work)
✓ Test 4: Empty input handled
✓ Test 5: Mixed hep_usage handled
```

---

### ✅ Phase 2: Data Selection Module (DONE)

**Files**: 
- `src/data_selection/__init__.py` (new)
- `src/data_selection/selector.py` (new)

**Implemented Functions**:

1. **`compute_epsilon_E()`**
   - Dynamic tolerance based on E score distribution
   - Formula: ε_E = α · (E_max - E_min), clamped to [0.02, 0.1]
   - Default α = 0.1 (10% of range)

2. **`select_for_training_data_v2()`**
   - Four-layer lexicographic selection: Q > H > E > P
   - Returns single winner (or None if no usable candidates)
   - Optional `return_all_tied=True` for P-near-optimal set
   - Verbose logging for debugging

**Tests**: ✅ 5 test cases pass
```
✓ Test 1: Normal Q-H-E-P selection
✓ Test 2: Q layer rejects catastrophic failures
✓ Test 3: Returns None when all candidates fail Q
✓ Test 4: Returns None when all candidates fail H
✓ Test 5: Dynamic ε_E allows P optimization
```

---

## Key Design Decisions

### 1. Strict Rejection Policy
- If C_Q or C_H is empty → return None
- No fallback, no "best effort" selection
- Training data quality > training data quantity

### 2. Dynamic ε_E
- Adapts to candidate quality distribution
- Wide spread (0.4) → larger tolerance (0.04)
- Narrow spread (0.2) → smaller tolerance (0.02)
- Clamped to [2%, 10%] to prevent extremes

### 3. Fallback Compatibility
- `selector.py` checks for Q layer in aggregated dict
- If Q not present (v8 format), manually checks atomic_check_results
- Allows gradual migration from v8 to v9

---

## Remaining Work

### 📋 Phase 3: Update judge_one Output

**File**: `src/orchestrator/judge_one.py`

**Changes needed**:
- Update `judge_one()` to call `aggregate_hep()` with Q_threshold
- Ensure Q layer is included in returned result dict
- Update docstring and examples

**Verification**:
- Run on single candidate (smoke test)
- Run on pico_sft_229964_v0 group (verify gen3 rejection at Q layer)

---

### 📋 Phase 4: Validation on 29 Cases

**Script**: `tests/validate_v9_on_29_cases.py` (to be created from v8 version)

**Goals**:
1. Compare v9 vs v8 selection results
2. Measure Q layer rejection rate
3. Verify no catastrophic failures slip through
4. Generate HTML comparison report

**Metrics**:
- Q pass rate
- H pass rate (after Q filtering)
- E score distribution
- P score distribution
- Winner change rate (v8 → v9)

---

### 📋 Phase 5: Hyperparameter Tuning

**Experiments**:
1. Q_threshold ∈ {5.0, 6.0, 7.0}
2. α_E ∈ {0.05, 0.1, 0.15}
3. H_threshold ∈ {6.5, 7.0, 7.5}

**Evaluation**:
- Selection rate (% of groups with at least one usable candidate)
- Human preference alignment (if annotation available)
- Training convergence (if used in GRPO)

---

## Example Usage

```python
from src.orchestrator.judge_one import judge_one
from src.data_selection.selector import select_for_training_data_v2

# Judge all candidates in a group
prompt = "Make the person smile"
images = load_candidate_images(group_id)
candidates = [judge_one(img, prompt) for img in images]

# Select winner using Q-H-E-P
winner = select_for_training_data_v2(
    candidates,
    prompt,
    Q_threshold=6.0,
    H_threshold=7.0,
    alpha_E=0.1,
    verbose=True
)

if winner is None:
    print("No usable candidates - skip this training sample")
else:
    print(f"Winner: {winner['candidate_id']}")
    print(f"  Q✓ H✓ E={winner['aggregated']['E']['score']:.2f} P={winner['aggregated']['P']['score']:.2f}")
    use_for_training(winner)
```

---

## Testing Summary

### Unit Tests: ✅ PASS

**hep_aggregator.py**: 5/5 tests pass
- Q layer correctly flags catastrophic failures
- Q and H thresholds work independently
- Empty input handled gracefully

**selector.py**: 5/5 tests pass
- Q layer rejection works correctly
- H layer rejection works correctly
- Dynamic ε_E computed correctly
- None returned when no usable candidates
- P optimization works within E tolerance

### Integration Tests: 🚧 PENDING
- judge_one → aggregator → selector pipeline
- Multi-candidate group selection
- Validation on 29 test cases

---

## Documentation Status

### ✅ Complete
- `QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md` - Full specification
- `DISCUSSION_NOTES_20260915_P0_CRITICAL.md` - Design decisions
- `REQUIRED_READING_PAPERS_20260915_P0_CRITICAL.md` - Literature review
- `V9_CHANGELOG.md` - Changes from v8
- This file (`V9_IMPLEMENTATION_PROGRESS.md`)

### 📋 To Create
- `V9_VALIDATION_REPORT.md` - Results on 29 cases
- `V9_TUNING_GUIDE.md` - Hyperparameter tuning results

---

## Known Issues / Limitations

### 1. Phase 0 Non-determinism Still Exists
- Q layer is a **safety net**, not a fix for Phase 0
- Inconsistent H-marking can still occur
- Q layer prevents catastrophic failures from passing, but doesn't eliminate root cause

### 2. Q Threshold Not Empirically Validated
- Current default (6.0) based on grading conventions
- Needs validation on real data
- May need dimension-specific thresholds (see DISCUSSION_NOTES Q4)

### 3. No Support for Partial Training
- Strict rejection: C_Q empty → None
- Alternative: Use rejected candidates as negative examples
- Not implemented in v9 (may add in future)

---

## Next Steps

### Immediate (Today)
1. ✅ Complete Phase 1 (Q layer in aggregator)
2. ✅ Complete Phase 2 (selector implementation)
3. 🚧 Complete Phase 3 (judge_one integration)
4. 🚧 Test on pico_sft_229964_v0 group

### Short Term (This Week)
5. Run validation on 29 test cases
6. Generate v8 vs v9 comparison report
7. Measure Q/H rejection rates

### Long Term (After Literature Review)
8. Read Phase 1 papers (Lexicographic RL, Thresholded Lex, Constrained GRPO)
9. Validate/revise Q-H-E-P formulation based on theory
10. Run hyperparameter tuning experiments
11. Integrate into GRPO training pipeline

---

**Status**: Phase 1 & 2 complete and tested. Ready for Phase 3.  
**Blocker**: None  
**Owner**: Development Team  
**Last Updated**: 2026-09-15 21:15
