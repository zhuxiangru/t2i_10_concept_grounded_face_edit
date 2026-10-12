# V8 中 validators 和 sop 目录的处理建议

**日期**: 2026-09-14  
**状态**: 需要更新

---

## 1. src/validators/ - ✅ 保留并扩展

### 当前状态
```
validators/
├── __init__.py
├── roi_validator.py              ✅ Phase A 使用
├── crop_judge_validator.py       ✅ Phase D (v7) 使用
└── candidate_group_validator.py  ❓ 用于训练数据验证
```

### v8 新增需求

需要添加两个新的 validator：

#### 1. `atomic_checks_validator.py` - Phase 0 输出验证
```python
"""Validator for Phase 0 (Determine Atomic Checks) output."""

def validate_atomic_checks(json_obj, **kwargs):
    """
    验证原子检查项清单格式:
    {
      "atomic_checks": [
        {
          "check_id": str,
          "description": str,
          "requirement_mode": "modify"|"keep"|"flexible",
          "hep_usage": {
            "hard_gate": bool,
            "edit_quality": bool,
            "preserve_quality": bool
          }
        }
      ]
    }
    """
    pass
```

#### 2. `atomic_judge_validator.py` - Phase D 输出验证
```python
"""Validator for Phase D (Judge Atomic Checks) output."""

def validate_atomic_judge(json_obj, **kwargs):
    """
    验证原子检查项打分结果:
    {
      "results": [
        {
          "check_id": str,
          "quality_score": int (0-10),
          "status": "pass"|"fail"|"unknown"|"error",
          "confidence": "certain"|"plausible",
          "visual_observation": str,
          "reasoning": str
        }
      ]
    }
    """
    pass
```

### 保留现有文件

| 文件 | v7 | v8 | 说明 |
|------|----|----|------|
| `roi_validator.py` | ✅ | ✅ | Phase A 通用 |
| `crop_judge_validator.py` | ✅ | ✅ | v7 模式仍需要 |
| `candidate_group_validator.py` | ✅ | ✅ | 训练数据验证 |

**结论**: ✅ **全部保留 + 新增 2 个 validator**

---

## 2. src/sop/ - ⚠️ 部分保留，标记遗留

### 当前状态
```
sop/
├── roi_detector.md              ✅ Phase A 使用
├── dp1_execution_mini.md        ❌ v8 不需要
├── dp2_position_mini.md         ❌ v8 不需要
├── dp3_scope_mini.md            ❌ v8 不需要
├── dp4_preserve_mini.md         ❌ v8 不需要
├── dp5_body_skin_mini.md        ❌ v8 不需要
├── dp6_spatial_mini.md          ❌ v8 不需要
├── dp7_world_knowledge_mini.md  ❌ v8 不需要
├── dp8_stylize_mini.md          ❌ v8 不需要
├── dp9_local_texture_mini.md    ❌ v8 不需要
├── dp10_perspective_mini.md     ❌ v8 不需要
├── dp13_aspect_mini.md          ❌ v8 不需要
└── dp15_minimal_edit_mini.md    ❌ v8 不需要
```

### v8 新增需求

需要添加新的 SOP 文档（如果使用）：

```
sop/
├── v8/
│   ├── atomic_check_determination.md  # Phase 0 prompt 指南
│   └── atomic_check_judging.md        # Phase D prompt 指南
└── v7/  # 将旧的 DP SOP 移到这里
    ├── dp1_execution_mini.md
    ├── dp2_position_mini.md
    └── ...
```

### 建议的目录结构

```
sop/
├── README.md                    # 说明 v7 vs v8
├── roi_detector.md              # 通用（v7 和 v8 都用）
├── v7/                          # v7 专用（DP-based）
│   ├── dp1_execution_mini.md
│   ├── dp2_position_mini.md
│   ├── dp3_scope_mini.md
│   ├── dp4_preserve_mini.md
│   ├── dp5_body_skin_mini.md
│   ├── dp6_spatial_mini.md
│   ├── dp7_world_knowledge_mini.md
│   ├── dp8_stylize_mini.md
│   ├── dp9_local_texture_mini.md
│   ├── dp10_perspective_mini.md
│   ├── dp13_aspect_mini.md
│   └── dp15_minimal_edit_mini.md
└── v8/                          # v8 专用（Atomic Check）
    ├── atomic_check_determination.md
    └── atomic_check_judging.md
```

**结论**: ⚠️ **重组目录结构，保留 v7 文档供向后兼容**

---

## 3. 实施优先级

### 立即需要（v8 基本功能）

1. ✅ **保留 validators/** - 已有的全部保留
2. ⚠️ **保留 sop/roi_detector.md** - Phase A 需要
3. ⚠️ **标记 sop/dp*.md 为 v7-only** - 移到子目录

### 短期需要（v8 完整功能）

4. 🆕 **添加 validators/atomic_checks_validator.py**
5. 🆕 **添加 validators/atomic_judge_validator.py**
6. 🆕 **创建 sop/v8/ 目录和文档**

### 长期优化

7. 📝 **清理未使用的文件**
8. 📝 **统一文档格式**
9. 📝 **添加版本标记**

---

## 4. 代码示例

### 在 atomic_checks/manager.py 中使用新 validator

```python
from src.validators.atomic_checks_validator import validate_atomic_checks
from src.validators.atomic_judge_validator import validate_atomic_judge

def determine_atomic_checks(...):
    result = call_mllm_refine(
        ...,
        post_verification_func=validate_atomic_checks,  # 使用新 validator
    )
    return result.get("atomic_checks", [])

def judge_atomic_checks_batch(...):
    result = call_mllm_refine(
        ...,
        post_verification_func=validate_atomic_judge,  # 使用新 validator
    )
    return result.get("results", [])
```

---

## 5. 总结

| 目录 | v7 状态 | v8 状态 | 处理方式 |
|------|---------|---------|----------|
| **validators/** | ✅ 使用 | ✅ 使用 + 扩展 | **保留全部 + 新增 2 个** |
| **sop/** | ✅ 使用 | ⚠️ 部分使用 | **重组：保留通用 + 分 v7/v8 子目录** |

### validators/ - ✅ 全部有用

```
✅ 保留现有 3 个
🆕 新增 2 个（atomic_checks, atomic_judge）
```

### sop/ - ⚠️ 需要重组

```
✅ 保留 roi_detector.md（通用）
⚠️ 移动 dp*.md → v7/ 子目录（v7 专用）
🆕 创建 v8/ 子目录（v8 专用）
```

---

**推荐行动**:
1. 短期：标记 DP SOP 为 v7-only，不影响功能
2. 中期：添加新 validators 和 v8 SOP
3. 长期：重组目录结构
