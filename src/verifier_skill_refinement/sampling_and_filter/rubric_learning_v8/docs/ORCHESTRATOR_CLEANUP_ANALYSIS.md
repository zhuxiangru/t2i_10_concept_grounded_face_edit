# src/orchestrator 目录文件分析

**日期**: 2026-09-14  
**目的**: 确定哪些文件在 v8 中有用，哪些可以清理

---

## 文件清单

```
src/orchestrator/
├── __init__.py
├── judge_one.py                    # 主文件
├── judge_one.py.backup
├── judge_one_refactored.py
├── aggregator.py                   # v7 旧聚合器
├── aggregator_hep.py               # v7 HEP 聚合器
├── hep_aggregator.py               # v8 HEP 聚合器（新）
├── candidate_selector.py
├── roi_judge_worker.py
├── example_aggregator_hep.py
├── test_aggregator_hep.py
├── verify_window3_complete.py
├── README_aggregator_hep.md
├── WINDOW_3_COMPLETION_REPORT.md
└── phases/
    ├── __init__.py
    ├── phase_1_detect.py
    ├── phase_2_classify.py
    ├── phase_3_tools.py
    ├── phase_4_refine.py
    ├── phase_5_judge.py
    ├── phase_6_minimal_edit.py
    └── phase_7_aggregate.py
```

---

## 使用情况分析

### ✅ 当前使用（v7 + v8）

| 文件 | 用途 | 被谁使用 | v8 需要 |
|------|------|----------|---------|
| **judge_one.py** | 主编排器 | 外部调用入口 | ✅ 必需 |
| **aggregator.py** | v7 旧聚合器 | judge_one.py (v7 模式) | ✅ 保留（向后兼容）|
| **aggregator_hep.py** | v7 HEP 聚合器 | judge_one.py (v7 模式) | ✅ 保留（向后兼容）|
| **hep_aggregator.py** | v8 HEP 聚合器 | judge_one.py (v8 模式) | ✅ 必需 |

### ⚠️ 部分使用（重构版本）

| 文件 | 用途 | 被谁使用 | 状态 |
|------|------|----------|------|
| **judge_one_refactored.py** | 重构版编排器 | test_refactored.py | ⚠️ 实验性，未正式使用 |
| **phases/** 目录 | 各阶段模块化 | judge_one_refactored.py | ⚠️ 仅被重构版使用 |

### ❓ 特定用途

| 文件 | 用途 | 被谁使用 | 建议 |
|------|------|----------|------|
| **candidate_selector.py** | 多候选样本选择 | 训练/评估脚本 | ⚠️ 如果使用多候选评估则保留 |
| **roi_judge_worker.py** | 单 ROI 判断 worker | phases/phase_5_judge.py | ⚠️ 仅被重构版使用 |

### 🗑️ 可以删除

| 文件 | 类型 | 原因 |
|------|------|------|
| **judge_one.py.backup** | 备份文件 | 已有 git 备份 |
| **example_aggregator_hep.py** | 示例代码 | 仅供参考 |
| **test_aggregator_hep.py** | 测试文件 | 已有独立测试 |
| **verify_window3_complete.py** | 验证脚本 | Window 3 已完成 |
| **README_aggregator_hep.md** | 文档 | 已有新文档 |
| **WINDOW_3_COMPLETION_REPORT.md** | 报告 | 历史文档 |

---

## 详细分析

### 1. judge_one.py ✅ 必需

**用途**: 主编排器，协调所有阶段

**当前状态**:
- v7 模式: 使用 aggregator.py 和 aggregator_hep.py
- v8 模式: 使用 hep_aggregator.py (新)
- 向后兼容两种模式

**结论**: **必须保留**

---

### 2. aggregator.py ✅ 保留

**用途**: v7 旧聚合器（min_score 模式）

**使用情况**:
```python
# judge_one.py
from src.orchestrator.aggregator import aggregate

if not use_hep_aggregation:
    aggregated = aggregate(verdicts_for_agg)
```

**结论**: **保留**（v7 向后兼容需要）

---

### 3. aggregator_hep.py ✅ 保留

**用途**: v7 HEP 聚合器

**使用情况**:
```python
# judge_one.py
from src.orchestrator.aggregator_hep import aggregate_hep

if use_hep_aggregation and not use_atomic_checks:
    aggregated = aggregate_hep(verdicts_for_agg)  # v7 HEP
```

**结论**: **保留**（v7 HEP 模式需要）

---

### 4. hep_aggregator.py ✅ 必需

**用途**: v8 HEP 聚合器（新）

**使用情况**:
```python
# judge_one.py
from src.orchestrator.hep_aggregator import aggregate_hep as aggregate_hep_v8

if use_atomic_checks:
    hep = aggregate_hep_v8(atomic_check_results)  # v8
```

**结论**: **必须保留**（v8 核心）

---

### 5. judge_one_refactored.py ⚠️ 实验性

**用途**: 重构版编排器，将各阶段模块化

**使用情况**:
- 仅被 `test_refactored.py` 使用
- 不是主流程

**优点**:
- 模块化更清晰
- 每个阶段独立文件

**缺点**:
- 未正式使用
- 与 judge_one.py 重复

**结论**: 
- ⚠️ **如果不打算使用重构版，可以删除**
- ✅ **如果计划未来重构，保留**

---

### 6. phases/ 目录 ⚠️ 仅重构版使用

**用途**: 各阶段的模块化实现

**使用情况**:
- 仅被 judge_one_refactored.py 导入
- 不被 judge_one.py 使用

**结论**: 
- ⚠️ **与 judge_one_refactored.py 绑定**
- 如果删除重构版，phases/ 也可以删除

---

### 7. candidate_selector.py ❓ 看用途

**用途**: 多候选样本的组级选择和排序

**使用场景**:
- 训练数据采样（选最优候选）
- 多候选评估

**使用情况**:
```python
# 外部脚本可能使用
from src.orchestrator.candidate_selector import select_best_candidate
```

**结论**:
- ✅ **如果使用多候选评估 → 保留**
- 🗑️ **如果只用单候选 → 可删除**

---

### 8. roi_judge_worker.py ⚠️ 仅重构版使用

**用途**: 单 ROI 判断的 worker 函数

**使用情况**:
- 仅被 `phases/phase_5_judge.py` 导入
- 不被 judge_one.py 使用（judge_one.py 内联了该逻辑）

**结论**: ⚠️ **与 judge_one_refactored.py 绑定**

---

### 9. 可删除的文件 🗑️

#### judge_one.py.backup
- **类型**: 备份文件
- **原因**: Git 已提供版本控制
- **建议**: 🗑️ **删除**

#### example_aggregator_hep.py
- **类型**: 示例代码
- **用途**: 演示 HEP 聚合器用法
- **建议**: 🗑️ **删除**（文档已足够）

#### test_aggregator_hep.py
- **类型**: 旧测试文件
- **状态**: 已有 tests/test_atomic_checks.py
- **建议**: 🗑️ **删除**（或移到 tests/）

#### verify_window3_complete.py
- **类型**: 验证脚本
- **用途**: 验证 Window 3 实施完成
- **状态**: Window 3 已完成
- **建议**: 🗑️ **删除**

#### README_aggregator_hep.md
- **类型**: 文档
- **状态**: 已有更新的文档
- **建议**: 🗑️ **删除**

#### WINDOW_3_COMPLETION_REPORT.md
- **类型**: 历史报告
- **用途**: Window 3 完成报告
- **建议**: 🗑️ **删除**（或移到 docs/archive/）

---

## 推荐方案

### 方案 A: 保守清理（推荐）

**删除文件**:
```bash
rm src/orchestrator/judge_one.py.backup
rm src/orchestrator/example_aggregator_hep.py
rm src/orchestrator/test_aggregator_hep.py
rm src/orchestrator/verify_window3_complete.py
rm src/orchestrator/README_aggregator_hep.md
rm src/orchestrator/WINDOW_3_COMPLETION_REPORT.md
```

**保留文件**:
- judge_one.py ✅
- aggregator.py ✅
- aggregator_hep.py ✅
- hep_aggregator.py ✅
- judge_one_refactored.py ⚠️（待定）
- phases/ ⚠️（待定）
- candidate_selector.py ❓（看需求）
- roi_judge_worker.py ⚠️（待定）

**优点**: 安全，删除确定无用的文件

---

### 方案 B: 激进清理

**如果决定不用重构版**，额外删除:
```bash
rm src/orchestrator/judge_one_refactored.py
rm src/orchestrator/roi_judge_worker.py
rm -rf src/orchestrator/phases/
```

**如果不用多候选评估**，额外删除:
```bash
rm src/orchestrator/candidate_selector.py
```

**优点**: 目录更简洁

**缺点**: 如果未来需要重构版或多候选，需要从 git 恢复

---

## 最终建议

### 立即删除（安全）🗑️

```bash
cd src/orchestrator/

# 删除备份和示例文件
rm judge_one.py.backup
rm example_aggregator_hep.py

# 删除旧测试和验证脚本
rm test_aggregator_hep.py
rm verify_window3_complete.py

# 删除旧文档
rm README_aggregator_hep.md
rm WINDOW_3_COMPLETION_REPORT.md
```

### 待决定 ⏸️

**保留以下文件，待确认需求后决定**:
1. `judge_one_refactored.py` + `phases/` + `roi_judge_worker.py`
   - 如果不打算用重构版 → 删除
   - 如果未来要重构 → 保留

2. `candidate_selector.py`
   - 如果使用多候选评估 → 保留
   - 如果只用单候选 → 删除

### 必须保留 ✅

```
src/orchestrator/
├── __init__.py              ✅
├── judge_one.py             ✅ 主编排器
├── aggregator.py            ✅ v7 旧聚合器
├── aggregator_hep.py        ✅ v7 HEP 聚合器
└── hep_aggregator.py        ✅ v8 HEP 聚合器
```

---

## 总结

| 类别 | 数量 | 文件 |
|------|------|------|
| **必须保留** | 5 | judge_one.py, aggregator.py, aggregator_hep.py, hep_aggregator.py, __init__.py |
| **立即删除** | 6 | .backup, example_, test_, verify_, README_, REPORT.md |
| **待决定** | 4+ | judge_one_refactored.py, phases/, candidate_selector.py, roi_judge_worker.py |

**建议行动**:
1. ✅ 立即删除 6 个无用文件
2. ⏸️ 确认是否使用重构版和多候选
3. 🗑️ 根据需求清理待定文件

---

**最后更新**: 2026-09-14
