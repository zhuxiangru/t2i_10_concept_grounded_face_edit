# 🚀 窗口 2：Judge 增强 - 开始提示词

## 📋 任务概述

你正在实现**窗口 2：Phase C Judge 增强**

**目标**：让 Judge 能够接收和使用窗口 1 的工具证据，提升判断准确性

---

## 🎯 核心任务

修改文件：`tools/mllm_crop_judge.py`

### 当前状态（旧版）
```python
def judge_crop(
    src_crop, tgt_crop, dp_category, hypothesis, cv2_stats, engine='gpt-6-astra'
):
    # Judge 只能看到：裁剪图 + 3 个 CV2 指标
    prompt = f"判断 {dp_category}..."
    images = [src_crop, tgt_crop]
    verdict = call_mllm(prompt, images, engine)
    return verdict
```

### 目标状态（新版）
```python
def judge_crop(
    src_crop, tgt_crop, dp_category, hypothesis, cv2_stats,
    # ===== 新增参数 =====
    alignment_results=None,
    visualization_results=None,
    signal_results=None,
    roi_results=None,
    engine='gpt-6-astra'
):
    # Judge 可以看到：裁剪图 + CV2 + 可视化图 + 客观信号 + ROI 检测
    prompt = build_enhanced_prompt(...)
    images = [src_crop, tgt_crop] + select_relevant_viz(...)
    verdict = call_mllm(prompt, images, engine)
    return verdict
```

---

## 📖 参考文档

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v7

# 主要文档
cat CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md | less

# 查看窗口 1 的输出格式
cat tools/batch_alignment.py | grep -A 30 "Returns:"
cat tools/batch_visualization.py | grep -A 30 "Returns:"
cat tools/batch_signals.py | grep -A 30 "Returns:"
cat tools/batch_rois.py | grep -A 30 "Returns:"
```

---

## 🛠️ 实现步骤

### 步骤 1：备份旧版本
```bash
cd tools
cp mllm_crop_judge.py mllm_crop_judge_v6_backup.py
```

### 步骤 2：修改函数签名
```python
def judge_crop(
    src_crop, tgt_crop, dp_category, hypothesis, cv2_stats,
    # 新增参数（都有默认值，保证后向兼容）
    alignment_results=None,
    visualization_results=None,
    signal_results=None,
    roi_results=None,
    engine='gpt-6-astra'
):
```

### 步骤 3：实现 3 个辅助函数

#### 函数 1：选择相关的客观信号
```python
def get_relevant_signals(dp_category, signal_results):
    """根据 dp_category 选择相关的客观信号"""
    mapping = {
        'DP5_person': [
            'similarity_color_rgb',
            'similarity_color_lab',
            'face_distance_cosine',
        ],
        'DP4_objects': [
            'similarity_ssim',
        ],
        # ... 其他映射
    }
    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in signal_results.items() if k in relevant_names}
```

#### 函数 2：选择相关的可视化图
```python
def get_relevant_visualizations(dp_category, visualization_results):
    """根据 dp_category 选择相关的可视化图"""
    mapping = {
        'DP5_person': ['overlay_color', 'overlay_brightness'],
        'DP4_objects': ['diff_heatmap'],
        'DP6_spatial': ['canny_overlay'],
        # ... 其他映射
    }
    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in visualization_results.items() if k in relevant_names}
```

#### 函数 3：选择相关的 ROI
```python
def get_relevant_rois(dp_category, roi_results):
    """根据 dp_category 选择相关的 ROI 检测结果"""
    mapping = {
        'DP5_person': ['roi_target_face_src', 'roi_target_face_tgt'],
        'DP4_objects': ['roi_hat_src', 'roi_hat_tgt'],
        # ... 其他映射
    }
    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in roi_results.items() if k in relevant_names}
```

### 步骤 4：修改 prompt 构建逻辑
```python
def judge_crop(...):
    # 基础 prompt
    prompt = f"""
    任务：判断 {dp_category} 是否违规
    假设：{hypothesis}
    
    CV2 统计：
    - SSIM: {cv2_stats.get('ssim')}
    - MSE: {cv2_stats.get('mse')}
    """
    
    # 准备图像列表
    images = [src_crop, tgt_crop]
    image_descriptions = ["第 1 张：源图裁剪", "第 2 张：目标图裁剪"]
    
    # ===== 添加客观信号 =====
    if signal_results:
        prompt += "\n\n客观信号："
        relevant_signals = get_relevant_signals(dp_category, signal_results)
        for name, data in relevant_signals.items():
            if data.get('status') == 'success':
                prompt += f"\n- {data.get('interpretation')}"
    
    # ===== 添加可视化图 =====
    if visualization_results:
        relevant_viz = get_relevant_visualizations(dp_category, visualization_results)
        for name, data in relevant_viz.items():
            if data.get('status') == 'success':
                images.append(data['image'])
                image_descriptions.append(f"第 {len(images)} 张：{data.get('summary')}")
    
    # ===== 添加 ROI 信息 =====
    if roi_results:
        prompt += "\n\nROI 检测："
        relevant_rois = get_relevant_rois(dp_category, roi_results)
        for name, data in relevant_rois.items():
            if data.get('status') == 'success':
                prompt += f"\n- {name}: bbox={data.get('bbox')}, conf={data.get('confidence'):.2f}"
    
    # 图像说明
    prompt += "\n\n图像说明：\n" + "\n".join(image_descriptions)
    prompt += "\n\n请根据以上证据判断..."
    
    # 调用 MLLM
    verdict = call_mllm(prompt, images, engine)
    return verdict
```

---

## 🎯 DP Category 映射表

根据 `CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md` 第 2.2.2 节：

| DP Category | 相关可视化 | 相关客观信号 | 相关 ROI |
|------------|-----------|-------------|---------|
| **DP5_person** | overlay_color, overlay_brightness | similarity_color_rgb, similarity_color_lab, face_distance_cosine | roi_target_face |
| **DP4_objects** | diff_heatmap | similarity_ssim | roi_hat, roi_changed_region |
| **DP6_spatial** | canny_overlay, sift_keypoints_overlay | similarity_ssim | roi_target_face, roi_secondary_persons |
| **DP9_technical** | diff_heatmap, canny_overlay | similarity_lpips, similarity_ssim | roi_changed_region |
| **DP13_minimal_edit** | diff_heatmap | similarity_color_rgb, similarity_brightness | roi_changed_region |

---

## 🧪 测试用例

### 测试 1：后向兼容（不传工具证据）
```python
# 应该能正常运行，退化到旧版本行为
verdict = judge_crop(
    src_crop, tgt_crop,
    'DP5_person', '肤色变白',
    cv2_stats={'ssim': 0.89}
    # 不传 alignment_results, visualization_results 等
)
assert verdict is not None
```

### 测试 2：完整工具证据
```python
signal_results = {
    'similarity_color_rgb': {
        'status': 'success',
        'value': 0.88,
        'interpretation': 'RGB 颜色相似度 88%',
    }
}
visualization_results = {
    'overlay_color': {
        'status': 'success',
        'image': np.array(...),
        'summary': '颜色变化热力图',
    }
}

verdict = judge_crop(
    src_crop, tgt_crop,
    'DP5_person', '肤色变白',
    cv2_stats={'ssim': 0.89},
    signal_results=signal_results,
    visualization_results=visualization_results,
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
# 应该只使用 success 的信号，忽略 error 的
```

---

## ✅ 验收标准

### 代码质量
- [ ] 函数签名已修改（添加 4 个新参数）
- [ ] 3 个辅助函数已实现
- [ ] prompt 构建逻辑已修改
- [ ] 后向兼容（不传新参数也能运行）

### 功能正确性
- [ ] 测试 1 通过（后向兼容）
- [ ] 测试 2 通过（完整工具证据）
- [ ] 测试 3 通过（部分工具失败）
- [ ] 只使用 status='success' 的工具结果

### 文档
- [ ] docstring 更新（包含新参数说明）
- [ ] 添加使用示例

---

## 🏁 完成后

在主窗口报告：
```
窗口 2 完成报告：
- ✅ judge_crop() 函数签名已修改
- ✅ 3 个辅助函数已实现
- ✅ 后向兼容测试通过
- ✅ 完整工具证据测试通过
- ✅ 部分工具失败测试通过
```

或者遇到的问题。

---

## 📞 需要帮助？

在主窗口问我：
- "如何构建增强的 prompt？"
- "DP category 映射表在哪里？"
- "测试用例怎么写？"
- "后向兼容测试失败了"

---

**现在可以开始了！** 🚀
