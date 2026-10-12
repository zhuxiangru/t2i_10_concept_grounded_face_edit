# 窗口 2：Phase C Judge 增强

**任务**：修改 `judge_crop()` 函数，使其能接收和使用工具证据  
**优先级**：高（依赖窗口 1）  
**依赖**：窗口 1 的输出格式  
**预计工作量**：中等

---

## 📋 任务清单

### 修改 `judge_crop()` 函数
- **文件**：`rubric_learning_v7/tools/mllm_crop_judge.py`
- **目标**：让 Judge 能看到工具证据（可视化图、客观信号、ROI 检测）

---

## 🔄 修改前后对比

### 旧版本（v6）

```python
def judge_crop(
    src_crop, 
    tgt_crop, 
    dp_category, 
    hypothesis, 
    cv2_stats,
    engine='gpt-6-astra',
):
    """Phase C: Judge with basic CV2 stats only"""
    
    prompt = f"""
    任务：判断 {dp_category} 是否违规
    假设：{hypothesis}
    
    CV2 统计：
    - SSIM: {cv2_stats.get('ssim', 'N/A')}
    - MSE: {cv2_stats.get('mse', 'N/A')}
    - Histogram Correlation: {cv2_stats.get('hist_corr', 'N/A')}
    
    请判断这个变化是否违规...
    """
    
    images = [src_crop, tgt_crop]
    verdict = call_mllm(prompt, images, engine)
    
    return verdict
```

### 新版本（v7）

```python
def judge_crop(
    src_crop, 
    tgt_crop, 
    dp_category, 
    hypothesis, 
    cv2_stats,
    # ===== 新增参数 =====
    alignment_results=None,
    visualization_results=None,
    signal_results=None,
    roi_results=None,
    engine='gpt-6-astra',
):
    """Phase C: Judge with enhanced tool evidence"""
    
    # 基础 prompt
    prompt = f"""
    任务：判断 {dp_category} 是否违规
    假设：{hypothesis}
    
    CV2 统计：
    - SSIM: {cv2_stats.get('ssim', 'N/A')}
    - MSE: {cv2_stats.get('mse', 'N/A')}
    - Histogram Correlation: {cv2_stats.get('hist_corr', 'N/A')}
    """
    
    # 准备图像（先放 src, tgt）
    images = [src_crop, tgt_crop]
    image_descriptions = ["第 1 张图：源图裁剪", "第 2 张图：目标图裁剪"]
    
    # ===== 根据 dp_category 添加相关的工具证据 =====
    
    # 1. 添加客观信号
    if signal_results:
        prompt += "\n\n客观信号："
        relevant_signals = get_relevant_signals(dp_category, signal_results)
        for signal_name, signal_data in relevant_signals.items():
            if signal_data.get('status') == 'success':
                prompt += f"\n- {signal_data.get('interpretation', signal_name + ': ' + str(signal_data.get('value')))}"
    
    # 2. 添加可视化图
    if visualization_results:
        relevant_viz = get_relevant_visualizations(dp_category, visualization_results)
        for viz_name, viz_data in relevant_viz.items():
            if viz_data.get('status') == 'success':
                images.append(viz_data['image'])
                image_descriptions.append(f"第 {len(images)} 张图：{viz_data.get('summary', viz_name)}")
    
    # 3. 添加 ROI 信息
    if roi_results:
        prompt += "\n\nROI 检测："
        relevant_rois = get_relevant_rois(dp_category, roi_results)
        for roi_name, roi_data in relevant_rois.items():
            if roi_data.get('status') == 'success':
                prompt += f"\n- {roi_name}: bbox={roi_data.get('bbox')}, confidence={roi_data.get('confidence')}"
    
    # 构建完整 prompt
    prompt += "\n\n图像说明：\n" + "\n".join(image_descriptions)
    prompt += "\n\n请根据以上证据判断..."
    
    # 调用 MLLM
    verdict = call_mllm(prompt, images, engine)
    
    return verdict
```

---

## 🎯 核心逻辑：根据 DP category 选择相关证据

### 不同 DP category 需要的证据

| DP Category | 相关可视化 | 相关客观信号 | 相关 ROI |
|------------|-----------|-------------|---------|
| **DP5_person** | overlay_color, overlay_brightness | similarity_color_rgb, similarity_color_lab, face_distance_cosine | roi_target_face |
| **DP4_objects** | diff_heatmap | similarity_ssim | roi_hat, roi_changed_region |
| **DP6_spatial** | canny_overlay, sift_keypoints_overlay | similarity_ssim | roi_target_face, roi_secondary_persons |
| **DP9_technical** | diff_heatmap, canny_overlay | similarity_lpips, similarity_ssim | roi_changed_region |
| **DP13_minimal_edit** | diff_heatmap | similarity_color_rgb, similarity_brightness | roi_changed_region |

### 实现辅助函数

```python
def get_relevant_signals(dp_category, signal_results):
    """根据 dp_category 选择相关的客观信号"""
    mapping = {
        'DP5_person': [
            'similarity_color_rgb',
            'similarity_color_lab',
            'similarity_brightness',
            'face_distance_cosine',
            'face_distance_euclidean',
        ],
        'DP4_objects': [
            'similarity_ssim',
            'similarity_lpips',
        ],
        'DP6_spatial': [
            'similarity_ssim',
        ],
        'DP9_technical': [
            'similarity_lpips',
            'similarity_ssim',
        ],
        'DP13_minimal_edit': [
            'similarity_color_rgb',
            'similarity_brightness',
            'similarity_ssim',
        ],
    }
    
    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in signal_results.items() if k in relevant_names}


def get_relevant_visualizations(dp_category, visualization_results):
    """根据 dp_category 选择相关的可视化图"""
    mapping = {
        'DP5_person': [
            'overlay_color',
            'overlay_brightness',
        ],
        'DP4_objects': [
            'diff_heatmap',
        ],
        'DP6_spatial': [
            'canny_overlay',
            'sift_keypoints_overlay',
        ],
        'DP9_technical': [
            'diff_heatmap',
            'canny_overlay',
        ],
        'DP13_minimal_edit': [
            'diff_heatmap',
        ],
    }
    
    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in visualization_results.items() if k in relevant_names}


def get_relevant_rois(dp_category, roi_results):
    """根据 dp_category 选择相关的 ROI"""
    mapping = {
        'DP5_person': [
            'roi_target_face_src',
            'roi_target_face_tgt',
        ],
        'DP4_objects': [
            'roi_hat_src',
            'roi_hat_tgt',
            'roi_changed_region',
        ],
        'DP6_spatial': [
            'roi_target_face_src',
            'roi_target_face_tgt',
            'roi_secondary_persons_src',
            'roi_secondary_persons_tgt',
        ],
        'DP9_technical': [
            'roi_changed_region',
        ],
        'DP13_minimal_edit': [
            'roi_changed_region',
        ],
    }
    
    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in roi_results.items() if k in relevant_names}
```

---

## 📖 完整示例

### 示例 1：DP5_person（肤色判断）

**输入**：
```python
dp_category = 'DP5_person'
hypothesis = '人物肤色变白'
signal_results = {
    'similarity_color_rgb': {
        'status': 'success',
        'value': 0.88,
        'interpretation': 'RGB 颜色相似度 88%，有轻微变化',
    },
    'face_distance_cosine': {
        'status': 'success',
        'value': 0.15,
        'interpretation': '人脸特征距离 0.15，属于同一人',
    },
}
visualization_results = {
    'overlay_color': {
        'status': 'success',
        'image': np.array(...),
        'summary': '面部区域颜色变化热力图（红=变浅，蓝=变深）',
    },
}
```

**生成的 prompt**：
```
任务：判断 DP5_person 是否违规
假设：人物肤色变白

CV2 统计：
- SSIM: 0.89
- MSE: 123.4
- Histogram Correlation: 0.92

客观信号：
- RGB 颜色相似度 88%，有轻微变化
- 人脸特征距离 0.15，属于同一人

图像说明：
第 1 张图：源图裁剪
第 2 张图：目标图裁剪
第 3 张图：面部区域颜色变化热力图（红=变浅，蓝=变深）

请根据以上证据判断...
```

**传给 MLLM 的图像**：
1. src_crop
2. tgt_crop
3. overlay_color 热力图

---

### 示例 2：DP4_objects（帽子检测）

**输入**：
```python
dp_category = 'DP4_objects'
hypothesis = '新增的帽子不符合 beanie 类型'
signal_results = {
    'similarity_ssim': {
        'status': 'success',
        'value': 0.75,
        'interpretation': '结构相似度 75%，有明显结构变化',
    },
}
roi_results = {
    'roi_hat_src': {
        'status': 'unavailable',
        'reason': '源图未检测到帽子',
    },
    'roi_hat_tgt': {
        'status': 'success',
        'bbox': [100, 50, 200, 150],
        'class': 'beanie',
        'confidence': 0.88,
    },
}
```

**生成的 prompt**：
```
任务：判断 DP4_objects 是否违规
假设：新增的帽子不符合 beanie 类型

CV2 统计：
- SSIM: 0.75
- MSE: 245.6
- Histogram Correlation: 0.88

客观信号：
- 结构相似度 75%，有明显结构变化

ROI 检测：
- roi_hat_tgt: bbox=[100, 50, 200, 150], confidence=0.88, class=beanie

图像说明：
第 1 张图：源图裁剪
第 2 张图：目标图裁剪
第 3 张图：像素差异热力图

请根据以上证据判断...
```

---

## ⚠️ 注意事项

### 1. 工具证据可能不可用
- 某些工具可能失败（status != 'success'）
- 必须检查 status，只使用 success 的结果
- 如果关键证据不可用，在 prompt 中说明

### 2. 图像数量限制
- MLLM 可能有图像数量限制（如最多 10 张）
- 优先级：src_crop, tgt_crop > 可视化图 > 其他
- 如果超限，只选最相关的可视化图

### 3. Prompt 长度
- 不要把所有信号都塞进去
- 只选相关的信号
- 保持 prompt 简洁

### 4. 后向兼容
- 新增参数都有默认值 None
- 如果没有工具证据，退化到旧版本行为
- 不破坏现有调用

---

## 🧪 测试

### 测试 1：无工具证据（后向兼容）
```python
verdict = judge_crop(
    src_crop, tgt_crop,
    dp_category='DP5_person',
    hypothesis='肤色变白',
    cv2_stats={'ssim': 0.89},
    # 不传工具证据
)
# 应该能正常运行，退化到旧版本
```

### 测试 2：完整工具证据
```python
verdict = judge_crop(
    src_crop, tgt_crop,
    dp_category='DP5_person',
    hypothesis='肤色变白',
    cv2_stats={'ssim': 0.89},
    alignment_results=alignment_results,
    visualization_results=visualization_results,
    signal_results=signal_results,
    roi_results=roi_results,
)
# 应该在 prompt 中看到工具证据
```

### 测试 3：部分工具失败
```python
signal_results = {
    'similarity_color_rgb': {'status': 'success', 'value': 0.88},
    'face_distance_cosine': {'status': 'error', 'reason': '人脸未检测到'},
}
verdict = judge_crop(..., signal_results=signal_results)
# 只应该使用 success 的信号
```

---

## 📖 参考文档

- 完整设计：`NEW_DP_WORKFLOW_DESIGN.md` 第 2.2 节
- 窗口 1 输出格式：`CONTEXT_WINDOW_1_PHASE_B_TOOLS.md`
- 旧版本代码：`rubric_learning_v6/tools/mllm_crop_judge.py`

---

## ✅ 完成标准

1. `judge_crop()` 函数能接收新参数
2. 根据 dp_category 正确选择相关证据
3. 生成的 prompt 包含工具证据
4. 后向兼容（不传工具证据时正常运行）
5. 写单元测试（至少 3 个场景）
6. 用真实图像测试一次

---

## 🚀 开始开发

1. 备份旧版本 `judge_crop()`
2. 修改函数签名（添加新参数）
3. 实现 3 个辅助函数（get_relevant_*）
4. 修改 prompt 构建逻辑
5. 测试后向兼容性
6. 测试完整工具证据

**有问题随时在这个窗口问！**
