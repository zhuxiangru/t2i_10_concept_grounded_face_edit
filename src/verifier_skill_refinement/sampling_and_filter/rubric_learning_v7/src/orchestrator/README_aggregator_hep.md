# H→E→P 聚合逻辑 (Phase D)

新的 v7 聚合逻辑，替代旧的 min_score 方法。

## 📖 概述

H→E→P 逻辑将 ROI 检查结果聚合为最终判决：

- **H (Hard Gate)**: 硬性门槛，一票否决
- **E (Edit Quality)**: 编辑质量，modify 类检查的平均分
- **P (Preserve Quality)**: 保持质量，keep 类检查的平均分

## 🎯 判决优先级

```
H (Hard Gate) > Unknown > E (Edit) > P (Preserve)
```

## 🚀 快速开始

### 基本用法

```python
from aggregator_hep import aggregate_hep

per_roi_verdicts = [
    {
        'dp_category': 'DP4_objects',
        'hypothesis': '帽子存在且类型正确',
        'verdict': 'authorized',
        'score': 9,
        'requirement_mode': 'modify',
        'hep_usage': {'edit_quality': True},
    },
    {
        'dp_category': 'DP5_person',
        'hypothesis': '肤色保持不变',
        'verdict': 'authorized',
        'score': 8,
        'requirement_mode': 'keep',
        'hep_usage': {'preserve_quality': True},
    },
]

result = aggregate_hep(per_roi_verdicts)
# result['verdict'] == 'pass'
# result['E'] == 9.0
# result['P'] == 8.0
```

### 自定义阈值

```python
# 降低阈值
result = aggregate_hep(
    per_roi_verdicts,
    edit_threshold=6.0,
    preserve_threshold=6.0
)
```

## 📊 输入格式

每个 ROI verdict 应包含：

| 字段 | 类型 | 说明 |
|------|------|------|
| `dp_category` | str | DP 类别 (DP1-DP6) |
| `hypothesis` | str | 检查的假设 |
| `verdict` | str | 'violation' \| 'authorized' \| 'unknown' |
| `score` | float \| None | 0-10 分数 |
| `requirement_mode` | str | 'modify' \| 'keep' \| 'flexible' |
| `hep_usage` | dict | `{'hard_gate': bool, 'edit_quality': bool, 'preserve_quality': bool}` |
| `reason` | str | (可选) 判决原因 |

## 📤 输出格式

### Pass 示例

```json
{
  "verdict": "pass",
  "E": 9.0,
  "E_detail": {
    "items": [...],
    "count": 2,
    "mean": 9.0,
    "min": 8
  },
  "P": 8.5,
  "P_detail": {
    "items": [...],
    "count": 3,
    "mean": 8.5,
    "min": 7
  }
}
```

### Fail 示例

```json
{
  "verdict": "fail",
  "reason": "edit_quality_low",
  "E": 6.2,
  "E_detail": {...},
  "P": 8.5,
  "P_detail": {...},
  "threshold": 7.0
}
```

### Unknown 示例

```json
{
  "verdict": "unknown",
  "reason": "insufficient_evidence",
  "E": 9.0,
  "E_detail": {...},
  "P": null,
  "P_detail": null,
  "unknown_checks": [
    {
      "dp_category": "DP5_person",
      "hypothesis": "肤色保持",
      "reason": "人脸检测失败"
    }
  ]
}
```

## 🧪 测试

运行测试套件：

```bash
python test_aggregator_hep.py
```

运行示例：

```bash
python example_aggregator_hep.py
```

## 📋 判决逻辑详解

### 1. Hard Gate (H)

任何一个 `hard_gate=True` 的检查项为 `violation` → 立即返回 `fail`

```python
if any(v['verdict'] == 'violation' for v in hard_gate_items):
    return {'verdict': 'fail', 'reason': 'hard_gate', ...}
```

### 2. Unknown

任何检查项为 `unknown` → 返回 `unknown`

```python
if any(v['verdict'] == 'unknown' for v in per_roi_verdicts):
    return {'verdict': 'unknown', 'reason': 'insufficient_evidence', ...}
```

### 3. Edit Quality (E)

所有 `requirement_mode='modify'` 的检查项平均分 < 7 → `fail`

```python
E = mean(v['score'] for v in modify_items)
if E < 7.0:
    return {'verdict': 'fail', 'reason': 'edit_quality_low', ...}
```

### 4. Preserve Quality (P)

所有 `requirement_mode='keep'` 的检查项平均分 < 7 → `fail`

```python
P = mean(v['score'] for v in keep_items)
if P < 7.0:
    return {'verdict': 'fail', 'reason': 'preserve_quality_low', ...}
```

### 5. Pass

所有检查都通过 → `pass`

## ⚠️ 注意事项

1. **E 和 P 可以为 None**
   - 如果没有 modify 检查 → E = None（合法）
   - 如果没有 keep 检查 → P = None（合法）

2. **优先级很重要**
   - Hard Gate 失败会立即返回，不再计算 E/P
   - Unknown 优先于 E/P 的失败

3. **向前兼容**
   - 如果 `hep_usage` 字段不存在，函数仍能正常工作
   - 通过 `requirement_mode` 推断

## 🔗 相关文档

- 完整设计文档：`../CONTEXT_WINDOW_3_AGGREGATOR_HEP.md`
- 工作流设计：`../NEW_DP_WORKFLOW_DESIGN.md`
- 旧版聚合逻辑：`aggregator.py` (v6)

## ✅ 完成状态

- [x] 核心函数 `aggregate_hep()` 实现
- [x] 11 个测试用例全部通过
- [x] 边界情况处理（空列表、E/P 为 None）
- [x] 示例代码和文档
- [x] 优先级逻辑验证
