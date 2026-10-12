# 窗口 4：主函数集成

**任务**：修改 `judge_one()` 主函数，集成所有改动  
**优先级**：低（最后，依赖窗口 1、2、3）  
**依赖**：窗口 1（工具批量调用）、窗口 2（Judge 增强）、窗口 3（聚合逻辑）  
**预计工作量**：中等

---

## 📋 任务清单

### 修改 `judge_one()` 函数
- **文件**：`rubric_learning_v7/orchestrator/judge_one.py`
- **目标**：在 Phase B 调用新工具，在 Phase C 传递工具证据，在 Phase D 使用新聚合

---

## 🔄 修改前后对比

### 旧版本（v6）

```python
def judge_one(uid, op, instruction, src_path, tgt_path, engine=None, ...):
    """Phase A → A.5 → B → C → C.5-C.7 → D"""
    
    # Phase A: ROI Detection
    rois = detect_rois(src_path, tgt_path, instruction, op, ...)
    
    # Phase A.5: Classifier
    classify_results = classify_rois_batch(src_path, rois, instruction, ...)
    expanded_rois = expand_subrois(rois, classify_results)
    
    # Phase B: CV2 Measurement（只有基础工具）
    baseline = compute_baseline_stats(src_path, tgt_path)
    
    # Phase C: Judge
    per_roi_verdicts = []
    for roi in expanded_rois:
        crop_src = crop_by_bbox_1000(src_path, roi.bbox)
        crop_tgt = crop_by_bbox_1000(tgt_path, roi.bbox)
        cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
        
        verdict = judge_crop(
            src_crop=crop_src,
            tgt_crop=crop_tgt,
            dp_category=roi.dp_category,
            hypothesis=roi.hypothesis,
            cv2_stats=cv2_stats,  # 只有 CV2 统计
        )
        per_roi_verdicts.append(verdict)
    
    # Phase C.5-C.7: Overrides/Arbiter/Spatial
    apply_op_overrides(per_roi_verdicts, ...)
    apply_arbiter(per_roi_verdicts, ...)
    run_spatial_verification(per_roi_verdicts, ...)
    
    # Phase D: Aggregate（旧的 min_score 逻辑）
    aggregated = aggregate_v6(per_roi_verdicts)
    
    return {
        'per_roi_verdicts': per_roi_verdicts,
        'aggregated': aggregated,
    }
```

---

### 新版本（v7）

```python
def judge_one(uid, op, instruction, src_path, tgt_path, engine=None, ...):
    """Phase A → A.5 → B（增强）→ C（增强）→ C.5-C.7 → D（新逻辑）"""
    
    # Phase A: ROI Detection（和 v6 一样）
    rois = detect_rois(src_path, tgt_path, instruction, op, ...)
    
    # Phase A.5: Classifier（和 v6 一样）
    classify_results = classify_rois_batch(src_path, rois, instruction, ...)
    expanded_rois = expand_subrois(rois, classify_results)
    
    # ===== Phase B: 工具证据生成（❗️增强❗️）=====
    
    # B.0: 任务类型判断
    task_type = classify_task_type(src_path, tgt_path, instruction, op)
    
    # B.1: 配准工具（6 种，并行，选最佳）
    alignment_results = run_alignment_tools(src_path, tgt_path, task_type)
    
    # B.2: 可视化工具（5 种，全并行）
    # 依赖配准结果
    if alignment_results.get('best_method'):
        best_aligned = alignment_results[alignment_results['best_method']]
        visualization_results = run_visualization_tools(
            best_aligned['aligned_src'],
            best_aligned['aligned_tgt']
        )
    else:
        visualization_results = {}
        # 配准失败时的 fallback
    
    # B.3: 客观信号工具（8 种，全并行）
    if alignment_results.get('best_method'):
        signal_results = run_signal_tools(
            best_aligned['aligned_src'],
            best_aligned['aligned_tgt'],
            rois=expanded_rois,
        )
    else:
        signal_results = {}
    
    # B.4: ROI 工具（4 种，全并行）
    roi_results = run_roi_tools(src_path, tgt_path)
    
    # B.5: 基础 CV2（和 v6 一样）
    baseline = compute_baseline_stats(src_path, tgt_path)
    
    # ===== Phase C: Judge（❗️输入增强❗️）=====
    per_roi_verdicts = []
    for roi in expanded_rois:
        crop_src = crop_by_bbox_1000(src_path, roi.bbox)
        crop_tgt = crop_by_bbox_1000(tgt_path, roi.bbox)
        cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
        
        # ❗️把工具证据传给 Judge❗️
        verdict = judge_crop(
            src_crop=crop_src,
            tgt_crop=crop_tgt,
            dp_category=roi.dp_category,
            hypothesis=roi.hypothesis,
            cv2_stats=cv2_stats,
            # 新增参数
            alignment_results=alignment_results,
            visualization_results=visualization_results,
            signal_results=signal_results,
            roi_results=roi_results,
        )
        per_roi_verdicts.append(verdict)
    
    # Phase C.5-C.7: Overrides/Arbiter/Spatial（和 v6 一样）
    apply_op_overrides(per_roi_verdicts, ...)
    apply_arbiter(per_roi_verdicts, ...)
    run_spatial_verification(per_roi_verdicts, ...)
    
    # ===== Phase D: Aggregate（❗️新的 H→E→P 逻辑❗️）=====
    aggregated = aggregate_hep(per_roi_verdicts)
    
    # 返回（包含工具结果，方便调试）
    return {
        'per_roi_verdicts': per_roi_verdicts,
        'aggregated': aggregated,
        'tool_results': {
            'task_type': task_type,
            'alignment': alignment_results,
            'visualization': visualization_results,
            'signals': signal_results,
            'rois': roi_results,
        },
    }
```

---

## 🎯 关键修改点

### 1. Phase B 的增强

#### B.0: 任务类型判断
```python
task_type = classify_task_type(src_path, tgt_path, instruction, op)
# 返回：'zoom' | 'non_zoom' | 'rotation' | 'auto'
# 用于选择合适的配准方法
```

#### B.1: 配准工具
```python
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools

alignment_results = run_alignment_tools(src_path, tgt_path, task_type)
# 返回：
# {
#   'aligned_sift_zoom': {...},
#   'aligned_yunet_zoom': {...},
#   'best_method': 'aligned_sift_zoom',
# }
```

#### B.2-B.4: 其他工具（依赖配准）
```python
from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
from rubric_learning_v7.tools.batch_signals import run_signal_tools
from rubric_learning_v7.tools.batch_rois import run_roi_tools

# 需要检查配准是否成功
if alignment_results.get('best_method'):
    best_aligned = alignment_results[alignment_results['best_method']]
    visualization_results = run_visualization_tools(
        best_aligned['aligned_src'],
        best_aligned['aligned_tgt']
    )
    signal_results = run_signal_tools(
        best_aligned['aligned_src'],
        best_aligned['aligned_tgt']
    )
else:
    # 配准失败的 fallback
    visualization_results = {}
    signal_results = {}
```

### 2. Phase C 的增强

```python
from rubric_learning_v7.tools.mllm_crop_judge import judge_crop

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
    engine=engine,
)
```

### 3. Phase D 的替换

```python
from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep

# 旧版本
# aggregated = aggregate_v6(per_roi_verdicts)

# 新版本
aggregated = aggregate_hep(per_roi_verdicts)
```

---

## ⚠️ 注意事项

### 1. 配准失败的 Fallback

如果配准失败（`best_method` 为 None），后续工具无法运行：
- 可视化工具需要配准后的图像
- 客观信号工具需要配准后的图像

**Fallback 策略**：
```python
if alignment_results.get('best_method'):
    # 正常流程
    best_aligned = alignment_results[alignment_results['best_method']]
    visualization_results = run_visualization_tools(...)
    signal_results = run_signal_tools(...)
else:
    # 配准失败，工具无法运行
    visualization_results = {}
    signal_results = {}
    # Judge 仍然可以工作（只是没有工具证据）
```

### 2. 错误传播

- Phase B 的工具失败不应该阻塞整个流程
- Judge 应该能处理"没有工具证据"的情况（退化到 v6 行为）
- 最终在 aggregated 中记录哪些工具失败了

### 3. 性能优化

Phase B 的工具可以进一步并行：
```python
from concurrent.futures import ThreadPoolExecutor

# 配准（必须先完成）
alignment_results = run_alignment_tools(src_path, tgt_path, task_type)

if alignment_results.get('best_method'):
    best_aligned = alignment_results[alignment_results['best_method']]
    
    # 可视化、信号、ROI 全并行
    with ThreadPoolExecutor(max_workers=3) as executor:
        f_viz = executor.submit(run_visualization_tools, 
                               best_aligned['aligned_src'], 
                               best_aligned['aligned_tgt'])
        f_sig = executor.submit(run_signal_tools, 
                               best_aligned['aligned_src'], 
                               best_aligned['aligned_tgt'])
        f_roi = executor.submit(run_roi_tools, src_path, tgt_path)
        
        visualization_results = f_viz.result()
        signal_results = f_sig.result()
        roi_results = f_roi.result()
```

### 4. 向后兼容

- 新增的参数都有默认值
- 如果不传工具证据，Judge 退化到 v6 行为
- 聚合逻辑可以通过参数选择（v6 或 v7）

```python
def judge_one(..., use_hep_aggregation=True):
    # ...
    
    if use_hep_aggregation:
        aggregated = aggregate_hep(per_roi_verdicts)
    else:
        aggregated = aggregate_v6(per_roi_verdicts)
    
    return {...}
```

---

## 🧪 测试

### 测试 1：完整流程（Happy Path）
```python
result = judge_one(
    uid='test_001',
    op='edit_face_attribute',
    instruction='让这个人微笑',
    src_path='/path/to/src.jpg',
    tgt_path='/path/to/tgt.jpg',
    engine='gpt-6-astra',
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

# 检查聚合结果
assert result['aggregated']['verdict'] in ['pass', 'fail', 'unknown']
if result['aggregated']['verdict'] != 'unknown':
    assert 'E' in result['aggregated']
    assert 'P' in result['aggregated']
```

### 测试 2：配准失败
```python
# 用一对无法配准的图测试
result = judge_one(..., src_path='completely_different_1.jpg', 
                         tgt_path='completely_different_2.jpg')

# 应该能完成，但工具证据为空
assert result['tool_results']['alignment']['best_method'] is None
assert result['tool_results']['visualization'] == {}
assert result['tool_results']['signals'] == {}

# Judge 应该仍能工作（退化到 v6 行为）
assert result['aggregated']['verdict'] in ['pass', 'fail', 'unknown']
```

### 测试 3：向后兼容（不使用 HEP）
```python
result = judge_one(..., use_hep_aggregation=False)

# 应该使用旧的 min_score 逻辑
assert 'min_score' in result['aggregated']
assert 'E' not in result['aggregated']
assert 'P' not in result['aggregated']
```

### 测试 4：与旧版本对比
```python
# 用相同的输入跑 v6 和 v7
result_v6 = judge_one_v6(uid, op, instruction, src_path, tgt_path, engine)
result_v7 = judge_one(uid, op, instruction, src_path, tgt_path, engine)

# 对比 ROI 数量（应该一样）
assert len(result_v6['per_roi_verdicts']) == len(result_v7['per_roi_verdicts'])

# 对比 verdict（可能不一样，因为有更多证据）
print(f"v6 verdict: {result_v6['aggregated']['verdict']}")
print(f"v7 verdict: {result_v7['aggregated']['verdict']}")
```

---

## 📖 完整代码框架

```python
# rubric_learning_v7/orchestrator/judge_one.py

from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
from rubric_learning_v7.tools.batch_signals import run_signal_tools
from rubric_learning_v7.tools.batch_rois import run_roi_tools
from rubric_learning_v7.tools.mllm_crop_judge import judge_crop
from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep


def judge_one(
    uid: str,
    op: str,
    instruction: str,
    src_path: str,
    tgt_path: str,
    engine: str = None,
    judge_engine: str = None,
    detector_engine: str = None,
    all_engine: str = None,
    use_hep_aggregation: bool = True,
    verbose: bool = False,
):
    """
    新 DP v7 的主函数
    
    Args:
        uid: 唯一标识符
        op: 操作类型
        instruction: 指令
        src_path: 源图路径
        tgt_path: 目标图路径
        engine: MLLM 引擎
        judge_engine: Judge 专用引擎（可选）
        detector_engine: Detector 专用引擎（可选）
        all_engine: 统一引擎（覆盖所有）
        use_hep_aggregation: 是否使用 H→E→P 聚合（默认 True）
        verbose: 是否打印详细信息
    
    Returns:
        {
            'per_roi_verdicts': [...],
            'aggregated': {...},
            'tool_results': {...},
        }
    """
    
    # 引擎选择
    detector_engine = all_engine or detector_engine or engine or 'gpt-6-astra'
    judge_engine = all_engine or judge_engine or engine or 'gpt-6-astra'
    
    # Phase A: ROI Detection
    if verbose:
        print(f"[{uid}] Phase A: ROI Detection...")
    rois = detect_rois(src_path, tgt_path, instruction, op, 
                      engine=detector_engine)
    
    # Phase A.5: Classifier
    if verbose:
        print(f"[{uid}] Phase A.5: Classifier...")
    classify_results = classify_rois_batch(src_path, rois, instruction,
                                          engine=detector_engine)
    expanded_rois = expand_subrois(rois, classify_results)
    
    # Phase B: 工具证据生成
    if verbose:
        print(f"[{uid}] Phase B: Tool Evidence Generation...")
    
    # B.0: 任务类型判断
    task_type = classify_task_type(src_path, tgt_path, instruction, op)
    
    # B.1: 配准工具
    alignment_results = run_alignment_tools(src_path, tgt_path, task_type)
    
    # B.2-B.4: 其他工具（依赖配准）
    if alignment_results.get('best_method'):
        best_aligned = alignment_results[alignment_results['best_method']]
        visualization_results = run_visualization_tools(
            best_aligned['aligned_src'],
            best_aligned['aligned_tgt']
        )
        signal_results = run_signal_tools(
            best_aligned['aligned_src'],
            best_aligned['aligned_tgt']
        )
    else:
        if verbose:
            print(f"[{uid}] WARNING: Alignment failed, skipping viz/signals")
        visualization_results = {}
        signal_results = {}
    
    roi_results = run_roi_tools(src_path, tgt_path)
    
    # B.5: 基础 CV2
    baseline = compute_baseline_stats(src_path, tgt_path)
    
    # Phase C: Judge
    if verbose:
        print(f"[{uid}] Phase C: Judge ({len(expanded_rois)} ROIs)...")
    
    per_roi_verdicts = []
    for i, roi in enumerate(expanded_rois):
        if verbose:
            print(f"[{uid}] Judging ROI {i+1}/{len(expanded_rois)}: {roi.dp_category}")
        
        crop_src = crop_by_bbox_1000(src_path, roi.bbox)
        crop_tgt = crop_by_bbox_1000(tgt_path, roi.bbox)
        cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
        
        verdict = judge_crop(
            src_crop=crop_src,
            tgt_crop=crop_tgt,
            dp_category=roi.dp_category,
            hypothesis=roi.hypothesis,
            cv2_stats=cv2_stats,
            alignment_results=alignment_results,
            visualization_results=visualization_results,
            signal_results=signal_results,
            roi_results=roi_results,
            engine=judge_engine,
        )
        per_roi_verdicts.append(verdict)
    
    # Phase C.5-C.7: Overrides/Arbiter/Spatial
    if verbose:
        print(f"[{uid}] Phase C.5-C.7: Overrides/Arbiter/Spatial...")
    apply_op_overrides(per_roi_verdicts, op, instruction)
    apply_arbiter(per_roi_verdicts, engine=judge_engine)
    run_spatial_verification(per_roi_verdicts, src_path, tgt_path, 
                            engine=judge_engine)
    
    # Phase D: Aggregate
    if verbose:
        print(f"[{uid}] Phase D: Aggregate...")
    
    if use_hep_aggregation:
        aggregated = aggregate_hep(per_roi_verdicts)
    else:
        aggregated = aggregate_v6(per_roi_verdicts)
    
    if verbose:
        print(f"[{uid}] Final verdict: {aggregated['verdict']}")
    
    return {
        'per_roi_verdicts': per_roi_verdicts,
        'aggregated': aggregated,
        'tool_results': {
            'task_type': task_type,
            'alignment': alignment_results,
            'visualization': visualization_results,
            'signals': signal_results,
            'rois': roi_results,
        },
    }
```

---

## 📖 参考文档

- 完整设计：`NEW_DP_WORKFLOW_DESIGN.md` 第 2.0 节
- 窗口 1：`CONTEXT_WINDOW_1_PHASE_B_TOOLS.md`
- 窗口 2：`CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md`
- 窗口 3：`CONTEXT_WINDOW_3_AGGREGATOR_HEP.md`
- 旧版本代码：`rubric_learning_v6/orchestrator/judge_one.py`

---

## ✅ 完成标准

1. `judge_one()` 函数修改完成
2. 能正常调用窗口 1、2、3 的函数
3. 配准失败时有 fallback
4. 4 个测试用例通过
5. 与 v6 对比测试（至少 3 对图）
6. 性能测试（记录 Phase B 的耗时）

---

## 🚀 开始开发

**前置条件**：窗口 1、2、3 都已完成

1. 备份旧版本 `judge_one.py`
2. 导入新的批量工具函数
3. 修改 Phase B（增加工具调用）
4. 修改 Phase C（传递工具证据）
5. 修改 Phase D（使用新聚合）
6. 测试完整流程
7. 与 v6 对比

**有问题随时在这个窗口问！**
