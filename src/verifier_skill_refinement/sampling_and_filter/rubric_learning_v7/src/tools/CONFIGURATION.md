# 批量工具配置指南

## 概述

批量工具的某些功能依赖外部模型或服务。本文档说明如何配置这些依赖。

---

## 1. YuNet 人脸检测模型

### 用途
- `run_roi_tools()` 中的人脸检测（`roi_target_face_*`, `roi_secondary_persons_*`）
- `run_alignment_tools()` 中的基于人脸的配准（`aligned_yunet_zoom`, `aligned_yunet_similarity`）

### 模型路径配置方式

有 3 种方式指定 YuNet 模型路径（按优先级排序）：

#### 1. **显式参数**（最高优先级，推荐用于测试）
```python
from rubric_learning_v7.tools.batch_rois import run_roi_tools
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools

# ROI 检测
rois = run_roi_tools(
    'src.jpg', 
    'tgt.jpg', 
    yunet_model_path='/path/to/face_detection_yunet_2023mar.onnx'
)

# 配准（基于人脸）
alignment = run_alignment_tools(
    'src.jpg', 
    'tgt.jpg', 
    task_type='zoom',
    yunet_model_path='/path/to/face_detection_yunet_2023mar.onnx'
)
```

#### 2. **环境变量**（推荐用于生产环境）
```bash
export YUNET_MODEL_PATH=/path/to/face_detection_yunet_2023mar.onnx
```

然后在代码中无需指定路径：
```python
# 自动从环境变量读取
rois = run_roi_tools('src.jpg', 'tgt.jpg')
alignment = run_alignment_tools('src.jpg', 'tgt.jpg', task_type='zoom')
```

#### 3. **默认路径**（无需配置）
如果未提供显式参数和环境变量，工具会按以下顺序查找：

1. `rubric_learning_v7/tools/models/face_detection_yunet_2023mar.onnx`（相对路径）
2. `/tmp/models/face_detection_yunet_2023mar.onnx`（通用路径）

### 下载模型

```bash
# 方法 1: 下载到默认位置
mkdir -p rubric_learning_v7/tools/models
cd rubric_learning_v7/tools/models
wget https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx

# 方法 2: 下载到任意位置并设置环境变量
wget https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
export YUNET_MODEL_PATH=$(pwd)/face_detection_yunet_2023mar.onnx
```

### 缺失时的行为

如果 YuNet 模型不可用：
- 人脸检测相关工具返回 `status='unavailable'`
- 错误消息会列出尝试过的所有路径
- 其他工具不受影响，继续正常执行

---

## 2. LPIPS 相似度模型

### 用途
- `run_signal_tools()` 中的 LPIPS 感知相似度（`similarity_lpips`）

### 依赖
- PyTorch
- lpips 库（或自定义的 similarity_metrics 模块）

### 安装

```bash
# 方法 1: 使用 lpips 库
pip install lpips

# 方法 2: 使用项目自带的 similarity_metrics
# （如果 rubric_learning_v7/tools/similarity_metrics.py 存在）
# 无需额外安装
```

### 缺失时的行为

如果 LPIPS 不可用：
- `similarity_lpips` 工具返回 `status='unavailable'`
- 其他 7 个信号工具继续正常工作

---

## 3. 面部嵌入模型

### 用途
- `run_signal_tools()` 中的面部相似度（`face_distance_cosine`, `face_distance_euclidean`）

### 依赖
- InsightFace 或其他面部识别库
- 预训练的面部嵌入模型

### 状态
目前这些工具可能返回 `unavailable`，因为：
- 需要检测到人脸
- 需要面部嵌入模型加载成功

### 缺失时的行为
- 面部距离工具返回 `status='unavailable'`
- 其他信号工具继续正常工作

---

## 4. MLLM 服务（帽子检测）

### 用途
- `run_roi_tools()` 中的帽子检测（`roi_hat_src`, `roi_hat_tgt`）

### 依赖
- 多模态大语言模型服务（如 GPT-4V, Claude Vision）
- API 密钥和端点配置

### 状态
目前帽子检测使用启发式估计（`status='estimated'`），因为 MLLM 服务不可用。

### 未来配置
```bash
# 设置 MLLM API（未来实现）
export MLLM_API_KEY=your_api_key
export MLLM_ENDPOINT=https://api.example.com/v1/vision
```

### 缺失时的行为
- 帽子检测返回 `status='estimated'`（启发式估计）
- 提供一个合理的近似结果，不阻塞流程

---

## 5. 环境变量总览

```bash
# YuNet 人脸检测模型
export YUNET_MODEL_PATH=/path/to/face_detection_yunet_2023mar.onnx

# MLLM 服务（未来）
export MLLM_API_KEY=your_api_key
export MLLM_ENDPOINT=https://api.example.com/v1/vision

# 其他可选配置
export OPENCV_LOG_LEVEL=ERROR  # 减少 OpenCV 日志
```

---

## 6. 验证配置

运行测试脚本验证配置：

```bash
python test_batch_tools.py
```

检查输出中的 `unavailable` 工具：

```
✓ similarity_lpips: status=unavailable, value=N/A
✓ face_distance_cosine: status=unavailable, value=N/A
✓ roi_target_face_src: status=unavailable, has_bbox=False
```

如果看到 `unavailable`，说明相应的依赖未配置。

---

## 7. 最小配置（推荐）

对于大多数用例，只需配置 YuNet 模型：

```bash
# 1. 下载 YuNet 模型
mkdir -p rubric_learning_v7/tools/models
cd rubric_learning_v7/tools/models
wget https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx

# 2. 验证
cd ../../../..
python test_batch_tools.py
```

这将启用：
- ✅ 人脸检测和配准
- ✅ 所有可视化工具
- ✅ 大部分信号工具（除 LPIPS 和面部嵌入）
- ✅ 变化区域检测

---

## 8. 故障排查

### Q: 所有配准工具都返回 unavailable

**可能原因**：
- 图像差异太大，无法配准
- 测试图像不相关

**解决方法**：
- 使用同一场景的 src/tgt 图像对
- 查看 `reason` 字段了解具体原因

### Q: YuNet 相关工具返回 unavailable

**可能原因**：
- 模型文件不存在

**解决方法**：
```bash
# 检查错误消息中列出的路径
python -c "
from rubric_learning_v7.tools.batch_rois import run_roi_tools
result = run_roi_tools('test.jpg', 'test.jpg')
print(result['roi_target_face_src']['reason'])
"

# 下载模型到其中一个路径
wget https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
```

### Q: LPIPS 返回 unavailable

**可能原因**：
- PyTorch 或 lpips 库未安装
- NumPy 版本不兼容

**解决方法**：
```bash
# 安装 lpips
pip install lpips

# 或降级 NumPy（如果有版本冲突）
pip install 'numpy<2'
```

---

## 更新日志

- **2026-09-14**: 初始版本，添加 YuNet 模型路径配置
