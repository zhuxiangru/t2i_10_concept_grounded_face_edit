# 快速启动清单

**开始时间**：__________  
**预计完成时间**：6-8 小时（4 个窗口并行）

---

## 🚀 立即开始

### 第 1 步：准备工作（5 分钟）

```bash
# 1. 确认当前目录
pwd
# 应该在：/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter

# 2. 检查所有上下文文档是否存在
ls -lh rubric_learning_v7/CONTEXT_WINDOW_*.md
# 应该看到 4 个文件

# 3. 准备测试图像（选择 1 对真实的 src/tgt）
export TEST_SRC="/path/to/test_src.jpg"
export TEST_TGT="/path/to/test_tgt.jpg"

# 4. 检查工具注册表
ls -lh rubric_learning_v7/tools/COMPLETE_TOOL_REGISTRY.md
```

---

## 📋 窗口开启顺序

### 🟢 立即开始（并行）

#### **窗口 1：Phase B 工具**
```bash
# 新建终端窗口
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter

# 阅读上下文
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md | less

# 开始实现
# 预计时间：2-3 小时
```

#### **窗口 3：聚合逻辑**
```bash
# 新建终端窗口
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter

# 阅读上下文
cat rubric_learning_v7/CONTEXT_WINDOW_3_AGGREGATOR_HEP.md | less

# 开始实现
# 预计时间：1.5-2 小时
```

---

### 🟡 等窗口 1 完成输出格式后（约 30 分钟后）

#### **窗口 2：Judge 增强**
```bash
# 新建终端窗口
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter

# 阅读上下文
cat rubric_learning_v7/CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md | less
cat rubric_learning_v7/CONTEXT_WINDOW_1_PHASE_B_TOOLS.md | less  # 了解输入格式

# 开始实现
# 预计时间：2 小时
```

---

### 🔴 等所有窗口完成后

#### **窗口 4：主函数集成**
```bash
# 新建终端窗口
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter

# 阅读上下文
cat rubric_learning_v7/CONTEXT_WINDOW_4_MAIN_INTEGRATION.md | less

# 开始实现
# 预计时间：2 小时
```

---

## ✅ 检查点

### 检查点 1：窗口 1 输出格式确定（30 分钟）

窗口 1 开发者应该在 30 分钟内完成第一个函数（`run_alignment_tools`），并确定输出格式。

**验证**：
```python
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
results = run_alignment_tools($TEST_SRC, $TEST_TGT, 'auto')
print(results.keys())
# 应该看到：dict_keys(['aligned_sift_zoom', 'aligned_yunet_zoom', ..., 'best_method'])
print(results['best_method'])
# 应该看到一个方法名或 None
```

**此时可以开始窗口 2！**

---

### 检查点 2：窗口 1、3 完成（2 小时）

**窗口 1 验证**：
```python
# 4 个函数都能运行
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
from rubric_learning_v7.tools.batch_signals import run_signal_tools
from rubric_learning_v7.tools.batch_rois import run_roi_tools

alignment = run_alignment_tools($TEST_SRC, $TEST_TGT, 'auto')
print(f"✅ Alignment: {alignment['best_method']}")

if alignment['best_method']:
    best = alignment[alignment['best_method']]
    viz = run_visualization_tools(best['aligned_src'], best['aligned_tgt'])
    print(f"✅ Visualization: {len(viz)} tools")
    
    sig = run_signal_tools(best['aligned_src'], best['aligned_tgt'])
    print(f"✅ Signals: {len(sig)} tools")

roi = run_roi_tools($TEST_SRC, $TEST_TGT)
print(f"✅ ROI: {len(roi)} tools")
```

**窗口 3 验证**：
```python
from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep

# 测试 pass 情况
per_roi_verdicts = [
    {'dp_category': 'DP4_objects', 'verdict': 'authorized', 'score': 9, 
     'requirement_mode': 'modify', 'hep_usage': {'edit_quality': True}},
    {'dp_category': 'DP5_person', 'verdict': 'authorized', 'score': 8, 
     'requirement_mode': 'keep', 'hep_usage': {'preserve_quality': True}},
]
result = aggregate_hep(per_roi_verdicts)
print(f"✅ Aggregator: verdict={result['verdict']}, E={result['E']}, P={result['P']}")
assert result['verdict'] == 'pass'
```

---

### 检查点 3：窗口 2 完成（4 小时）

**验证**：
```python
from rubric_learning_v7.tools.mllm_crop_judge import judge_crop
import numpy as np

# 准备假数据
src_crop = np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8)
tgt_crop = np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8)
cv2_stats = {'ssim': 0.89, 'mse': 123, 'hist_corr': 0.92}

# 测试后向兼容（不传工具证据）
verdict1 = judge_crop(src_crop, tgt_crop, 'DP5_person', '肤色变白', cv2_stats)
print(f"✅ Judge (no tools): {verdict1.get('verdict', 'N/A')}")

# 测试完整工具证据
signal_results = {
    'similarity_color_rgb': {'status': 'success', 'value': 0.88, 
                             'interpretation': 'RGB 颜色相似度 88%'},
}
verdict2 = judge_crop(src_crop, tgt_crop, 'DP5_person', '肤色变白', cv2_stats,
                      signal_results=signal_results)
print(f"✅ Judge (with tools): {verdict2.get('verdict', 'N/A')}")
```

---

### 检查点 4：窗口 4 完成（6 小时）

**验证**：
```python
from rubric_learning_v7.orchestrator.judge_one import judge_one

# 完整流程测试
result = judge_one(
    uid='test_001',
    op='edit_face_attribute',
    instruction='让这个人微笑',
    src_path=$TEST_SRC,
    tgt_path=$TEST_TGT,
    verbose=True,
)

print(f"✅ Judge One Complete!")
print(f"  - ROI count: {len(result['per_roi_verdicts'])}")
print(f"  - Final verdict: {result['aggregated']['verdict']}")
print(f"  - E: {result['aggregated'].get('E', 'N/A')}")
print(f"  - P: {result['aggregated'].get('P', 'N/A')}")
print(f"  - Tools used: {list(result['tool_results'].keys())}")
```

---

## 📊 进度追踪

### 窗口 1：Phase B 工具
- [ ] `run_alignment_tools()` 实现
- [ ] `run_visualization_tools()` 实现
- [ ] `run_signal_tools()` 实现
- [ ] `run_roi_tools()` 实现
- [ ] 输出格式统一
- [ ] 测试通过

**完成时间**：__________

---

### 窗口 2：Judge 增强
- [ ] 函数签名修改
- [ ] `get_relevant_signals()` 实现
- [ ] `get_relevant_visualizations()` 实现
- [ ] `get_relevant_rois()` 实现
- [ ] 后向兼容测试
- [ ] 完整工具证据测试

**完成时间**：__________

---

### 窗口 3：聚合逻辑
- [ ] `aggregate_hep()` 实现
- [ ] Hard Gate 测试
- [ ] Edit Quality 测试
- [ ] Preserve Quality 测试
- [ ] Unknown 测试
- [ ] Pass 测试

**完成时间**：__________

---

### 窗口 4：主函数集成
- [ ] Phase B 工具调用
- [ ] Phase C 工具证据传递
- [ ] Phase D 新聚合
- [ ] 配准失败 fallback
- [ ] 完整流程测试
- [ ] 与 v6 对比

**完成时间**：__________

---

## 🐛 遇到问题？

### 问题：窗口 1 找不到某个工具
**解决**：
```bash
# 检查工具是否在注册表中
grep "tool_name" rubric_learning_v7/tools/COMPLETE_TOOL_REGISTRY.md

# 如果找不到，可能需要先实现这个工具
# 或者先 mock 一个假的实现
```

### 问题：窗口 2 不知道如何构建 prompt
**解决**：
```bash
# 参考旧版本
cat rubric_learning_v6/tools/mllm_crop_judge.py | grep -A 20 "def judge_crop"

# 或者参考窗口 2 的上下文文档中的示例
```

### 问题：窗口 3 测试不通过
**解决**：
```bash
# 打印详细信息
python -m pytest rubric_learning_v7/orchestrator/test_aggregator_hep.py -v -s

# 或者在函数中加 print 调试
```

### 问题：窗口 4 配准失败导致崩溃
**解决**：
```python
# 检查是否有 fallback
if alignment_results.get('best_method'):
    # 正常流程
else:
    # fallback：visualization_results = {}, signal_results = {}
```

---

## 📞 主窗口（监督者）联系方式

在主窗口问我：
- "窗口 1 的输出格式对吗？"
- "窗口 2 的 prompt 构建逻辑对吗？"
- "窗口 3 的测试用例通过了，但结果不符合预期"
- "窗口 4 集成时遇到了 XXX 错误"

我会：
- 检查你的代码
- 给出建议
- 协调不同窗口之间的接口

---

## 🎉 全部完成后

```bash
# 1. 运行完整测试
python -m pytest rubric_learning_v7/ -v

# 2. 性能测试（对 6 个候选）
python -m rubric_learning_v7.scripts.batch_test_candidates \
    --manifest candidate_groups_all.jsonl \
    --limit 6 \
    --output test_results.jsonl

# 3. 对比 v6 和 v7
python -m rubric_learning_v7.scripts.compare_v6_v7 \
    --test-results test_results.jsonl

# 4. 更新文档
echo "✅ 实现完成" >> rubric_learning_v7/NEW_DP_WORKFLOW_DESIGN.md
```

---

**现在可以开始了！祝顺利！** 🚀

**时间规划**：
- 窗口 1 + 3：并行，约 2-3 小时
- 窗口 2：依赖窗口 1，约 2 小时
- 窗口 4：依赖所有，约 2 小时
- **总计**：6-8 小时（如果顺利）
