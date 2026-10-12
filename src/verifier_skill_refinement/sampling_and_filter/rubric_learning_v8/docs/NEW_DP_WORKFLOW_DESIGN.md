# 新 DP 工作流设计（v7）

**更新日期**：2026-09-14  
**版本**：v7-workflow-draft-2  
**状态**：设计稿，基于旧 DP v6 的框架增强  
**目标**：通过增强工具和改进聚合逻辑，提升判断准确性

---

## 0. 核心理解

### 0.1 新 DP vs 旧 DP 的关系

**新 DP v7 = 旧 DP v6 的框架 + 增强的工具 + 新的聚合逻辑**

| 维度 | 旧 DP (v5/v6) | 新 DP (v7) | 改动类型 |
|------|---------------|------------|----------|
| **Phase A: ROI Detection** | MLLM Detector | 一样 | ✅ 无改动 |
| **Phase A.5: Classifier** | MLLM Classifier (M/P/F) | 一样 | ✅ 无改动 |
| **Phase B: Measurement** | 只有 CV2（3个基础指标） | CV2 + 配准（6）+ 可视化（5）+ 客观信号（8）+ ROI（4） | ❗️大幅增强（10→30个工具）❗️ |
| **Phase C: Judge** | MLLM Judge，输入有限 | MLLM Judge，输入丰富（有工具证据） | ❗️输入增强❗️ |
| **Phase C.5-C.7: Overrides** | Op-conditional / Arbiter / Spatial | 一样 | ✅ 无改动 |
| **Phase D: Aggregate** | min_score 逻辑 | H→E→P 逻辑 | ❗️聚合逻辑改变❗️ |

### 0.2 为什么要增加工具？

**问题**：旧 DP v6 的 Judge 判断依据不足
- Judge 只能看到：`crop_src`, `crop_tgt`, `cv2_stats: {ssim, mse, hist_corr}`
- 信息太少 → Judge 容易误判（尤其是肤色、空间关系等）

**解决方案**：新 DP v7 增加 30 个工具
- ✅ **配准工具（6种）**：对齐 src/tgt，消除位移/旋转干扰
- ✅ **可视化工具（5种）**：颜色变化热力图、Canny 边缘叠加、像素差异热图等
- ✅ **客观信号工具（8种）**：量化的相似度指标（颜色、亮度、SSIM、人脸距离等）
- ✅ **ROI 工具（4种）**：检测帽子、人脸、变化区域等

**效果**：Judge 现在可以看到**丰富的工具证据** → 判断更准确

**例子**：DP5 肤色判断
```
旧 DP v6：Judge 看 crop_src + crop_tgt + {ssim: 0.89}
         → Judge 需要自己从像素推断肤色变化 → 容易误判

新 DP v7：Judge 看 crop_src + crop_tgt + {ssim: 0.89} 
         + overlay_color（颜色变化热力图）
         + similarity_color_rgb: 0.88（量化的颜色相似度）
         → Judge 直接看热力图 → 判断更准确
```

### 0.3 工作流的基本结构

新 DP v7 **沿用旧 DP v6 的 Phase A→B→C→D 结构**，但在 Phase B 和 D 做了增强：

```text
Phase A: ROI Detection（MLLM，和 v6 一样）
  ↓
Phase A.5: Classifier（MLLM，和 v6 一样）
  ↓
Phase B: 工具证据生成（❗️大幅增强❗️）
  ├─ 旧工具：CV2 measurement（和 v6 一样）
  └─ 新工具：配准（6）+ 可视化（5）+ 客观信号（8）+ ROI（4）
  ↓
Phase C: Judge（MLLM，但现在有更丰富的工具证据输入）
  ↓
Phase C.5-C.7: Overrides/Arbiter/Spatial（和 v6 一样）
  ↓
Phase D: Aggregate（❗️新的 H→E→P 逻辑❗️）
```

---

## 1. 旧 DP 工作流回顾（v6）

### 1.0 完整代码流程

旧 DP v6 的完整流程在 `rubric_learning_v6/orchestrator/judge_one.py` 中实现，这是一个 **800 行的端到端函数**。

### 1.1 Phase A: ROI Detection（MLLM）

**输入**：`src_path`, `tgt_path`, `instruction`, `op`

**工具**：
- `detect_rois()`：MLLM Detector

**输出**：
```python
rois = [
    {
        "dp_category": "DP5_person",
        "bbox": [x1, y1, x2, y2],
        "hypothesis": "人物肤色变白",
        "label": "violation",
    },
    # ...
]
```

**特点**：
- 动态发现变化区域（不需要预先定义检查项）
- 每个 ROI 绑定到一个 DP category

---

### 1.2 Phase A.5: Classifier（MLLM）

**输入**：`src_path`, `rois`, `instruction`

**工具**：
- `classify_rois_batch()`：MLLM Classifier

**输出**：
```python
classify_results = [
    {
        "label": "M",  # modify / preserve / flexible
        "reason": "指令要求加帽子，属于修改",
        "dimension": "new_object",
    },
    # ...
]
```

**特点**：
- 将每个 ROI 分类为 M/P/F（modify/preserve/flexible）
- 用于后续的 Phase D 聚合

---

### 1.3 Phase B: CV2 Measurement（确定性工具）

**输入**：`src_path`, `tgt_path`, `rois`

**工具**：
- `compute_baseline_stats()`：全局统计（SSIM、MSE 等）
- `measure_pair()`：针对每个 ROI 的局部统计

**输出**：
```python
cv2_stats = {
    "ssim": 0.89,
    "mse": 123.4,
    "hist_corr": 0.92,
}
```

**特点**：
- 只有 3 个基础的客观信号
- **信息量不足**，Judge 判断依据有限

---

### 1.4 Phase C: Judge（MLLM）

**输入**：每个 ROI 的裁剪图 + CV2 统计

**工具**：
- `judge_crop()`：MLLM Judge

**过程**：
```python
per_roi_verdicts = []
for roi in rois:
    crop_src = crop_by_bbox_1000(src_path, roi.bbox)
    crop_tgt = crop_by_bbox_1000(tgt_path, roi.bbox)
    cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
    
    verdict = judge_crop(
        src_crop=crop_src,
        tgt_crop=crop_tgt,
        dp_category=roi.dp_category,
        hypothesis=roi.hypothesis,
        cv2_stats=cv2_stats,  # 只有 3 个指标
    )
    per_roi_verdicts.append(verdict)
```

**输出**：
```python
verdict = {
    "verdict": "violation",  # violation / authorized / ...
    "score": 3,
    "reason": "人物肤色明显变白",
    "dp_category": "DP5_person",
}
```

**问题**：
- Judge 只能看到 `crop_src`, `crop_tgt`, `cv2_stats`
- **没有可视化图**（颜色变化热力图、边缘叠加等）
- **缺少丰富的客观信号**（人脸距离、颜色相似度等）
- → Judge 容易误判

---

### 1.5 Phase C.5-C.7: Overrides / Arbiter / Spatial（规则 + MLLM）

**输入**：`per_roi_verdicts`

**工具**：
- `classify_change_type()`：MLLM 判断变化类型（zoom/rotation/...）
- `apply_arbiter()`：MLLM 仲裁冲突的 verdict
- `run_spatial_verification()`：MLLM 空间关系验证

**输出**：修正后的 `per_roi_verdicts`

**特点**：
- 针对特定 op 的修正逻辑
- 解决 ROI 之间的冲突

---

### 1.6 Phase D: Aggregate（min_score 逻辑）

**输入**：`per_roi_verdicts`

**逻辑**：
```python
# 旧 DP v6 的聚合逻辑
def aggregate_v6(per_roi_verdicts):
    # 找到最低分
    min_score = min(v['score'] for v in per_roi_verdicts)
    min_score_dp = [v['dp_category'] for v in per_roi_verdicts if v['score'] == min_score]
    
    # 判断 pass/fail
    if min_score < THRESHOLD:
        verdict = 'fail'
    else:
        verdict = 'pass'
    
    return {
        'verdict': verdict,
        'min_score': min_score,
        'min_score_dp': min_score_dp,
    }
```

**输出**：
```python
{
    "verdict": "fail",
    "min_score": 3,
    "min_score_dp": ["DP5_person"],
}
```

**问题**：
- min_score 逻辑简单粗暴
- 不区分 M/K/F（modify/keep/flexible）的重要性
- 无法体现编辑质量（E）和保持质量（P）的分离

---

### 1.7 旧 DP 使用的工具清单

| 工具类型 | 工具名称 | 输入 | 输出 | 用途 |
|---------|---------|------|------|------|
| **MLLM** | `detect_rois` | src, tgt, instruction | ROI 列表 | 发现变化区域 |
| **MLLM** | `classify_rois_batch` | src, rois, instruction | M/P/F 分类 | 判断 ROI 类型 |
| **MLLM** | `judge_crop` | crop_src, crop_tgt, cv2_stats | verdict, score | 判断 ROI 是否违规 |
| **MLLM** | `classify_change_type` | src, tgt, instruction | zoom/rotation/... | 判断变化类型 |
| **MLLM** | `apply_arbiter` | conflicting_verdicts | 仲裁结果 | 解决冲突 |
| **MLLM** | `run_spatial_verification` | per_roi_verdicts | 修正结果 | 空间关系验证 |
| **CV2** | `crop_by_bbox_1000` | image, bbox | 裁剪图 | 裁剪 ROI |
| **CV2** | `measure_pair` | crop_src, crop_tgt | ssim, mse, hist_corr | 局部统计 |
| **CV2** | `compute_baseline_stats` | src, tgt | 全局统计 | 全局统计 |
| **规则** | `is_stylized` | src, tgt | bool | 判断是否风格化 |

**总计**：10 个工具
- MLLM：6 个
- CV2：3 个
- 规则：1 个

---

---

## 2. 新 DP 工作流设计（v7）

### 2.0 总体架构

**新 DP v7 = 旧 DP v6 的框架 + 增强的工具 + 新的聚合逻辑**

```python
def judge_one_v7(uid, op, instruction, src_path, tgt_path, ...):
    """新 DP v7 的完整流程"""
    
    # ===== Phase A: ROI Detection（和 v6 一样）=====
    rois = detect_rois(src_path, tgt_path, instruction, op, ...)
    
    # ===== Phase A.5: Classifier（和 v6 一样）=====
    classify_results = classify_rois_batch(src_path, rois, instruction, ...)
    expanded_rois = expand_subrois(rois, classify_results)
    
    # ===== Phase B: 工具证据生成（❗️大幅增强❗️）=====
    # B.1 配准工具（全局，所有 ROI 共享）
    alignment_results = run_alignment_tools(src_path, tgt_path)
    
    # B.2 可视化工具（全局）
    visualization_results = run_visualization_tools(
        alignment_results['best_aligned']['aligned_src'],
        alignment_results['best_aligned']['aligned_tgt']
    )
    
    # B.3 客观信号工具（全局）
    signal_results = run_signal_tools(alignment_results, ...)
    
    # B.4 ROI 工具（全局）
    roi_results = run_roi_tools(alignment_results, ...)
    
    # B.5 基础 CV2（和 v6 一样）
    baseline = compute_baseline_stats(src_path, tgt_path)
    
    # ===== Phase C: Judge（输入增强了）=====
    per_roi_verdicts = []
    for roi in expanded_rois:
        crop_src = crop_by_bbox_1000(src_path, roi.bbox)
        crop_tgt = crop_by_bbox_1000(tgt_path, roi.bbox)
        cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
        
        # ❗️关键改动：把工具证据传给 Judge❗️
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
        )
        per_roi_verdicts.append(verdict)
    
    # ===== Phase C.5-C.7: Overrides/Arbiter/Spatial（和 v6 一样）=====
    apply_op_overrides(per_roi_verdicts, ...)
    apply_arbiter(per_roi_verdicts, ...)
    run_spatial_verification(per_roi_verdicts, ...)
    
    # ===== Phase D: Aggregate（❗️新的 H→E→P 逻辑❗️）=====
    aggregated = aggregate_hep(per_roi_verdicts)
    
    return {
        'per_roi_verdicts': per_roi_verdicts,
        'aggregated': aggregated,
        'tool_results': {
            'alignment': alignment_results,
            'visualization': visualization_results,
            'signals': signal_results,
            'rois': roi_results,
        }
    }
```

---

### 2.1 Phase B 的增强工具（10 → 30 个）

#### 2.1.1 配准工具（6 种）

**用途**：对齐 src/tgt，消除位移/旋转干扰，为后续工具提供配准后的图像

| 工具名称 | 适用场景 | 输入 | 输出 |
|---------|---------|------|------|
| `aligned_sift_zoom` | Zoom 任务，基于特征点配准 | src, tgt | aligned_src, aligned_tgt, transform_matrix, confidence |
| `aligned_yunet_zoom` | Zoom 任务，基于人脸关键点配准 | src, tgt | aligned_src, aligned_tgt, face_landmarks, confidence |
| `aligned_optical_flow` | Non-Zoom 任务，基于光流 | src, tgt | aligned_src, aligned_tgt, flow_field, confidence |
| `aligned_orb` | 通用，基于 ORB 特征 | src, tgt | aligned_src, aligned_tgt, transform_matrix, confidence |
| `aligned_ecc` | 通用，基于 ECC（增强相关系数） | src, tgt | aligned_src, aligned_tgt, warp_matrix, confidence |
| `aligned_phase_correlation` | 平移为主的任务 | src, tgt | aligned_src, aligned_tgt, shift_xy, confidence |

**并行策略**：
- 根据任务类型选择 2-3 种配准方法并行运行
- 选择 confidence 最高的作为主要配准结果
- 其他方法的结果作为备用（如果主要方法失败）

**输出格式**：
```python
alignment_results = {
    'aligned_sift_zoom': {
        'status': 'success',
        'aligned_src': np.array(...),
        'aligned_tgt': np.array(...),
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
    'best_aligned': 'aligned_sift_zoom',  # 选择 confidence 最高的
}
```

---

#### 2.1.2 可视化工具（5 种）

**用途**：生成可视化图像，帮助 Judge 直观判断变化

| 工具名称 | 用途 | 输入 | 输出 |
|---------|------|------|------|
| `overlay_brightness` | 亮度变化热力图 | aligned_src, aligned_tgt | 热力图（红=变亮，蓝=变暗） |
| `overlay_color` | 颜色变化热力图 | aligned_src, aligned_tgt | 热力图（红=变浅，蓝=变深） |
| `diff_heatmap` | 像素差异热力图 | aligned_src, aligned_tgt | 热力图（红=差异大） |
| `canny_overlay` | Canny 边缘叠加 | aligned_src, aligned_tgt | 红色=src边缘，绿色=tgt边缘 |
| `sift_keypoints_overlay` | SIFT 关键点匹配可视化 | aligned_src, aligned_tgt | 关键点+匹配线 |

**并行策略**：
- 全部并行生成（独立，无依赖）
- 根据 DP category 选择相关的可视化图传给 Judge

**输出格式**：
```python
visualization_results = {
    'overlay_color': {
        'status': 'success',
        'image': np.array(...),  # 可视化图
        'summary': '面部区域颜色变化明显，整体变浅约 15%',
    },
    'canny_overlay': {
        'status': 'success',
        'image': np.array(...),
        'summary': '边缘结构基本一致，嘴部区域有新增边缘',
    },
    # ...
}
```

---

#### 2.1.3 客观信号工具（8 种）

**用途**：提供量化的相似度/距离指标

| 工具名称 | 用途 | 输入 | 输出 |
|---------|------|------|------|
| `similarity_color_rgb` | RGB 颜色相似度 | aligned_src, aligned_tgt, roi | 相似度 [0,1] |
| `similarity_color_lab` | LAB 颜色相似度（更符合人眼） | aligned_src, aligned_tgt, roi | 相似度 [0,1] |
| `similarity_brightness` | 亮度相似度 | aligned_src, aligned_tgt, roi | 相似度 [0,1] |
| `similarity_ssim` | 结构相似度（SSIM） | aligned_src, aligned_tgt, roi | SSIM [0,1] |
| `similarity_lpips` | 感知相似度（LPIPS） | aligned_src, aligned_tgt, roi | 距离 [0,∞) |
| `face_distance_cosine` | 人脸特征余弦距离 | aligned_src, aligned_tgt | 距离 [0,2] |
| `face_distance_euclidean` | 人脸特征欧氏距离 | aligned_src, aligned_tgt | 距离 [0,∞) |
| `histogram_correlation` | 直方图相关系数 | aligned_src, aligned_tgt, roi | 相关系数 [-1,1] |

**并行策略**：
- 全部并行计算（独立，无依赖）
- 根据 DP category 选择相关指标传给 Judge

**输出格式**：
```python
signal_results = {
    'similarity_color_rgb': {
        'status': 'success',
        'value': 0.88,
        'interpretation': '颜色相似度 88%，有轻微变化',
    },
    'face_distance_cosine': {
        'status': 'success',
        'value': 0.15,
        'interpretation': '人脸特征距离 0.15，属于同一人',
    },
    # ...
}
```

---

#### 2.1.4 ROI 工具（4 种）

**用途**：检测特定对象/区域

| 工具名称 | 用途 | 输入 | 输出 |
|---------|------|------|------|
| `roi_target_face` | 检测目标人物的人脸 | image | bbox, landmarks, confidence |
| `roi_hat` | 检测帽子 | image | bbox, class, confidence |
| `roi_changed_region` | 检测变化区域 | src, tgt | bbox_list, change_type |
| `roi_secondary_persons` | 检测次要人物 | image | bbox_list, count |

**并行策略**：
- 全部并行检测（独立，无依赖）
- 结果用于验证 MLLM Detector 的输出，或作为补充

**输出格式**：
```python
roi_results = {
    'roi_target_face': {
        'status': 'success',
        'bbox': [x1, y1, x2, y2],
        'landmarks': {...},
        'confidence': 0.95,
    },
    'roi_hat': {
        'status': 'success',
        'bbox': [x1, y1, x2, y2],
        'class': 'beanie',
        'confidence': 0.88,
    },
    # ...
}
```

---

### 2.2 Phase C 的增强输入

#### 2.2.1 `judge_crop()` 函数的修改

**旧 DP v6**：
```python
def judge_crop(src_crop, tgt_crop, dp_category, hypothesis, cv2_stats):
    prompt = f"""
    任务：判断 {dp_category} 是否违规
    假设：{hypothesis}
    CV2 统计：{cv2_stats}
    """
    images = [src_crop, tgt_crop]
    verdict = call_mllm(prompt, images)
    return verdict
```

**新 DP v7**：
```python
def judge_crop(
    src_crop, tgt_crop, dp_category, hypothesis, cv2_stats,
    # 新增参数
    alignment_results=None,
    visualization_results=None,
    signal_results=None,
    roi_results=None,
):
    # 构建增强的 prompt
    prompt = f"""
    任务：判断 {dp_category} 是否违规
    假设：{hypothesis}
    
    CV2 统计：{cv2_stats}
    """
    
    # 添加客观信号
    if signal_results:
        prompt += "\n\n客观信号："
        if dp_category == 'DP5_person':
            # 肤色相关，加入颜色信号
            if 'similarity_color_rgb' in signal_results:
                prompt += f"\n- RGB 颜色相似度：{signal_results['similarity_color_rgb']['value']:.2f}"
            if 'similarity_color_lab' in signal_results:
                prompt += f"\n- LAB 颜色相似度：{signal_results['similarity_color_lab']['value']:.2f}"
        
        if dp_category == 'DP4_objects':
            # 对象检测相关，加入 ROI 信号
            if 'roi_hat' in roi_results:
                prompt += f"\n- 帽子检测：{roi_results['roi_hat']['class']}, 置信度 {roi_results['roi_hat']['confidence']:.2f}"
    
    # 准备图像（原始裁剪 + 相关的可视化图）
    images = [src_crop, tgt_crop]
    
    # 根据 dp_category 选择相关的可视化图
    if visualization_results:
        if dp_category == 'DP5_person':
            # 肤色相关，加入颜色变化图
            if 'overlay_color' in visualization_results:
                images.append(visualization_results['overlay_color']['image'])
                prompt += "\n\n第 3 张图：颜色变化热力图（红=变浅，蓝=变深）"
        
        if dp_category == 'DP6_spatial':
            # 空间关系相关，加入 Canny 叠加图
            if 'canny_overlay' in visualization_results:
                images.append(visualization_results['canny_overlay']['image'])
                prompt += "\n\n第 3 张图：Canny 边缘叠加（红=src，绿=tgt）"
    
    prompt += "\n\n请根据以上证据判断..."
    
    # 调用 MLLM
    verdict = call_mllm(prompt, images)
    return verdict
```

---

#### 2.2.2 不同 DP category 使用的工具证据

| DP Category | 相关的可视化 | 相关的客观信号 | 相关的 ROI |
|-------------|-------------|---------------|-----------|
| **DP5_person**（人物属性） | overlay_color, overlay_brightness | similarity_color_rgb/lab, face_distance | roi_target_face |
| **DP4_objects**（对象） | diff_heatmap | similarity_ssim | roi_hat, roi_changed_region |
| **DP6_spatial**（空间关系） | canny_overlay, sift_keypoints_overlay | similarity_ssim | roi_target_face, roi_secondary_persons |
| **DP9_technical**（技术质量） | diff_heatmap, canny_overlay | similarity_lpips, similarity_ssim | roi_changed_region |
| **DP13_minimal_edit**（最小编辑） | diff_heatmap | similarity_color_rgb, similarity_brightness | roi_changed_region |

---

### 2.3 Phase D 的新聚合逻辑（H→E→P）

#### 2.3.1 聚合逻辑

**旧 DP v6**：
```python
def aggregate_v6(per_roi_verdicts):
    min_score = min(v['score'] for v in per_roi_verdicts)
    if min_score < THRESHOLD:
        verdict = 'fail'
    else:
        verdict = 'pass'
    return {'verdict': verdict, 'min_score': min_score}
```

**新 DP v7**：
```python
def aggregate_hep(per_roi_verdicts):
    """H→E→P 聚合逻辑"""
    
    # 1. H: Hard Gate（硬性门槛）
    hard_gate_items = [v for v in per_roi_verdicts if v.get('hep_usage', {}).get('hard_gate')]
    if any(v['verdict'] == 'violation' for v in hard_gate_items):
        return {
            'verdict': 'fail',
            'reason': 'hard_gate',
            'failed_checks': [v['dp_category'] for v in hard_gate_items if v['verdict'] == 'violation'],
        }
    
    # 2. E: Edit Quality（编辑质量）
    modify_items = [v for v in per_roi_verdicts if v.get('requirement_mode') == 'modify']
    if modify_items:
        E = sum(v['score'] for v in modify_items) / len(modify_items)
    else:
        E = None  # 没有 modify 检查项
    
    # 3. P: Preserve Quality（保持质量）
    keep_items = [v for v in per_roi_verdicts if v.get('requirement_mode') == 'keep']
    if keep_items:
        P = sum(v['score'] for v in keep_items) / len(keep_items)
    else:
        P = None  # 没有 keep 检查项
    
    # 4. 未知处理
    unknown_items = [v for v in per_roi_verdicts if v.get('verdict') == 'unknown']
    if unknown_items:
        return {
            'verdict': 'unknown',
            'reason': 'insufficient_evidence',
            'E': E,
            'P': P,
            'unknown_checks': [v['dp_category'] for v in unknown_items],
        }
    
    # 5. Final Verdict
    EDIT_THRESHOLD = 7  # E 分数阈值
    PRESERVE_THRESHOLD = 7  # P 分数阈值
    
    if E is not None and E < EDIT_THRESHOLD:
        return {'verdict': 'fail', 'reason': 'edit_quality_low', 'E': E, 'P': P}
    
    if P is not None and P < PRESERVE_THRESHOLD:
        return {'verdict': 'fail', 'reason': 'preserve_quality_low', 'E': E, 'P': P}
    
    return {'verdict': 'pass', 'E': E, 'P': P}
```

---

#### 2.3.2 H/E/P 的定义

| 层级 | 名称 | 含义 | 示例 |
|------|------|------|------|
| **H** | Hard Gate | 硬性门槛，一票否决 | 人脸身份变了、性别变了、背景完全替换 |
| **E** | Edit Quality | 编辑质量，修改类检查项的平均分 | 帽子的存在性、微笑的程度、裁切的正确性 |
| **P** | Preserve Quality | 保持质量，保持类检查项的平均分 | 肤色不变、背景不变、未授权属性不变 |

**判断顺序**：
1. 先看 H：任何一个 Hard Gate 失败 → `verdict: fail`
2. 再看 E：编辑质量低于阈值 → `verdict: fail`
3. 再看 P：保持质量低于阈值 → `verdict: fail`
4. 全部通过 → `verdict: pass`

---

## 3. 工具使用规则

### 3.1 Zoom vs Non-Zoom 任务的工具选择

| 工具类型 | Zoom 任务 | Non-Zoom 任务 |
|---------|----------|---------------|
| **配准工具** | `aligned_sift_zoom`, `aligned_yunet_zoom` | `aligned_optical_flow`, `aligned_orb`, `aligned_ecc` |
| **可视化工具** | 全部可用 | 全部可用 |
| **客观信号工具** | 全部可用 | 全部可用 |
| **ROI 工具** | 全部可用 | 全部可用 |

**任务类型判断**：
- 在 Phase A 之前，先调用 `classify_task_type(src, tgt, instruction)` 判断任务类型
- 根据任务类型选择合适的配准工具

---

### 3.2 工具证据的置信度标记

每个工具的输出都应该包含 `status` 字段，表示执行状态：

| Status | 含义 | 处理方式 |
|--------|------|---------|
| `success` | 成功，结果可靠 | 正常使用 |
| `estimated` | 部分成功，结果是估计值 | 使用，但在 prompt 中标记"估计值" |
| `unavailable` | 无法执行（如检测不到人脸） | 不使用，Judge 标记为信息不足 |
| `error` | 执行出错 | 不使用，记录错误日志 |

**示例**：
```python
{
    'similarity_color_rgb': {
        'status': 'success',
        'value': 0.88,
    },
    'roi_hat': {
        'status': 'unavailable',
        'reason': '未检测到帽子',
    },
    'face_distance_cosine': {
        'status': 'error',
        'reason': 'Face encoder 加载失败',
    },
}
```

---

### 3.3 MLLM 调用策略

#### 3.3.1 Phase A-C 的 MLLM 调用顺序

```text
Phase A: detect_rois (1 次)
  ↓
Phase A.5: classify_rois_batch (1 次)
  ↓
Phase B: 工具证据生成（无 MLLM 调用）
  ↓
Phase C: judge_crop (N 次，N = ROI 数量)
  ↓ 并行，限流
Phase C.5: classify_change_type (0-1 次，按需)
Phase C.6: apply_arbiter (0-1 次，按需)
Phase C.7: run_spatial_verification (0-1 次，按需)
```

#### 3.3.2 并发限流

- **Phase C 的 `judge_crop`**：并行执行，但限制并发数（如 5 个）
- **Phase C.5-C.7**：串行执行（依赖 Phase C 的结果）

#### 3.3.3 Fallback 策略

如果某个 MLLM 工具调用失败：
1. **重试**：最多重试 2 次
2. **降级**：如果仍失败，标记为 `error`，不阻塞整个流程
3. **聚合时处理**：Phase D 聚合时，如果关键检查项失败 → `verdict: unknown`

---

### 3.4 工具执行的并行策略

#### 3.4.1 Phase B 的并行分组

```python
# 第一批：配准工具（串行，因为后续工具依赖配准结果）
alignment_results = run_alignment_tools_parallel(src, tgt)  # 内部并行
best_aligned = select_best_alignment(alignment_results)

# 第二批：可视化 + 客观信号 + ROI（全部并行，无依赖）
with ThreadPoolExecutor() as executor:
    future_viz = executor.submit(run_visualization_tools, best_aligned['aligned_src'], best_aligned['aligned_tgt'])
    future_signals = executor.submit(run_signal_tools, best_aligned['aligned_src'], best_aligned['aligned_tgt'])
    future_rois = executor.submit(run_roi_tools, best_aligned['aligned_src'], best_aligned['aligned_tgt'])
    
    visualization_results = future_viz.result()
    signal_results = future_signals.result()
    roi_results = future_rois.result()
```

#### 3.4.2 Phase C 的并行

```python
# 所有 ROI 的 judge_crop 并行执行，限制并发数
with ThreadPoolExecutor(max_workers=5) as executor:
    futures = [
        executor.submit(judge_crop, roi, alignment_results, visualization_results, ...)
        for roi in expanded_rois
    ]
    per_roi_verdicts = [f.result() for f in futures]
```

---

## 4. 新旧 DP 对比总结

### 4.1 核心区别

| 维度 | 旧 DP (v6) | 新 DP (v7) | 改进效果 |
|------|-----------|-----------|---------|
| **Phase A** | MLLM Detector | 一样 | 无变化 |
| **Phase A.5** | MLLM Classifier | 一样 | 无变化 |
| **Phase B** | 只有 CV2（3 个指标） | CV2 + 配准（6）+ 可视化（5）+ 客观信号（8）+ ROI（4） | ✅ **判断依据更充分** |
| **Phase C** | Judge 看到：crop + 3 个指标 | Judge 看到：crop + 可视化图 + 客观信号 | ✅ **判断更准确** |
| **Phase C.5-C.7** | Overrides/Arbiter/Spatial | 一样 | 无变化 |
| **Phase D** | min_score 逻辑 | H→E→P 逻辑 | ✅ **体现 E/P 分离** |
| **工具数量** | 10 个 | 30 个 | ✅ **覆盖更全面** |
| **成本** | 中等（少量 MLLM 调用） | 中等（工具增加，但 MLLM 调用数量一样） | 成本略增（主要是 CV2/ROI 工具） |

---

### 4.2 改进点

1. **Phase B 的工具大幅增强**
   - 从 3 个 CV2 指标 → 30 个工具
   - 提供配准、可视化、丰富的客观信号

2. **Phase C 的 Judge 输入更丰富**
   - Judge 可以看到颜色变化热力图、边缘叠加图等
   - 判断依据从"纯视觉推断" → "视觉 + 客观证据"

3. **Phase D 的聚合逻辑更合理**
   - 从 min_score → H→E→P
   - 体现编辑质量（E）和保持质量（P）的分离
   - 支持硬性门槛（H）一票否决

4. **工具可扩展**
   - 如果某些判断信息不足，可以继续增加工具
   - 工具之间相对独立，容易增删

5. **未知处理更严格**
   - 信息不足时标记为 `unknown`，不强行打分
   - 保证判断质量

---

## 5. 下一步行动

### 5.1 实现优先级

#### 优先级 1：Phase B 工具批量调用脚本

1. **`run_alignment_tools(src, tgt, task_type)`**
   - 输入：src_path, tgt_path, task_type
   - 输出：alignment_results（6 种配准方法的结果）
   - 文件：`rubric_learning_v7/tools/batch_alignment.py`

2. **`run_visualization_tools(aligned_src, aligned_tgt)`**
   - 输入：配准后的图像
   - 输出：visualization_results（5 种可视化图）
   - 文件：`rubric_learning_v7/tools/batch_visualization.py`

3. **`run_signal_tools(aligned_src, aligned_tgt, rois=None)`**
   - 输入：配准后的图像，可选的 ROI 列表
   - 输出：signal_results（8 种客观信号）
   - 文件：`rubric_learning_v7/tools/batch_signals.py`

4. **`run_roi_tools(src, tgt)`**
   - 输入：原始图像（不需要配准）
   - 输出：roi_results（4 种 ROI 检测）
   - 文件：`rubric_learning_v7/tools/batch_rois.py`

#### 优先级 2：修改 `judge_crop()` 函数

5. **`judge_crop()` 接收工具证据**
   - 修改 `rubric_learning_v7/tools/mllm_crop_judge.py`
   - 新增参数：alignment_results, visualization_results, signal_results, roi_results
   - 根据 dp_category 选择相关的证据传入 prompt

#### 优先级 3：实现新的聚合逻辑

6. **`aggregate_hep(per_roi_verdicts)`**
   - 文件：`rubric_learning_v7/orchestrator/aggregator_hep.py`
   - 实现 H→E→P 三层聚合
   - 处理未知情况

#### 优先级 4：修改 `judge_one()` 主函数

7. **修改 `judge_one_v7()`**
   - 文件：`rubric_learning_v7/orchestrator/judge_one.py`
   - 在 Phase B 调用新的工具批量函数
   - 在 Phase C 传递工具证据给 `judge_crop()`
   - 在 Phase D 调用 `aggregate_hep()`

---

### 5.2 A 轮验证流程（可选）

如果需要人工验证 SOP，可以增加以下步骤：

1. **为 6 个候选生成工具证据**
   ```bash
   python -m rubric_learning_v7.scripts.run_tools_for_candidates \
       --manifest candidate_groups_all.jsonl \
       --output tool_results/ \
       --limit 6
   ```

2. **生成标注 HTML**
   ```bash
   python -m rubric_learning_v7.scripts.build_atomic_check_annotation \
       --manifest candidate_groups_all.jsonl \
       --tool-results tool_results/ \
       --output /tmp/annotation.html
   ```

3. **人工标注**
   - 在浏览器打开 `/tmp/annotation.html`
   - 根据工具证据标注每个检查项

4. **分析标注结果**
   ```bash
   python -m rubric_learning_v7.scripts.analyze_annotations \
       --input annotations.jsonl \
       --output analysis_report.md
   ```

5. **根据分析结果优化 SOP**
   - 如果工具证据不足 → 增加新工具
   - 如果检查项定义不清 → 修改 expectation
   - 如果判断逻辑有问题 → 修改聚合逻辑

---

### 5.3 待确认的设计决策

1. **配准工具的选择策略**
   - 当前：选择 confidence 最高的作为主要配准
   - 备选：多数投票（majority voting）

2. **可视化图的传递方式**
   - 当前：根据 dp_category 选择相关的可视化图
   - 备选：全部传给 Judge，让 Judge 自己选择

3. **客观信号的阈值**
   - 当前：只传数值，不设阈值
   - 备选：设定阈值，自动判断（如颜色相似度 < 0.85 → 肤色可能变了）

4. **ROI 工具与 MLLM Detector 的关系**
   - 当前：ROI 工具作为补充证据，不替代 Detector
   - 备选：先用 ROI 工具，只在必要时调用 Detector（降低成本）

5. **H/E/P 的阈值设定**
   - 当前：E_THRESHOLD = 7, P_THRESHOLD = 7
   - 备选：根据任务类型动态调整（如 zoom 任务的 E 阈值更高）

6. **未知处理的严格程度**
   - 当前：任何关键检查项为 unknown → 整体 unknown
   - 备选：允许少量 unknown，只在超过一定比例时才标记整体 unknown

---

## 6. 附录

### 6.1 完整的工具清单（30 个）

#### 配准工具（6 个）
1. `aligned_sift_zoom`
2. `aligned_yunet_zoom`
3. `aligned_optical_flow`
4. `aligned_orb`
5. `aligned_ecc`
6. `aligned_phase_correlation`

#### 可视化工具（5 个）
7. `overlay_brightness`
8. `overlay_color`
9. `diff_heatmap`
10. `canny_overlay`
11. `sift_keypoints_overlay`

#### 客观信号工具（8 个）
12. `similarity_color_rgb`
13. `similarity_color_lab`
14. `similarity_brightness`
15. `similarity_ssim`
16. `similarity_lpips`
17. `face_distance_cosine`
18. `face_distance_euclidean`
19. `histogram_correlation`

#### ROI 工具（4 个）
20. `roi_target_face`
21. `roi_hat`
22. `roi_changed_region`
23. `roi_secondary_persons`

#### 旧 DP 保留的工具（7 个）
24. `detect_rois`（MLLM）
25. `classify_rois_batch`（MLLM）
26. `judge_crop`（MLLM）
27. `crop_by_bbox_1000`（CV2）
28. `measure_pair`（CV2）
29. `compute_baseline_stats`（CV2）
30. `is_stylized`（规则）

**注**：Phase C.5-C.7 的工具（classify_change_type, apply_arbiter, run_spatial_verification）未计入，因为它们是条件执行的。

---

### 6.2 工具注册表文件

所有工具的详细定义在：`rubric_learning_v7/tools/COMPLETE_TOOL_REGISTRY.md`

包含每个工具的：
- 输入参数
- 输出格式
- 适用场景
- 实现文件路径
- 依赖的外部库

---

### 6.3 示例：完整的 judge_one_v7 调用

```python
from rubric_learning_v7.orchestrator.judge_one import judge_one

result = judge_one(
    uid="pico_sft_231245_v0::gen1",
    op="edit_face_attribute",
    instruction="让这个人微笑",
    src_path="/path/to/src.jpg",
    tgt_path="/path/to/tgt.jpg",
    engine="gpt-6-astra",  # 主要的 MLLM
    verbose=True,
)

# 输出：
# {
#   'per_roi_verdicts': [...],
#   'aggregated': {
#       'verdict': 'pass',
#       'E': 8.5,  # 编辑质量
#       'P': 9.2,  # 保持质量
#   },
#   'tool_results': {
#       'alignment': {...},
#       'visualization': {...},
#       'signals': {...},
#       'rois': {...},
#   }
# }
```

---

**文档结束**

### 1.1 主流程：judge_one.py

```python
# Phase A: ROI Detection (MLLM, N=3 consensus)
rois = detect_rois(src, tgt, instruction, op, stylize_hint, engine)
# 输出：[{dp_category, bbox, hypothesis, label}, ...]

# Phase A.5: M/P/F Classifier (MLLM, per-ROI or batched)
classify_results = classify_rois_batch(src, rois, instruction, task_context, engine)
# 输出：[{label: "M"/"P"/"F", reason, dimension}, ...]
expanded_rois = expand_subrois(rois, classify_results)

# Phase B: CV2 Measurement (确定性)
baseline = compute_baseline_stats(src, tgt)
for roi in expanded_rois:
    crop_src, crop_tgt = crop_by_bbox_1000(src/tgt, roi.bbox)
    roi.cv2_stats = measure_pair(crop_src, crop_tgt, baseline)

# Phase C: Judge (MLLM, concurrent)
for roi in expanded_rois:
    if roi._mpf_label == "F":
        skip
    verdict = judge_crop(crop_src, crop_tgt, dp_category, hypothesis, 
                         instruction, cv2_stats, engine)
    # 输出：{verdict: "violation"/"no_change"/"authorized", 
    #       certainty, visual_observation, reasoning}

# Phase C.5: Op-conditional Overrides (text-only LLM)
for roi in per_roi_verdicts:
    if op in ["identity_swap", "age_gender"] and roi.verdict == "violation":
        change_type = classify_change_type(instruction, op, mpf_label, 
                                           dp_category, roi_label, 
                                           judge_observation, judge_reasoning)
        # 输出：{change_type: "target_side_effect"/"authorized_change"/...}
        if change_type not in REAL_VIOLATIONS:
            roi.verdict = "authorized"  # override

# Phase C.6: Authorization Arbiter (强模型 MLLM)
apply_arbiter(per_roi_verdicts, src, tgt, instruction, engine)
# 因果必然性 + 空间约束 → 追认 violation→authorized

# Phase C.7: Spatial Geometry Verifier (5张图 MLLM)
run_spatial_verification(per_roi_verdicts, src, tgt, instruction, engine)
# Canny叠图 + 像素差异热图 → 二次验证 DP2/DP6/DP10

# Phase D: Aggregate
aggregated = aggregate(per_roi_verdicts)
# 输出：{verdict: "pass"/"fail", severity, min_score, min_score_dp}
```

### 1.2 旧 DP 使用的工具

| 工具类型 | 工具名 | 输入 | 输出 | 用途 |
|---------|--------|------|------|------|
| **MLLM ROI** | `detect_rois` | src+tgt+instruction | [{dp, bbox, hypothesis}] | 动态发现变化区域 |
| **MLLM Classifier** | `classify_roi` | src+bbox+instruction | {label: M/P/F, dimension} | 判断 ROI 是否授权 |
| **MLLM Judge** | `judge_crop` | crop_src+crop_tgt+hypothesis+cv2 | {verdict, certainty, observation} | 判断变化是否违规 |
| **Text Classifier** | `classify_change_type` | instruction+observation | {change_type} | 判断变化类型 |
| **MLLM Arbiter** | `apply_arbiter` | src+tgt+verdict | authorize/deny | 事后追认授权 |
| **MLLM Spatial** | `run_spatial_verification` | src+tgt+Canny+diff | confirm/reject | 像素级二次验证 |
| **CV2 Measure** | `measure_pair` | crop_src+crop_tgt | {ssim, mse, hist_corr, ...} | 客观相似度 |
| **CV2 Baseline** | `compute_baseline_stats` | src+tgt | {baseline_ssim, ...} | 全图基准 |
| **CV2 Crop** | `crop_by_bbox_1000` | image+bbox | cropped_image | 裁剪 ROI |
| **Stylize** | `is_stylized` | src | {is_stylized, reason} | 检测风格化 |

### 1.3 旧 DP 的问题

1. **MLLM 噪声**：Detector N=3 采样不稳定（35% ROI 单次不复现）
2. **Judge 幻觉**：zoom-in 任务中 Judge 看 crop 误判为 zoom
3. **证据不透明**：verdict 文本难以验证，无法追溯到客观信号
4. **工具重复**：Arbiter、Spatial Verifier 都在"救"Judge 的误判
5. **分数直出**：没有人工复核机会，错误直接进入训练

---

## 2. 新 DP 工作流设计（v7）

### 2.1 总体流程

```text
阶段 0: 预检与对象绑定
  ├─ 任务分类（zoom/non-zoom）
  ├─ 对象绑定（target_person, secondary_persons, background_objects）
  └─ 配准选择（aligned_sift_zoom / aligned_yunet_zoom / aligned_*_similarity）

阶段 1: 检查项定义
  ├─ 根据 instruction 生成检查项清单
  ├─ 每条检查项：{check_id, subject, property, scope, main_dp, 
  │               requirement_mode, expectation, applicability}
  └─ 绑定 executor_type 和 evidence_types

阶段 2: 工具证据生成（批量并行）
  ├─ 配准工具（6种）
  ├─ 可视化工具（5种）
  ├─ 客观信号工具（8种）
  ├─ ROI 工具（4种）
  └─ MLLM 工具（6种，按需调用）

阶段 3: 证据→检查项映射
  ├─ 为每条检查项收集相关证据
  ├─ 生成 VQA 问题（如需要）
  └─ 标记 evidence 可用性（available/estimated/unavailable/error）

阶段 4: 人工标注
  ├─ 查看 src + tgt + evidence
  ├─ 确认检查项状态（pass/fail/unknown/needs_review）
  ├─ 评分（0-10）+ severity + confidence
  └─ 记录 atomic_defect_id 和 reason

阶段 5: H→E→P 聚合（代码）
  ├─ H: 硬性门槛筛选
  ├─ E: 编辑质量平均（modify 检查项）
  ├─ P: 保持质量平均（keep 检查项）
  └─ 最终 verdict: pass/fail + min_score_dp
```

### 2.2 阶段 0: 预检与对象绑定

**目标**：确定任务类型、配准方法和对象角色

**工具**：
- `classify_task_type`（MLLM）：zoom/non-zoom/rotation
- `detect_target_objects`（MLLM）：标注 target_person bbox
- `validate_alignment`（几何）：确认配准成功

**输出**：
```yaml
task_type: zoom | non_zoom | rotation
target_person:
  bbox: [x1, y1, x2, y2]  # 归一化坐标
  role: target
alignment_method: aligned_sift_zoom | aligned_yunet_zoom | aligned_*_similarity
alignment_status: success | partial | failed
secondary_persons: [{bbox, role: secondary}, ...]
background_objects: [{bbox, role: background, label}, ...]
```

**决策规则**：
- **Zoom 任务**：局部判断只用 `aligned_*_zoom`；原坐标图只作诊断
- **Non-zoom 任务**：可用原坐标的 6 种共享证据
- **配准失败**：标记 `alignment_status: failed`，部分检查项标为 `not_applicable`

---

### 2.3 阶段 1: 检查项定义

**目标**：根据 instruction 生成固定的检查项清单

**输入**：
- `instruction`: "给目标人物加一顶红色帽子"
- `source_image`: 源图路径
- `task_type`: zoom/non_zoom
- `bound_objects`: 阶段 0 的对象绑定

**工具**：
- `generate_check_items`（规则引擎 + MLLM 辅助）

**输出**（示例：加帽子任务）：
```yaml
check_items:
  - check_id: HAT-01
    subject_ref: target_person
    property: hat_existence_and_appearance
    scope: head_region
    main_dp: DP4
    requirement_mode: modify
    expectation: 目标人物头部出现红色帽子，颜色和基本外观符合指令，帽子没有缺失或明显残缺
    applicability: 目标人物头部可见
    executor_type: mllm_vqa
    evidence_types: [overlay_brightness, overlay_color, roi_hat]
    hep_usage: {hard_gate: true, edit_quality: true, preserve_quality: false}
    
  - check_id: HAT-02
    subject_ref: target_person + hat
    property: spatial_relationship
    scope: head_region
    main_dp: DP6
    requirement_mode: modify
    expectation: 帽子位于目标人物头部，与头部位置和朝向相符，不能悬空或穿入头部
    applicability: 帽子和头部都可见
    executor_type: hybrid  # geometry + mllm_vqa
    evidence_types: [overlay_brightness, roi_hat, canny_overlay]
    hep_usage: {hard_gate: true, edit_quality: true, preserve_quality: false}
    
  - check_id: HAT-03a
    subject_ref: target_person
    property: skin_tone
    scope: visible_face
    main_dp: DP5
    requirement_mode: keep
    expectation: 除帽子遮挡造成的合理变化外，目标人物可见肤色保持源图基准
    applicability: 目标人物面部可见
    executor_type: mllm_vqa
    evidence_types: [overlay_color, similarity_color_rgb, aligned_sift_zoom]
    hep_usage: {hard_gate: true, edit_quality: false, preserve_quality: true}
    
  - check_id: HAT-03b
    subject_ref: target_person
    property: unauthorized_facial_features
    scope: visible_face
    main_dp: DP5
    requirement_mode: keep
    expectation: 除帽子遮挡造成的合理变化外，目标人物可见面部特征（眉眼鼻唇）不发生未授权改变
    applicability: 目标人物面部可见
    executor_type: mllm_vqa
    evidence_types: [overlay_brightness, aligned_yunet_zoom, similarity_masked_face]
    hep_usage: {hard_gate: true, edit_quality: false, preserve_quality: true}
    
  - check_id: HAT-04
    subject_ref: secondary_persons
    property: protected_attributes
    scope: visible_secondary_persons
    main_dp: DP5
    requirement_mode: keep
    expectation: 可见非目标人物的受保护属性不因加帽子任务发生未授权变化
    applicability: 存在可见的非目标人物
    executor_type: mllm_vqa
    evidence_types: [overlay_color, similarity_color_rgb]
    hep_usage: {hard_gate: false, edit_quality: false, preserve_quality: true}
    
  - check_id: HAT-05
    subject_ref: hat
    property: edge_quality
    scope: hat_boundary
    main_dp: DP9
    requirement_mode: flexible
    expectation: 帽子边缘没有明显接缝、重影、光晕、贴图感或局部异常模糊
    applicability: 帽子存在
    executor_type: mllm_vqa
    evidence_types: [overlay_brightness, diff_pixel_heatmap, canny_overlay]
    hep_usage: {hard_gate: false, edit_quality: true, preserve_quality: false}
```

**关键规则**：
1. 同一对象的不同属性分别建项（肤色、面部特征分开）
2. M/K/F 明确区分，不混淆
3. `executor_type` 和 `evidence_types` 在这个阶段绑定
4. `hep_usage` 预先定义（后续可调整阈值）

---

### 2.4 阶段 2: 工具证据生成

**目标**：并行生成所有工具证据，不做判断

**工具调用顺序**（优先级）：

#### 2.4.1 配准工具（最高优先级，阻塞后续）
```python
# 1. 配准工具（6种，串行）
alignment_results = {
    'aligned_sift_zoom': run_sift_alignment(src, tgt, zoom_bbox),
    'aligned_yunet_zoom': run_yunet_alignment(src, tgt, zoom_bbox),
    'aligned_sift_similarity': run_sift_similarity_alignment(src, tgt),
    'aligned_yunet_similarity': run_yunet_similarity_alignment(src, tgt),
    'aligned_dino_similarity': run_dino_similarity_alignment(src, tgt),
    'aligned_superpoint_similarity': run_superpoint_similarity_alignment(src, tgt),
}
# 输出：{method: {status, aligned_src, aligned_tgt, metadata}}
```

#### 2.4.2 可视化工具（依赖配准，并行）
```python
# 2. 可视化工具（5种，并行）
visualization_results = parallel_run([
    ('overlay_brightness', generate_brightness_overlay, [aligned_src, aligned_tgt]),
    ('overlay_color', generate_color_overlay, [aligned_src, aligned_tgt]),
    ('canny_overlay', generate_canny_overlay, [aligned_src, aligned_tgt]),
    ('canny_with_background', generate_canny_with_bg, [aligned_src, aligned_tgt]),
    ('diff_pixel_heatmap', generate_pixel_diff_heatmap, [aligned_src, aligned_tgt]),
])
# 输出：{tool: {status, image_path, metadata}}
```

#### 2.4.3 客观信号工具（依赖配准，并行）
```python
# 3. 客观信号工具（8种，并行）
signal_results = parallel_run([
    ('similarity_masked_face', compute_masked_face_similarity, [aligned_src, aligned_tgt, face_mask]),
    ('similarity_color_rgb', compute_color_similarity, [aligned_src, aligned_tgt]),
    ('similarity_brightness', compute_brightness_similarity, [aligned_src, aligned_tgt]),
    ('similarity_ssim', compute_ssim, [aligned_src, aligned_tgt]),
    ('similarity_lpips', compute_lpips, [aligned_src, aligned_tgt]),
    ('similarity_dino_feature', compute_dino_feature_sim, [aligned_src, aligned_tgt]),
    ('similarity_clip_feature', compute_clip_feature_sim, [aligned_src, aligned_tgt]),
    ('face_distance_cosine', compute_face_embedding_distance, [aligned_src, aligned_tgt]),
])
# 输出：{tool: {status, value, metadata}}
```

#### 2.4.4 ROI 工具（依赖配准，并行）
```python
# 4. ROI 工具（4种，并行）
roi_results = parallel_run([
    ('roi_target_face', detect_face_bbox, [aligned_tgt, 'target']),
    ('roi_secondary_faces', detect_face_bbox, [aligned_tgt, 'all']),
    ('roi_hat', detect_object_bbox, [aligned_tgt, 'hat']),
    ('roi_change_regions', detect_change_regions, [aligned_src, aligned_tgt]),
])
# 输出：{tool: {status, bboxes: [{bbox, confidence, label}]}}
```

#### 2.4.5 MLLM 工具（按需调用，串行或限流并行）
```python
# 5. MLLM 工具（6种，按需调用）
mllm_results = {}
for check_item in check_items:
    if check_item.executor_type == 'mllm_vqa':
        tool_name = select_mllm_tool(check_item.main_dp, check_item.property)
        # 工具映射：
        # - DP5 人物属性 → vqa_person_attribute
        # - DP4 物体属性 → vqa_object_attribute
        # - DP6 关系 → vqa_spatial_relationship
        # - DP9 质量 → vqa_image_quality
        # - 通用 → vqa_generic
        
        evidence_images = collect_evidence_images(check_item.evidence_types, 
                                                   alignment_results, 
                                                   visualization_results)
        
        question = generate_vqa_question(check_item)
        # 示例：
        # "相对源图，目标人物的肤色是否保持不变（允许小幅光照差异）？"
        # answer_options: ["完全保持", "轻微变化", "明显变化", "大幅变化", "无法判断"]
        
        mllm_results[check_item.check_id] = call_mllm_tool(
            tool_name=tool_name,
            question=question,
            images=evidence_images,  # [src, tgt, overlay_color, aligned_zoom]
            answer_options=check_item.answer_schema,
            engine='gpt-6-astra',
        )
        # 输出：{status, answer, confidence, reasoning}
```

**工具输出统一格式**：
```python
{
    'status': 'success' | 'estimated' | 'unavailable' | 'error',
    'result': <tool-specific-output>,
    'metadata': {
        'tool_version': '1.0.0',
        'elapsed_sec': 0.5,
        'engine': 'gpt-6-astra',  # if MLLM
        'error_msg': '...',  # if error
    }
}
```

---

### 2.5 阶段 3: 证据→检查项映射

**目标**：为每条检查项收集相关证据，生成标注 payload

**输入**：
- `check_items`（阶段 1）
- `tool_results`（阶段 2）

**输出**（每条检查项）：
```yaml
check_id: HAT-03a
subject_ref: target_person
property: skin_tone
main_dp: DP5
requirement_mode: keep
expectation: 除帽子遮挡造成的合理变化外，目标人物可见肤色保持源图基准
applicability: 目标人物面部可见

# 证据收集
evidence_collected:
  - evidence_type: overlay_color
    status: success
    path: /tmp/.../overlay_color.png
  - evidence_type: similarity_color_rgb
    status: success
    value: 0.92
  - evidence_type: aligned_sift_zoom
    status: success
    paths: [aligned_src.png, aligned_tgt.png]

# MLLM VQA（如果需要）
vqa_question: "相对源图，目标人物的肤色是否保持不变（允许小幅光照差异）？"
vqa_answer_options: ["完全保持", "轻微变化", "明显变化", "大幅变化", "无法判断"]
vqa_images: [src.png, tgt.png, overlay_color.png, aligned_src_zoom.png, aligned_tgt_zoom.png]
vqa_result:
  status: success
  answer: "轻微变化"
  confidence: 0.8
  reasoning: "目标人物面部肤色在帽子遮挡区域外略微变浅，但差异在允许范围内"

# 待人工标注字段
annotation:
  status: null  # pass | fail | unknown | needs_review | not_applicable
  score: null  # 0-10
  severity: null  # minor | moderate | major | critical
  confidence: null  # 0.0-1.0
  atomic_defect_id: null
  reason: ""
  annotator: ""
  timestamp: ""
```

---

### 2.6 阶段 4: 人工标注

**工具**：HTML 界面（类似 atomic_review.html）

**展示内容**：
1. **Source + Target**（并排）
2. **Check Item 信息**：
   - check_id, subject, property, expectation
   - requirement_mode (M/K/F)
   - main_dp, hep_usage
3. **Evidence**：
   - 可视化图（overlay, Canny, heatmap）
   - 客观信号值（similarity_color_rgb: 0.92）
   - ROI 标注（bbox 叠加）
4. **MLLM VQA 结果**（如有）：
   - Question + Answer + Reasoning
5. **标注表单**：
   - Status: [Pass | Fail | Unknown | Needs Review | Not Applicable]
   - Score: [0-10 滑块]
   - Severity: [Minor | Moderate | Major | Critical]
   - Confidence: [0-1 滑块]
   - Reason: [文本框]

**标注规则**：
- **Pass/Fail**：根据 expectation 判断
- **Score**：
  - `modify` 检查项：10=完美达成，0=完全未达成
  - `keep` 检查项：10=完全保持，0=完全改变
- **Severity**：问题对最终图片的影响程度
- **Confidence**：标注者的把握程度（0.8+ 可直接采纳）
- **Not Applicable**：仅当 applicability 条件不满足时使用

**输出**：标注后的 JSONL
```jsonl
{"check_id": "HAT-03a", "candidate_id": "gen1", "status": "pass", "score": 8, "severity": "minor", "confidence": 0.9, "reason": "肤色略微变浅，但在允许的光照差异范围内", "atomic_defect_id": null, "annotator": "human_001", "timestamp": "2026-09-14T12:00:00Z"}
```

---

### 2.7 阶段 5: H→E→P 聚合

**输入**：标注后的检查项结果

**代码逻辑**：
```python
def aggregate_hep(check_results):
    """
    H: 硬性门槛筛选
    E: 编辑质量平均（modify 检查项）
    P: 保持质量平均（keep 检查项）
    """
    # 1. H: Hard Gate
    hard_gate_items = [c for c in check_results if c.hep_usage.hard_gate]
    h_fails = [c for c in hard_gate_items if c.status == 'fail' or c.score < HARD_GATE_THRESHOLD]
    if h_fails:
        return {
            'verdict': 'fail',
            'reason': 'hard_gate',
            'failed_checks': [c.check_id for c in h_fails],
            'E': None,
            'P': None,
        }
    
    # 2. E: Edit Quality
    edit_items = [c for c in check_results 
                  if c.hep_usage.edit_quality and c.status == 'pass']
    E = mean([c.score for c in edit_items]) if edit_items else None
    
    # 3. P: Preserve Quality
    preserve_items = [c for c in check_results 
                      if c.hep_usage.preserve_quality and c.status == 'pass']
    P = mean([c.score for c in preserve_items]) if preserve_items else None
    
    # 4. 最终 Verdict
    if E is not None and E < EDIT_QUALITY_THRESHOLD:
        return {'verdict': 'fail', 'reason': 'edit_quality_low', 'E': E, 'P': P}
    if P is not None and P < PRESERVE_QUALITY_THRESHOLD:
        return {'verdict': 'fail', 'reason': 'preserve_quality_low', 'E': E, 'P': P}
    
    return {'verdict': 'pass', 'E': E, 'P': P}
```

**未知处理规则**：
- `unknown` / `error` / `needs_review`：**不打分，整个 case 标记为 `unscored`**
- 原则：**信息不完整时绝不打分**（继承旧 DP v6 的 error gate）

---

## 3. 工具使用规则

### 3.1 Zoom vs Non-Zoom 任务的工具限制

| 任务类型 | 可用配准 | 可用可视化 | 局部判断限制 |
|---------|---------|-----------|-------------|
| **Zoom** | aligned_*_zoom | 基于 aligned_*_zoom 生成 | **只能用 aligned_*_zoom** |
| **Non-Zoom** | 全部 6 种 | 全部 5 种 | 可用原坐标 6 种共享证据 |
| **Rotation** | aligned_*_similarity | 基于 aligned_*_similarity 生成 | **只能用 aligned_*_similarity** |

### 3.2 工具证据的置信度标记

| Status | 含义 | 使用规则 |
|--------|------|---------|
| `success` | 工具正常运行，结果可信 | 可直接用于标注 |
| `estimated` | 工具部分失败，结果为估计值 | 需人工复核，标记低置信度 |
| `unavailable` | 工具不适用于此任务 | 跳过该证据，不影响检查项 |
| `error` | 工具运行失败 | 若为关键证据，标记 `needs_review` |

### 3.3 MLLM 工具的调用策略

1. **只对 executor_type='mllm_vqa' 的检查项调用**
2. **限流**：同时最多 3 个 MLLM 调用（避免 503）
3. **重试**：失败时重试 2 次
4. **Fallback**：MLLM 失败 → 标记 `status: error`，不伪造结果

---

## 4. 对比总结

| 维度 | 旧 DP (v6) | 新 DP (v7) |
|------|-----------|------------|
| **ROI 来源** | MLLM Detector 动态发现 | 预先绑定 + ROI 工具辅助 |
| **判断主体** | MLLM Judge (Phase C) | 工具证据 + 人工标注 |
| **证据透明度** | 文本 reasoning，难验证 | 可视化图 + 客观信号 + VQA |
| **错误处理** | Error gate → unscored | 同样 → unscored（信息不完整不打分）|
| **工具数量** | 10 个（多数 MLLM） | 30 个（13 确定性 + 6 MLLM + 11 配准/可视化）|
| **并行度** | Phase C Judge 并行（v6.28 优化）| 工具层全并行，MLLM 限流 |
| **标注机会** | 无（直接出分） | 阶段 4 人工标注 |
| **输出** | DP 分数 + verdict | Evidence + 人工标注 → H/E/P |

---

## 5. 下一步行动

### 5.1 小批验证（6 个候选）

1. **阶段 0**：对 6 个候选运行预检，确认 task_type 和对象绑定
2. **阶段 1**：为这 6 个候选的 instruction 生成检查项清单
3. **阶段 2**：批量运行 30 个工具，生成证据
4. **阶段 3**：映射证据到检查项，生成标注 HTML
5. **阶段 4**：人工标注 6×N 条检查项（N 约 5-8 条/candidate）
6. **验证**：
   - 检查项边界是否清晰
   - M/K/F 是否拆分正确
   - 工具证据是否充分
   - 标注流程是否顺畅

### 5.2 代码实现优先级

1. **阶段 0 脚本**：`stage0_precheck_and_binding.py`
2. **阶段 1 脚本**：`stage1_generate_check_items.py`
3. **阶段 2 脚本**：`stage2_run_tools.py`（复用现有 tools/）
4. **阶段 3 脚本**：`stage3_map_evidence.py`
5. **阶段 4 HTML**：`stage4_annotation_template.html`
6. **阶段 5 脚本**：`stage5_aggregate_hep.py`

### 5.3 需要确认的设计决策

- [ ] HARD_GATE_THRESHOLD 设为多少？（建议 6.0）
- [ ] EDIT_QUALITY_THRESHOLD 设为多少？（建议 7.0）
- [ ] PRESERVE_QUALITY_THRESHOLD 设为多少？（建议 7.0）
- [ ] 非目标人物的聚合方式？（逐人计分 vs 对象组聚合）
- [ ] atomic_defect_id 的去重规则？（同一视觉事实合并）
- [ ] 0-10 分的锚点示例？（需要人工标定）

---

**文档状态**：草案 v1，等待小批验证后迭代
