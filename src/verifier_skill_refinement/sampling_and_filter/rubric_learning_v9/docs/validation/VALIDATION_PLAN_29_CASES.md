# 🎯 29 Case 验证计划

**状态**：准备就绪  
**日期**：2026-09-14

---

## ✅ 当前状态

### 代码完成情况
- ✅ 窗口 1-5 全部完成
- ✅ 所有测试通过（57+ 个测试）
- ✅ 新 DP v7 代码完整

### 测试数据
- ✅ 29 个 case 已加载
- ✅ 每个 case 有 10 个候选图像
- ✅ 所有文件都存在（290 张图像）

### Case 统计
```
总 case 数: 29
文件完整率: 100%

Op 分布:
  - 空（未标注）: 17 (58.6%)
  - pose_action: 5 (17.2%)
  - face_edit: 3 (10.3%)
  - age_gender: 2 (6.9%)
  - stylize_preserve_id: 2 (6.9%)

指令长度:
  - 平均: 293 字符
  - 范围: 39-1066 字符

候选数量:
  - 每个 case: 10 个候选
```

---

## ❌ 当前问题

### 导入路径问题

`orchestrator/judge_one.py` 使用了相对导入：

```python
from ..tools.mllm_roi_detect import detect_rois
from ..tools.batch_alignment import run_alignment_tools
# ... 其他相对导入
```

**错误**：
```
ImportError: attempted relative import beyond top-level package
```

**原因**：
- `judge_one.py` 被作为模块直接导入
- 但它使用了相对导入（`..tools`）
- Python 认为它不在包内

---

## 🔧 解决方案

### 方案 1：修改导入语句（推荐，最简单）

将 `orchestrator/judge_one.py` 中的所有相对导入改为绝对导入：

**修改前**：
```python
from ..tools.mllm_roi_detect import detect_rois
from ..tools.batch_alignment import run_alignment_tools
from ..tools.batch_visualization import run_visualization_tools
```

**修改后**：
```python
from tools.mllm_roi_detect import detect_rois
from tools.batch_alignment import run_alignment_tools
from tools.batch_visualization import run_visualization_tools
```

### 方案 2：创建包结构

在 `rubric_learning_v7/` 下创建 `__init__.py`：

```bash
touch __init__.py
touch orchestrator/__init__.py
touch tools/__init__.py
```

然后修改导入：
```python
from rubric_learning_v7.tools.mllm_roi_detect import detect_rois
```

### 方案 3：添加到 PYTHONPATH

```bash
export PYTHONPATH="/path/to/sampling_and_filter:$PYTHONPATH"
cd rubric_learning_v7
python scripts/validate_v7_on_29_cases.py
```

---

## 🎯 推荐的下一步

### 步骤 1：快速修复导入（5 分钟）

检查 `orchestrator/judge_one.py` 的导入语句，如果使用了相对导入，改为绝对导入。

**需要检查的文件**：
- `orchestrator/judge_one.py`
- `orchestrator/aggregator_hep.py`
- `tools/mllm_crop_judge.py`
- `tools/batch_*.py`
- `tools/roi_detection/refine_roi_pairwise.py`

### 步骤 2：运行快速测试（5 分钟）

测试 1 个 case，确保流程正常：

```python
# test_single_case.py
import sys
sys.path.insert(0, '.')

from orchestrator.judge_one import judge_one

result = judge_one(
    uid='test_case_1',
    op='face_edit',
    instruction='让这个人微笑',
    src_path='data/source.jpg',
    tgt_path='data/target.jpg',
    verbose=True,
)

print(f"判决: {result['aggregated']['verdict']}")
print(f"E: {result['aggregated'].get('E')}")
print(f"P: {result['aggregated'].get('P')}")
```

### 步骤 3：运行 29 个 case 验证（30-60 分钟）

```bash
python scripts/validate_v7_on_29_cases.py --limit 5  # 先测试 5 个
python scripts/validate_v7_on_29_cases.py  # 测试全部 29 个
```

### 步骤 4：分析结果

检查：
1. **判决分布**：pass/fail/unknown 的比例
2. **E/P 分数**：编辑质量和保持质量的分布
3. **工具使用**：哪些工具最常用、哪些最常失败
4. **ROI 精配准**：精配准的成功率

### 步骤 5：对比 v6 和 v7（可选）

如果有 v6 的结果，对比：
- 判决是否更准确
- E/P 分数是否合理
- 工具证据是否有帮助

---

## 📊 预期结果

### 成功标准

1. **运行成功率**：> 95%（至少 27/29 个 case 能运行）
2. **判决合理性**：
   - pass 的图像确实编辑得好
   - fail 的图像确实有问题
   - E/P 分数能区分编辑质量和保持质量
3. **工具使用**：
   - 配准成功率 > 80%
   - 可视化生成成功率 > 90%
   - ROI 精配准成功率 > 70%

### 可能的问题

1. **配准失败**：某些图像无法配准（完全不同的场景）
   - 预期：会 fallback，不影响 Judge
2. **MLLM 调用失败**：API 限流或错误
   - 预期：需要重试机制
3. **判决不符合预期**：某些 case 的判决可能不合理
   - 预期：需要调整阈值或工具选择

---

## 💡 验证重点

### 关注这些 case

根据 Op 类型，重点关注：

#### 1. face_edit（3 个 case）
- Case 1: pico_sft_229964_v0 - 微笑表情
- Case 4: pico_sft_231245_v0 - 加强微笑
- Case 15: pico_pref_47760_v0 - 微笑表情

**预期**：
- E 分数应该高（表情编辑成功）
- P 分数应该高（背景、肤色保持）
- 人脸距离应该小（身份保持）

#### 2. age_gender（2 个 case）
- Case 3: pico_sft_237014_v0 - 婴儿 → 年轻女性
- Case 7: pico_sft_232252_v0 - 年轻女性 → 50 岁男性

**预期**：
- E 分数可能低（大幅度变化）
- P 分数应该关注背景和姿势
- 人脸距离会大（身份变了）

#### 3. pose_action（5 个 case）
- Case 5, 6, 8, 12, 13 - 各种姿势调整

**预期**：
- ROI 精配准很重要（姿势变化导致 bbox 变化）
- 空间关系检查（DP6_spatial）
- Canny、SIFT 可视化应该有帮助

#### 4. stylize_preserve_id（2 个 case）
- Case 11, 16 - 轻度卡通化

**预期**：
- E 分数中等（风格化效果）
- P 分数高（身份保持）
- LPIPS 信号应该有变化

---

## 🚀 立即行动

### 现在就做（10 分钟）

1. **检查导入**：
   ```bash
   grep -r "from \.\." orchestrator/ tools/
   ```
   
2. **修复导入**（如果有相对导入）：
   - 将 `..tools` 改为 `tools`
   - 将 `..orchestrator` 改为 `orchestrator`

3. **测试导入**：
   ```bash
   python -c "from orchestrator.judge_one import judge_one; print('✅ 导入成功')"
   ```

### 然后做（60 分钟）

4. **运行验证脚本**：
   ```bash
   python scripts/validate_v7_on_29_cases.py --limit 5
   ```

5. **分析结果**：
   - 检查 `validation_results.jsonl`
   - 看判决是否合理
   - 看工具使用情况

6. **调整和优化**：
   - 如果某些工具经常失败，调查原因
   - 如果判决不合理，检查 E/P 阈值
   - 如果 ROI 精配准效果不好，调整置信度阈值

---

**状态**：✅ 准备就绪，等待修复导入问题后开始验证！
