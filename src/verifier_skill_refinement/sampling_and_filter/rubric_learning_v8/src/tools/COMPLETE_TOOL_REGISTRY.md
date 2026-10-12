# 新 DP 完整工具注册表（2026-09-14）

## 目标
梳理旧 DP 和新 DP 所有可能需要的工具，明确：
1. **工具名称**
2. **适用场合**
3. **输入**
4. **输出**
5. **是否在新 DP 注册**
6. **当前状态**

---

## 0. 批量工具调用函数（Phase B 新增）

### 0.1 run_alignment_tools (batch_alignment.py)
- **适用场合**：Phase B 第一步，并行运行多个配准方法并选择最佳
- **输入**：src_path, tgt_path, task_type ('auto'/'zoom'/'similarity'/'non_zoom')
- **输出**：dict，包含所有配准结果 + 'best_method' 键
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/batch_alignment.py`）
- **当前状态**：可用，已通过格式验证测试

### 0.2 run_visualization_tools (batch_visualization.py)
- **适用场合**：Phase B，基于配准后的图像生成 5 种可视化
- **输入**：aligned_src (ndarray), aligned_tgt (ndarray)
- **输出**：dict，包含 5 种可视化图像（RGB uint8）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/batch_visualization.py`）
- **当前状态**：可用，已通过格式验证测试

### 0.3 run_signal_tools (batch_signals.py)
- **适用场合**：Phase B，并行计算 8 种客观信号指标
- **输入**：aligned_src (ndarray), aligned_tgt (ndarray), rois (optional)
- **输出**：dict，包含 8 种信号值 + interpretation
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/batch_signals.py`）
- **当前状态**：可用，已通过格式验证测试（部分工具如 LPIPS/face embedding 可能 unavailable）

### 0.4 run_roi_tools (batch_rois.py)
- **适用场合**：Phase B，并行检测 ROI（人脸、帽子、变化区域等）
- **输入**：src_path, tgt_path
- **输出**：dict，包含 7 个 ROI 检测结果（bbox, landmarks, confidence）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/batch_rois.py`）
- **当前状态**：可用，已通过格式验证测试（帽子检测依赖 MLLM 当前返回 estimated）

---

## 1. 配准与几何工具

### 1.1 zoom_registration (SIFT)
- **适用场合**：明确 zoom/crop 指令，需要估计源图局部与候选的统一缩放+平移对应
- **输入**：source.png, target.png
- **输出**：JSON，包含 `status` (estimated/unavailable/error), `transform` (矩阵、pixel_scale、平移), `source_region`, `valid_overlap`, `matching` (内点数、残差)
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/zoom_registration.py`）
- **当前状态**：可用，已验证 3 组 zoom 任务（76403: 10/10, 74725: 10/10, 70304: 8/10）

### 1.2 similarity_registration (SIFT)
- **适用场合**：明确头部旋转/倾斜指令，需要允许旋转的相似变换估计
- **输入**：source.png, target.png
- **输出**：JSON，包含 `status`, `transform` (矩阵、pixel_scale、平移、rotation_degrees_ccw), `source_region`, `matching`
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/similarity_registration.py`）
- **当前状态**：可用，已验证 3 组旋转任务（232482: 10/10, 237277: 10/10, 245385: 10/10）

### 1.3 face_landmark_registration (YuNet)
- **适用场合**：人脸五点对应，用于 zoom 或 similarity 估计（补充 SIFT）
- **输入**：source.png, target.png, --mode (zoom/similarity), --model-path
- **输出**：JSON，包含 `status`, `transform`, 人脸框、五点坐标、每点残差
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/face_landmark_registration.py`）
- **当前状态**：可用，76403/70304 zoom 各 10/10；小脸/遮挡时可能 unavailable

### 1.4 composition_scale
- **适用场合**：明确 zoom/crop 指令，独立检测主体框、画布比例和尺度变化量
- **输入**：source.png, target.png, --subject (face/person)
- **输出**：JSON，包含 `status`, source/target 检测框（归一化宽高/面积/中心）、比例、`feature_support`（眼睛、嘴部、肤色等观察）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/composition_scale.py`）
- **当前状态**：可用，但多检测框时需要人工绑定（76403/70304 都有多框）

---

## 2. 对齐与可视化工具

### 2.1 aligned_blend_50
- **适用场合**：使用已确认的配准结果，生成对齐后 50% 叠图（zoom 任务局部判断的主证据）
- **输入**：source.png, target.png, output.png, --registration zoom.json
- **输出**：PNG 图像（候选画布，源图按变换映射后 50% 混合，有效重合区外保留候选）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/aligned_blend_50.py`）
- **当前状态**：可用，只接受 `estimated` 结果，验证路径/尺寸/模型匹配

### 2.2 blend_50
- **适用场合**：非 zoom 任务的原坐标 50% 叠图
- **输入**：source.png, target.png, output.png
- **输出**：PNG 图像（原坐标，候选缩放到源图尺寸后 50% 混合）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/blend_50.py`）
- **当前状态**：可用，但 **zoom/crop 任务禁用**（整幅错位是预期结果）

### 2.3 difference_heatmap
- **适用场合**：非 zoom 任务，显示变化集中在哪里
- **输入**：source.png, target.png, output.png
- **输出**：PNG 图像（每像素 RGB 差异的 HOT 热力图）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/difference_heatmap.py`）
- **当前状态**：可用，但 **zoom/crop 任务禁用**（热区主要反映位移）

### 2.4 lightness_change
- **适用场合**：非 zoom 任务，辅助检查光照/肤色变亮/变暗方向
- **输入**：source.png, target.png, output.png
- **输出**：PNG 图像（Lab-L 有符号变化图）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/lightness_change.py`）
- **当前状态**：可用，但 **zoom/crop 任务禁用**（未配准会混入位置变化）

### 2.5 chroma_change
- **适用场合**：非 zoom 任务，显示色度变化幅度
- **输入**：source.png, target.png, output.png
- **输出**：PNG 图像（Lab a/b 变化幅度图）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/chroma_change.py`）
- **当前状态**：可用，但 **zoom/crop 任务禁用**（色差混入错位）；不编码黄/红/蓝方向

### 2.6 canny_black
- **适用场合**：非 zoom 任务，检查边缘是否重合（黑底版本）
- **输入**：source.png, target.png, output.png
- **输出**：PNG 图像（源边缘红、候选边缘青、共同边缘白）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/canny_black.py`）
- **当前状态**：可用，但 **zoom/crop 任务禁用**（红/青分离主要来自合法位移）

### 2.7 canny_overlay
- **适用场合**：非 zoom 任务，Canny 叠原图
- **输入**：source.png, target.png, output.png
- **输出**：PNG 图像（边缘叠加在原图上，底图亮度 28%）
- **新 DP 注册**：✅ 是（`rubric_learning_v7/tools/canny_overlay.py`）
- **当前状态**：可用，但 **zoom/crop 任务禁用**

---

## 3. 客观信号与提示工具

### 3.1 cv2_measure
- **适用场合**：作为"疑似变化"提示，不能直接转 pass/fail
- **输入**：source.png, target.png
- **输出**：JSON，包含 SSIM、RGB color distance、ORB match ratio
- **新 DP 注册**：❓ 未明确（可能在 `spatial_geometry_verifier` 或独立模块）
- **当前状态**：可用，但原始网格会把 zoom/crop 当作差异；阈值不能直接变成质量分

### 3.2 stylize_detect
- **适用场合**：图像风格提示，路由提示（级联人脸检测可能不稳）
- **输入**：image.png
- **输出**：JSON，包含 HSV 饱和度、Laplacian 方差、`is_stylized`
- **新 DP 注册**：❓ 未明确
- **当前状态**：可用，但只是路由提示，不判断质量

---

## 4. ROI 与裁剪工具

### 4.1 cv2_crop / image_utils
- **适用场合**：把证据聚焦到一个检查项的 ROI
- **输入**：image.png, bbox (x, y, w, h), padding
- **输出**：裁剪后的图像
- **新 DP 注册**：✅ 是（基础工具模块）
- **当前状态**：可用，但 bbox 来源仍需对象绑定

---

## 5. 旧 DP MLLM 语义工具（当前阻断）

### 5.1 mllm_roi_detect
- **适用场合**：ROI 检测和语义理解
- **输入**：source.png, target.png, instruction
- **输出**：JSON，包含 ROI 坐标、对象描述
- **新 DP 注册**：✅ 是（理论上可复用）
- **当前状态**：❌ **当前不可用**（2026-09-14 Astra 返回 503，key 分组无可用渠道）

### 5.2 mpf_classifier
- **适用场合**：分类检查项为 Modify/Preserve/Flexible
- **输入**：instruction, check_description
- **输出**：JSON，包含 M/P/F 分类
- **新 DP 注册**：✅ 是（理论上可复用）
- **当前状态**：❌ **当前不可用**（依赖 MLLM endpoint）

### 5.3 mllm_crop_judge
- **适用场合**：对 ROI 裁剪区域进行语义判断
- **输入**：source_crop.png, target_crop.png, check_definition
- **输出**：JSON，包含 pass/fail/unknown、理由、置信度
- **新 DP 注册**：✅ 是（理论上可复用）
- **当前状态**：❌ **当前不可用**（依赖 MLLM endpoint）

### 5.4 旧 DP judge/validator
- **适用场合**：旧 DP 的 verdict，作为 evidence
- **输入**：取决于旧 DP 具体工具
- **输出**：JSON，包含旧 verdict、ROI、调用状态和理由
- **新 DP 注册**：✅ 是（作为 evidence，不搬分数）
- **当前状态**：❌ **当前不可用**（依赖 MLLM endpoint）

### 5.5 instruction_scope_parser
- **适用场合**：指令解析与 expectation 辅助
- **输入**：instruction 文本
- **输出**：JSON，包含指令范围、局部成功条件
- **新 DP 注册**：✅ 是（理论上可复用）
- **当前状态**：❌ **当前不可用**（依赖 MLLM endpoint）

### 5.6 roi_relocate
- **适用场合**：ROI 转移、场景关系复核
- **输入**：source.png, target.png, source_roi
- **输出**：JSON，包含目标 ROI 位置
- **新 DP 注册**：✅ 是（理论上可复用）
- **当前状态**：❌ **当前不可用**（依赖 MLLM endpoint）

### 5.7 spatial_geometry_verifier
- **适用场合**：旧 DP 的空间几何验证器（生成六种共享证据的组装层）
- **输入**：source.png, target.png
- **输出**：六种可视化图 + 几何测量
- **新 DP 注册**：✅ 是（作为兼容层，新工具已拆分独立）
- **当前状态**：可用，但作为旧调用方的兼容层，新流程应直接调用独立工具

---

## 6. Schema 验证工具

### 6.1 candidate_group_validator
- **适用场合**：验证候选组数据完整性
- **输入**：candidate_group JSON
- **输出**：验证结果（字段、枚举、路径一致性）
- **新 DP 注册**：✅ 是
- **当前状态**：可用

### 6.2 crop_judge_validator
- **适用场合**：验证 crop judge 输出 schema
- **输入**：judge 输出 JSON
- **输出**：验证结果
- **新 DP 注册**：✅ 是
- **当前状态**：可用

---

## 7. 工具状态总结

### ✅ 可用且已注册（13 个）
1. zoom_registration (SIFT)
2. similarity_registration (SIFT)
3. face_landmark_registration (YuNet)
4. composition_scale
5. aligned_blend_50
6. blend_50
7. difference_heatmap
8. lightness_change
9. chroma_change
10. canny_black
11. canny_overlay
12. cv2_crop / image_utils
13. candidate_group_validator / crop_judge_validator

### ❓ 可能可用但未明确注册（2 个）
14. cv2_measure
15. stylize_detect

### ❌ 已注册但当前不可用（6 个，依赖 MLLM）
16. mllm_roi_detect
17. mpf_classifier
18. mllm_crop_judge
19. 旧 DP judge/validator
20. instruction_scope_parser
21. roi_relocate

### 🔄 兼容层（1 个）
22. spatial_geometry_verifier（旧调用方兼容层）

---

## 8. 关键使用规则

### Zoom/Crop 任务
- ✅ **允许使用**：composition_scale, zoom_registration, face_landmark_registration, aligned_blend_50
- ❌ **禁止使用**：blend_50, difference_heatmap, lightness_change, chroma_change, canny_black, canny_overlay（原坐标六图）

### 旋转/倾斜任务
- ✅ **允许使用**：similarity_registration, aligned_blend_50（使用 similarity 配准结果）
- ⚠️ **仅作辅助**：旋转只描述模型适配，不能证明任务授权

### 非 Zoom 任务
- ✅ **允许使用**：所有原坐标六图 (blend_50, difference_heatmap, lightness_change, chroma_change, canny_black, canny_overlay)

---

## 9. 下一步建议

1. **明确注册** cv2_measure 和 stylize_detect（如果需要）
2. **修复或替换** 6 个 MLLM 工具的 endpoint（或在服务恢复前标记为 unavailable）
3. **补充工具**：
   - 方向性色彩测量（区分偏黄/偏红/偏蓝）
   - 多主体对象绑定工具（辅助 composition_scale）
4. **文档化**：为每个工具创建独立文档，包含示例输入/输出和失败模式
