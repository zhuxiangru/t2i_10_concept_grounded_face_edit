# V8 重构完成状态

**时间**: 2026-09-14  
**任务**: 创建 rubric_learning_v8 并准备 H/E/P 重构文档

---

## ✅ 已完成

### 1. 目录创建
```bash
rubric_learning_v8/  # 从 v7 完整复制
```

### 2. 核心文档（3个）

#### 📘 [README_V8.md](README_V8.md) - 项目入口
- V7 vs V8 对比表
- 文档导航
- 5分钟快速测试
- 实施清单
- 使用场景（分级筛选、Rubric Learning、数据分析）
- 调试指南
- 性能对比

#### 📗 [V8_QUICK_START.md](V8_QUICK_START.md) - 快速上手指南 ⭐
- **从这里开始**
- 背景速览
- 文件结构
- **5个实施步骤**（详细代码）
  - Step 1: M/P/F → M/K/F 重命名
  - Step 2: 创建 H/E/P 聚合器
  - Step 3: E 增强（质量检测）
  - Step 4: 扩展 judge_one 输出
  - Step 5: 测试验证
- 使用示例（单样本、批量、Rubric Learning）
- 调试技巧
- 常见问题 FAQ

#### 📕 [V8_HEP_REFACTOR_PLAN.md](V8_HEP_REFACTOR_PLAN.md) - 详细设计文档
- 命名规范（M/K/F vs H/E/P）
- 为什么需要 v8
- **H/E/P 维度映射**（详细）
  - H 的 evidence 来源 + 计算公式
  - E 的 evidence 来源 + 计算公式 + 新增质量检测
  - P 的 evidence 来源 + 计算公式
- 实施计划（Phase 1-4）
- 验证计划
- 性能优化

---

## 🎯 核心概念

### 命名规范（避免混淆）

**区域分类器**（per_roi_verdicts 中的标签）:
- **M** = Modify（指令目标区域）
- **K** = Keep（环境区域，需保持） ← v7 的 P (Preserve)
- **F** = Free（无关区域）

**最终评分维度**（输出的三个分数）:
- **H** = Harmlessness（正确性）
- **E** = Effectiveness（质量）
- **P** = Preservation（最小改动）

### 分级筛选逻辑
```
所有候选图
  ↓ H 过滤（合格线）
符合要求的图（很多）
  ↓ E 排序
符合要求 + 好看的图（一些）
  ↓ P 排序
符合要求 + 好看 + 改动最小的图（最终选择）
```

---

## 📋 下一步（新窗口执行）

### 推荐顺序

1. **打开快速指南**
   ```bash
   cd rubric_learning_v8
   cat V8_QUICK_START.md  # 或用编辑器打开
   ```

2. **按 Step 1-5 执行**
   - Step 1: 重命名 (M/P/F → M/K/F)
   - Step 2: 创建 hep_aggregator.py
   - Step 3: 创建 quality_metrics.py
   - Step 4: 修改 judge_one.py 输出
   - Step 5: 测试验证

3. **单元测试**
   ```bash
   python tests/test_hep_aggregator.py
   python tests/test_v8_integration.py
   ```

4. **运行测试样本**
   ```bash
   python scripts/test_v8_on_samples.py
   ```

---

## 🗂️ 关键文件位置

### 需要创建的新文件
```
src/orchestrator/hep_aggregator.py       # H/E/P 聚合器（Phase 2）
src/tools/quality_metrics.py             # E 质量检测（Phase 3）
src/tools/mkf_classifier.py              # M/K/F 分类器（Phase 1，复制 mpf_classifier.py）
src/tools/mkf_router.py                  # M/K/F 路由器（Phase 1，复制 mpf_router.py）
tests/test_hep_aggregator.py             # 单元测试（Phase 2）
tests/test_v8_integration.py             # 集成测试（Phase 5）
```

### 需要修改的现有文件
```
src/orchestrator/judge_one.py            # Phase 1 + 3 + 4
  - 全局替换 _mpf_label → _mkf_label
  - Phase B 加入 quality_metrics
  - return 前调用 aggregate_hep()
```

---

## 📊 H/E/P 公式速查

### H（正确性）
```python
H_scores = {
    "M_correctness": M_pass_rate,          # M 区域通过率
    "K_preservation": K_preserve_rate,     # K 区域保持率
    "no_fatal": 1.0 if no fatal else 0.0,
    "no_unresolved_violation": 1.0 if clean else 0.0,
}
H_overall = 0.7 * M_correctness + 0.3 * K_preservation

# 合格线
H_qualified = (
    M_correctness >= 0.95 and
    K_preservation >= 0.80 and
    no_fatal == 1.0 and
    no_unresolved_violation == 1.0
)
```

### E（质量）
```python
E = 1.0
# 负面扣分
if "distort" in observation: E -= 0.15
if spatial_confirmed: E -= 0.2
if sharpness_degradation > 0.1: E -= 0.1
if noise_increase > 5.0: E -= 0.1
if texture_coherence < 0.7: E -= 0.15

# 可选：美学加权
if aesthetic_score:
    E = 0.6 * E + 0.4 * (aesthetic_score / 10.0)
```

### P（最小改动）
```python
P = (
    0.4 * (dp15_score / 10.0) +           # DP15 全图范围
    0.2 * (1.0 - change_ratio) +          # ROI 数量
    0.2 * avg_ssim +                      # 每个 ROI 精准度
    0.2 * (1.0 - K_violation_rate)        # K 区域保持
)
```

---

## 💡 使用示例

### 基础调用
```python
from src.orchestrator.judge_one import judge_one

result = judge_one(
    uid="test_001",
    op="identity_swap",
    instruction="Change to celebrity X",
    src_path="/data/src.jpg",
    tgt_path="/data/tgt.jpg",
    detector_engine="gemini-2.0-flash-exp",
    classifier_engine="gemini-2.0-flash-exp",
    judge_engine="gemini-2.0-flash-exp",
    arbiter_engine="gemini-2.0-flash-exp",
    verifier_engine="gemini-2.0-flash-exp",
    use_hep_aggregation=True,  # ← 启用 H/E/P
)

# 提取分数
H = result["hep"]["H"]["overall"]
E = result["hep"]["E"]["score"]
P = result["hep"]["P"]["score"]
H_qualified = result["hep"]["H"]["qualified"]

print(f"H={H:.2f} ({'✅' if H_qualified else '❌'}), E={E:.2f}, P={P:.2f}")
```

### 分级筛选
```python
candidates = [judge_one(**s, use_hep_aggregation=True) for s in samples]

# H → E → P
H_pass = [c for c in candidates if c["hep"]["H"]["qualified"]]
E_sorted = sorted(H_pass, key=lambda x: x["hep"]["E"]["score"], reverse=True)[:10]
P_sorted = sorted(E_sorted, key=lambda x: x["hep"]["P"]["score"], reverse=True)
best = P_sorted[0]
```

---

## 🐛 常见问题速查

### Q1: 找不到 `_mkf_label`
```python
# 向后兼容读取
label = roi.get("_mkf_label") or roi.get("_mpf_label")
```

### Q2: H 分数太低
```python
# 检查分项
H_details = result["hep"]["H"]["details"]
print(H_details)  # 看哪个子项不达标
```

### Q3: 质量指标计算失败
```python
# 检查 quality_metrics
qm = result.get("quality_metrics", {})
if "error" in qm:
    print(f"Quality metrics error: {qm['error']}")
```

---

## 📞 需要帮助时

1. **设计问题**: 查看 [V8_HEP_REFACTOR_PLAN.md](V8_HEP_REFACTOR_PLAN.md)
2. **实施问题**: 查看 [V8_QUICK_START.md](V8_QUICK_START.md)
3. **使用问题**: 查看 [README_V8.md](README_V8.md)
4. **V7 参考**: 查看 `NEW_DP_WORKFLOW_DESIGN.md`

---

## ✨ 重构目标

1. **速度**: v7 太慢（~240s），v8 可配置跳过非必要阶段
2. **多维度**: v7 只有 pass/fail，v8 有 H/E/P 三个独立分数
3. **RL 友好**: H/E/P 分数可直接用于 rubric learning

---

**状态**: ✅ 文档已就绪，可开始实施  
**下一步**: 打开新窗口，从 `V8_QUICK_START.md` 开始

**Good luck! 🚀**
