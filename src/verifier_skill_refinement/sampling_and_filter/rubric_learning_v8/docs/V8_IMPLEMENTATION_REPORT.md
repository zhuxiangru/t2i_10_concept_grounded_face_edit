# V8 Atomic Check Implementation Report

**Date**: 2026-09-14  
**Status**: ✅ Complete

---

## Implementation Summary

Successfully refactored rubric_learning_v8 from v7 (DP-based) to v8 (atomic check) architecture.

### Core Changes

**v7 → v8 Transformation:**
```
v7: DP (DP4/DP5/DP15) → 打分 → min_score
v8: 原子问题 → 打分 → H/E/P
```

**Key Understanding:**
- ✅ 原子问题 = 打分单元（如"肤色是否保持？"）
- ✅ ROI = 证据（不是打分单元）
- ✅ 工具 = 证据（不是打分单元）
- ✅ 不需要 DP 编号
- ✅ 不需要分类标签

---

## Tasks Completed

### ✅ Task 1: Rename M/P/F → M/K/F

**Files Modified:**
- `src/tools/mkf_classifier.py` (copied from mpf_classifier.py)
- `src/tools/mkf_router.py` (copied from mpf_router.py)
- `src/orchestrator/judge_one.py` (updated imports and references)

**Changes:**
- Renamed all `_mpf_label` → `_mkf_label`
- Updated imports to use `mkf_classifier` and `mkf_router`
- Changed variable names `mpf` → `mkf` throughout

**Reason:** Avoid confusion between Preserve (P in M/P/F) and Preservation (P in H/E/P)

---

### ✅ Task 2: Create Atomic Check Manager

**New Files:**
- `src/atomic_checks/__init__.py`
- `src/atomic_checks/manager.py`

**Functions Implemented:**

#### `determine_atomic_checks(instruction, src_path)` - Phase 0
Generates atomic check item list from instruction

**Input:**
```python
instruction = "让目标人物轻微微笑，其他保持不变"
src_path = "source.jpg"
```

**Output:**
```python
[
    {
        "check_id": "ac_smile_execution",
        "description": "目标人物是否实现轻微微笑",
        "requirement_mode": "modify",
        "hep_usage": {
            "hard_gate": True,
            "edit_quality": True,
            "preserve_quality": False,
        },
    },
    {
        "check_id": "ac_skin_tone_preserve",
        "description": "肤色是否保持不变",
        "requirement_mode": "keep",
        "hep_usage": {
            "hard_gate": True,
            "edit_quality": False,
            "preserve_quality": True,
        },
    },
]
```

#### `judge_atomic_checks_batch(atomic_checks, src_path, tgt_path, rois, tool_results)` - Phase D
Batch scores all atomic checks

**Input:**
- Atomic checks from Phase 0
- Source/target images
- ROIs as evidence
- Tool results as evidence

**Output:**
```python
[
    {
        "check_id": "ac_smile_execution",
        "description": "目标人物是否实现轻微微笑",
        "requirement_mode": "modify",
        "hep_usage": {...},
        "quality_score": 9,  # 0-10
        "status": "pass",
        "confidence": "certain",
        "evidence": {
            "relevant_rois": [...],
            "tool_results": {...},
            "visual_observation": "明显微笑",
            "reasoning": "嘴角上扬角度适中",
        },
    },
]
```

---

### ✅ Task 3: Create H/E/P Aggregator

**New File:**
- `src/orchestrator/hep_aggregator.py`

**Functions Implemented:**

#### `aggregate_hep(atomic_check_results, H_threshold=7.0)` - Phase E
Aggregates atomic check scores into H/E/P

**Aggregation Rules:**
```python
# H (Hard Gate): 二值判断
H = all([c["quality_score"] >= 7 for c in checks if c["hep_usage"]["hard_gate"]])

# E (Edit Quality): 0-1 平均分
E = mean([c["quality_score"] for c in checks if c["hep_usage"]["edit_quality"]]) / 10

# P (Preserve Quality): 0-1 平均分
P = mean([c["quality_score"] for c in checks if c["hep_usage"]["preserve_quality"]]) / 10
```

**Output:**
```python
{
    "H": {
        "qualified": True,
        "failed_checks": [],
        "passed_checks": ["ac_smile", "ac_skin"],
    },
    "E": {
        "score": 0.90,
        "evidence_check_ids": ["ac_smile"],
        "evidence_scores": [9],
    },
    "P": {
        "score": 0.85,
        "evidence_check_ids": ["ac_skin", "ac_background"],
        "evidence_scores": [8, 9],
    },
}
```

#### `format_hep_summary(hep)`
Formats H/E/P results as human-readable summary

**Example Output:**
```
H: ✓ QUALIFIED (2/2 hard gates passed)
E: 0.90 (based on 1 edit quality checks)
P: 0.85 (based on 2 preservation checks)
```

**Tests:** All smoke tests pass (see inline tests in hep_aggregator.py)

---

### ✅ Task 4: Modify judge_one.py

**File Modified:**
- `src/orchestrator/judge_one.py`

**Changes:**

#### 1. Added Imports
```python
from src.atomic_checks.manager import determine_atomic_checks, judge_atomic_checks_batch
from src.orchestrator.hep_aggregator import aggregate_hep as aggregate_hep_v8, format_hep_summary
```

#### 2. Added Parameter
```python
def judge_one(
    ...,
    use_atomic_checks: bool = False,  # New parameter
) -> Dict:
```

#### 3. Added Phase 0 (Determine Atomic Checks)
```python
# --- Phase 0: Determine Atomic Checks (v8) ---
if use_atomic_checks:
    atomic_checks = determine_atomic_checks(
        instruction=instruction,
        src_path=src_path,
        engine=classifier_engine,
        interaction_logger=interaction_logger,
    )
```

#### 4. Modified Phase D (Judge)
```python
# --- Phase D: Judge ---
if use_atomic_checks and atomic_checks:
    # v8 Path: Atomic Check Judging
    atomic_check_results = judge_atomic_checks_batch(
        atomic_checks=atomic_checks,
        src_path=src_path,
        tgt_path=tgt_path,
        instruction=instruction,
        rois=rois,
        tool_results=all_tool_results,
        engine=judge_engine,
        interaction_logger=interaction_logger,
    )
elif rois_to_judge:
    # v7 Path: Per-ROI Judging
    per_roi_verdicts = [...]
```

#### 5. Modified Phase E (Aggregate)
```python
# --- Phase E: Aggregate ---
if use_atomic_checks and atomic_check_results:
    # v8 Path: Aggregate from atomic checks
    hep = aggregate_hep_v8(atomic_check_results, H_threshold=7.0)
    aggregated = {
        "verdict": "pass" if hep["H"]["qualified"] else "fail",
        "H": hep["H"],
        "E": hep["E"],
        "P": hep["P"],
        "_aggregation_mode": "v8_atomic_checks",
    }
else:
    # v7 Path: Aggregate from per-ROI verdicts
    aggregated = aggregate_hep(verdicts_for_agg)
```

#### 6. Updated Output
```python
result = {
    ...,
    "atomic_checks": atomic_check_results,  # v8 only
    "_v8_atomic_mode": True,  # v8 only
}
```

---

### ✅ Task 5: Create Tests

**New File:**
- `tests/test_atomic_checks.py`

**Tests Implemented:**
1. ✅ `test_determine_atomic_checks_structure()` - **Phase 0** structure validation
2. ✅ `test_judge_atomic_checks_structure()` - **Phase D** structure validation
3. ✅ `test_aggregate_hep_pass()` - **Phase E** aggregation with all passing
4. ✅ `test_aggregate_hep_fail()` - **Phase E** aggregation with hard gate failure
5. ✅ `test_hep_format_summary()` - Summary formatting
6. ✅ `test_atomic_checks_end_to_end_mock()` - Full workflow (Phase 0→D→E) with mocked data
7. ✅ `test_v8_output_format()` - v8 output format validation

**Test Results:**
```
============================================================
Running v8 Atomic Check Architecture Tests
============================================================
✓ Phase 0 structure test passed
✓ Phase C structure test passed
✓ H/E/P aggregation (pass) test passed
✓ H/E/P aggregation (fail) test passed
✓ H/E/P summary formatting test passed
✓ End-to-end mock test passed
✓ v8 output format test passed

============================================================
✅ All v8 atomic check tests passed!
============================================================
```

---

## Usage

### Running v8 Mode

```python
from src.orchestrator.judge_one import judge_one

result = judge_one(
    uid="test_001",
    op="smile",
    instruction="让目标人物轻微微笑",
    src_path="src.jpg",
    tgt_path="tgt.jpg",
    detector_engine="gpt-6-astra",
    classifier_engine="gpt-6-astra",
    judge_engine="gpt-6-astra",
    arbiter_engine="gpt-6-astra",
    verifier_engine="gpt-6-astra",
    use_atomic_checks=True,  # Enable v8 mode
)

# v8 output includes:
print(result["atomic_checks"])  # List of atomic check results
print(result["aggregated"]["H"])  # Hard gate result
print(result["aggregated"]["E"])  # Edit quality score
print(result["aggregated"]["P"])  # Preserve quality score
```

### Backward Compatibility

v7 mode still works (default):
```python
result = judge_one(
    ...,
    use_atomic_checks=False,  # v7 mode (default)
)
```

---

## File Structure

```
rubric_learning_v8/
├── src/
│   ├── atomic_checks/          # NEW (Task 2)
│   │   ├── __init__.py
│   │   └── manager.py
│   ├── orchestrator/
│   │   ├── hep_aggregator.py   # NEW (Task 3)
│   │   └── judge_one.py        # MODIFIED (Task 4)
│   └── tools/
│       ├── mkf_classifier.py   # NEW (Task 1)
│       ├── mkf_router.py       # NEW (Task 1)
│       ├── mpf_classifier.py   # OLD (kept for compatibility)
│       └── mpf_router.py       # OLD (kept for compatibility)
└── tests/
    └── test_atomic_checks.py   # NEW (Task 5)
```

---

## Architecture Comparison

### v7 Architecture (DP-based, legacy)
```
Phase A: ROI Detection → rois
Phase B: MKF Classifier → labels (M/K/F) + routing
Phase C: Tools → evidence
Phase D: Per-ROI Judge → verdicts per DP
Phase E: Aggregate → min_score across DPs
```

### v8 Architecture (Atomic Check)
```
Phase 0: Determine Checks → atomic_checks (LLM)
Phase A: ROI Detection → rois (evidence)
Phase B: MKF Classifier → labels (evidence)
Phase C: Tools → evidence (alignment, viz, signals, ROI tools)
Phase D: Judge Atomic Checks → quality_scores (0-10) (MLLM batch)
Phase E: Aggregate → H/E/P
```

**注意**: Phase B 在 v8 中是**必选**的（不是可选），但用途不同：
- v7: Classifier 用于路由（决定走 M/P/F 哪条路径）
- v8: Classifier 结果作为证据（帮助原子问题判断）

---

## Key Benefits

1. **Clearer Scoring Units**: Atomic questions instead of DP categories
2. **Better Evidence Model**: ROIs and tools are evidence, not scoring units
3. **Simplified Architecture**: No DP taxonomy needed
4. **Flexible Aggregation**: H/E/P dimensions based on hep_usage
5. **Backward Compatible**: v7 mode still available

---

## Next Steps

1. **Integration Testing**: Test v8 mode on real images
2. **Performance Tuning**: Measure latency vs v7
3. **Prompt Engineering**: Refine Phase 0 and Phase C prompts
4. **Documentation**: Update user-facing docs
5. **Migration Path**: Plan v7→v8 migration for production

---

## References

- `V8_ATOMIC_CHECK_ARCHITECTURE.md` - Complete architecture specification
- `V8_QUICK_START_ATOMIC.md` - Implementation guide
- `RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md` - H/E/P theory (EQ1/EQ2/EQ3)
- `CONCRETE_CHECK_ITEM_SPEC.md` - Atomic check item specification

---

**Status**: ✅ All 5 tasks complete and tested
