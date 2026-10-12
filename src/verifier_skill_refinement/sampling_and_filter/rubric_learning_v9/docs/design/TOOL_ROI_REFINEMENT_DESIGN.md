# ROI 精配准工具设计文档

**工具名称**：`refine_roi_pairwise`  
**工具编号**：第 31 个工具（Phase B）  
**日期**：2026-09-14  
**状态**：待审计和实现

---

## 🎯 问题背景

### 当前 ROI 匹配的问题

在旧 DP v6 和新 DP v7 的 Phase A 中：

```python
# Phase A: MLLM Detector 返回 ROI
rois = detect_rois(src, tgt, instruction, op)
# 输出示例：
# [
#   {
#     'src_bbox': [100, 200, 300, 400],  # src 中的位置
#     'tgt_bbox': [105, 205, 305, 405],  # tgt 中的位置（MLLM 估计）
#     'dp_category': 'DP5_person',
#     'label': 'target_person',
#   },
#   {
#     'src_bbox': [400, 100, 500, 200],
#     'tgt_bbox': [410, 95, 510, 195],  # ❌ 可能不准确！
#     'dp_category': 'DP4_objects',
#     'label': 'hat',
#   }
# ]
```

**问题**：
1. ❌ MLLM 给的 `tgt_bbox` 是"大概位置"，不是像素级精确
2. ❌ 如果 src 和 tgt 之间有位移、旋转、缩放，bbox 对应更不准确
3. ❌ 导致 Phase C 裁剪时，src_crop 和 tgt_crop 不是真正对应的区域
4. ❌ Judge 看到的是"错位的图"，容易误判

### 实际案例

**案例 1：帽子位置错位**
```
src 图：人在左边戴帽子
tgt 图：人在右边戴帽子（整体右移 20 像素）

Phase A MLLM 返回：
  src_bbox: [400, 100, 500, 200]  # 帽子在 src 的位置
  tgt_bbox: [400, 100, 500, 200]  # ❌ MLLM 给的位置和 src 一样，但实际应该是 [420, 100, 520, 200]

Phase C 裁剪：
  src_crop: src[100:200, 400:500]  # 正确的帽子
  tgt_crop: tgt[100:200, 400:500]  # ❌ 错位了！实际帽子在 [100:200, 420:520]

Judge 看到：
  src_crop: 帽子
  tgt_crop: 一半帽子 + 一半背景  # ❌ 错位导致 Judge 误判"帽子消失了"
```

**案例 2：人脸旋转**
```
src 图：正脸
tgt 图：脸向左转 15 度

Phase A MLLM 返回：
  src_bbox: [100, 200, 300, 400]  # 矩形框住正脸
  tgt_bbox: [100, 200, 300, 400]  # ❌ 同样的矩形，但脸旋转了，框不对应

Phase C 裁剪：
  Judge 看到两个矩形裁剪，但实际对应的特征点（眼睛、鼻子）不在同一位置
  → 误判为"人脸变形"
```

---

## 💡 解决方案

### 核心思路

**在 Phase B 增加 ROI 精配准步骤**：
- 输入：Phase A 给的粗略 bbox（src_bbox, tgt_bbox）
- 输出：精配准的 bbox（特别是修正 tgt_bbox）
- 方法：混合策略（全局配准 + 模板匹配）

### 工作流集成

```
Phase A: ROI Detection
  ↓ rois (粗略的 src_bbox, tgt_bbox)
Phase B.1: 全局配准
  ↓ alignment_results (global transform)
Phase B.2-B.4: 其他工具
  ↓
Phase B.5: ROI 精配准 ⭐ 新增
  ↓ refined_rois (精确的 src_bbox, tgt_bbox)
Phase C: Judge
  ↓ 使用精配准后的 bbox 裁剪
```

---

## 🛠️ 技术方案

### 方案概述

**混合策略**（优先级从高到低）：

1. **策略 1：利用全局配准**（快速，大多数情况够用）
   - 如果 Phase B.1 的全局配准成功
   - 将全局变换矩阵应用到 src_bbox 的 4 个角点
   - 得到精配准的 tgt_bbox
   - 检查偏移是否合理（< 100 像素）

2. **策略 2：模板匹配**（fallback，适用于局部变化）
   - 从 src 裁剪 ROI 作为模板
   - 在 tgt 的 "tgt_bbox 附近"（扩大 1.5 倍）搜索
   - 找到最匹配的位置
   - 返回精确的 tgt_bbox

3. **策略 3：使用原始 bbox**（fallback，置信度低时）
   - 如果策略 1、2 都失败或置信度低
   - 使用 Phase A 给的原始 tgt_bbox
   - 标记 status = 'low_confidence'

---

## 📐 技术细节

### 策略 1：利用全局配准

**原理**：
- Phase B.1 已经计算了 src → tgt 的全局变换矩阵 `M`
- 将 src_bbox 的 4 个角点通过 `M` 变换
- 得到在 tgt 图中的对应位置

**步骤**：
```python
def refine_roi_global_alignment(src_roi_bbox, tgt_roi_bbox, transform_matrix):
    # 1. src_bbox 的 4 个角点
    corners_src = np.array([
        [src_bbox[0], src_bbox[1]],  # 左上 (x1, y1)
        [src_bbox[2], src_bbox[1]],  # 右上 (x2, y1)
        [src_bbox[2], src_bbox[3]],  # 右下 (x2, y2)
        [src_bbox[0], src_bbox[3]],  # 左下 (x1, y2)
    ])
    
    # 2. 应用全局变换 M
    corners_tgt = cv2.transform(corners_src.reshape(-1, 1, 2), transform_matrix)
    corners_tgt = corners_tgt.reshape(-1, 2)
    
    # 3. 计算新的外接矩形
    x_min, y_min = corners_tgt.min(axis=0)
    x_max, y_max = corners_tgt.max(axis=0)
    
    refined_tgt_bbox = [int(x_min), int(y_min), int(x_max), int(y_max)]
    
    # 4. 计算偏移
    offset = [x_min - tgt_bbox[0], y_min - tgt_bbox[1]]
    
    return {
        'status': 'success',
        'method': 'global_alignment',
        'refined_tgt_bbox': refined_tgt_bbox,
        'offset': offset,
        'confidence': 0.9,  # 继承全局配准的置信度
    }
```

**优点**：
- ✅ 快速（不需要额外计算）
- ✅ 适用于全局位移/旋转/缩放
- ✅ 对所有 ROI 都适用

**缺点**：
- ❌ 依赖全局配准成功
- ❌ 如果局部变化和全局不一致，可能不准

**适用场景**：
- 全图有一致的变换（位移、旋转、缩放）
- 例如：相机角度变化、人物整体移动

---

### 策略 2：模板匹配

**原理**：
- 将 src_roi 作为模板
- 在 tgt 的 "附近" 搜索最匹配的位置
- 不依赖全局配准

**步骤**：
```python
def refine_roi_template_matching(src_roi_bbox, tgt_roi_bbox, src_img, tgt_img):
    # 1. 裁剪 src ROI（精确裁剪，作为模板）
    src_crop = src_img[src_bbox[1]:src_bbox[3], src_bbox[0]:src_bbox[2]]
    h, w = src_crop.shape[:2]
    
    # 2. 定义 tgt 的搜索区域（tgt_bbox 周围扩大 1.5 倍）
    search_bbox = expand_bbox(tgt_bbox, factor=1.5)
    search_region = tgt_img[search_bbox[1]:search_bbox[3], search_bbox[0]:search_bbox[2]]
    
    # 3. 模板匹配（OpenCV）
    result = cv2.matchTemplate(search_region, src_crop, cv2.TM_CCOEFF_NORMED)
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
    
    # 4. 转换回全图坐标
    # max_loc 是在 search_region 坐标系下的
    refined_x1 = search_bbox[0] + max_loc[0]
    refined_y1 = search_bbox[1] + max_loc[1]
    refined_x2 = refined_x1 + w
    refined_y2 = refined_y1 + h
    
    return {
        'status': 'success',
        'method': 'template_matching',
        'refined_tgt_bbox': [refined_x1, refined_y1, refined_x2, refined_y2],
        'offset': [refined_x1 - tgt_bbox[0], refined_y1 - tgt_bbox[1]],
        'confidence': float(max_val),  # 匹配分数 [0, 1]
    }
```

**优点**：
- ✅ 不依赖全局配准
- ✅ 适用于局部变化
- ✅ 简单直接，OpenCV 内置

**缺点**：
- ❌ 如果 ROI 内容变化大（如人脸表情变化），匹配分数低
- ❌ 对旋转、缩放不鲁棒（但可以用多尺度匹配改进）

**适用场景**：
- 全局配准失败
- ROI 是刚性物体（帽子、眼镜、背景物体）
- 局部变化和全局变化不一致

---

### 策略 3：Fallback 到原始 bbox

**触发条件**：
- 策略 1、2 都失败
- 或置信度 < 0.6

**返回**：
```python
{
    'status': 'low_confidence',
    'method': 'fallback_to_original',
    'refined_tgt_bbox': tgt_bbox,  # 使用原始 bbox
    'offset': [0, 0],
    'confidence': 0.5,
}
```

---

## 🔧 完整实现

### 主函数

```python
def refine_roi_pairwise(rois, src_img, tgt_img, global_alignment=None):
    """
    批量精配准所有 ROI 的 src/tgt 对应关系
    
    Args:
        rois: Phase A 返回的 ROI 列表
            [
                {'src_bbox': [x1,y1,x2,y2], 'tgt_bbox': [x1,y1,x2,y2], ...},
                ...
            ]
        src_img: 源图（路径或 np.array）
        tgt_img: 目标图（路径或 np.array）
        global_alignment: 可选，Phase B.1 的全局配准结果
            {
                'best_method': 'aligned_sift_zoom',
                'aligned_sift_zoom': {
                    'transform_matrix': np.array([[...], [...]]),
                    'confidence': 0.95,
                },
            }
    
    Returns:
        {
            'roi_0': {
                'status': 'success' | 'low_confidence' | 'error',
                'method': 'global_alignment' | 'template_matching' | 'fallback_to_original',
                'refined_src_bbox': [x1,y1,x2,y2],  # src 不变
                'refined_tgt_bbox': [x1,y1,x2,y2],  # tgt 精配准后
                'offset': [dx, dy],  # 相对原始 tgt_bbox 的偏移
                'confidence': 0.0-1.0,
            },
            'roi_1': {...},
            ...
        }
    """
    # 加载图像
    if isinstance(src_img, str):
        src_img = cv2.imread(src_img)
    if isinstance(tgt_img, str):
        tgt_img = cv2.imread(tgt_img)
    
    results = {}
    
    for i, roi in enumerate(rois):
        try:
            src_bbox = roi.src_bbox if hasattr(roi, 'src_bbox') else roi['src_bbox']
            tgt_bbox = roi.tgt_bbox if hasattr(roi, 'tgt_bbox') else roi['tgt_bbox']
            
            refined = None
            
            # === 策略 1: 尝试全局配准 ===
            if global_alignment and global_alignment.get('best_method'):
                best = global_alignment[global_alignment['best_method']]
                transform = best.get('transform_matrix')
                
                if transform is not None:
                    refined = refine_roi_global_alignment(src_bbox, tgt_bbox, transform)
                    
                    # 检查偏移是否合理（< 100 像素）
                    offset = refined['offset']
                    if abs(offset[0]) > 100 or abs(offset[1]) > 100:
                        # 偏移太大，不可信，丢弃
                        refined = None
            
            # === 策略 2: 模板匹配 ===
            if refined is None:
                refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)
            
            # === 策略 3: 检查置信度 ===
            if refined and refined.get('confidence', 0) > 0.6:
                # 置信度足够，使用精配准结果
                refined['refined_src_bbox'] = src_bbox  # src 始终不变
                results[f'roi_{i}'] = refined
            else:
                # 置信度低，fallback 到原始 bbox
                results[f'roi_{i}'] = {
                    'status': 'low_confidence',
                    'method': 'fallback_to_original',
                    'refined_src_bbox': src_bbox,
                    'refined_tgt_bbox': tgt_bbox,
                    'offset': [0, 0],
                    'confidence': 0.5,
                }
        
        except Exception as e:
            # 异常，fallback 到原始 bbox
            results[f'roi_{i}'] = {
                'status': 'error',
                'reason': str(e),
                'refined_src_bbox': src_bbox,
                'refined_tgt_bbox': tgt_bbox,
                'offset': [0, 0],
                'confidence': 0.0,
            }
    
    return results
```

---

### 辅助函数

```python
def expand_bbox(bbox, factor=1.5):
    """扩展 bbox（用于定义搜索区域）"""
    x1, y1, x2, y2 = bbox
    w, h = x2 - x1, y2 - y1
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    new_w, new_h = w * factor, h * factor
    return [
        int(cx - new_w / 2),
        int(cy - new_h / 2),
        int(cx + new_w / 2),
        int(cy + new_h / 2),
    ]


def crop_bbox(img, bbox):
    """裁剪 bbox（带边界检查）"""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = bbox
    x1 = max(0, min(x1, w))
    y1 = max(0, min(y1, h))
    x2 = max(0, min(x2, w))
    y2 = max(0, min(y2, h))
    return img[y1:y2, x1:x2]


def refine_roi_global_alignment(src_bbox, tgt_bbox, transform_matrix):
    """利用全局配准精配准（策略 1）"""
    corners = np.array([
        [src_bbox[0], src_bbox[1]],
        [src_bbox[2], src_bbox[1]],
        [src_bbox[2], src_bbox[3]],
        [src_bbox[0], src_bbox[3]],
    ], dtype=np.float32)
    
    corners_transformed = cv2.transform(corners.reshape(-1, 1, 2), transform_matrix).reshape(-1, 2)
    
    x_min, y_min = corners_transformed.min(axis=0)
    x_max, y_max = corners_transformed.max(axis=0)
    
    refined_tgt_bbox = [int(x_min), int(y_min), int(x_max), int(y_max)]
    
    return {
        'status': 'success',
        'method': 'global_alignment',
        'refined_tgt_bbox': refined_tgt_bbox,
        'offset': [x_min - tgt_bbox[0], y_min - tgt_bbox[1]],
        'confidence': 0.9,
    }


def refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img):
    """模板匹配精配准（策略 2）"""
    # 1. 裁剪 src ROI（模板）
    src_crop = crop_bbox(src_img, src_bbox)
    if src_crop.size == 0:
        raise ValueError("src_crop is empty")
    
    h, w = src_crop.shape[:2]
    
    # 2. 定义搜索区域
    search_bbox = expand_bbox(tgt_bbox, factor=1.5)
    search_region = crop_bbox(tgt_img, search_bbox)
    if search_region.size == 0:
        raise ValueError("search_region is empty")
    
    # 3. 转灰度
    if len(src_crop.shape) == 3:
        src_crop_gray = cv2.cvtColor(src_crop, cv2.COLOR_BGR2GRAY)
        search_region_gray = cv2.cvtColor(search_region, cv2.COLOR_BGR2GRAY)
    else:
        src_crop_gray = src_crop
        search_region_gray = search_region
    
    # 4. 模板匹配
    result = cv2.matchTemplate(search_region_gray, src_crop_gray, cv2.TM_CCOEFF_NORMED)
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
    
    # 5. 转换回全图坐标
    refined_x1 = search_bbox[0] + max_loc[0]
    refined_y1 = search_bbox[1] + max_loc[1]
    refined_x2 = refined_x1 + w
    refined_y2 = refined_y1 + h
    
    return {
        'status': 'success',
        'method': 'template_matching',
        'refined_tgt_bbox': [refined_x1, refined_y1, refined_x2, refined_y2],
        'offset': [refined_x1 - tgt_bbox[0], refined_y1 - tgt_bbox[1]],
        'confidence': float(max_val),
    }
```

---

## 🔗 集成到 Phase B

### 在 `judge_one()` 中调用

```python
def judge_one(...):
    # Phase A: ROI Detection
    rois = detect_rois(...)
    
    # Phase A.5: Classifier
    expanded_rois = expand_subrois(...)
    
    # Phase B: 工具证据生成
    
    # B.1: 配准（全局）
    alignment_results = run_alignment_tools(src_path, tgt_path, 'auto')
    
    # B.2: 可视化
    if alignment_results.get('best_method'):
        best = alignment_results[alignment_results['best_method']]
        visualization_results = run_visualization_tools(
            best['aligned_src'], best['aligned_tgt']
        )
    else:
        visualization_results = {}
    
    # B.3: 客观信号
    # ...
    
    # B.4: ROI 工具
    roi_results = run_roi_tools(src_path, tgt_path)
    
    # ===== B.5: ROI 精配准（新增！）=====
    roi_refined = refine_roi_pairwise(
        rois=expanded_rois,
        src_img=src_path,
        tgt_img=tgt_path,
        global_alignment=alignment_results,
    )
    
    # Phase C: Judge
    per_roi_verdicts = []
    for i, roi in enumerate(expanded_rois):
        # 使用精配准的 bbox（如果可用且可信）
        refined = roi_refined.get(f'roi_{i}', {})
        
        if refined.get('status') == 'success' and refined.get('confidence', 0) > 0.7:
            src_bbox = refined['refined_src_bbox']
            tgt_bbox = refined['refined_tgt_bbox']
        else:
            # 使用原始 bbox
            src_bbox = roi.src_bbox
            tgt_bbox = roi.tgt_bbox
        
        # 裁剪
        crop_src = crop_by_bbox_1000(src_path, src_bbox)
        crop_tgt = crop_by_bbox_1000(tgt_path, tgt_bbox)
        
        # 继续 Judge...
        cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
        verdict = judge_crop(...)
        per_roi_verdicts.append(verdict)
```

---

## 📊 预期效果

### 改进前（旧 DP）
```
Phase A MLLM:
  src_bbox: [400, 100, 500, 200]  # 帽子
  tgt_bbox: [400, 100, 500, 200]  # ❌ 实际应该是 [420, 100, 520, 200]

Phase C 裁剪:
  src_crop: 正确的帽子
  tgt_crop: 错位的图（一半帽子 + 一半背景）

Judge: "帽子消失了" ❌ 误判
```

### 改进后（新 DP v7 + ROI 精配准）
```
Phase A MLLM:
  src_bbox: [400, 100, 500, 200]
  tgt_bbox: [400, 100, 500, 200]  # 粗略位置

Phase B.5 精配准:
  refined_tgt_bbox: [420, 100, 520, 200]  # ✅ 精确位置
  confidence: 0.92

Phase C 裁剪:
  src_crop: 正确的帽子
  tgt_crop: 正确的帽子（精配准后）

Judge: "帽子保持，颜色略有变化" ✅ 正确判断
```

---

## 🧪 测试用例

### 测试 1：全局位移
```python
# 场景：tgt 整体右移 20 像素
src_bbox = [100, 100, 200, 200]
tgt_bbox = [100, 100, 200, 200]  # MLLM 给的（不准确）
global_transform = np.array([[1, 0, 20], [0, 1, 0], [0, 0, 1]])  # 右移 20

refined = refine_roi_global_alignment(src_bbox, tgt_bbox, global_transform)

# 预期：
assert refined['refined_tgt_bbox'] == [120, 100, 220, 200]
assert refined['offset'] == [20, 0]
assert refined['confidence'] > 0.8
```

### 测试 2：模板匹配
```python
# 场景：全局配准失败，使用模板匹配
src_bbox = [100, 100, 200, 200]
tgt_bbox = [105, 95, 205, 195]  # MLLM 给的（略有偏差）

refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)

# 预期：
# refined['refined_tgt_bbox'] 应该接近真实位置
# refined['confidence'] > 0.7
```

### 测试 3：低置信度 fallback
```python
# 场景：ROI 内容变化太大，匹配失败
src_bbox = [100, 100, 200, 200]  # 正脸
tgt_bbox = [100, 100, 200, 200]  # 侧脸（变化太大）

refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)

# 预期：
assert refined['confidence'] < 0.6  # 置信度低
# 主函数会 fallback 到原始 bbox
```

---

## ⚠️ 注意事项

### 1. 何时使用精配准结果

**建议策略**：
```python
if refined['status'] == 'success' and refined['confidence'] > 0.7:
    # 使用精配准的 bbox
    tgt_bbox = refined['refined_tgt_bbox']
else:
    # 使用原始 bbox（MLLM 给的）
    tgt_bbox = roi.tgt_bbox
```

**置信度阈值**：
- `> 0.9`：非常可信（全局配准 + 偏移小）
- `> 0.7`：可信（模板匹配分数高）
- `< 0.7`：不可信，fallback 到原始 bbox

### 2. 边界情况

**ROI 太小**（< 20x20 像素）：
- 模板匹配可能不稳定
- 建议直接使用原始 bbox

**ROI 太大**（> 500x500 像素）：
- 模板匹配计算量大
- 建议先缩小再匹配

**ROI 内容变化大**：
- 例如：表情变化、光照变化
- 模板匹配分数低，自动 fallback

### 3. 性能考虑

**耗时估计**：
- 全局配准方式：~1 ms/ROI（几乎无开销）
- 模板匹配方式：~50-200 ms/ROI（取决于搜索区域大小）

**优化建议**：
- 优先用全局配准（快速）
- 只对全局配准失败的 ROI 用模板匹配
- 可以并行处理多个 ROI

---

## ✅ 总结

### 核心改进
1. ✅ **解决 ROI 错位问题**（MLLM 给的 bbox 不精确）
2. ✅ **混合策略**（全局配准 + 模板匹配 + fallback）
3. ✅ **鲁棒性好**（有置信度检查，低置信度自动降级）
4. ✅ **易于集成**（作为 Phase B.5，在 Phase C 之前）

### 适用场景
- ✅ 全局位移/旋转/缩放
- ✅ 局部变化（帽子、眼镜、物体）
- ✅ MLLM bbox 不精确

### 不适用场景
- ❌ ROI 内容变化太大（表情、光照）
- ❌ ROI 太小（< 20x20）
- ❌ 严重遮挡

### 下一步
1. **审计代码**（新窗口）
2. **实现和测试**
3. **集成到 `judge_one()`**
4. **用真实案例验证**

---

**文档状态**：待审计  
**审计窗口**：请在新窗口审查此方案的正确性和可行性
