# 窗口 5：ROI 精配准工具审计和实现

**任务**：审计 ROI 精配准工具设计，并实现  
**优先级**：中（可与窗口 1、3 并行）  
**预计时间**：2-3 小时  
**依赖**：无（独立工具）

---

## 📋 任务目标

### 审计阶段（30-60 分钟）
1. ✅ 阅读设计文档 `TOOL_ROI_REFINEMENT_DESIGN.md`
2. ✅ 审查技术方案是否合理
3. ✅ 检查边界情况是否考虑完整
4. ✅ 提出改进建议（如果有）

### 实现阶段（1-2 小时）
1. ✅ 创建文件 `tools/roi_detection/refine_roi_pairwise.py`
2. ✅ 实现主函数和辅助函数
3. ✅ 编写测试用例
4. ✅ 用真实图像验证

---

## 📖 审计清单

### 1. 技术方案审查

#### 问题 1：策略 1（全局配准）的正确性
**关键代码**：
```python
corners_src = np.array([
    [src_bbox[0], src_bbox[1]],  # 左上
    [src_bbox[2], src_bbox[1]],  # 右上
    [src_bbox[2], src_bbox[3]],  # 右下
    [src_bbox[0], src_bbox[3]],  # 左下
])
corners_transformed = cv2.transform(corners_src.reshape(-1, 1, 2), transform_matrix)
```

**审查点**：
- [ ] `transform_matrix` 的格式是什么？（2x3 仿射矩阵？3x3 透视矩阵？）
- [ ] `cv2.transform()` 是否适用于这个格式？
- [ ] 如果是透视变换，需要用 `cv2.perspectiveTransform()` 吗？
- [ ] Phase B.1 的配准工具返回的变换矩阵格式是什么？

**建议检查**：
```bash
# 查看 Phase B.1 配准工具的输出格式
cat rubric_learning_v7/tools/alignment/aligned_sift_zoom.py | grep -A 10 "transform_matrix"
```

---

#### 问题 2：策略 2（模板匹配）的搜索区域
**关键代码**：
```python
search_bbox = expand_bbox(tgt_bbox, factor=1.5)
```

**审查点**：
- [ ] factor=1.5 是否足够？如果 MLLM 偏差大（>50 像素），1.5 倍够吗？
- [ ] 搜索区域是否会超出图像边界？需要边界检查吗？
- [ ] 如果 ROI 很大（500x500），搜索区域会很大（750x750），性能影响？

**建议**：
- 动态调整 factor（小 ROI 用 2.0，大 ROI 用 1.3）
- 加边界检查：`search_bbox = clip_bbox_to_image(search_bbox, img.shape)`

---

#### 问题 3：置信度阈值
**关键代码**：
```python
if refined['confidence'] > 0.7:
    # 使用精配准结果
else:
    # fallback 到原始 bbox
```

**审查点**：
- [ ] 0.7 的阈值是否合理？
- [ ] 对于不同的 dp_category，阈值应该不同吗？
  - 刚性物体（帽子、眼镜）：阈值可以低一些（0.6）
  - 非刚性物体（人脸、身体）：阈值应该高一些（0.8）
- [ ] 如何校准这个阈值？

**建议**：
- 先用 0.7，实际测试后调整
- 或者根据 `method` 调整：
  - `global_alignment`：0.8（要求高）
  - `template_matching`：0.7

---

#### 问题 4：边界情况

**场景 1：ROI 部分超出图像**
```python
src_bbox = [950, 100, 1100, 200]  # 图像宽度 1024，超出了
```
- [ ] `crop_bbox()` 会处理吗？
- [ ] 裁剪后的尺寸变小，影响匹配吗？

**场景 2：ROI 太小**
```python
src_bbox = [100, 100, 110, 110]  # 只有 10x10 像素
```
- [ ] 模板匹配是否稳定？
- [ ] 需要设置最小尺寸吗？

**场景 3：ROI 内容为纯色**
```python
src_crop = np.ones((100, 100, 3)) * 255  # 纯白色
```
- [ ] 模板匹配会匹配到任何白色区域
- [ ] 需要检测纯色吗？

**建议**：
- 加最小尺寸检查：`if w < 20 or h < 20: fallback`
- 加纯色检测：`if np.std(src_crop) < 5: fallback`

---

#### 问题 5：性能

**场景**：10 个 ROI，每个 ROI 200x200，搜索区域 300x300
- 模板匹配：~100 ms/ROI
- 总耗时：~1 秒

**审查点**：
- [ ] 是否可接受？
- [ ] 需要并行化吗？
- [ ] 需要降采样加速吗？

**建议**：
- 如果 ROI 数量 > 5，考虑并行化
- 如果 ROI 很大，先缩小到 256x256 再匹配

---

### 2. 代码审查

#### 完整性检查
- [ ] 所有函数都有 docstring
- [ ] 所有参数都有类型和说明
- [ ] 所有异常都有处理
- [ ] 所有边界情况都有检查

#### 正确性检查
- [ ] `expand_bbox()` 的中心点计算正确
- [ ] `crop_bbox()` 的边界检查正确
- [ ] 坐标转换正确（search_region → 全图）
- [ ] `cv2.matchTemplate()` 的返回值理解正确

#### 鲁棒性检查
- [ ] 图像加载失败处理
- [ ] ROI bbox 无效处理（x2 < x1, y2 < y1）
- [ ] 空裁剪处理（size == 0）
- [ ] transform_matrix 为 None 处理

---

### 3. 测试用例设计

#### 测试 1：全局位移（简单）
```python
# 构造测试：tgt 整体右移 20 像素
src_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)
tgt_img = np.zeros_like(src_img)
tgt_img[:, 20:] = src_img[:, :-20]  # 右移 20

src_bbox = [100, 100, 200, 200]
tgt_bbox = [100, 100, 200, 200]  # MLLM 不知道位移

transform = np.array([[1, 0, 20], [0, 1, 0]], dtype=np.float32)  # 右移 20

refined = refine_roi_global_alignment(src_bbox, tgt_bbox, transform)

assert refined['refined_tgt_bbox'] == [120, 100, 220, 200]
assert refined['offset'] == [20, 0]
```

#### 测试 2：模板匹配（中等）
```python
# 构造测试：在 tgt 的不同位置放置相同的 pattern
src_img = create_pattern_image()  # 有特征的图案
tgt_img = create_pattern_image()

src_bbox = [100, 100, 200, 200]
tgt_bbox = [105, 95, 205, 195]  # MLLM 略有偏差

refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)

# 预期：refined_tgt_bbox 应该接近 [100, 100, 200, 200]
assert abs(refined['refined_tgt_bbox'][0] - 100) < 5
assert refined['confidence'] > 0.9
```

#### 测试 3：低置信度（边界）
```python
# 构造测试：src 和 tgt 完全不同
src_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)
tgt_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)

src_bbox = [100, 100, 200, 200]
tgt_bbox = [100, 100, 200, 200]

refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)

# 预期：置信度很低
assert refined['confidence'] < 0.5
```

#### 测试 4：真实图像（集成）
```python
# 用真实的 src/tgt 图像对
src_path = "/path/to/real_src.jpg"
tgt_path = "/path/to/real_tgt.jpg"

# 手动标注的真实 bbox
src_bbox = [100, 200, 300, 400]  # 真实的人脸位置
tgt_bbox_mllm = [105, 205, 305, 405]  # MLLM 给的（略有偏差）
tgt_bbox_gt = [102, 198, 302, 398]  # 真实的位置（ground truth）

refined = refine_roi_template_matching(src_bbox, tgt_bbox_mllm, src_path, tgt_path)

# 预期：精配准后的 bbox 应该接近 ground truth
error = bbox_iou(refined['refined_tgt_bbox'], tgt_bbox_gt)
assert error > 0.9  # IoU > 0.9
```

---

## 🚀 实现步骤

### 步骤 1：审计设计文档（30 分钟）
```bash
# 在新窗口执行
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter

# 阅读设计文档
cat rubric_learning_v7/TOOL_ROI_REFINEMENT_DESIGN.md | less

# 检查 Phase B.1 配准工具的输出格式
cat rubric_learning_v7/tools/alignment/aligned_sift_zoom.py | grep -A 20 "transform"

# 或者查看工具注册表
cat rubric_learning_v7/tools/COMPLETE_TOOL_REGISTRY.md | grep -A 10 "aligned_sift_zoom"
```

**审计输出**：
- 在主窗口报告：
  - 发现的问题
  - 改进建议
  - 是否同意实现

---

### 步骤 2：创建文件（5 分钟）
```bash
# 创建主文件
touch rubric_learning_v7/tools/roi_detection/refine_roi_pairwise.py

# 创建测试文件
touch rubric_learning_v7/tools/roi_detection/test_refine_roi_pairwise.py
```

---

### 步骤 3：实现代码（1 小时）
```python
# 复制设计文档中的完整实现
# 根据审计结果修改
# 加入边界检查和错误处理
```

**实现清单**：
- [ ] `expand_bbox()`
- [ ] `crop_bbox()`
- [ ] `refine_roi_global_alignment()`
- [ ] `refine_roi_template_matching()`
- [ ] `refine_roi_pairwise()`（主函数）

---

### 步骤 4：编写测试（30 分钟）
```python
# test_refine_roi_pairwise.py

import pytest
import numpy as np
import cv2
from refine_roi_pairwise import (
    expand_bbox,
    crop_bbox,
    refine_roi_global_alignment,
    refine_roi_template_matching,
    refine_roi_pairwise,
)


def test_expand_bbox():
    bbox = [100, 100, 200, 200]
    expanded = expand_bbox(bbox, factor=1.5)
    # 预期：中心不变，宽高变为 1.5 倍
    assert expanded[0] == 50  # x1
    assert expanded[1] == 50  # y1
    assert expanded[2] == 250  # x2
    assert expanded[3] == 250  # y2


def test_crop_bbox():
    img = np.zeros((500, 500, 3), dtype=np.uint8)
    bbox = [100, 100, 200, 200]
    crop = crop_bbox(img, bbox)
    assert crop.shape == (100, 100, 3)


def test_refine_roi_global_alignment():
    src_bbox = [100, 100, 200, 200]
    tgt_bbox = [100, 100, 200, 200]
    transform = np.array([[1, 0, 20], [0, 1, 10]], dtype=np.float32)
    
    refined = refine_roi_global_alignment(src_bbox, tgt_bbox, transform)
    
    assert refined['status'] == 'success'
    assert refined['refined_tgt_bbox'] == [120, 110, 220, 210]
    assert refined['offset'] == [20, 10]


def test_refine_roi_template_matching_simple():
    # 创建简单的测试图像
    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    src_img[100:200, 100:200] = 255  # 白色方块
    
    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img[100:200, 120:220] = 255  # 白色方块右移 20
    
    src_bbox = [100, 100, 200, 200]
    tgt_bbox = [100, 100, 200, 200]  # MLLM 不知道位移
    
    refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)
    
    assert refined['status'] == 'success'
    # 预期：匹配到 [120, 100, 220, 200]
    assert abs(refined['refined_tgt_bbox'][0] - 120) < 5
    assert refined['confidence'] > 0.9


def test_refine_roi_pairwise_integration():
    # 集成测试
    src_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)
    tgt_img = src_img.copy()
    
    rois = [
        {'src_bbox': [100, 100, 200, 200], 'tgt_bbox': [100, 100, 200, 200]},
        {'src_bbox': [300, 300, 400, 400], 'tgt_bbox': [300, 300, 400, 400]},
    ]
    
    results = refine_roi_pairwise(rois, src_img, tgt_img)
    
    assert 'roi_0' in results
    assert 'roi_1' in results
    assert results['roi_0']['status'] in ['success', 'low_confidence', 'error']


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
```

---

### 步骤 5：测试和验证（30 分钟）
```bash
# 运行测试
cd rubric_learning_v7
python -m pytest tools/roi_detection/test_refine_roi_pairwise.py -v

# 用真实图像测试
python -c "
from tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise
import cv2

src = cv2.imread('/path/to/test_src.jpg')
tgt = cv2.imread('/path/to/test_tgt.jpg')

rois = [
    {'src_bbox': [100, 200, 300, 400], 'tgt_bbox': [105, 205, 305, 405]},
]

results = refine_roi_pairwise(rois, src, tgt)
print(results)
"
```

---

## 📊 验收标准

### 代码质量
- [ ] 所有函数都有 docstring
- [ ] 所有测试通过
- [ ] 边界情况都有处理
- [ ] 错误有 try-except

### 功能正确性
- [ ] 全局配准方式正确（测试通过）
- [ ] 模板匹配方式正确（测试通过）
- [ ] 置信度计算合理
- [ ] Fallback 机制正确

### 性能
- [ ] 单个 ROI 精配准 < 200 ms（模板匹配）
- [ ] 10 个 ROI < 2 秒

### 集成
- [ ] 可以在 `judge_one()` 中调用
- [ ] 输出格式符合规范
- [ ] 与窗口 1 的配准工具兼容

---

## 🎯 完成后

在主窗口报告：
1. **审计结果**：
   - 发现的问题
   - 做出的改进
   - 最终方案

2. **测试结果**：
   - 哪些测试通过
   - 哪些测试失败（如果有）
   - 真实图像的效果

3. **建议**：
   - 是否应该集成到 Phase B
   - 置信度阈值建议
   - 性能优化建议

---

## 📞 遇到问题？

在主窗口问我：
- "transform_matrix 的格式是什么？"
- "模板匹配的置信度阈值怎么定？"
- "如何处理 ROI 部分超出图像的情况？"
- "测试用例 X 失败了，什么原因？"

我会帮你：
- 检查代码逻辑
- 解释技术细节
- 调试问题
- 优化性能

---

**现在可以开始了！祝审计和实现顺利！** 🚀
