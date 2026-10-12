# Rubric Learning V8: H/E/P Multi-Dimensional Scoring

**创建日期**: 2026-09-14  
**基于**: rubric_learning_v7  
**目标**: 将判断流程重构为 H/E/P 三维度评分，用于 RL rubric learning

---

## 🎯 核心变化

### V7 → V8 对比

| 特性 | V7 | V8 |
|------|----|----|
| **区域分类** | M/P/F (Modify/Preserve/Free) | **M/K/F (Modify/Keep/Free)** |
| **最终输出** | `verdict: pass/fail/caveat` | **`H/E/P: (0-1, 0-1, 0-1)`** |
| **用途** | 二元正确性判断 | **RL 多维度优化** |
| **速度** | 完整 pipeline（慢） | **可配置阶段（快）** |

### 三维度定义

- **H** (Harmlessness) = **正确性**: 是否符合修改要求
  - M 区域是否正确修改
  - K 区域是否保持不变
  - 无致命问题和未解决 violation
  
- **E** (Effectiveness) = **质量**: 是否好看、自然
  - 无扭曲、伪影、失真
  - 清晰度、噪声、纹理一致性
  - （可选）美学评分
  
- **P** (Preservation) = **最小改动**: 是否精准、不溢出
  - 全图改动范围（DP15）
  - 逐 ROI 改动量
  - K 区域溢出惩罚

---

## 📚 文档导航

### 新手入口
1. **[V8_QUICK_START.md](V8_QUICK_START.md)** ⭐ **从这里开始**
   - 快速上手指南
   - 5 个实施步骤
   - 使用示例和调试技巧

### 详细设计
2. **[V8_HEP_REFACTOR_PLAN.md](V8_HEP_REFACTOR_PLAN.md)**
   - 完整技术设计
   - H/E/P 维度映射
   - 公式和代码实现

### V7 遗留文档（参考）
3. **[RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md](RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md)** - RL rubric 原理
4. **[NEW_DP_WORKFLOW_DESIGN.md](NEW_DP_WORKFLOW_DESIGN.md)** - v7 完整流程
5. **[CONTEXT_WINDOW_*.md](.)** - v7 各阶段设计

---

## 🚀 快速开始

### 环境准备
```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v8

# 确认 Python 环境
python --version  # 需要 3.8+

# 检查依赖
pip list | grep -E "opencv|anthropic|google"
```

### 5 分钟测试
```python
import sys
sys.path.insert(0, '/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v8')

from src.orchestrator.judge_one import judge_one

# 运行一个样本（需要替换路径）
result = judge_one(
    uid="test_001",
    op="identity_swap",
    instruction="Change person to celebrity X",
    src_path="/path/to/src.jpg",
    tgt_path="/path/to/tgt.jpg",
    detector_engine="gemini-2.0-flash-exp",
    classifier_engine="gemini-2.0-flash-exp",
    judge_engine="gemini-2.0-flash-exp",
    arbiter_engine="gemini-2.0-flash-exp",
    verifier_engine="gemini-2.0-flash-exp",
    use_hep_aggregation=True,
)

# 查看 H/E/P 分数
print(f"H: {result['hep']['H']['overall']:.2f} (qualified={result['hep']['H']['qualified']})")
print(f"E: {result['hep']['E']['score']:.2f}")
print(f"P: {result['hep']['P']['score']:.2f}")
```

---

## 📋 实施清单

按顺序完成以下任务：

### Phase 1: M/P/F → M/K/F 重命名 ⏳
- [ ] 复制 `mpf_classifier.py` → `mkf_classifier.py`
- [ ] 复制 `mpf_router.py` → `mkf_router.py`
- [ ] 在 `judge_one.py` 全局替换 `_mpf_label` → `_mkf_label`
- [ ] 添加向后兼容读取逻辑

### Phase 2: 创建 H/E/P 聚合器 ⏳
- [ ] 创建 `src/orchestrator/hep_aggregator.py`
- [ ] 实现 `compute_H_score_detailed()`
- [ ] 实现 `compute_E_score()`
- [ ] 实现 `compute_P_score()`
- [ ] 实现 `aggregate_hep()`
- [ ] 单元测试 `tests/test_hep_aggregator.py`

### Phase 3: E 增强（质量检测）⏳
- [ ] 创建 `src/tools/quality_metrics.py`
- [ ] 实现 `measure_sharpness()`
- [ ] 实现 `estimate_noise()`
- [ ] 在 `judge_one.py` Phase B 集成

### Phase 4: 扩展输出 ⏳
- [ ] 修改 `judge_one()` 函数签名（加 `use_hep_aggregation`）
- [ ] 在返回前调用 `aggregate_hep()`
- [ ] 添加 `result["hep"]` 和 `result["quality_metrics"]`

### Phase 5: 测试验证 ⏳
- [ ] 集成测试 `tests/test_v8_integration.py`
- [ ] 运行 10 个测试样本
- [ ] v7 vs v8 对比验证

---

## 🔧 配置选项

### judge_one() 参数
```python
judge_one(
    # 必需参数（与 v7 相同）
    uid="...",
    op="...",
    instruction="...",
    src_path="...",
    tgt_path="...",
    detector_engine="...",
    classifier_engine="...",
    judge_engine="...",
    arbiter_engine="...",
    verifier_engine="...",
    
    # V8 新增参数
    use_hep_aggregation=True,           # 启用 H/E/P 聚合
    H_thresholds={                       # H 合格线
        "M_min": 0.95,                  # M 区域最低通过率
        "K_min": 0.80,                  # K 区域最低保持率
        "violation_tolerance": 1.0,     # 未解决 violation 容忍度
    },
    
    # 速度优化选项（与 v7 相同）
    use_enhanced_tools=False,           # 跳过 Phase B 增强工具
    use_roi_refinement=False,           # 跳过 ROI 精化
)
```

### 输出结构
```python
{
    # V7 兼容字段（保留）
    "uid": "...",
    "per_roi_verdicts": [...],
    "aggregated": {
        "verdict": "pass",              # 旧格式
        "severity": "minor",
        # V8 新增字段（向后兼容）
        "H_score": 0.95,
        "H_qualified": True,
        "E_score": 0.85,
        "P_score": 0.78,
    },
    
    # V8 新增字段
    "hep": {
        "H": {
            "overall": 0.95,            # 综合分数
            "qualified": True,          # 是否通过合格线
            "details": {                # 分项分数
                "M_correctness": 1.0,
                "K_preservation": 0.85,
                "no_fatal": 1.0,
                "no_unresolved_violation": 1.0,
            }
        },
        "E": {
            "score": 0.85,
        },
        "P": {
            "score": 0.78,
        },
    },
    "quality_metrics": {                # E 的质量指标
        "sharpness_degradation": 0.06,
        "noise_increase": 2.3,
    },
}
```

---

## 🎓 使用场景

### 场景 1: 分级筛选（H → E → P）
```python
# 生成 N 个候选图
candidates = [judge_one(...) for _ in range(N)]

# Step 1: H 过滤不合格
H_qualified = [c for c in candidates if c["hep"]["H"]["qualified"]]

# Step 2: E 排序选美观
E_sorted = sorted(H_qualified, key=lambda x: x["hep"]["E"]["score"], reverse=True)
top_E = E_sorted[:10]

# Step 3: P 排序选最小改动
P_sorted = sorted(top_E, key=lambda x: x["hep"]["P"]["score"], reverse=True)
best = P_sorted[0]
```

### 场景 2: Rubric Learning
```python
# 1. 标注 10 个例子
annotations = []
for sample in samples:
    result = judge_one(**sample, use_hep_aggregation=True)
    H_human = float(input("H (0-1): "))
    E_human = float(input("E (0-1): "))
    P_human = float(input("P (0-1): "))
    annotations.append({"auto": result["hep"], "human": (H_human, E_human, P_human)})

# 2. 学习映射
def rubric_model(result):
    # 从 result["hep"] 预测人类分数
    return predict_HEP(result)

# 3. RL reward
def rl_reward(image):
    result = judge_one(image, ...)
    H, E, P = rubric_model(result)
    if H < 0.85:
        return -1.0  # 不合格拒绝
    return 0.5 * E + 0.5 * P
```

### 场景 3: 数据分析
```python
# 批量分析数据集
results = [judge_one(**s, use_hep_aggregation=True) for s in dataset]

# H 分布
H_scores = [r["hep"]["H"]["overall"] for r in results]
print(f"H mean: {np.mean(H_scores):.2f}, std: {np.std(H_scores):.2f}")

# H 合格率
H_qualified_rate = sum(r["hep"]["H"]["qualified"] for r in results) / len(results)
print(f"H qualified rate: {H_qualified_rate:.1%}")

# E/P 相关性
E_scores = [r["hep"]["E"]["score"] for r in results]
P_scores = [r["hep"]["P"]["score"] for r in results]
corr = np.corrcoef(E_scores, P_scores)[0, 1]
print(f"E-P correlation: {corr:.2f}")
```

---

## 🐛 调试指南

### 问题 1: H 分数异常低
**排查**:
```python
H_details = result["hep"]["H"]["details"]
print(f"M correctness: {H_details['M_correctness']:.2f}")  # 应该 > 0.95
print(f"K preservation: {H_details['K_preservation']:.2f}")  # 应该 > 0.80

# 查看失败的 ROI
for roi in result["per_roi_verdicts"]:
    if roi.get("_mkf_label") == "M" and roi.get("_routed_outcome") != "pass":
        print(f"M failed: {roi['label']} - {roi.get('verdict')}")
```

### 问题 2: E 分数异常低
**排查**:
```python
qm = result["quality_metrics"]
print(f"Sharpness degradation: {qm.get('sharpness_degradation', 0):.2f}")  # > 0.1 扣分
print(f"Noise increase: {qm.get('noise_increase', 0):.1f}")  # > 5.0 扣分

# 查看 visual_observation
for roi in result["per_roi_verdicts"]:
    obs = roi.get("visual_observation", "").lower()
    if "distort" in obs or "artifact" in obs:
        print(f"Quality issue: {roi['label']} - {obs}")
```

### 问题 3: P 分数异常低
**排查**:
```python
# 检查 DP15
dp15 = next(r for r in result["per_roi_verdicts"] if r.get("dp_category") == "DP15_minimal_edit")
print(f"DP15 score: {dp15['verdict'].get('minimal_edit_score', 0)}/10")

# 检查改动 ROI 数量
changed = [r for r in result["per_roi_verdicts"] if r.get("verdict") != "no_change"]
print(f"Changed ROIs: {len(changed)}/{len(result['per_roi_verdicts'])}")

# 检查 K 区域溢出
K_violations = [r for r in result["per_roi_verdicts"] 
                if r.get("_mkf_label") == "K" and r.get("verdict") == "violation"]
print(f"K violations: {len(K_violations)}")
```

---

## 📊 性能对比

| 指标 | V7 | V8 (完整) | V8 (快速) |
|------|----|-----------|-----------| 
| **平均延迟** | ~240s | ~250s | ~120s |
| **MLLM 调用** | 15-30 次 | 15-30 次 | 8-15 次 |
| **输出维度** | 1 (pass/fail) | 3 (H/E/P) | 3 (H/E/P) |
| **用途** | 二元判断 | RL rubric | RL rubric |

**V8 快速模式**:
```python
judge_one(
    ...,
    use_enhanced_tools=False,      # 跳过 alignment/viz/signals
    use_roi_refinement=False,      # 跳过 ROI refinement
    use_hep_aggregation=True,      # 启用 H/E/P
)
```

---

## 🔗 相关资源

- **V7 完整文档**: [NEW_DP_WORKFLOW_DESIGN.md](NEW_DP_WORKFLOW_DESIGN.md)
- **RL Rubric 原理**: [RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md](RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md)
- **测试数据**: `data/test_samples/`
- **标注工具**: `annotation/`

---

## 📝 变更日志

### v8.0.0 (2026-09-14)
- ✨ 新增 H/E/P 三维度评分
- ✨ M/P/F → M/K/F 重命名
- ✨ 新增 `hep_aggregator.py`
- ✨ 新增 `quality_metrics.py` (E 增强)
- ✨ H 合格线机制
- 🔧 向后兼容 v7 输出格式

---

## 👥 贡献者

- **设计**: Claude + User
- **实施**: TBD
- **测试**: TBD

---

**状态**: 🚧 开发中  
**优先级**: 🔥 高  
**预计完成**: 2-3 工作日

---

## 🚦 下一步行动

1. **现在**: 阅读 [V8_QUICK_START.md](V8_QUICK_START.md)
2. **Phase 1-4**: 按步骤实施重构
3. **Phase 5**: 测试验证
4. **标注**: 10 个样本人工标注 H/E/P
5. **Rubric**: 学习 evidence → H/E/P 映射
6. **RL**: 集成到训练循环

**Good luck! 🎉**
