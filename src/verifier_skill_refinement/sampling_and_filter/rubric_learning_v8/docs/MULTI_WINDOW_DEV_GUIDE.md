# 多窗口并行开发指南

**项目**：新 DP v7 工作流实现  
**日期**：2026-09-14  
**策略**：4 个窗口并行开发

---

## 🎯 总体架构

```
窗口 1: Phase B 工具批量调用（基础层）
   ↓ 输出格式
窗口 2: Phase C Judge 增强（消费层）
   ↓ verdict 格式
窗口 3: Phase D 聚合逻辑（独立）
   ↓ 集成
窗口 4: 主函数集成（最后）
```

---

## 📦 窗口分工

### **窗口 1：Phase B 工具批量调用**（最优先）

**上下文文档**：`CONTEXT_WINDOW_1_PHASE_B_TOOLS.md`

**任务**：
1. `run_alignment_tools()`
2. `run_visualization_tools()`
3. `run_signal_tools()`
4. `run_roi_tools()`

**输出**：4 个批量调用函数 + 统一的输出格式

**依赖**：无，可立即开始

**预计时间**：2-3 小时

**验收标准**：
- [ ] 4 个函数都能运行
- [ ] 用 1 对测试图验证
- [ ] 输出格式符合规范
- [ ] 所有工具都有 status 字段

---

### **窗口 2：Phase C Judge 增强**

**上下文文档**：`CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md`

**任务**：
1. 修改 `judge_crop()` 函数签名
2. 实现 3 个辅助函数（`get_relevant_*`）
3. 根据 dp_category 选择工具证据
4. 构建增强的 prompt

**输出**：增强的 `judge_crop()` 函数

**依赖**：窗口 1（需要知道输出格式）

**预计时间**：2 小时

**验收标准**：
- [ ] 新参数都能接收
- [ ] 后向兼容（不传工具证据也能运行）
- [ ] prompt 正确包含工具证据
- [ ] 3 个测试场景通过

---

### **窗口 3：Phase D 聚合逻辑**

**上下文文档**：`CONTEXT_WINDOW_3_AGGREGATOR_HEP.md`

**任务**：
1. 实现 `aggregate_hep()` 函数
2. 实现 H→E→P 三层判断
3. 处理 Unknown 情况
4. 处理 E/P 为 None 的情况

**输出**：`aggregate_hep()` 函数

**依赖**：无（相对独立）

**预计时间**：1.5 小时

**验收标准**：
- [ ] 5 个测试用例全部通过
- [ ] 边界情况处理正确
- [ ] 输出格式符合规范

---

### **窗口 4：主函数集成**（最后）

**上下文文档**：`CONTEXT_WINDOW_4_MAIN_INTEGRATION.md`

**任务**：
1. 修改 `judge_one()` 函数
2. 在 Phase B 调用新工具
3. 在 Phase C 传递工具证据
4. 在 Phase D 使用新聚合
5. 处理配准失败的 fallback

**输出**：完整的 `judge_one()` v7

**依赖**：窗口 1、2、3 全部完成

**预计时间**：2 小时

**验收标准**：
- [ ] 完整流程能运行
- [ ] 配准失败时有 fallback
- [ ] 4 个测试用例通过
- [ ] 与 v6 对比测试

---

## 🚀 开发流程

### 阶段 1：窗口 1 + 窗口 3 并行（最优先）

**窗口 1 和窗口 3 可以同时开始**，因为它们相互独立。

#### 窗口 1 开发者：
```bash
# 1. 打开新窗口
cd /path/to/project

# 2. 读取上下文
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md

# 3. 创建文件
touch rubric_learning_v7/tools/batch_alignment.py
touch rubric_learning_v7/tools/batch_visualization.py
touch rubric_learning_v7/tools/batch_signals.py
touch rubric_learning_v7/tools/batch_rois.py

# 4. 实现函数（按文档中的示例）
# 5. 测试
python -m pytest rubric_learning_v7/tools/test_batch_tools.py
```

#### 窗口 3 开发者：
```bash
# 1. 打开新窗口
cd /path/to/project

# 2. 读取上下文
cat rubric_learning_v7/CONTEXT_WINDOW_3_AGGREGATOR_HEP.md

# 3. 创建文件
touch rubric_learning_v7/orchestrator/aggregator_hep.py

# 4. 实现函数（按文档中的示例）
# 5. 测试
python -m pytest rubric_learning_v7/orchestrator/test_aggregator_hep.py
```

#### 我（监督者）：
- 在主窗口待命
- 回答窗口 1、3 的问题
- 检查输出格式是否一致

---

### 阶段 2：窗口 2 开始（等窗口 1 完成输出格式）

**前置条件**：窗口 1 的输出格式确定

#### 窗口 2 开发者：
```bash
# 1. 打开新窗口
cd /path/to/project

# 2. 读取上下文
cat rubric_learning_v7/CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md  # 了解输入格式

# 3. 备份旧版本
cp rubric_learning_v7/tools/mllm_crop_judge.py \
   rubric_learning_v7/tools/mllm_crop_judge_v6_backup.py

# 4. 修改函数（按文档中的示例）
# 5. 测试
python -m pytest rubric_learning_v7/tools/test_mllm_crop_judge.py
```

---

### 阶段 3：窗口 4 集成（最后）

**前置条件**：窗口 1、2、3 全部完成

#### 窗口 4 开发者：
```bash
# 1. 打开新窗口
cd /path/to/project

# 2. 读取上下文
cat rubric_learning_v7/CONTEXT_WINDOW_4_MAIN_INTEGRATION.md
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md
cat rubric_learning_v7/CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md
cat rubric_learning_v7/CONTEXT_WINDOW_3_AGGREGATOR_HEP.md

# 3. 备份旧版本
cp rubric_learning_v7/orchestrator/judge_one.py \
   rubric_learning_v7/orchestrator/judge_one_v6_backup.py

# 4. 修改函数（按文档中的示例）
# 5. 集成测试
python -m pytest rubric_learning_v7/orchestrator/test_judge_one.py
```

---

## 📋 检查清单

### 窗口 1 完成标准
- [ ] 4 个批量函数文件已创建
- [ ] 每个函数都能运行（至少 happy path）
- [ ] 输出格式统一（status, result/value, confidence）
- [ ] 用 1 对测试图验证过
- [ ] 错误处理正确（try-except）
- [ ] 并行执行正常（ThreadPoolExecutor）

### 窗口 2 完成标准
- [ ] `judge_crop()` 函数签名已修改
- [ ] 3 个辅助函数已实现（get_relevant_*）
- [ ] 后向兼容测试通过
- [ ] 完整工具证据测试通过
- [ ] 部分工具失败测试通过
- [ ] prompt 正确包含工具证据

### 窗口 3 完成标准
- [ ] `aggregate_hep()` 函数已实现
- [ ] 5 个测试用例全部通过
- [ ] 边界情况处理正确（E/P 为 None）
- [ ] 输出格式符合规范
- [ ] docstring 完整

### 窗口 4 完成标准
- [ ] `judge_one()` 函数已修改
- [ ] Phase B 调用新工具
- [ ] Phase C 传递工具证据
- [ ] Phase D 使用新聚合
- [ ] 配准失败有 fallback
- [ ] 4 个测试用例通过
- [ ] 与 v6 对比测试完成

---

## 🔧 工具和资源

### 测试图像
```bash
# 准备测试图像对
src_test="/path/to/test_src.jpg"
tgt_test="/path/to/test_tgt.jpg"

# 准备无法配准的图像对（用于测试 fallback）
src_fail="/path/to/completely_different_1.jpg"
tgt_fail="/path/to/completely_different_2.jpg"
```

### 调试命令
```python
# 窗口 1 调试
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
results = run_alignment_tools(src_test, tgt_test, 'auto')
print(results.keys())
print(results['best_method'])

# 窗口 2 调试
from rubric_learning_v7.tools.mllm_crop_judge import judge_crop
verdict = judge_crop(src_crop, tgt_crop, 'DP5_person', '肤色变白', 
                     cv2_stats, visualization_results=viz_results)
print(verdict)

# 窗口 3 调试
from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep
aggregated = aggregate_hep(per_roi_verdicts)
print(aggregated)

# 窗口 4 调试
from rubric_learning_v7.orchestrator.judge_one import judge_one
result = judge_one('test_001', 'edit', '微笑', src_test, tgt_test, verbose=True)
print(result['aggregated'])
```

---

## 📖 参考文档

### 设计文档
- **完整设计**：`NEW_DP_WORKFLOW_DESIGN.md`（1622 行）
- **总结文档**：`NEW_DP_WORKFLOW_SUMMARY.md`

### 窗口上下文
- **窗口 1**：`CONTEXT_WINDOW_1_PHASE_B_TOOLS.md`
- **窗口 2**：`CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md`
- **窗口 3**：`CONTEXT_WINDOW_3_AGGREGATOR_HEP.md`
- **窗口 4**：`CONTEXT_WINDOW_4_MAIN_INTEGRATION.md`

### 旧代码参考
- **旧 DP v6**：`rubric_learning_v6/orchestrator/judge_one.py`
- **工具注册表**：`tools/COMPLETE_TOOL_REGISTRY.md`

---

## 🐛 常见问题

### Q1: 窗口 1 的工具都在哪里？
**A**: 在 `tools/COMPLETE_TOOL_REGISTRY.md` 中列出。每个工具都已实现。

### Q2: 如果配准失败怎么办？
**A**: 窗口 4 会处理 fallback。可视化和信号工具会返回空字典，Judge 退化到 v6 行为。

### Q3: 如何测试后向兼容？
**A**: 不传新参数，调用 `judge_crop()`，应该能正常运行。

### Q4: E/P 为 None 合法吗？
**A**: 合法。如果没有 modify 检查项，E 为 None；没有 keep 检查项，P 为 None。

### Q5: 如何并行开发窗口 1 和 3？
**A**: 它们互相独立。窗口 1 处理工具调用，窗口 3 处理聚合逻辑，没有交集。

---

## ✅ 最终验收

### 集成测试（所有窗口完成后）

```python
# 测试 1: 完整流程
result = judge_one('test_001', 'edit_face_attribute', '让这个人微笑',
                   src_test, tgt_test, verbose=True)
assert result['aggregated']['verdict'] in ['pass', 'fail', 'unknown']

# 测试 2: 配准失败
result = judge_one('test_002', 'edit', 'xxx', src_fail, tgt_fail)
assert result['tool_results']['alignment']['best_method'] is None
assert result['aggregated']['verdict'] in ['pass', 'fail', 'unknown']

# 测试 3: 与 v6 对比
result_v6 = judge_one_v6('test_003', 'edit', '微笑', src_test, tgt_test)
result_v7 = judge_one('test_003', 'edit', '微笑', src_test, tgt_test)
print(f"v6: {result_v6['aggregated']}")
print(f"v7: {result_v7['aggregated']}")

# 测试 4: 性能
import time
start = time.time()
result = judge_one('test_004', 'edit', '微笑', src_test, tgt_test)
elapsed = time.time() - start
print(f"Total time: {elapsed:.2f}s")
print(f"Phase B time: {result.get('timings', {}).get('phase_b', 'N/A')}")
```

---

## 🎉 完成后

1. **更新文档**
   - 在 `NEW_DP_WORKFLOW_DESIGN.md` 中标记"已实现"
   - 更新 `tools/COMPLETE_TOOL_REGISTRY.md`

2. **性能测试**
   - 对 6 个候选运行完整流程
   - 记录每个阶段的耗时
   - 对比 v6 和 v7 的准确性

3. **下一步**
   - A 轮人工验证（如果需要）
   - 或者直接对 290 张候选运行批量测试

---

**祝开发顺利！有问题随时在主窗口找我！** 🚀
