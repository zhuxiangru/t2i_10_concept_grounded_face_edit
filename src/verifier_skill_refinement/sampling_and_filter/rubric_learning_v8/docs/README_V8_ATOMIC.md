# Rubric Learning V8: 原子检查项架构

**创建日期**: 2026-09-14  
**基于**: rubric_learning_v7  
**核心**: 原子问题 → H/E/P 三维度评分

---

## 🎯 核心变化

### V7 → V8 对比

```
v7: DP（DP4/DP5/DP15）→ 打分 → min_score → pass/fail
v8: 原子问题（ac_xxx）→ 打分 → H/E/P → 分级筛选
```

| 维度 | V7 | V8 |
|------|----|----|
| **打分单元** | DP（如 DP4、DP5、DP15） | **原子检查项**（如 ac_smile_execution） |
| **ROI 角色** | 检测区域，可能对应检查项 | **纯证据**，不是检查项 |
| **工具角色** | 辅助 Judge | **纯证据**，不是检查项 |
| **DP 编号** | 用于打分和聚合 | **❌ 不再使用** |
| **分类标签** | DP5、DP15 等 | **❌ 不需要** |
| **聚合逻辑** | 按 DP 聚合 min_score | **按 hep_usage 聚合** |
| **输出** | `verdict: pass/fail` | **`hep: {H, E, P}`** |

### 三个核心概念

1. **原子问题（Atomic Check Item）= 打分单元**
   - 每个原子问题回答一个独立的检查问题
   - 例：「目标人物是否实现轻微微笑？」「肤色是否保持？」
   - 每个得到一个 quality_score (0-10)

2. **证据（Evidence）= ROI + 工具结果**
   - ROI 不是检查项，ROI 是证据
   - 工具（cv2_stats, spatial_verifier 等）也是证据
   - 多个证据共同回答一个原子问题

3. **H/E/P = 评分维度**
   - H (Harmlessness) = 正确性（合格/不合格，二值）
   - E (Effectiveness) = 编辑质量（0-1 分）
   - P (Preservation) = 保持质量（0-1 分）

---

## 📚 文档导航

### ⭐ 新手必读
1. **[V8_ATOMIC_CHECK_ARCHITECTURE.md](V8_ATOMIC_CHECK_ARCHITECTURE.md)** ⭐⭐⭐
   - 完整架构说明
   - 工作流详解
   - 输出结构
   - **从这里开始！**

2. **[V8_QUICK_START_ATOMIC.md](V8_QUICK_START_ATOMIC.md)** ⭐⭐
   - 5 个实施步骤（含完整代码）
   - 使用示例
   - 测试方法

3. **[NEW_WINDOW_PROMPT_ATOMIC.md](NEW_WINDOW_PROMPT_ATOMIC.md)** ⭐
   - 新窗口提示词
   - 复制粘贴即用

### V7 参考文档（理解背景）
4. **[RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md](RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md)** - H/E/P 理论基础（EQ1/EQ2/EQ3）
5. **[CONCRETE_CHECK_ITEM_SPEC.md](CONCRETE_CHECK_ITEM_SPEC.md)** - 原子检查项详细规范
6. **[NEW_DP_WORKFLOW_DESIGN.md](NEW_DP_WORKFLOW_DESIGN.md)** - v7 完整流程

### 旧文档（已过时，仅供参考）
- V8_HEP_REFACTOR_PLAN.md - 旧版设计（基于 DP）
- V8_QUICK_START.md - 旧版指南（基于 DP）
- NEW_WINDOW_PROMPT.md - 旧版提示词（基于 DP）

---

## 🚀 快速开始

### 1 分钟理解

```python
# 原子检查项 = 打分单元
atomic_check = {
    "check_id": "ac_smile_execution",
    "description": "目标人物是否实现轻微微笑",
    "quality_score": 9,  # 0-10 分（核心！）
    "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
    "evidence": {
        "relevant_rois": [...],   # ROI 是证据
        "tool_results": {...},    # 工具是证据
    }
}

# H/E/P 聚合
H = all([c["quality_score"] >= 7 for c in checks if c["hep_usage"]["hard_gate"]])
E = mean([c["quality_score"] for c in checks if c["hep_usage"]["edit_quality"]]) / 10
P = mean([c["quality_score"] for c in checks if c["hep_usage"]["preserve_quality"]]) / 10
```

### 5 分钟运行

```python
from src.orchestrator.judge_one import judge_one

result = judge_one(
    uid="test_001",
    instruction="让目标人物轻微微笑，其他保持不变",
    src_path="/path/to/src.jpg",
    tgt_path="/path/to/tgt.jpg",
    detector_engine="gemini-2.0-flash-exp",
    classifier_engine="gemini-2.0-flash-exp",
    judge_engine="gemini-2.0-flash-exp",
    arbiter_engine="gemini-2.0-flash-exp",
    verifier_engine="gemini-2.0-flash-exp",
    use_atomic_checks=True,  # 启用 v8
)

# 查看原子检查项
for check in result["atomic_checks"]:
    print(f"{check['check_id']}: {check['quality_score']}/10")

# 查看 H/E/P
print(f"H: {result['hep']['H']['qualified']}")
print(f"E: {result['hep']['E']['score']:.2f}")
print(f"P: {result['hep']['P']['score']:.2f}")
```

---

## 📋 工作流（5 个 Phase）

```
Phase 0: 确定原子检查项清单（新增）
  ↓
Phase A: ROI Detection（证据收集，保留 v7）
  ↓
Phase B: Tool Evidence（证据收集，保留 v7）
  ↓
Phase C: Judge Atomic Checks（打分，改动）
  ↓
Phase D: H/E/P Aggregation（聚合，改动）
```

### Phase 0: 确定原子检查项清单 ⭐ 新增

```python
# 根据指令生成原子检查项
atomic_checks = determine_atomic_checks(
    instruction="让目标人物轻微微笑，其他保持不变",
    src_path="/path/to/src.jpg"
)

# [
#   {"check_id": "ac_smile_execution", "description": "是否实现轻微微笑", ...},
#   {"check_id": "ac_skin_tone_preserve", "description": "肤色是否保持", ...},
#   ...
# ]
```

### Phase C: 对原子问题打分 ⭐ 改动

```python
# 不再是 per ROI，而是 per atomic check
atomic_check_results = judge_atomic_checks_batch(
    atomic_checks=atomic_checks,
    rois=rois,              # 证据
    tool_results=tool_results,  # 证据
)

# 每个原子问题得到 quality_score
```

### Phase D: H/E/P 聚合 ⭐ 改动

```python
# 基于 hep_usage 聚合，不是按 DP
hep = aggregate_hep(atomic_check_results)

# {
#   "H": {"qualified": True},
#   "E": {"score": 0.90},
#   "P": {"score": 0.93},
# }
```

---

## 🎓 使用场景

### 场景 1: 分级筛选（H → E → P）

```python
# 生成 N 个候选图
candidates = [judge_one(..., use_atomic_checks=True) for _ in range(N)]

# Step 1: H 过滤不合格
H_pass = [c for c in candidates if c["hep"]["H"]["qualified"]]

# Step 2: E 排序选美观
E_sorted = sorted(H_pass, key=lambda x: x["hep"]["E"]["score"], reverse=True)
top_E = E_sorted[:10]

# Step 3: P 排序选最小改动
P_sorted = sorted(top_E, key=lambda x: x["hep"]["P"]["score"], reverse=True)
best = P_sorted[0]
```

### 场景 2: Rubric Learning

```python
# 1. 标注 10 个例子
for sample in samples:
    result = judge_one(**sample, use_atomic_checks=True)
    
    # 人工标注每个原子检查项的分数
    for check in result["atomic_checks"]:
        human_score = int(input(f"{check['description']} (0-10): "))
        annotations.append({
            "check_id": check["check_id"],
            "auto_score": check["quality_score"],
            "human_score": human_score,
        })

# 2. 学习映射
def rubric_model(result):
    # 从 atomic_checks 预测人类分数
    return predict_scores(result["atomic_checks"])

# 3. RL reward
def rl_reward(image):
    result = judge_one(image, ..., use_atomic_checks=True)
    H, E, P = result["hep"]["H"]["qualified"], result["hep"]["E"]["score"], result["hep"]["P"]["score"]
    if not H:
        return -1.0  # 不合格拒绝
    return 0.5 * E + 0.5 * P
```

---

## 🔧 实施清单

### Phase 1: M/P/F → M/K/F 重命名 ⏳
- [ ] 复制 `mpf_classifier.py` → `mkf_classifier.py`
- [ ] 复制 `mpf_router.py` → `mkf_router.py`
- [ ] 全局替换 `_mpf_label` → `_mkf_label`

### Phase 2: 创建原子检查项管理器 ⏳
- [ ] 创建 `src/atomic_checks/manager.py`
- [ ] 实现 `determine_atomic_checks()`
- [ ] 实现 `judge_atomic_checks_batch()`

### Phase 3: 创建 H/E/P 聚合器 ⏳
- [ ] 创建 `src/orchestrator/hep_aggregator.py`
- [ ] 实现 `aggregate_hep()`（基于 EQ1/EQ2/EQ3）

### Phase 4: 修改 judge_one.py ⏳
- [ ] 添加 Phase 0（确定原子检查项）
- [ ] 改 Phase C（per atomic check，不是 per ROI）
- [ ] 改 Phase D（aggregate_hep，不是 min_score）
- [ ] 输出加 `atomic_checks` 和 `hep`

### Phase 5: 测试验证 ⏳
- [ ] 单元测试 `tests/test_atomic_checks.py`
- [ ] 集成测试（完整流程）
- [ ] 对比 v7 vs v8

---

## 🐛 常见问题

### Q1: 原子检查项从哪来？
A: Phase 0 根据指令动态生成（LLM）或使用预定义模板

### Q2: ROI 还检测吗？
A: 检测！但 ROI 不是检查项，是证据。多个 ROI 可以作为同一个原子问题的证据。

### Q3: DP 编号完全不要了？
A: 完全不要！不需要 DP5、DP15 这些编号，也不需要任何分类标签。

### Q4: 一个原子问题可以用多个 ROI？
A: 可以！例如"肤色是否保持"可以用 face_skin ROI + neck_skin ROI 共同回答。

### Q5: H/E/P 怎么算？
A: 
- H = 所有 hard_gate 检查项都 >= 7 分（二值）
- E = edit_quality 检查项的平均分 / 10（0-1）
- P = preserve_quality 检查项的平均分 / 10（0-1）

---

## 📊 输出结构

```python
{
    # === 核心 ===
    "atomic_checks": [
        {
            "check_id": "ac_smile_execution",
            "description": "目标人物是否实现轻微微笑",
            "requirement_mode": "modify",
            "quality_score": 9,  # 打分单元！
            "status": "pass",
            "confidence": "certain",
            "hep_usage": {
                "hard_gate": True,
                "edit_quality": True,
                "preserve_quality": False,
            },
            "evidence": {
                "relevant_rois": [...],
                "tool_results": {...},
                "visual_observation": "...",
                "reasoning": "...",
            }
        },
        ...
    ],
    
    # === 辅助（证据） ===
    "rois_detected": [...],
    "tool_results": {...},
    
    # === H/E/P ===
    "hep": {
        "H": {"qualified": True, "failed_checks": []},
        "E": {"score": 0.90, "evidence_check_ids": [...], "evidence_scores": [...]},
        "P": {"score": 0.93, "evidence_check_ids": [...], "evidence_scores": [...]},
    }
}
```

---

## 🔗 相关资源

- **V7 代码**: `../rubric_learning_v7/` - 了解现有实现
- **理论基础**: `RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md` - H/E/P 的数学定义
- **检查项规范**: `CONCRETE_CHECK_ITEM_SPEC.md` - 原子检查项详细说明

---

## 📝 变更日志

### v8.0.0 (2026-09-14)
- ✨ **核心重构**: 从 DP 打分体系改为原子检查项打分体系
- ✨ 新增 Phase 0: 确定原子检查项清单
- ✨ 改 Phase C: 对原子问题打分（不是 per ROI）
- ✨ 改 Phase D: H/E/P 聚合（不是 min_score）
- ❌ 移除 DP 编号（DP5、DP15 等）
- ❌ 移除分类标签（main_category 等）
- 🔧 M/P/F → M/K/F 重命名

---

**状态**: 🚧 架构已确定，待实施  
**优先级**: 🔥 高  
**预计完成**: 3-5 工作日

---

## 🚦 下一步行动

1. **现在**: 阅读 [V8_ATOMIC_CHECK_ARCHITECTURE.md](V8_ATOMIC_CHECK_ARCHITECTURE.md)
2. **实施**: 按 [V8_QUICK_START_ATOMIC.md](V8_QUICK_START_ATOMIC.md) 执行
3. **新窗口**: 使用 [NEW_WINDOW_PROMPT_ATOMIC.md](NEW_WINDOW_PROMPT_ATOMIC.md)

**Good luck! 🎉**
