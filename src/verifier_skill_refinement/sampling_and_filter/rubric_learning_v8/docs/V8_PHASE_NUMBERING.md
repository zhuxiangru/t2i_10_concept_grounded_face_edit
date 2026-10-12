# V8 Phase 编号系统更新说明

**日期**: 2026-09-14  
**版本**: v8 最终版

---

## 编号变更原因

v8 新增了 Phase 0（确定原子检查项），导致原有的 Phase A.5（Classifier）编号不够清晰。

为了让架构更加清晰，我们统一重新编号：

---

## 新的 Phase 编号（v8）

### 完整流程

```
Phase 0: 确定原子检查项 (Determine Atomic Checks)
Phase A: ROI 检测 (ROI Detection)
Phase B: MKF 分类器 (MKF Classifier)
Phase C: 工具证据生成 (Tool Evidence Generation)
Phase D: 原子检查项打分 (Judge Atomic Checks)
Phase E: H/E/P 聚合 (H/E/P Aggregation)
```

### 详细说明

| Phase | 名称 | 输入 | 输出 | 作用 |
|-------|------|------|------|------|
| **Phase 0** | 确定原子检查项 | instruction, src_path | atomic_checks | LLM 生成需要检查的原子问题清单 |
| **Phase A** | ROI 检测 | src_path, tgt_path | rois | MLLM 检测图像中的感兴趣区域 |
| **Phase B** | MKF 分类器 | rois, instruction | M/K/F labels | MLLM 标记每个 ROI 是修改/保持/灵活 |
| **Phase C** | 工具证据生成 | src_path, tgt_path | tool_results | 对齐、可视化、信号、ROI 工具 |
| **Phase D** | 原子检查项打分 | atomic_checks, rois, tools | quality_scores | MLLM 批量对原子问题打分（0-10） |
| **Phase E** | H/E/P 聚合 | quality_scores, hep_usage | H/E/P | 聚合成三个维度的最终评分 |

### Phase C 子阶段

```
Phase C.0: 任务类型分类
Phase C.1: 对齐工具 (Alignment)
Phase C.2: 可视化工具 (Visualization)
Phase C.3: 信号工具 (Signals)
Phase C.4: ROI 工具
Phase C.5: 基线统计 (Baseline stats)
Phase C.6: ROI 细化 (ROI Refinement)
```

### Phase D 子阶段（v7 遗留）

```
Phase D.1: Op 条件覆盖 (Op-conditional overrides)
Phase D.2: 授权仲裁器 (Authorization Arbiter)
Phase D.3: 空间几何验证器 (Spatial Geometry Verifier)
Phase D.4: 全图最小编辑检查 (DP15 Full-image minimal-edit)
```

**注意**: Phase D 子阶段只在 v7 模式下执行（per-ROI 判断后的后处理）

---

## 旧编号 vs 新编号对照表

| v7 旧编号 | v8 新编号 | 说明 |
|-----------|-----------|------|
| - | **Phase 0** | v8 新增 |
| Phase A | **Phase A** | 保持不变 |
| Phase A.5 | **Phase B** | 升级为主要阶段 |
| Phase B | **Phase C** | 升级 |
| Phase C | **Phase D** | 升级 |
| Phase D | **Phase E** | 升级 |

---

## v7 vs v8 架构对比

### v7 流程（DP-based，旧编号）

```
Phase A: ROI Detection
  ↓
Phase A.5: MPF Classifier → M/P/F 路由
  ↓
Phase B: Tools → 证据
  ↓
Phase C: Per-ROI Judge → 每个 ROI 按 DP 打分
  ↓
Phase C.5~C.8: 后处理（Override, Arbiter, Verifier, DP15）
  ↓
Phase D: Aggregate → min_score across DPs
```

### v8 流程（Atomic Check，新编号）

```
Phase 0: Determine Atomic Checks → 原子问题清单
  ↓
Phase A: ROI Detection → rois（证据）
  ↓
Phase B: MKF Classifier → M/K/F labels（证据）
  ↓
Phase C: Tools → tool_results（证据）
  ↓
Phase D: Judge Atomic Checks → 批量对原子问题打分
  ↓
Phase E: H/E/P Aggregation → H（合格性）+ E（编辑质量）+ P（保持质量）
```

---

## 关键区别

### Phase B 在两个版本中的作用

| 版本 | Phase B | 作用 |
|------|---------|------|
| **v7** | MPF Classifier | **路由决策**：决定 ROI 走 M/P/F 哪条判断路径 |
| **v8** | MKF Classifier | **提供证据**：M/K/F 标签作为原子问题判断的参考信息 |

**重要**: Phase B 在 v8 中是**必选**的，不是可选的！

### Phase D 在两个版本中的作用

| 版本 | Phase D | 打分单元 | 聚合方式 |
|------|---------|----------|----------|
| **v7** | Per-ROI Judge | ROI × DP | min_score（取最低分） |
| **v8** | Atomic Check Judge | 原子问题 | H/E/P（分维度聚合） |

---

## 代码中的体现

### 主函数签名
```python
def judge_one(
    ...,
    use_atomic_checks: bool = False,  # True = v8, False = v7
) -> Dict:
```

### 日志输出
```python
# v8 模式
Phase 0: Determine Atomic Checks...
Phase A: ROI Detect...
Phase B: MKF Classifier...
Phase C: Tool Evidence Generation...
Phase D (v8): Judge Atomic Checks...
Phase E (v8): Aggregate H/E/P from atomic checks...

# v7 模式
Phase A: ROI Detect...
Phase B: MKF Classifier...
Phase C: Tool Evidence Generation...
Phase D: Judge each (sub-)ROI...
Phase D.1~D.4: Post-processing...
Phase E: Aggregate...
```

### 返回值字段
```python
result["elapsed"] = {
    "phase_a": ...,          # Phase A 时间
    "phase_b": ...,          # Phase B 时间（旧字段名 phase_classify）
    "phase_c_plus_d": ...,   # Phase C+D 时间（旧字段名 phase_b_plus_c）
    "phase_dp15": ...,       # DP15 时间
    "total": ...,
}
```

---

## 迁移指南

### 如果你在用 v7

v7 模式完全向后兼容，编号更新**不影响**功能：

```python
result = judge_one(..., use_atomic_checks=False)  # v7 模式
# Phase A/B/C/D/E 都正常工作，只是日志显示的编号更新了
```

### 如果你要切换到 v8

```python
result = judge_one(..., use_atomic_checks=True)  # v8 模式

# 访问 v8 特有字段
atomic_checks = result["atomic_checks"]  # Phase 0 输出
hep = result["aggregated"]
print(hep["H"]["qualified"])  # Phase E: Hard gate
print(hep["E"]["score"])      # Phase E: Edit quality
print(hep["P"]["score"])      # Phase E: Preserve quality
```

---

## 文档更新清单

✅ 更新完成的文档：
- `src/orchestrator/judge_one.py` - 代码注释和日志
- `V8_IMPLEMENTATION_REPORT.md` - 实施报告
- `V8_PHASE_NUMBERING.md` - 本文档

📝 需要更新的文档（如果使用旧编号）：
- 用户手册
- API 文档
- 培训材料

---

## 总结

**新编号的优势：**
1. ✅ **更清晰**：Phase 0/A/B/C/D/E 一目了然
2. ✅ **更一致**：没有 A.5 这样的中间编号
3. ✅ **更易扩展**：未来可以继续添加 Phase F/G
4. ✅ **向后兼容**：v7 功能完全保留

**记住口诀：**
```
0 → 定检查项（v8 only）
A → 检测 ROI
B → 分类标签
C → 生成证据
D → 判断打分
E → 聚合结果
```
