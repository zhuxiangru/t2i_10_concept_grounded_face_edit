# 新窗口提示词

复制下面的内容到新窗口：

---

我需要重构 rubric_learning_v8，实施原子检查项架构。

## 位置
```
/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v8
```

## 核心变化

**v7 → v8**:
```
v7: DP（DP4/DP5/DP15）打分 → 按 DP 聚合 → min_score
v8: 原子问题打分 → 按 hep_usage 聚合 → H/E/P
```

**关键理解**:
1. **原子问题 = 打分单元**（如"肤色是否保持？"）
2. **ROI = 证据**（不是打分单元！）
3. **工具 = 证据**（不是打分单元！）
4. **不需要 DP 编号**（去掉 DP5、DP15 等）
5. **不需要分类标签**（去掉 main_category）

## 原子检查项结构

```python
{
    "check_id": "ac_smile_execution",
    "description": "目标人物是否实现轻微微笑",
    "requirement_mode": "modify",  # M/K/F
    "quality_score": 9,  # 0-10 分（核心！）
    "hep_usage": {
        "hard_gate": True,       # 参与 H
        "edit_quality": True,    # 参与 E
        "preserve_quality": False,  # 参与 P
    },
    "evidence": {
        "relevant_rois": [...],      # ROI 是证据
        "tool_results": {...},       # 工具是证据
    }
}
```

## H/E/P 聚合

```python
# H: 所有 hard_gate 检查项都 >= 7 分
H = all([c["quality_score"] >= 7 for c in checks if c["hep_usage"]["hard_gate"]])

# E: edit_quality 检查项平均分
E = mean([c["quality_score"] for c in checks if c["hep_usage"]["edit_quality"]]) / 10

# P: preserve_quality 检查项平均分
P = mean([c["quality_score"] for c in checks if c["hep_usage"]["preserve_quality"]]) / 10
```

## 实施任务

按以下顺序执行：

### 1. 重命名 M/P/F → M/K/F
```bash
cd src/tools
cp mpf_classifier.py mkf_classifier.py
cp mpf_router.py mkf_router.py

cd ../orchestrator
sed -i 's/_mpf_label/_mkf_label/g' judge_one.py
```

### 2. 创建原子检查项管理器
**新建**: `src/atomic_checks/manager.py`

需要实现：
- `determine_atomic_checks(instruction, src_path)` → 生成原子检查项清单
- `judge_atomic_checks_batch(atomic_checks, src_path, tgt_path, rois, tool_results)` → 批量打分

### 3. 创建 H/E/P 聚合器
**新建**: `src/orchestrator/hep_aggregator.py`

需要实现：
- `aggregate_hep(atomic_check_results, H_threshold=7)` → 基于 hep_usage 聚合

### 4. 修改 judge_one.py
在 `src/orchestrator/judge_one.py` 中：
1. 添加 Phase 0: 确定原子检查项清单
2. 改 Phase C: 对原子问题打分（不是 per ROI）
3. 改 Phase D: 调用 aggregate_hep()（不是 min_score）
4. 输出加 `atomic_checks` 和 `hep` 字段

### 5. 测试
**新建**: `tests/test_atomic_checks.py`

测试：
- Phase 0 生成
- Phase C 打分
- Phase D 聚合
- 完整流程

## 参考文档（已在目录）

**必读**:
- `V8_ATOMIC_CHECK_ARCHITECTURE.md` - 完整架构
- `V8_QUICK_START_ATOMIC.md` - 详细实现代码

**v7 参考**:
- `RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md` - H/E/P 理论（EQ1/EQ2/EQ3）
- `CONCRETE_CHECK_ITEM_SPEC.md` - 原子检查项规范

## 输出格式

```python
{
    "atomic_checks": [  # 核心
        {
            "check_id": "...",
            "quality_score": 9,  # 打分单元
            "hep_usage": {...},
            "evidence": {...},
        }
    ],
    "rois_detected": [...],  # 证据
    "tool_results": {...},   # 证据
    "hep": {
        "H": {"qualified": True},
        "E": {"score": 0.90},
        "P": {"score": 0.93},
    }
}
```

## 开始

从任务 1 开始，逐步实施。完成每个任务后报告进度。

有问题时查看 `V8_ATOMIC_CHECK_ARCHITECTURE.md` 和 `V8_QUICK_START_ATOMIC.md`。
