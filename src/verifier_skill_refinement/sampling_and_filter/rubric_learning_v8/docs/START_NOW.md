# 🚀 立即开始：窗口启动指令

**更新时间**：2026-09-14  
**窗口数量**：5 个（1、3、5 可并行）

---

## 🎯 推荐启动顺序

### 第 1 批：立即并行启动（3 个窗口）

#### **窗口 1**：Phase B 工具批量调用 ⭐ 最重要
```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md | less
```
**任务**：实现 4 个批量工具函数  
**时间**：2-3 小时  
**优先级**：最高（窗口 2 依赖）

---

#### **窗口 3**：聚合逻辑 H→E→P
```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_3_AGGREGATOR_HEP.md | less
```
**任务**：实现 `aggregate_hep()` 函数  
**时间**：1.5-2 小时  
**优先级**：高（独立，可并行）

---

#### **窗口 5**：ROI 精配准工具 ⭐ 新增
```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_5_ROI_REFINEMENT.md | less
```
**任务**：审计设计 + 实现 ROI 精配准  
**时间**：2-3 小时  
**优先级**：中（独立，可并行）

---

### 第 2 批：等窗口 1 完成后（约 30 分钟）

#### **窗口 2**：Judge 增强
```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md | less
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md | less  # 了解输入格式
```
**任务**：修改 `judge_crop()` 接收工具证据  
**时间**：2 小时  
**依赖**：窗口 1 的输出格式

---

### 第 3 批：等所有窗口完成后

#### **窗口 4**：主函数集成
```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_4_MAIN_INTEGRATION.md | less
```
**任务**：集成所有改动到 `judge_one()`  
**时间**：2 小时  
**依赖**：窗口 1、2、3、5 全部完成

---

## 📋 窗口任务卡片

### 窗口 1：Phase B 工具批量调用

**创建 4 个文件**：
```
tools/batch_alignment.py       → run_alignment_tools()
tools/batch_visualization.py   → run_visualization_tools()
tools/batch_signals.py         → run_signal_tools()
tools/batch_rois.py            → run_roi_tools()
```

**关键里程碑（30 分钟）**：
完成 `run_alignment_tools()`，确定输出格式，告诉主窗口

**验收**：
```python
from tools.batch_alignment import run_alignment_tools
results = run_alignment_tools(src, tgt, 'auto')
print(results['best_method'])
```

---

### 窗口 2：Judge 增强

**修改 1 个文件**：
```
tools/mllm_crop_judge.py  → 修改 judge_crop() 函数
```

**新增 3 个函数**：
```python
get_relevant_signals()
get_relevant_visualizations()
get_relevant_rois()
```

**验收**：
```python
from tools.mllm_crop_judge import judge_crop
verdict = judge_crop(src_crop, tgt_crop, 'DP5_person', '肤色变白',
                     cv2_stats, signal_results=sig_results)
```

---

### 窗口 3：聚合逻辑

**创建 1 个文件**：
```
orchestrator/aggregator_hep.py  → aggregate_hep()
```

**验收**：
```python
from orchestrator.aggregator_hep import aggregate_hep
result = aggregate_hep(per_roi_verdicts)
print(result['verdict'], result['E'], result['P'])
```

---

### 窗口 4：主函数集成

**修改 1 个文件**：
```
orchestrator/judge_one.py  → 修改 judge_one() 函数
```

**验收**：
```python
from orchestrator.judge_one import judge_one
result = judge_one('test_001', 'edit', '微笑', src, tgt)
print(result['aggregated'])
```

---

### 窗口 5：ROI 精配准

**创建 2 个文件**：
```
tools/roi_detection/refine_roi_pairwise.py  → 主实现
tools/roi_detection/test_refine_roi_pairwise.py  → 测试
```

**阶段 1（30 分钟）**：审计设计文档
- 检查技术方案
- 提出改进建议
- 在主窗口报告

**阶段 2（2 小时）**：实现和测试
- 实现函数
- 编写测试
- 用真实图像验证

**验收**：
```python
from tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise
results = refine_roi_pairwise(rois, src, tgt, global_alignment)
print(results['roi_0'])
```

---

## ⏱️ 时间线

```
T+0:00  ┌─────────────────────────────────────────────┐
        │ 启动窗口 1、3、5（并行）                    │
        └─────────────────────────────────────────────┘
        
T+0:30  ┌─────────────────────────────────────────────┐
        │ 窗口 1：完成 run_alignment_tools()         │
        │ → 在主窗口报告输出格式                      │
        │ → 启动窗口 2                                │
        └─────────────────────────────────────────────┘
        
T+0:30  ┌─────────────────────────────────────────────┐
        │ 窗口 5：完成审计，开始实现                  │
        └─────────────────────────────────────────────┘

T+2:00  ┌─────────────────────────────────────────────┐
        │ 窗口 3：完成 aggregate_hep()                │
        └─────────────────────────────────────────────┘

T+3:00  ┌─────────────────────────────────────────────┐
        │ 窗口 1：完成所有 4 个批量函数               │
        │ 窗口 5：完成 ROI 精配准                     │
        └─────────────────────────────────────────────┘

T+4:00  ┌─────────────────────────────────────────────┐
        │ 窗口 2：完成 Judge 增强                     │
        └─────────────────────────────────────────────┘

T+4:00  ┌─────────────────────────────────────────────┐
        │ 启动窗口 4（集成）                          │
        └─────────────────────────────────────────────┘

T+6:00  ┌─────────────────────────────────────────────┐
        │ 窗口 4：完成主函数集成                      │
        │ → 完整测试                                  │
        └─────────────────────────────────────────────┘

T+6:30  ┌─────────────────────────────────────────────┐
        │ 🎉 全部完成！                               │
        └─────────────────────────────────────────────┘
```

---

## 📞 主窗口协调

### 在主窗口待命，回答：

**窗口 1**：
- "输出格式是这样对吗？"
- "某个工具调用失败怎么办？"
- "并行执行的代码对吗？"

**窗口 2**：
- "如何构建增强的 prompt？"
- "哪些 dp_category 需要哪些工具？"
- "后向兼容测试失败"

**窗口 3**：
- "H→E→P 逻辑对吗？"
- "E/P 为 None 怎么处理？"
- "测试用例为什么不通过？"

**窗口 4**：
- "配准失败的 fallback 怎么写？"
- "如何集成窗口 5 的 ROI 精配准？"
- "完整流程测试失败"

**窗口 5**：
- "transform_matrix 格式是什么？"
- "模板匹配的搜索区域多大合适？"
- "置信度阈值怎么定？"
- "边界情况怎么处理？"

---

## ✅ 检查清单

### 窗口 1 完成标准
- [ ] 4 个批量函数文件已创建
- [ ] 每个函数都能运行
- [ ] 输出格式统一（已在主窗口确认）
- [ ] 用 1 对测试图验证过
- [ ] 错误处理正确
- [ ] 并行执行正常

### 窗口 2 完成标准
- [ ] `judge_crop()` 函数签名已修改
- [ ] 3 个辅助函数已实现
- [ ] 后向兼容测试通过
- [ ] 完整工具证据测试通过
- [ ] prompt 正确包含工具证据

### 窗口 3 完成标准
- [ ] `aggregate_hep()` 函数已实现
- [ ] 5 个测试用例全部通过
- [ ] 边界情况处理正确
- [ ] 输出格式符合规范

### 窗口 4 完成标准
- [ ] `judge_one()` 函数已修改
- [ ] Phase B 调用新工具
- [ ] Phase C 传递工具证据
- [ ] Phase D 使用新聚合
- [ ] 配准失败有 fallback
- [ ] 集成了窗口 5 的 ROI 精配准
- [ ] 4 个测试用例通过

### 窗口 5 完成标准
- [ ] 审计报告已在主窗口提交
- [ ] `refine_roi_pairwise.py` 已实现
- [ ] 测试用例已编写并通过
- [ ] 真实图像验证通过
- [ ] 性能满足要求（< 200 ms/ROI）

---

## 🎯 你现在应该做什么

### 选项 A：立即开始 3 个并行窗口（推荐）

**在 3 个新终端分别执行**：

```bash
# 窗口 1（最重要）
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md | less

# 窗口 3
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_3_AGGREGATOR_HEP.md | less

# 窗口 5（新增的 ROI 精配准）
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
cat rubric_learning_v7/CONTEXT_WINDOW_5_ROI_REFINEMENT.md | less
```

**然后在主窗口告诉我："3 个窗口已启动"**

---

### 选项 B：先只启动窗口 1

如果你不想同时开 3 个窗口，可以：
1. 先完成窗口 1（最重要）
2. 然后启动窗口 3 和 5

---

### 选项 C：先审计窗口 5 的设计

如果你想先看看 ROI 精配准的设计是否合理：
1. 在一个新窗口阅读 `TOOL_ROI_REFINEMENT_DESIGN.md`
2. 审计技术方案
3. 在主窗口报告审计结果
4. 决定是否实现

---

## 📚 所有文档清单

| 文档 | 用途 |
|------|------|
| `README_START_HERE.md` | 总体指引 |
| `NEW_DP_WORKFLOW_DESIGN.md` | 完整设计（1622 行） |
| `NEW_DP_WORKFLOW_SUMMARY.md` | 快速理解 |
| `MULTI_WINDOW_DEV_GUIDE.md` | 多窗口开发指南 |
| `QUICK_START_CHECKLIST.md` | 快速启动清单 |
| `FILE_MANIFEST_AND_DEPENDENCIES.md` | 文件清单和依赖 |
| `TOOL_ROI_REFINEMENT_DESIGN.md` | ROI 精配准设计 ⭐ 新增 |
| `CONTEXT_WINDOW_1_PHASE_B_TOOLS.md` | 窗口 1 上下文 |
| `CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md` | 窗口 2 上下文 |
| `CONTEXT_WINDOW_3_AGGREGATOR_HEP.md` | 窗口 3 上下文 |
| `CONTEXT_WINDOW_4_MAIN_INTEGRATION.md` | 窗口 4 上下文 |
| `CONTEXT_WINDOW_5_ROI_REFINEMENT.md` | 窗口 5 上下文 ⭐ 新增 |

---

## 🎉 准备完毕！

**现在告诉我：**
- A. 立即开始 3 个并行窗口（窗口 1、3、5）
- B. 先只启动窗口 1
- C. 先审计窗口 5 的 ROI 精配准设计
- D. 其他

**我在主窗口等你！** 🚀
