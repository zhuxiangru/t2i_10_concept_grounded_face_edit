# 新窗口 V8 实施提示词（基于原子检查项架构）

**复制下面的内容到新窗口，开始 V8 原子检查项重构**

---

```
我需要实施 rubric_learning_v8 的原子检查项架构。

## 背景
- 位置: /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v8
- 基于: rubric_learning_v7 完整复制
- 目标: 从 DP 打分体系重构为原子检查项打分体系

## 核心架构变化

### v7 → v8
```
v7: DP（DP4/DP5/DP15）→ 打分 → min_score → pass/fail
v8: 原子问题（ac_xxx）→ 打分 → H/E/P → 分级筛选
```

### 三个核心概念
1. **原子问题 = 打分单元**（如"肤色是否保持"）
2. **ROI = 证据**（不是检查项！）
3. **工具 = 证据**（不是检查项！）

### 关键点
- ✅ 每个原子问题得到一个 quality_score (0-10)
- ✅ 多个证据（ROI、工具）回答一个原子问题
- ❌ 不再使用 DP 编号（DP5、DP15 等）
- ❌ 不需要分类标签（main_category 等）

## 原子检查项结构

```python
atomic_check = {
    # 必需字段
    "check_id": "ac_smile_execution",
    "description": "目标人物是否实现轻微微笑",
    "requirement_mode": "modify",  # M/K/F
    
    # 评分结果
    "quality_score": 9,  # 0-10 分（核心！）
    "status": "pass",
    "confidence": "certain",
    
    # H/E/P 用途
    "hep_usage": {
        "hard_gate": True,          # 参与 H
        "edit_quality": True,       # 参与 E
        "preserve_quality": False,  # 参与 P
    },
    
    # 证据
    "evidence": {
        "relevant_rois": [...],      # 相关 ROI
        "tool_results": {...},       # 相关工具结果
        "visual_observation": "...",
        "reasoning": "...",
    },
}
```

## 工作流（5个Phase）

```
Phase 0: 确定原子检查项清单（新增）
  输入: instruction, src_path
  输出: 原子检查项定义列表（未打分）
  
Phase A: ROI Detection（证据收集，保留v7）
  输出: ROI 列表（证据）
  
Phase B: Tool Evidence（证据收集，保留v7）
  输出: 工具结果（证据）
  
Phase C: Judge Atomic Checks（打分，核心改动）
  输入: 原子检查项 + ROI（证据）+ 工具（证据）
  输出: 每个原子检查项的 quality_score
  
Phase D: H/E/P Aggregation（聚合，核心改动）
  输入: 原子检查项打分结果
  输出: H（二值）、E（0-1）、P（0-1）
```

## H/E/P 聚合逻辑（EQ1/EQ2/EQ3）

```python
# EQ1: H（合格性，二值）
for check in atomic_checks:
    if check["hep_usage"]["hard_gate"]:
        if check["quality_score"] < 7:
            H = False

# EQ2: E（编辑质量，0-1）
E_scores = [c["quality_score"] for c in atomic_checks 
            if c["hep_usage"]["edit_quality"]]
E = mean(E_scores) / 10.0

# EQ3: P（保持质量，0-1）
P_scores = [c["quality_score"] for c in atomic_checks 
            if c["hep_usage"]["preserve_quality"]]
P = mean(P_scores) / 10.0
```

## 实施任务（按优先级）

### Phase 1: M/P/F → M/K/F 重命名（高优先级）
```bash
cd src/tools
cp mpf_classifier.py mkf_classifier.py
cp mpf_router.py mkf_router.py

cd ../orchestrator
sed -i 's/_mpf_label/_mkf_label/g' judge_one.py
sed -i 's/_mpf_reason/_mkf_reason/g' judge_one.py
```

### Phase 2: 创建原子检查项管理器（高优先级）
**新文件**: `src/atomic_checks/manager.py`

实现两个核心函数：
1. `determine_atomic_checks(instruction, src_path)` - Phase 0
   - 根据指令生成原子检查项清单
   - 可以用 LLM 动态生成
   
2. `judge_atomic_checks_batch(atomic_checks, src_path, tgt_path, rois, tool_results)` - Phase C
   - 批量对原子检查项打分
   - 一次 MLLM 调用处理所有检查项

### Phase 3: 创建 H/E/P 聚合器（高优先级）
**新文件**: `src/orchestrator/hep_aggregator.py`

实现：
- `aggregate_hep(atomic_check_results, H_threshold=7)`
- 基于 RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md 的 EQ1/EQ2/EQ3

### Phase 4: 修改 judge_one.py（高优先级）
添加：
1. 参数 `use_atomic_checks: bool = True`
2. Phase 0: 调用 `determine_atomic_checks()`
3. Phase C: 改为 `judge_atomic_checks_batch()`（不是 per ROI）
4. Phase D: 改为 `aggregate_hep()`（不是 min_score）
5. 输出加 `atomic_checks` 和 `hep` 字段

### Phase 5: 测试（高优先级）
**新文件**: `tests/test_atomic_checks.py`

测试：
1. Phase 0 生成原子检查项
2. Phase C 批量打分
3. Phase D H/E/P 聚合
4. 完整流程

## 输出格式

```python
{
    # 核心
    "atomic_checks": [
        {
            "check_id": "ac_smile_execution",
            "description": "目标人物是否实现轻微微笑",
            "quality_score": 9,
            "hep_usage": {...},
            "evidence": {...},
        },
        ...
    ],
    
    # 辅助（证据，保留供参考）
    "rois_detected": [...],
    "tool_results": {...},
    
    # H/E/P
    "hep": {
        "H": {"qualified": True, "failed_checks": []},
        "E": {"score": 0.90, "evidence_check_ids": [...]},
        "P": {"score": 0.93, "evidence_check_ids": [...]},
    },
}
```

## 参考文档（已在目录中）
⭐ **必读**:
- V8_ATOMIC_CHECK_ARCHITECTURE.md - 完整架构说明
- V8_QUICK_START_ATOMIC.md - 快速上手指南（含完整代码）

v7 参考:
- RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md - H/E/P 理论基础（EQ1/EQ2/EQ3）
- CONCRETE_CHECK_ITEM_SPEC.md - 原子检查项规范
- NEW_DP_WORKFLOW_DESIGN.md - v7 工作流（了解现有结构）

## 注意事项
1. **向后兼容**: 保留 v7 的所有字段，只增加不删除
2. **证据复用**: ROI 和工具结果只收集一次，多个原子问题共享
3. **批量优化**: 尽量批量调用 MLLM，减少调用次数
4. **测试优先**: 每个 Phase 完成后立即测试

## 关键理解（避免误区）
❌ 错误: 每个 ROI 是一个检查项
✅ 正确: 原子问题是检查项，ROI 是证据

❌ 错误: 按 DP 聚合分数
✅ 正确: 按 hep_usage 聚合分数

❌ 错误: 需要 main_category 分类
✅ 正确: 不需要任何分类标签

## 开始实施
请从 Phase 1 开始，逐步实施。完成每个 Phase 后报告进度。

如有疑问，参考 V8_ATOMIC_CHECK_ARCHITECTURE.md 和 V8_QUICK_START_ATOMIC.md。
```
