# 🚀 窗口 4：主函数集成 - 开始提示词

## 📋 任务概述

你正在实现**窗口 4：主函数集成**

**目标**：将窗口 1、2、3、5 的所有改动集成到 `judge_one()` 主函数中

**前置条件**：
- ✅ 窗口 1 完成（Phase B 工具批量调用）
- ✅ 窗口 2 完成（Judge 增强）
- ✅ 窗口 3 完成（H→E→P 聚合）
- ✅ 窗口 5 完成（ROI 精配准）

---

## 🎯 核心任务

修改文件：`orchestrator/judge_one.py`

### 当前状态（旧版 v6）
```python
def judge_one(...):
    # Phase A: ROI Detection
    rois = detect_rois(...)
    
    # Phase A.5: Classifier
    expanded_rois = expand_subrois(...)
    
    # Phase B: 只有基础 CV2
    baseline = compute_baseline_stats(...)
    
    # Phase C: Judge（输入简单）
    for roi in expanded_rois:
        crop_src = crop_by_bbox_1000(...)
        crop_tgt = crop_by_bbox_1000(...)
        cv2_stats = measure_pair(...)
        verdict = judge_crop(src_crop, tgt_crop, ..., cv2_stats)
        per_roi_verdicts.append(verdict)
    
    # Phase D: 旧的 min_score 聚合
    aggregated = aggregate_v6(per_roi_verdicts)
    
    return {'per_roi_verdicts': per_roi_verdicts, 'aggregated': aggregated}
```

### 目标状态（新版 v7）
```python
def judge_one(...):
    # Phase A: ROI Detection（不变）
    rois = detect_rois(...)
    
    # Phase A.5: Classifier（不变）
    expanded_rois = expand_subrois(...)
    
    # ===== Phase B: 工具证据生成（增强！）=====
    # B.1: 配准
    alignment_results = run_alignment_tools(...)
    
    # B.2: 可视化
    visualization_results = run_visualization_tools(...)
    
    # B.3: 客观信号
    signal_results = run_signal_tools(...)
    
    # B.4: ROI 工具
    roi_results = run_roi_tools(...)
    
    # B.5: ROI 精配准（新增！）
    roi_refined = refine_roi_pairwise(...)
    
    # B.6: 基础 CV2
    baseline = compute_baseline_stats(...)
    
    # ===== Phase C: Judge（输入增强！）=====
    for i, roi in enumerate(expanded_rois):
        # 使用精配准的 bbox（如果可用）
        refined = roi_refined.get(f'roi_{i}', {})
        if refined.get('status') == 'success' and refined.get('confidence', 0) > 0.7:
            tgt_bbox = refined['refined_tgt_bbox']
        else:
            tgt_bbox = roi.tgt_bbox
        
        crop_src = crop_by_bbox_1000(..., roi.src_bbox)
        crop_tgt = crop_by_bbox_1000(..., tgt_bbox)
        cv2_stats = measure_pair(...)
        
        # 传递工具证据
        verdict = judge_crop(
            src_crop, tgt_crop, ..., cv2_stats,
            alignment_results=alignment_results,
            visualization_results=visualization_results,
            signal_results=signal_results,
            roi_results=roi_results,
        )
        per_roi_verdicts.append(verdict)
    
    # Phase C.5-C.7: Overrides（不变）
    apply_op_overrides(...)
    
    # ===== Phase D: 新的 H→E→P 聚合（改变！）=====
    aggregated = aggregate_hep(per_roi_verdicts)
    
    return {
        'per_roi_verdicts': per_roi_verdicts,
        'aggregated': aggregated,
        'tool_results': {
            'alignment': alignment_results,
            'visualization': visualization_results,
            'signals': signal_results,
            'rois': roi_results,
            'roi_refined': roi_refined,
        }
    }
```

---

## 📖 参考文档

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v7

# 主要文档
cat CONTEXT_WINDOW_4_MAIN_INTEGRATION.md | less

# 窗口 1、2、3、5 的接口
cat tools/batch_alignment.py | grep -A 10 "def run_alignment_tools"
cat tools/mllm_crop_judge.py | grep -A 20 "def judge_crop"
cat orchestrator/aggregator_hep.py | grep -A 10 "def aggregate_hep"
cat tools/roi_detection/refine_roi_pairwise.py | grep -A 10 "def refine_roi_pairwise"
```

---

## 🛠️ 实现步骤

### 步骤 1：备份旧版本
```bash
cd orchestrator
cp judge_one.py judge_one_v6_backup.py
```

### 步骤 2：添加导入
```python
# 在文件开头添加
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
from rubric_learning_v7.tools.batch_signals import run_signal_tools
from rubric_learning_v7.tools.batch_rois import run_roi_tools
from rubric_learning_v7.tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise
from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep
```

### 步骤 3：修改 Phase B

#### 原代码（v6）
```python
# Phase B: CV2 Measurement
baseline = compute_baseline_stats(src_path, tgt_path)
```

#### 新代码（v7）
```python
# Phase B: 工具证据生成
if verbose:
    print(f"[{uid}] Phase B: Tool Evidence Generation...")

# B.0: 任务类型判断
task_type = classify_task_type(src_path, tgt_path, instruction, op)

# B.1: 配准工具
alignment_results = run_alignment_tools(src_path, tgt_path, task_type)

# B.2-B.4: 其他工具（依赖配准）
if alignment_results.get('best_method'):
    best = alignment_results[alignment_results['best_method']]
    visualization_results = run_visualization_tools(
        best['aligned_src'], 
        best['aligned_tgt']
    )
    signal_results = run_signal_tools(
        best['aligned_src'], 
        best['aligned_tgt']
    )
else:
    # 配准失败的 fallback
    if verbose:
        print(f"[{uid}] WARNING: Alignment failed, skipping viz/signals")
    visualization_results = {}
    signal_results = {}

roi_results = run_roi_tools(src_path, tgt_path)

# B.5: ROI 精配准（新增！）
roi_refined = refine_roi_pairwise(
    rois=expanded_rois,
    src_img=src_path,
    tgt_img=tgt_path,
    global_alignment=alignment_results,
)

# B.6: 基础 CV2
baseline = compute_baseline_stats(src_path, tgt_path)
```

### 步骤 4：修改 Phase C

#### 原代码（v6）
```python
for roi in expanded_rois:
    crop_src = crop_by_bbox_1000(src_path, roi.bbox)
    crop_tgt = crop_by_bbox_1000(tgt_path, roi.bbox)
    cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
    
    verdict = judge_crop(
        src_crop=crop_src,
        tgt_crop=crop_tgt,
        dp_category=roi.dp_category,
        hypothesis=roi.hypothesis,
        cv2_stats=cv2_stats,
        engine=judge_engine,
    )
    per_roi_verdicts.append(verdict)
```

#### 新代码（v7）
```python
for i, roi in enumerate(expanded_rois):
    if verbose:
        print(f"[{uid}] Judging ROI {i+1}/{len(expanded_rois)}: {roi.dp_category}")
    
    # 使用精配准的 bbox（如果可用且可信）
    refined = roi_refined.get(f'roi_{i}', {})
    if refined.get('status') == 'success' and refined.get('confidence', 0) > 0.7:
        src_bbox = refined['refined_src_bbox']
        tgt_bbox = refined['refined_tgt_bbox']
        if verbose:
            print(f"[{uid}]   Using refined bbox (conf={refined['confidence']:.2f})")
    else:
        src_bbox = roi.src_bbox
        tgt_bbox = roi.tgt_bbox
    
    crop_src = crop_by_bbox_1000(src_path, src_bbox)
    crop_tgt = crop_by_bbox_1000(tgt_path, tgt_bbox)
    cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
    
    verdict = judge_crop(
        src_crop=crop_src,
        tgt_crop=crop_tgt,
        dp_category=roi.dp_category,
        hypothesis=roi.hypothesis,
        cv2_stats=cv2_stats,
        # ===== 新增参数 =====
        alignment_results=alignment_results,
        visualization_results=visualization_results,
        signal_results=signal_results,
        roi_results=roi_results,
        engine=judge_engine,
    )
    per_roi_verdicts.append(verdict)
```

### 步骤 5：修改 Phase D

#### 原代码（v6）
```python
# Phase D: Aggregate
aggregated = aggregate_v6(per_roi_verdicts)
```

#### 新代码（v7）
```python
# Phase D: Aggregate
if verbose:
    print(f"[{uid}] Phase D: Aggregate...")

if use_hep_aggregation:
    aggregated = aggregate_hep(per_roi_verdicts)
else:
    # 使用旧的 min_score 逻辑（用于对比）
    aggregated = aggregate_v6(per_roi_verdicts)

if verbose:
    print(f"[{uid}] Final verdict: {aggregated['verdict']}")
```

### 步骤 6：修改返回值

#### 原代码（v6）
```python
return {
    'per_roi_verdicts': per_roi_verdicts,
    'aggregated': aggregated,
}
```

#### 新代码（v7）
```python
return {
    'per_roi_verdicts': per_roi_verdicts,
    'aggregated': aggregated,
    'tool_results': {
        'task_type': task_type,
        'alignment': alignment_results,
        'visualization': visualization_results,
        'signals': signal_results,
        'rois': roi_results,
        'roi_refined': roi_refined,
    },
}
```

---

## ⚠️ 注意事项

### 1. 配准失败的 Fallback

如果 Phase B.1 配准失败，后续工具无法运行：

```python
if alignment_results.get('best_method'):
    # 正常流程
    best = alignment_results[alignment_results['best_method']]
    visualization_results = run_visualization_tools(...)
    signal_results = run_signal_tools(...)
else:
    # Fallback：配准失败
    visualization_results = {}
    signal_results = {}
    # Judge 仍然可以工作（只是没有工具证据）
```

### 2. 性能优化（可选）

Phase B 的工具可以进一步并行：

```python
from concurrent.futures import ThreadPoolExecutor

# 配准（必须先完成）
alignment_results = run_alignment_tools(...)

if alignment_results.get('best_method'):
    best = alignment_results[alignment_results['best_method']]
    
    # 可视化、信号、ROI 全并行
    with ThreadPoolExecutor(max_workers=3) as executor:
        f_viz = executor.submit(run_visualization_tools, best['aligned_src'], best['aligned_tgt'])
        f_sig = executor.submit(run_signal_tools, best['aligned_src'], best['aligned_tgt'])
        f_roi = executor.submit(run_roi_tools, src_path, tgt_path)
        
        visualization_results = f_viz.result()
        signal_results = f_sig.result()
        roi_results = f_roi.result()
```

### 3. 向后兼容（可选）

添加参数控制是否使用新功能：

```python
def judge_one(
    ...,
    use_hep_aggregation=True,  # 是否使用 H→E→P 聚合
    use_enhanced_tools=True,   # 是否使用增强工具
    use_roi_refinement=True,   # 是否使用 ROI 精配准
    verbose=False,
):
    if use_enhanced_tools:
        # 运行 Phase B 增强工具
    else:
        # 只运行基础 CV2
    
    if use_hep_aggregation:
        aggregated = aggregate_hep(...)
    else:
        aggregated = aggregate_v6(...)
```

---

## 🧪 测试用例

### 测试 1：完整流程（Happy Path）
```python
result = judge_one(
    uid='test_001',
    op='edit_face_attribute',
    instruction='让这个人微笑',
    src_path='/path/to/src.jpg',
    tgt_path='/path/to/tgt.jpg',
    engine='gpt-6-astra',
    verbose=True,
)

# 检查输出
assert 'per_roi_verdicts' in result
assert 'aggregated' in result
assert 'tool_results' in result

# 检查工具结果
assert 'alignment' in result['tool_results']
assert 'visualization' in result['tool_results']
assert 'signals' in result['tool_results']
assert 'rois' in result['tool_results']
assert 'roi_refined' in result['tool_results']

# 检查聚合结果
assert result['aggregated']['verdict'] in ['pass', 'fail', 'unknown']
if result['aggregated']['verdict'] != 'unknown':
    assert 'E' in result['aggregated']
    assert 'P' in result['aggregated']
```

### 测试 2：配准失败
```python
# 用完全不同的两张图测试
result = judge_one(
    ...,
    src_path='completely_different_1.jpg',
    tgt_path='completely_different_2.jpg',
)

# 应该能完成，但工具证据为空
assert result['tool_results']['alignment']['best_method'] is None
assert result['tool_results']['visualization'] == {}
assert result['tool_results']['signals'] == {}

# Judge 应该仍能工作（退化到 v6 行为）
assert result['aggregated']['verdict'] in ['pass', 'fail', 'unknown']
```

### 测试 3：与 v6 对比
```python
# 用相同的输入跑 v6 和 v7
result_v6 = judge_one_v6('test_003', 'edit', '微笑', src, tgt)
result_v7 = judge_one('test_003', 'edit', '微笑', src, tgt)

# 对比 ROI 数量（应该一样）
assert len(result_v6['per_roi_verdicts']) == len(result_v7['per_roi_verdicts'])

# 对比 verdict（可能不一样，因为有更多证据）
print(f"v6 verdict: {result_v6['aggregated']['verdict']}")
print(f"v7 verdict: {result_v7['aggregated']['verdict']}")
```

### 测试 4：性能
```python
import time

start = time.time()
result = judge_one('test_004', 'edit', '微笑', src, tgt)
elapsed = time.time() - start

print(f"Total time: {elapsed:.2f}s")
# Phase B 应该 < 5 秒（并行执行）
```

---

## ✅ 验收标准

### 代码质量
- [ ] 导入语句已添加
- [ ] Phase B 已增强（调用 6 个工具）
- [ ] Phase C 已修改（传递工具证据 + 使用精配准 bbox）
- [ ] Phase D 已修改（使用 aggregate_hep）
- [ ] 返回值已增强（包含 tool_results）
- [ ] 配准失败有 fallback

### 功能正确性
- [ ] 测试 1 通过（完整流程）
- [ ] 测试 2 通过（配准失败）
- [ ] 测试 3 通过（与 v6 对比）
- [ ] 测试 4 通过（性能测试）

### 文档
- [ ] docstring 更新
- [ ] 添加参数说明（use_hep_aggregation 等）
- [ ] 添加使用示例

---

## 🏁 完成后

在主窗口报告：
```
窗口 4 完成报告：
- ✅ judge_one() 函数已修改
- ✅ Phase B 调用 6 个新工具
- ✅ Phase C 传递工具证据 + 使用精配准 bbox
- ✅ Phase D 使用 aggregate_hep
- ✅ 配准失败有 fallback
- ✅ 4 个测试用例通过
- ✅ 与 v6 对比测试完成
```

或者遇到的问题。

---

## 📞 需要帮助？

在主窗口问我：
- "如何处理配准失败的 fallback？"
- "如何集成窗口 5 的 ROI 精配准？"
- "测试用例怎么写？"
- "性能优化怎么做？"
- "完整流程测试失败了"

---

**现在可以开始了！这是最后一个窗口！** 🚀
