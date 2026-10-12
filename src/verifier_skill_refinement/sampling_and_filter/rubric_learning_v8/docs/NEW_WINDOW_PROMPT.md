# 新窗口 V8 重构提示词

**复制下面的内容到新窗口，开始 V8 H/E/P 重构**

---

```
我需要重构 rubric_learning_v8，实施 H/E/P 三维度评分系统。

## 背景
- 位置: /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v8
- 基于: rubric_learning_v7 完整复制
- 目标: 将 v7 的二元 verdict (pass/fail) 重构为 H/E/P 三维度评分 (0-1, 0-1, 0-1)

## 核心变化
1. **区域分类器重命名**: M/P/F → M/K/F (Modify/Keep/Free)
   - 避免 Preserve (P) 与 Preservation (P) 混淆
   
2. **新增 H/E/P 评分维度**:
   - H (Harmlessness) = 正确性：M区域正确修改 + K区域保持不变
   - E (Effectiveness) = 质量：无扭曲/伪影 + 清晰度/噪声检测
   - P (Preservation) = 最小改动：DP15全图 + 逐ROI改动量

3. **分级筛选**: 候选图 → H合格线过滤 → E排序(质量) → P排序(最小改动)

## 实施任务

请按以下优先级执行：

### Phase 1: M/P/F → M/K/F 重命名 (高优先级)
1. 复制文件:
   - src/tools/mpf_classifier.py → src/tools/mkf_classifier.py
   - src/tools/mpf_router.py → src/tools/mkf_router.py

2. 在 judge_one.py 全局替换:
   - _mpf_label → _mkf_label
   - _mpf_reason → _mkf_reason
   - _mpf_dimension → _mkf_dimension
   - _mpf_parent_label → _mkf_parent_label
   - _mpf_fallback_all_f → _mkf_fallback_all_f

3. 向后兼容: 读取时同时检查 _mkf_label 和 _mpf_label

### Phase 2: 创建 H/E/P 聚合器 (高优先级)
创建 src/orchestrator/hep_aggregator.py，实现：
- compute_H_score_detailed(per_roi_verdicts, aggregated) → H 分项分数
- check_H_qualification(scores, thresholds) → 检查 H 合格线
- compute_E_score(per_roi_verdicts, quality_metrics) → E 分数
- compute_P_score(per_roi_verdicts, tool_results) → P 分数
- aggregate_hep() → 主聚合函数

详细公式见 V8_HEP_REFACTOR_PLAN.md 第三节。

### Phase 3: E 增强 - 质量检测 (中优先级)
创建 src/tools/quality_metrics.py，实现：
- measure_sharpness(image) → Laplacian 方差检测清晰度
- estimate_noise(image) → 高频噪声估计
- compute_quality_metrics(src_path, tgt_path) → 综合质量指标

集成到 judge_one.py Phase B（baseline 计算后）。

### Phase 4: 扩展 judge_one 输出 (高优先级)
修改 src/orchestrator/judge_one.py：
1. 函数签名加参数: use_hep_aggregation=True, H_thresholds=None
2. 在 return 前调用 aggregate_hep()
3. 添加 result["hep"] 和 result["quality_metrics"]
4. 向后兼容: 在 result["aggregated"] 加 H_score/E_score/P_score

### Phase 5: 测试验证 (高优先级)
1. 单元测试: tests/test_hep_aggregator.py
2. 集成测试: tests/test_v8_integration.py
3. 运行 3-5 个测试样本，检查输出格式

## 参考文档 (已在目录中)
- V8_QUICK_START.md - 快速上手指南（含完整代码）⭐ 从这里开始
- V8_HEP_REFACTOR_PLAN.md - 详细设计文档
- README_V8.md - 项目总览
- V8_STATUS.md - 快速定位

## 期望输出格式
```python
{
  "hep": {
    "H": {
      "overall": 0.95,
      "qualified": True,
      "details": {
        "M_correctness": 1.0,
        "K_preservation": 0.85,
        "no_fatal": 1.0,
        "no_unresolved_violation": 1.0,
      }
    },
    "E": {"score": 0.85},
    "P": {"score": 0.78},
  },
  "quality_metrics": {
    "sharpness_degradation": 0.06,
    "noise_increase": 2.3,
  },
  # ... 保留 v7 的所有字段
}
```

## 注意事项
1. 向后兼容 v7: 保留所有旧字段，只增加不删除
2. 代码复用: 尽量复用 v7 的现有逻辑，只在输出层加 H/E/P
3. 测试优先: 每个 Phase 完成后立即测试
4. 文档同步: 如发现设计文档有误，及时更新

## 问题时查阅
- 设计疑问 → V8_HEP_REFACTOR_PLAN.md 第三节 (H/E/P 维度映射)
- 实施疑问 → V8_QUICK_START.md Step 1-5 (含完整代码)
- v7 参考 → NEW_DP_WORKFLOW_DESIGN.md

请从 Phase 1 开始，逐步实施。完成每个 Phase 后报告进度。
```

---

## 补充说明

### 如果新窗口 Claude 需要更多上下文

可以追加说明：

```
补充信息：

1. judge_one.py 是主流程文件，位于 src/orchestrator/judge_one.py
2. 当前已有 7 个 Phase:
   - Phase A: ROI Detection
   - Phase A.5: M/P/F Classifier
   - Phase B: cv2 Measurement + Tool Evidence
   - Phase C: Per-ROI Judge
   - Phase C.5-C.8: Router/Overrides/Arbiter/Spatial Verifier/DP15
   - Phase D: Aggregation

3. v8 的核心是在 Phase D 后加入 H/E/P 聚合，不改动 Phase A-C 的逻辑

4. 测试样本可以用 v7 的测试数据（如果有的话），或者手动指定几个图片路径

5. 优先完成 Phase 1, 2, 4，确保基础框架能跑通。Phase 3 (E增强) 和 Phase 5 (完整测试) 可以后续补充
```

### 如果需要简化版提示词

```
快速版提示词：

我在 rubric_learning_v8 目录，需要实施 H/E/P 三维度评分。

核心任务：
1. 重命名 M/P/F → M/K/F (避免混淆)
2. 创建 hep_aggregator.py 计算 H/E/P 分数
3. 修改 judge_one.py 输出加入 hep 字段

参考文档：V8_QUICK_START.md（含完整代码）

从 Phase 1 开始，逐步实施。
```
