# Phase B 批量工具使用指南

## 概述

Phase B 提供 4 个批量函数，用于并行调用多个底层工具：

1. **run_alignment_tools** - 配准工具批量调用
2. **run_visualization_tools** - 可视化工具批量调用
3. **run_signal_tools** - 客观信号批量调用
4. **run_roi_tools** - ROI 检测批量调用

> 📖 **配置说明**: 某些工具依赖外部模型（如 YuNet）。详见 [CONFIGURATION.md](./CONFIGURATION.md)

---

## 典型工作流

```python
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
from rubric_learning_v7.tools.batch_signals import run_signal_tools
from rubric_learning_v7.tools.batch_rois import run_roi_tools

# 步骤 1: 配准
alignment_results = run_alignment_tools(src_path, tgt_path, task_type='auto')

best_method = alignment_results.get('best_method')
if best_method:
    aligned_src = alignment_results[best_method]['aligned_src']
    aligned_tgt = alignment_results[best_method]['aligned_tgt']
    
    # 步骤 2: 可视化
    viz_results = run_visualization_tools(aligned_src, aligned_tgt)
    
    # 步骤 3: 客观信号
    signal_results = run_signal_tools(aligned_src, aligned_tgt)
else:
    print("所有配准方法都失败了")

# 步骤 4: ROI 检测（独立于配准）
roi_results = run_roi_tools(src_path, tgt_path)
```

---

## 1. run_alignment_tools()

### 用途
并行运行多个配准方法，自动选择 confidence 最高的作为最佳方法。

### 参数
- `src_path`: 源图路径
- `tgt_path`: 目标图路径
- `task_type`: 配准类型
  - `'auto'`: 尝试多种方法（SIFT zoom, YuNet zoom, SIFT similarity）
  - `'zoom'`: 仅 zoom/crop 配准（SIFT zoom, YuNet zoom）
  - `'similarity'`: 仅旋转/倾斜配准（SIFT similarity, YuNet similarity）
  - `'non_zoom'`: 不需要配准，直接返回

### 返回格式
```python
{
    'aligned_sift_zoom': {
        'status': 'success',  # 'estimated', 'unavailable', 'error'
        'registration': {...},  # 完整配准 JSON
        'aligned_src': np.ndarray,  # BGR, uint8
        'aligned_tgt': np.ndarray,  # BGR, uint8
        'confidence': 0.85,
    },
    'aligned_yunet_zoom': {...},
    'aligned_sift_similarity': {...},
    'best_method': 'aligned_sift_zoom'  # 或 None
}
```

### 使用示例
```python
# 自动模式（推荐）
results = run_alignment_tools('src.jpg', 'tgt.jpg', 'auto')

# 检查是否有成功的配准
if results['best_method']:
    best = results[results['best_method']]
    print(f"最佳方法: {results['best_method']}")
    print(f"置信度: {best['confidence']:.2f}")
    
    # 使用配准后的图像
    aligned_src = best['aligned_src']
    aligned_tgt = best['aligned_tgt']
else:
    print("所有配准方法都失败")
    # 回退方案：使用原始图像
```

---

## 2. run_visualization_tools()

### 用途
基于配准后的图像，生成 5 种可视化图，用于人工检查。

### 参数
- `aligned_src`: 配准后的源图（numpy array, BGR, uint8）
- `aligned_tgt`: 配准后的目标图（numpy array, BGR, uint8）

### 返回格式
```python
{
    'overlay_color': {
        'status': 'success',
        'image': np.ndarray,  # RGB, uint8
        'summary': '50% blend overlay',
    },
    'canny_overlay': {...},
    'diff_heatmap': {...},
    'overlay_brightness': {...},
    'sift_keypoints_overlay': {...}
}
```

### 使用示例
```python
viz_results = run_visualization_tools(aligned_src, aligned_tgt)

# 保存所有可视化图
import cv2
for name, result in viz_results.items():
    if result['status'] == 'success':
        img_rgb = result['image']
        img_bgr = img_rgb[..., ::-1]  # RGB to BGR
        cv2.imwrite(f'viz_{name}.png', img_bgr)
        print(f"{name}: {result['summary']}")
```

---

## 3. run_signal_tools()

### 用途
并行计算 8 种客观信号指标，用于量化相似度/差异度。

### 参数
- `aligned_src`: 配准后的源图（numpy array, BGR, uint8）
- `aligned_tgt`: 配准后的目标图（numpy array, BGR, uint8）
- `rois`: （可选）ROI 区域，用于局部计算

### 返回格式
```python
{
    'similarity_color_rgb': {
        'status': 'success',
        'value': 0.47,
        'interpretation': 'RGB color similarity 47%, moderate changes',
    },
    'similarity_color_lab': {...},
    'similarity_brightness': {...},
    'similarity_ssim': {...},
    'similarity_lpips': {...},  # 可能 unavailable
    'face_distance_cosine': {...},  # 可能 unavailable
    'face_distance_euclidean': {...},  # 可能 unavailable
    'histogram_correlation': {...}
}
```

### 使用示例
```python
signal_results = run_signal_tools(aligned_src, aligned_tgt)

# 提取所有成功的信号
signals = {}
for name, result in signal_results.items():
    if result['status'] == 'success':
        signals[name] = result['value']
        print(f"{name}: {result['interpretation']}")

# 计算平均相似度（可选）
if signals:
    avg_similarity = sum(signals.values()) / len(signals)
    print(f"平均相似度: {avg_similarity:.2%}")
```

---

## 4. run_roi_tools()

### 用途
并行检测多个 ROI 区域，包括人脸、帽子、变化区域、次要人物。

### 参数
- `src_path`: 源图路径
- `tgt_path`: 目标图路径

### 返回格式
```python
{
    'roi_target_face_src': {
        'status': 'success',
        'bbox': [x1, y1, x2, y2],  # 像素坐标
        'landmarks': {
            'right_eye': [x, y],
            'left_eye': [x, y],
            'nose': [x, y],
            'right_mouth': [x, y],
            'left_mouth': [x, y],
        },
        'confidence': 0.95,
    },
    'roi_target_face_tgt': {...},
    'roi_hat_src': {...},  # 当前可能是 estimated
    'roi_hat_tgt': {...},
    'roi_changed_region': {...},
    'roi_secondary_persons_src': {'bboxes': [...], 'count': 2},
    'roi_secondary_persons_tgt': {...}
}
```

### 使用示例
```python
roi_results = run_roi_tools('src.jpg', 'tgt.jpg')

# 检查主人脸检测
src_face = roi_results['roi_target_face_src']
if src_face['status'] == 'success':
    bbox = src_face['bbox']
    print(f"源图人脸: {bbox}, 置信度: {src_face['confidence']:.2f}")

# 检查变化区域
changed = roi_results['roi_changed_region']
if changed['status'] == 'success' and changed['bbox']:
    print(f"变化区域: {changed['bbox']}")

# 检查次要人物
secondary = roi_results['roi_secondary_persons_src']
if secondary['status'] == 'success' and secondary['count'] > 0:
    print(f"检测到 {secondary['count']} 个次要人物")
```

---

## 错误处理

所有批量函数都遵循"失败不阻塞"原则：

```python
# 单个工具失败不影响其他工具
results = run_alignment_tools(src, tgt, 'auto')

for name, result in results.items():
    if name == 'best_method':
        continue
    
    status = result.get('status')
    if status == 'success':
        # 使用结果
        pass
    elif status == 'unavailable':
        # 工具不可用（如缺少模型、未检测到人脸）
        print(f"{name} unavailable: {result.get('reason')}")
    elif status == 'error':
        # 工具执行出错
        print(f"{name} error: {result.get('reason')}")
    elif status == 'estimated':
        # 工具返回估计值（如 MLLM 不可用时的 fallback）
        print(f"{name} estimated: {result.get('reason')}")
```

---

## 性能提示

1. **并行执行**：所有工具都是并行执行的，不需要手动管理线程
2. **按需调用**：如果不需要某类工具，可以不调用对应的批量函数
3. **缓存配准结果**：配准结果可以被多个下游函数复用
4. **ROI 独立**：ROI 检测不依赖配准，可以与配准并行执行

---

## 集成测试

运行完整的格式验证测试：

```bash
python test_batch_tools.py
```

预期输出：
```
============================================================
✅ ALL TESTS PASSED
============================================================

📋 Summary of output formats:
  - run_alignment_tools(): 3 tools tested
  - run_visualization_tools(): 5 tools tested
  - run_signal_tools(): 8 tools tested
  - run_roi_tools(): 7 tools tested
```

---

## 下一步

这些批量函数为 Phase B 提供了统一的接口。窗口 2 可以基于这些输出格式开发：

- **窗口 2**: Phase B 编排器（使用批量函数的输出）
- **窗口 3**: Phase C MLLM 调用（基于 ROI 和可视化）
- **窗口 4**: Phase D 裁决逻辑（综合所有证据）

---

## 更新日志

- **2026-09-14**: 初始实现，通过格式验证测试
