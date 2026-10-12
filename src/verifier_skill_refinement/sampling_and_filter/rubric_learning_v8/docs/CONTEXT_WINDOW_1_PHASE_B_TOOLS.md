# 窗口 1：Phase B 工具批量调用

**任务**：实现 Phase B 的 4 个批量工具调用函数  
**优先级**：最高（其他窗口依赖此窗口的输出格式）  
**依赖**：无，可独立开发  
**预计工作量**：中等

---

## 📋 任务清单

### 1. `run_alignment_tools(src_path, tgt_path, task_type='auto')`
- **文件**：`rubric_learning_v7/tools/batch_alignment.py`
- **输入**：src_path, tgt_path, task_type
- **输出**：alignment_results（6 种配准方法的结果）

### 2. `run_visualization_tools(aligned_src, aligned_tgt)`
- **文件**：`rubric_learning_v7/tools/batch_visualization.py`
- **输入**：配准后的图像（numpy array）
- **输出**：visualization_results（5 种可视化图）

### 3. `run_signal_tools(aligned_src, aligned_tgt, rois=None)`
- **文件**：`rubric_learning_v7/tools/batch_signals.py`
- **输入**：配准后的图像，可选的 ROI 列表
- **输出**：signal_results（8 种客观信号）

### 4. `run_roi_tools(src_path, tgt_path)`
- **文件**：`rubric_learning_v7/tools/batch_rois.py`
- **输入**：原始图像路径（不需要配准）
- **输出**：roi_results（4 种 ROI 检测）

---

## 📊 工具清单

### 配准工具（6 个）
从 `tools/COMPLETE_TOOL_REGISTRY.md` 中：
1. `aligned_sift_zoom`
2. `aligned_yunet_zoom`
3. `aligned_optical_flow`
4. `aligned_orb`
5. `aligned_ecc`
6. `aligned_phase_correlation`

### 可视化工具（5 个）
7. `overlay_brightness`
8. `overlay_color`
9. `diff_heatmap`
10. `canny_overlay`
11. `sift_keypoints_overlay`

### 客观信号工具（8 个）
12. `similarity_color_rgb`
13. `similarity_color_lab`
14. `similarity_brightness`
15. `similarity_ssim`
16. `similarity_lpips`
17. `face_distance_cosine`
18. `face_distance_euclidean`
19. `histogram_correlation`

### ROI 工具（4 个）
20. `roi_target_face`
21. `roi_hat`
22. `roi_changed_region`
23. `roi_secondary_persons`

---

## 🎯 输出格式规范

### 通用格式
每个工具的输出都应该是：
```python
{
    'status': 'success' | 'estimated' | 'unavailable' | 'error',
    'result': {...},  # 工具特定的结果
    'confidence': 0.0-1.0,  # 可选
    'reason': str,  # status != 'success' 时必填
}
```

### 1. `run_alignment_tools()` 输出

```python
{
    'aligned_sift_zoom': {
        'status': 'success',
        'aligned_src': np.array(...),  # 配准后的 src
        'aligned_tgt': np.array(...),  # 配准后的 tgt
        'transform_matrix': np.array([[...]]),
        'confidence': 0.92,
    },
    'aligned_yunet_zoom': {
        'status': 'success',
        'aligned_src': np.array(...),
        'aligned_tgt': np.array(...),
        'face_landmarks': {...},
        'confidence': 0.88,
    },
    # ... 其他配准方法
    'best_method': 'aligned_sift_zoom',  # 选择 confidence 最高的
}
```

### 2. `run_visualization_tools()` 输出

```python
{
    'overlay_color': {
        'status': 'success',
        'image': np.array(...),  # RGB 图像，uint8
        'summary': '面部区域颜色变化明显，整体变浅约 15%',
    },
    'canny_overlay': {
        'status': 'success',
        'image': np.array(...),
        'summary': '边缘结构基本一致，嘴部区域有新增边缘',
    },
    # ... 其他可视化
}
```

### 3. `run_signal_tools()` 输出

```python
{
    'similarity_color_rgb': {
        'status': 'success',
        'value': 0.88,  # 主要数值
        'interpretation': '颜色相似度 88%，有轻微变化',
    },
    'face_distance_cosine': {
        'status': 'success',
        'value': 0.15,
        'interpretation': '人脸特征距离 0.15，属于同一人',
    },
    # ... 其他信号
}
```

### 4. `run_roi_tools()` 输出

```python
{
    'roi_target_face': {
        'status': 'success',
        'bbox': [x1, y1, x2, y2],  # 归一化或像素坐标（统一）
        'landmarks': {...},
        'confidence': 0.95,
    },
    'roi_hat': {
        'status': 'success',
        'bbox': [x1, y1, x2, y2],
        'class': 'beanie',
        'confidence': 0.88,
    },
    'roi_hat_tgt': {  # tgt 图中的帽子
        'status': 'success',
        'bbox': [x1, y1, x2, y2],
        'class': 'beanie',
        'confidence': 0.90,
    },
    # ... 其他 ROI
}
```

---

## 🔧 实现建议

### 1. `run_alignment_tools()`

```python
def run_alignment_tools(src_path, tgt_path, task_type='auto'):
    """批量运行配准工具"""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from rubric_learning_v7.tools.alignment import (
        aligned_sift_zoom,
        aligned_yunet_zoom,
        # ... 导入其他配准工具
    )
    
    # 根据 task_type 选择工具
    if task_type == 'zoom':
        tools = [aligned_sift_zoom, aligned_yunet_zoom]
    elif task_type == 'non_zoom':
        tools = [aligned_optical_flow, aligned_orb, aligned_ecc]
    else:  # auto
        tools = [aligned_sift_zoom, aligned_yunet_zoom, aligned_orb]
    
    results = {}
    
    # 并行执行
    with ThreadPoolExecutor(max_workers=len(tools)) as executor:
        futures = {
            executor.submit(tool, src_path, tgt_path): tool.__name__
            for tool in tools
        }
        
        for future in as_completed(futures):
            tool_name = futures[future]
            try:
                results[tool_name] = future.result()
            except Exception as e:
                results[tool_name] = {
                    'status': 'error',
                    'reason': str(e),
                }
    
    # 选择最佳配准
    successful = {k: v for k, v in results.items() if v.get('status') == 'success'}
    if successful:
        best_method = max(successful.keys(), key=lambda k: successful[k].get('confidence', 0))
        results['best_method'] = best_method
    else:
        results['best_method'] = None
    
    return results
```

### 2. `run_visualization_tools()`

```python
def run_visualization_tools(aligned_src, aligned_tgt):
    """批量运行可视化工具"""
    from concurrent.futures import ThreadPoolExecutor
    from rubric_learning_v7.tools.visualization import (
        overlay_brightness,
        overlay_color,
        diff_heatmap,
        canny_overlay,
        sift_keypoints_overlay,
    )
    
    tools = [overlay_brightness, overlay_color, diff_heatmap, canny_overlay, sift_keypoints_overlay]
    results = {}
    
    with ThreadPoolExecutor(max_workers=len(tools)) as executor:
        futures = {
            executor.submit(tool, aligned_src, aligned_tgt): tool.__name__
            for tool in tools
        }
        
        for future, tool_name in futures.items():
            try:
                results[tool_name] = future.result()
            except Exception as e:
                results[tool_name] = {
                    'status': 'error',
                    'reason': str(e),
                }
    
    return results
```

### 3. `run_signal_tools()`

类似 `run_visualization_tools()`，并行调用 8 个客观信号工具。

### 4. `run_roi_tools()`

```python
def run_roi_tools(src_path, tgt_path):
    """批量运行 ROI 工具"""
    from rubric_learning_v7.tools.roi_detection import (
        roi_target_face,
        roi_hat,
        roi_changed_region,
        roi_secondary_persons,
    )
    
    # 注意：需要分别对 src 和 tgt 运行某些工具
    results = {}
    
    # 并行运行
    with ThreadPoolExecutor() as executor:
        # src 的 ROI
        f_src_face = executor.submit(roi_target_face, src_path)
        f_src_hat = executor.submit(roi_hat, src_path)
        f_src_persons = executor.submit(roi_secondary_persons, src_path)
        
        # tgt 的 ROI
        f_tgt_face = executor.submit(roi_target_face, tgt_path)
        f_tgt_hat = executor.submit(roi_hat, tgt_path)
        f_tgt_persons = executor.submit(roi_secondary_persons, tgt_path)
        
        # 变化区域（需要 src + tgt）
        f_changed = executor.submit(roi_changed_region, src_path, tgt_path)
        
        # 收集结果
        results['roi_target_face_src'] = f_src_face.result()
        results['roi_target_face_tgt'] = f_tgt_face.result()
        results['roi_hat_src'] = f_src_hat.result()
        results['roi_hat_tgt'] = f_tgt_hat.result()
        results['roi_secondary_persons_src'] = f_src_persons.result()
        results['roi_secondary_persons_tgt'] = f_tgt_persons.result()
        results['roi_changed_region'] = f_changed.result()
    
    return results
```

---

## ⚠️ 注意事项

### 1. 错误处理
- 每个工具都可能失败，必须 try-except
- 失败的工具返回 `{'status': 'error', 'reason': ...}`
- 不要让一个工具的失败阻塞其他工具

### 2. 并行执行
- 配准工具：并行（独立）
- 可视化工具：并行（独立，但依赖配准结果）
- 客观信号工具：并行（独立，但依赖配准结果）
- ROI 工具：并行（独立）

### 3. 配准方法选择
- 如果所有配准方法都失败 → `best_method: None`
- 下游工具（可视化、信号）需要检查 `best_method` 是否为 None

### 4. 图像格式
- 配准输出：numpy array，RGB，uint8
- 可视化输出：numpy array，RGB，uint8
- 坐标系：统一使用像素坐标 [x1, y1, x2, y2]

---

## 📖 参考文档

- 完整设计：`NEW_DP_WORKFLOW_DESIGN.md` 第 2.1 节
- 工具注册表：`tools/COMPLETE_TOOL_REGISTRY.md`
- 旧 DP 参考：`rubric_learning_v6/orchestrator/judge_one.py` Phase B

---

## ✅ 完成标准

1. 4 个批量函数都能运行
2. 对 1 对 src/tgt 测试，所有工具都有输出（success 或 error）
3. 输出格式符合规范
4. 写单元测试（至少测试 happy path）
5. 更新 `tools/COMPLETE_TOOL_REGISTRY.md`，记录批量函数的位置

---

## 🚀 开始开发

1. 创建 4 个文件
2. 从 `run_alignment_tools()` 开始（最基础）
3. 用 1 对测试图测试
4. 然后实现其他 3 个函数
5. 最后写集成测试

**有问题随时在这个窗口问！**
