# 窗口 3：Phase D 聚合逻辑

**任务**：实现新的 H→E→P 聚合逻辑  
**优先级**：高（相对独立）  
**依赖**：无（可与窗口 1、2 并行开发）  
**预计工作量**：中等

---

## 📋 任务清单

### 实现 `aggregate_hep()` 函数
- **文件**：`rubric_learning_v7/orchestrator/aggregator_hep.py`
- **目标**：实现 H→E→P 三层聚合逻辑，替代旧的 min_score 逻辑

---

## 🔄 旧版本 vs 新版本对比

### 旧版本（v6）：min_score 逻辑

```python
def aggregate_v6(per_roi_verdicts):
    """旧的聚合逻辑：找最低分"""
    # 找到最低分
    min_score = min(v['score'] for v in per_roi_verdicts)
    min_score_dp = [
        v['dp_category'] 
        for v in per_roi_verdicts 
        if v['score'] == min_score
    ]
    
    # 判断 pass/fail
    if min_score < THRESHOLD:
        verdict = 'fail'
    else:
        verdict = 'pass'
    
    return {
        'verdict': verdict,
        'min_score': min_score,
        'min_score_dp': min_score_dp,
    }
```

**问题**：
- 简单粗暴，不区分 M/K/F 的重要性
- 无法体现编辑质量（E）和保持质量（P）的分离
- 没有硬性门槛（H）的概念

---

### 新版本（v7）：H→E→P 逻辑

```python
def aggregate_hep(per_roi_verdicts):
    """新的 H→E→P 聚合逻辑"""
    
    # 1. H: Hard Gate（硬性门槛，一票否决）
    hard_gate_items = [
        v for v in per_roi_verdicts 
        if v.get('hep_usage', {}).get('hard_gate') == True
    ]
    
    hard_gate_violations = [
        v for v in hard_gate_items 
        if v.get('verdict') == 'violation'
    ]
    
    if hard_gate_violations:
        return {
            'verdict': 'fail',
            'reason': 'hard_gate',
            'failed_checks': [v['dp_category'] for v in hard_gate_violations],
            'failed_hypotheses': [v['hypothesis'] for v in hard_gate_violations],
        }
    
    # 2. E: Edit Quality（编辑质量）
    modify_items = [
        v for v in per_roi_verdicts 
        if v.get('requirement_mode') == 'modify'
    ]
    
    if modify_items:
        E = sum(v['score'] for v in modify_items) / len(modify_items)
        E_detail = {
            'items': [
                {
                    'dp_category': v['dp_category'],
                    'hypothesis': v['hypothesis'],
                    'score': v['score'],
                }
                for v in modify_items
            ],
            'count': len(modify_items),
            'mean': E,
            'min': min(v['score'] for v in modify_items),
        }
    else:
        E = None
        E_detail = None
    
    # 3. P: Preserve Quality（保持质量）
    keep_items = [
        v for v in per_roi_verdicts 
        if v.get('requirement_mode') == 'keep'
    ]
    
    if keep_items:
        P = sum(v['score'] for v in keep_items) / len(keep_items)
        P_detail = {
            'items': [
                {
                    'dp_category': v['dp_category'],
                    'hypothesis': v['hypothesis'],
                    'score': v['score'],
                }
                for v in keep_items
            ],
            'count': len(keep_items),
            'mean': P,
            'min': min(v['score'] for v in keep_items),
        }
    else:
        P = None
        P_detail = None
    
    # 4. 未知处理
    unknown_items = [
        v for v in per_roi_verdicts 
        if v.get('verdict') == 'unknown'
    ]
    
    if unknown_items:
        return {
            'verdict': 'unknown',
            'reason': 'insufficient_evidence',
            'E': E,
            'E_detail': E_detail,
            'P': P,
            'P_detail': P_detail,
            'unknown_checks': [
                {
                    'dp_category': v['dp_category'],
                    'hypothesis': v['hypothesis'],
                    'reason': v.get('reason', 'unknown'),
                }
                for v in unknown_items
            ],
        }
    
    # 5. Final Verdict
    EDIT_THRESHOLD = 7  # E 分数阈值
    PRESERVE_THRESHOLD = 7  # P 分数阈值
    
    if E is not None and E < EDIT_THRESHOLD:
        return {
            'verdict': 'fail',
            'reason': 'edit_quality_low',
            'E': E,
            'E_detail': E_detail,
            'P': P,
            'P_detail': P_detail,
            'threshold': EDIT_THRESHOLD,
        }
    
    if P is not None and P < PRESERVE_THRESHOLD:
        return {
            'verdict': 'fail',
            'reason': 'preserve_quality_low',
            'E': E,
            'E_detail': E_detail,
            'P': P,
            'P_detail': P_detail,
            'threshold': PRESERVE_THRESHOLD,
        }
    
    # 全部通过
    return {
        'verdict': 'pass',
        'E': E,
        'E_detail': E_detail,
        'P': P,
        'P_detail': P_detail,
    }
```

---

## 🎯 H/E/P 的定义

### H: Hard Gate（硬性门槛）
- **含义**：一票否决的检查项
- **判断标准**：任何一个 Hard Gate 检查项为 violation → 整体 fail
- **示例**：
  - 人脸身份变了
  - 性别变了
  - 背景完全替换（未授权）

### E: Edit Quality（编辑质量）
- **含义**：修改类检查项的平均分
- **计算**：所有 `requirement_mode == 'modify'` 的检查项的平均分
- **阈值**：默认 7 分
- **示例**：
  - 帽子的存在性
  - 微笑的程度
  - 裁切的正确性

### P: Preserve Quality（保持质量）
- **含义**：保持类检查项的平均分
- **计算**：所有 `requirement_mode == 'keep'` 的检查项的平均分
- **阈值**：默认 7 分
- **示例**：
  - 肤色不变
  - 背景不变
  - 未授权属性不变

---

## 📊 判断流程图

```
输入：per_roi_verdicts
  ↓
1. 检查 Hard Gate
  ├─ 有 violation → fail (reason: hard_gate)
  └─ 无 violation → 继续
  ↓
2. 检查 Unknown
  ├─ 有 unknown → unknown (reason: insufficient_evidence)
  └─ 无 unknown → 继续
  ↓
3. 计算 E（modify 检查项平均分）
  ├─ E < 7 → fail (reason: edit_quality_low)
  └─ E ≥ 7 → 继续
  ↓
4. 计算 P（keep 检查项平均分）
  ├─ P < 7 → fail (reason: preserve_quality_low)
  └─ P ≥ 7 → 继续
  ↓
5. 全部通过 → pass
```

---

## 📖 输入输出格式

### 输入：`per_roi_verdicts`

```python
per_roi_verdicts = [
    {
        'dp_category': 'DP5_person',
        'hypothesis': '人物肤色变白',
        'verdict': 'authorized',  # violation / authorized / unknown
        'score': 8,
        'reason': '肤色保持良好',
        'requirement_mode': 'keep',  # modify / keep / flexible
        'hep_usage': {
            'hard_gate': False,  # 是否为硬性门槛
            'edit_quality': False,  # 是否计入 E
            'preserve_quality': True,  # 是否计入 P
        },
    },
    {
        'dp_category': 'DP4_objects',
        'hypothesis': '新增的帽子不符合 beanie 类型',
        'verdict': 'authorized',
        'score': 9,
        'reason': '帽子类型正确',
        'requirement_mode': 'modify',
        'hep_usage': {
            'hard_gate': False,
            'edit_quality': True,
            'preserve_quality': False,
        },
    },
    # ...
]
```

### 输出：`aggregated`

#### Case 1: Hard Gate 失败
```python
{
    'verdict': 'fail',
    'reason': 'hard_gate',
    'failed_checks': ['DP5_person'],
    'failed_hypotheses': ['人物性别变了'],
}
```

#### Case 2: Unknown（信息不足）
```python
{
    'verdict': 'unknown',
    'reason': 'insufficient_evidence',
    'E': 8.5,
    'E_detail': {...},
    'P': None,  # 可能有些已知，有些未知
    'P_detail': None,
    'unknown_checks': [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色变白',
            'reason': '人脸检测失败，无法获取肤色信号',
        },
    ],
}
```

#### Case 3: Edit Quality 低
```python
{
    'verdict': 'fail',
    'reason': 'edit_quality_low',
    'E': 6.2,
    'E_detail': {
        'items': [
            {'dp_category': 'DP4_objects', 'hypothesis': '帽子存在性', 'score': 5},
            {'dp_category': 'DP5_person', 'hypothesis': '微笑程度', 'score': 7},
        ],
        'count': 2,
        'mean': 6.2,
        'min': 5,
    },
    'P': 8.5,
    'P_detail': {...},
    'threshold': 7,
}
```

#### Case 4: Preserve Quality 低
```python
{
    'verdict': 'fail',
    'reason': 'preserve_quality_low',
    'E': 8.5,
    'E_detail': {...},
    'P': 6.8,
    'P_detail': {
        'items': [
            {'dp_category': 'DP5_person', 'hypothesis': '肤色保持', 'score': 6},
            {'dp_category': 'DP4_objects', 'hypothesis': '背景保持', 'score': 8},
        ],
        'count': 2,
        'mean': 6.8,
        'min': 6,
    },
    'threshold': 7,
}
```

#### Case 5: Pass
```python
{
    'verdict': 'pass',
    'E': 8.5,
    'E_detail': {
        'items': [...],
        'count': 3,
        'mean': 8.5,
        'min': 8,
    },
    'P': 9.0,
    'P_detail': {
        'items': [...],
        'count': 2,
        'mean': 9.0,
        'min': 9,
    },
}
```

---

## 🧪 测试用例

### 测试 1：Hard Gate 失败
```python
per_roi_verdicts = [
    {
        'dp_category': 'DP5_person',
        'hypothesis': '人物性别变了',
        'verdict': 'violation',
        'score': 0,
        'requirement_mode': 'keep',
        'hep_usage': {'hard_gate': True},
    },
    {
        'dp_category': 'DP4_objects',
        'hypothesis': '帽子存在',
        'verdict': 'authorized',
        'score': 9,
        'requirement_mode': 'modify',
        'hep_usage': {'hard_gate': False, 'edit_quality': True},
    },
]

result = aggregate_hep(per_roi_verdicts)
assert result['verdict'] == 'fail'
assert result['reason'] == 'hard_gate'
```

### 测试 2：Edit Quality 低
```python
per_roi_verdicts = [
    {
        'dp_category': 'DP4_objects',
        'hypothesis': '帽子存在',
        'verdict': 'violation',
        'score': 5,
        'requirement_mode': 'modify',
        'hep_usage': {'hard_gate': False, 'edit_quality': True},
    },
    {
        'dp_category': 'DP5_person',
        'hypothesis': '微笑程度',
        'verdict': 'authorized',
        'score': 7,
        'requirement_mode': 'modify',
        'hep_usage': {'hard_gate': False, 'edit_quality': True},
    },
]

result = aggregate_hep(per_roi_verdicts)
assert result['verdict'] == 'fail'
assert result['reason'] == 'edit_quality_low'
assert result['E'] == 6.0  # (5 + 7) / 2
```

### 测试 3：Preserve Quality 低
```python
per_roi_verdicts = [
    {
        'dp_category': 'DP5_person',
        'hypothesis': '肤色保持',
        'verdict': 'violation',
        'score': 6,
        'requirement_mode': 'keep',
        'hep_usage': {'hard_gate': False, 'preserve_quality': True},
    },
    {
        'dp_category': 'DP4_objects',
        'hypothesis': '帽子存在',
        'verdict': 'authorized',
        'score': 9,
        'requirement_mode': 'modify',
        'hep_usage': {'hard_gate': False, 'edit_quality': True},
    },
]

result = aggregate_hep(per_roi_verdicts)
assert result['verdict'] == 'fail'
assert result['reason'] == 'preserve_quality_low'
assert result['P'] == 6.0
assert result['E'] == 9.0
```

### 测试 4：Unknown
```python
per_roi_verdicts = [
    {
        'dp_category': 'DP5_person',
        'hypothesis': '肤色保持',
        'verdict': 'unknown',
        'score': None,
        'reason': '人脸检测失败',
        'requirement_mode': 'keep',
    },
    {
        'dp_category': 'DP4_objects',
        'hypothesis': '帽子存在',
        'verdict': 'authorized',
        'score': 9,
        'requirement_mode': 'modify',
        'hep_usage': {'edit_quality': True},
    },
]

result = aggregate_hep(per_roi_verdicts)
assert result['verdict'] == 'unknown'
assert result['reason'] == 'insufficient_evidence'
assert result['E'] == 9.0  # modify 检查项已知
assert result['P'] is None  # keep 检查项未知
```

### 测试 5：Pass
```python
per_roi_verdicts = [
    {
        'dp_category': 'DP4_objects',
        'hypothesis': '帽子存在',
        'verdict': 'authorized',
        'score': 9,
        'requirement_mode': 'modify',
        'hep_usage': {'edit_quality': True},
    },
    {
        'dp_category': 'DP5_person',
        'hypothesis': '肤色保持',
        'verdict': 'authorized',
        'score': 8,
        'requirement_mode': 'keep',
        'hep_usage': {'preserve_quality': True},
    },
]

result = aggregate_hep(per_roi_verdicts)
assert result['verdict'] == 'pass'
assert result['E'] == 9.0
assert result['P'] == 8.0
```

---

## ⚠️ 注意事项

### 1. 未知处理的优先级
- Hard Gate 失败 > Unknown > E/P 低
- 即使有 Unknown，如果 Hard Gate 失败，仍返回 fail (hard_gate)

### 2. E/P 可以为 None
- 如果没有 modify 检查项 → E = None
- 如果没有 keep 检查项 → P = None
- 这是合法的（如某些任务只有 modify，没有 keep）

### 3. 阈值可配置
- 当前硬编码为 7
- 未来可以根据任务类型动态调整
- 可以作为函数参数传入

### 4. 向前兼容
- 旧的 per_roi_verdicts 可能没有 `hep_usage` 字段
- 需要有 fallback 逻辑
- 根据 `requirement_mode` 推断

---

## 📖 参考文档

- 完整设计：`NEW_DP_WORKFLOW_DESIGN.md` 第 2.3 节
- 旧版本聚合：`rubric_learning_v6/orchestrator/aggregator.py`

---

## ✅ 完成标准

1. `aggregate_hep()` 函数实现完整
2. 5 个测试用例全部通过
3. 边界情况处理（E/P 为 None）
4. 输出格式符合规范
5. 文档完整（docstring）

---

## 🚀 开始开发

1. 创建文件 `rubric_learning_v7/orchestrator/aggregator_hep.py`
2. 实现主函数 `aggregate_hep()`
3. 实现 5 个测试用例
4. 边界测试（空列表、E/P 为 None）
5. 集成测试（用真实的 per_roi_verdicts）

**有问题随时在这个窗口问！**
