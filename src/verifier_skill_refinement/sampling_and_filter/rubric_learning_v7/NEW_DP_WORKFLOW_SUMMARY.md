# 新 DP 工作流总结（v7）

**日期**：2026-09-14  
**完整文档**：`NEW_DP_WORKFLOW_DESIGN.md`（1622 行）

---

## 🎯 核心理解

### 新 DP v7 = 旧 DP v6 + 增强工具 + 新聚合逻辑

**关键点**：
1. ✅ **Phase A-C 的框架和 v6 一样**（MLLM Detector/Classifier/Judge）
2. ✅ **Phase B 大幅增强**（10 个工具 → 30 个工具）
3. ✅ **Phase C 的 Judge 输入更丰富**（有可视化图和客观信号）
4. ✅ **Phase D 改用 H→E→P 聚合逻辑**（替代 min_score）

---

## 📊 新旧 DP 对比

| Phase | 旧 DP v6 | 新 DP v7 | 改动 |
|-------|----------|----------|------|
| **A: ROI Detection** | MLLM Detector | 一样 | 无改动 |
| **A.5: Classifier** | MLLM Classifier | 一样 | 无改动 |
| **B: Measurement** | 只有 CV2（3 个指标） | CV2 + 配准（6）+ 可视化（5）+ 客观信号（8）+ ROI（4） | ❗️10→30 个工具❗️ |
| **C: Judge** | Judge 看：crop + 3 指标 | Judge 看：crop + 可视化 + 客观信号 | ❗️输入增强❗️ |
| **C.5-C.7: Overrides** | 规则 + MLLM | 一样 | 无改动 |
| **D: Aggregate** | min_score 逻辑 | H→E→P 逻辑 | ❗️聚合改变❗️ |

---

## 🛠️ 30 个工具分类

### 配准工具（6 个）
对齐 src/tgt，消除位移/旋转干扰
- `aligned_sift_zoom`（Zoom 任务，SIFT 特征点）
- `aligned_yunet_zoom`（Zoom 任务，人脸关键点）
- `aligned_optical_flow`（Non-Zoom，光流）
- `aligned_orb`（通用，ORB 特征）
- `aligned_ecc`（通用，ECC）
- `aligned_phase_correlation`（平移为主）

### 可视化工具（5 个）
生成热力图/叠加图，帮助 Judge 直观判断
- `overlay_brightness`（亮度变化热力图）
- `overlay_color`（颜色变化热力图）
- `diff_heatmap`（像素差异热力图）
- `canny_overlay`（Canny 边缘叠加）
- `sift_keypoints_overlay`（SIFT 关键点匹配）

### 客观信号工具（8 个）
量化的相似度/距离指标
- `similarity_color_rgb`（RGB 颜色相似度）
- `similarity_color_lab`（LAB 颜色相似度）
- `similarity_brightness`（亮度相似度）
- `similarity_ssim`（结构相似度）
- `similarity_lpips`（感知相似度）
- `face_distance_cosine`（人脸余弦距离）
- `face_distance_euclidean`（人脸欧氏距离）
- `histogram_correlation`（直方图相关系数）

### ROI 工具（4 个）
检测特定对象/区域
- `roi_target_face`（目标人物的人脸）
- `roi_hat`（帽子检测）
- `roi_changed_region`（变化区域）
- `roi_secondary_persons`（次要人物）

### 旧 DP 保留的工具（7 个）
- MLLM：`detect_rois`, `classify_rois_batch`, `judge_crop`
- CV2：`crop_by_bbox_1000`, `measure_pair`, `compute_baseline_stats`
- 规则：`is_stylized`

---

## 🔄 完整工作流

```python
def judge_one_v7(uid, op, instruction, src_path, tgt_path):
    # Phase A: ROI Detection（和 v6 一样）
    rois = detect_rois(src, tgt, instruction, op)
    
    # Phase A.5: Classifier（和 v6 一样）
    classify_results = classify_rois_batch(src, rois, instruction)
    
    # ===== Phase B: 工具证据生成（增强！）=====
    # B.1 配准（6 种方法并行，选最佳）
    alignment_results = run_alignment_tools(src, tgt)
    
    # B.2 可视化（5 种，全并行）
    visualization_results = run_visualization_tools(aligned_src, aligned_tgt)
    
    # B.3 客观信号（8 种，全并行）
    signal_results = run_signal_tools(aligned_src, aligned_tgt)
    
    # B.4 ROI 工具（4 种，全并行）
    roi_results = run_roi_tools(src, tgt)
    
    # B.5 基础 CV2（和 v6 一样）
    baseline = compute_baseline_stats(src, tgt)
    
    # ===== Phase C: Judge（输入增强！）=====
    per_roi_verdicts = []
    for roi in rois:
        crop_src = crop_by_bbox_1000(src, roi.bbox)
        crop_tgt = crop_by_bbox_1000(tgt, roi.bbox)
        cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
        
        # ❗️把工具证据传给 Judge❗️
        verdict = judge_crop(
            crop_src, crop_tgt, roi.dp_category, roi.hypothesis,
            cv2_stats,
            alignment_results=alignment_results,      # 新增
            visualization_results=visualization_results,  # 新增
            signal_results=signal_results,            # 新增
            roi_results=roi_results,                  # 新增
        )
        per_roi_verdicts.append(verdict)
    
    # Phase C.5-C.7: Overrides/Arbiter/Spatial（和 v6 一样）
    apply_op_overrides(per_roi_verdicts)
    apply_arbiter(per_roi_verdicts)
    run_spatial_verification(per_roi_verdicts)
    
    # ===== Phase D: Aggregate（新逻辑！）=====
    aggregated = aggregate_hep(per_roi_verdicts)  # H→E→P
    
    return aggregated
```

---

## 💡 为什么要增加工具？

### 问题：旧 DP 的 Judge 判断依据不足

**旧 DP v6**：
```
Judge 看到：crop_src + crop_tgt + {ssim: 0.89, mse: 123, hist_corr: 0.92}
          ↓
Judge 需要自己从像素推断变化 → 容易误判
```

**新 DP v7**：
```
Judge 看到：crop_src + crop_tgt + {ssim: 0.89, ...}
          + overlay_color（颜色变化热力图）
          + similarity_color_rgb: 0.88（量化的颜色相似度）
          ↓
Judge 直接看热力图 + 客观数值 → 判断更准确
```

### 例子：DP5 肤色判断

| 旧 DP v6 | 新 DP v7 |
|---------|---------|
| Judge 只能看裁剪图 | Judge 看裁剪图 + 颜色变化热力图 |
| 只有 3 个粗略指标 | 有 RGB/LAB 颜色相似度、人脸距离等 |
| 需要自己推断肤色是否变了 | 直接看热力图：红色=变浅，蓝色=变深 |
| 容易误判 | 判断更准确 |

---

## 📈 H→E→P 聚合逻辑

### 三层判断

| 层级 | 名称 | 含义 | 示例 |
|------|------|------|------|
| **H** | Hard Gate | 硬性门槛，一票否决 | 人脸身份变了、性别变了 |
| **E** | Edit Quality | 编辑质量（modify 检查项平均分） | 帽子存在性、微笑程度 |
| **P** | Preserve Quality | 保持质量（keep 检查项平均分） | 肤色不变、背景不变 |

### 判断顺序

```
1. 先看 H：任何 Hard Gate 失败 → fail
2. 再看 E：编辑质量 < 阈值 → fail
3. 再看 P：保持质量 < 阈值 → fail
4. 全部通过 → pass
```

### 未知处理

- 如果有检查项无法判断（信息不足） → `verdict: unknown`
- **不能因为信息不足而强行打分**

---

## 🚀 下一步实现

### 优先级 1：实现工具批量调用

1. **`run_alignment_tools(src, tgt, task_type)`**
   - 文件：`rubric_learning_v7/tools/batch_alignment.py`
   - 输出：6 种配准结果 + 最佳配准选择

2. **`run_visualization_tools(aligned_src, aligned_tgt)`**
   - 文件：`rubric_learning_v7/tools/batch_visualization.py`
   - 输出：5 种可视化图

3. **`run_signal_tools(aligned_src, aligned_tgt, rois=None)`**
   - 文件：`rubric_learning_v7/tools/batch_signals.py`
   - 输出：8 种客观信号

4. **`run_roi_tools(src, tgt)`**
   - 文件：`rubric_learning_v7/tools/batch_rois.py`
   - 输出：4 种 ROI 检测

### 优先级 2：修改 Judge 函数

5. **修改 `judge_crop()`**
   - 文件：`rubric_learning_v7/tools/mllm_crop_judge.py`
   - 新增参数：接收工具证据
   - 根据 dp_category 选择相关证据传入 prompt

### 优先级 3：实现新聚合

6. **`aggregate_hep(per_roi_verdicts)`**
   - 文件：`rubric_learning_v7/orchestrator/aggregator_hep.py`
   - 实现 H→E→P 三层聚合

### 优先级 4：修改主函数

7. **修改 `judge_one_v7()`**
   - 文件：`rubric_learning_v7/orchestrator/judge_one.py`
   - Phase B：调用新工具批量函数
   - Phase C：传递工具证据
   - Phase D：调用新聚合函数

---

## 🔧 工具可扩展性

**如果某些判断信息不足，可以继续增加工具**：
- 增加新的配准方法（如深度学习配准）
- 增加新的可视化（如语义分割叠加）
- 增加新的客观信号（如风格相似度、纹理相似度）
- 增加新的 ROI 检测（如衣服、手部）

**工具之间相对独立，容易增删**。

---

## 📝 完整文档

详细设计请参考：`NEW_DP_WORKFLOW_DESIGN.md`（1622 行）

包含：
- 旧 DP v6 的完整流程回顾
- 新 DP v7 的详细设计
- 每个工具的输入输出格式
- Phase C Judge 如何使用工具证据
- H→E→P 聚合逻辑的完整代码
- 工具执行的并行策略
- 30 个工具的完整清单

---

**总结**：新 DP v7 通过增强工具（10→30）和改进聚合逻辑（min_score→H/E/P），让 Judge 的判断更准确、更可靠。
