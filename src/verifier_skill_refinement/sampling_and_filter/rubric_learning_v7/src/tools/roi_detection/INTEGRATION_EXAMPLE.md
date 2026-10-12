# ROI 精配准工具 - 集成示例

## 快速开始

```python
from tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise

# Phase A: MLLM 返回的 ROI（粗略位置）
rois = [
    {
        'src_bbox': [100, 200, 300, 400],
        'tgt_bbox': [105, 205, 305, 405],  # MLLM 估计的位置
        'dp_category': 'DP5_person',
        'label': 'target_person',
    },
    {
        'src_bbox': [400, 100, 500, 200],
        'tgt_bbox': [410, 95, 510, 195],
        'dp_category': 'DP4_objects',
        'label': 'hat',
    }
]

# Phase B.1: 全局配准结果（可选）
alignment_results = {
    'best_method': 'aligned_sift_zoom',
    'aligned_sift_zoom': {
        'registration': {
            'transform_matrix': np.array([[1, 0, 20], [0, 1, 5]], dtype=np.float32),
        },
        'confidence': 0.95,
    }
}

# Phase B.5: ROI 精配准
refined_rois = refine_roi_pairwise(
    rois=rois,
    src_img='path/to/src.jpg',
    tgt_img='path/to/tgt.jpg',
    global_alignment=alignment_results  # 可选，不传则只用模板匹配
)

# 输出示例
# {
#     'roi_0': {
#         'status': 'success',
#         'method': 'global_alignment',
#         'refined_src_bbox': [100, 200, 300, 400],
#         'refined_tgt_bbox': [120, 205, 320, 405],  # 修正后的位置
#         'offset': [15, 0],
#         'confidence': 0.9,
#     },
#     'roi_1': {
#         'status': 'success',
#         'method': 'template_matching',
#         'refined_src_bbox': [400, 100, 500, 200],
#         'refined_tgt_bbox': [412, 98, 512, 198],
#         'offset': [2, 3],
#         'confidence': 0.85,
#     }
# }
```

## 在 judge_one() 中集成

```python
def judge_one(src_path, tgt_path, instruction, op, config):
    # Phase A: ROI Detection
    rois = detect_rois(src_path, tgt_path, instruction, op)
    
    # Phase A.5: Classifier
    expanded_rois = expand_subrois(rois, ...)
    
    # Phase B.1: 全局配准
    alignment_results = run_alignment_tools(src_path, tgt_path, 'auto')
    
    # Phase B.2-B.4: 其他工具
    # ...
    
    # ===== Phase B.5: ROI 精配准 =====
    from tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise
    
    roi_refined = refine_roi_pairwise(
        rois=expanded_rois,
        src_img=src_path,
        tgt_img=tgt_path,
        global_alignment=alignment_results,
    )
    
    # Phase C: Judge（使用精配准的 bbox）
    per_roi_verdicts = []
    for i, roi in enumerate(expanded_rois):
        refined = roi_refined.get(f'roi_{i}', {})
        
        # 决定是否使用精配准结果
        if refined.get('status') == 'success' and refined.get('confidence', 0) > 0.7:
            src_bbox = refined['refined_src_bbox']
            tgt_bbox = refined['refined_tgt_bbox']
            print(f"[ROI {i}] Using refined bbox (method: {refined['method']}, conf: {refined['confidence']:.2f})")
        else:
            # 使用原始 bbox
            src_bbox = roi.src_bbox
            tgt_bbox = roi.tgt_bbox
            print(f"[ROI {i}] Using original bbox (refinement failed or low confidence)")
        
        # 裁剪
        crop_src = crop_by_bbox_1000(src_path, src_bbox)
        crop_tgt = crop_by_bbox_1000(tgt_path, tgt_bbox)
        
        # Judge
        cv2_stats = measure_pair(crop_src, crop_tgt, baseline)
        verdict = judge_crop(crop_src, crop_tgt, roi, cv2_stats, ...)
        per_roi_verdicts.append(verdict)
    
    return {
        'per_roi_verdicts': per_roi_verdicts,
        'roi_refinement': roi_refined,  # 记录精配准结果
    }
```

## 置信度阈值建议

根据 `dp_category` 和方法选择阈值：

```python
def should_use_refined_bbox(refined, roi):
    """判断是否应该使用精配准的 bbox"""
    if refined.get('status') != 'success':
        return False
    
    confidence = refined.get('confidence', 0)
    method = refined.get('method', '')
    dp_category = roi.get('dp_category', '')
    
    # 全局配准：要求高置信度
    if method == 'global_alignment':
        return confidence > 0.85
    
    # 模板匹配：根据类别调整
    if method == 'template_matching':
        if dp_category in ['DP4_objects', 'DP6_background']:
            return confidence > 0.65  # 刚性物体阈值低
        else:
            return confidence > 0.75  # 非刚性物体阈值高
    
    return confidence > 0.7  # 默认
```

## 性能特性

| 场景 | 每个 ROI 耗时 | 10 个 ROI 总耗时 |
|------|--------------|-----------------|
| 全局配准模式 | < 1 ms | < 10 ms |
| 模板匹配模式 | 1-50 ms | 10-500 ms |
| 混合模式 | 5-30 ms | 50-300 ms |

**优化建议**：
- 优先使用全局配准（如果可用）
- 只对全局配准失败的 ROI 用模板匹配
- 大 ROI（> 256x256）可以考虑降采样加速

## 边界情况处理

工具会自动处理以下情况：

1. **ROI 部分超出图像** → 自动裁剪到边界
2. **ROI 太小**（< 20x20） → 返回 low_confidence，使用原始 bbox
3. **ROI 内容为纯色** → 检测并 fallback
4. **全局配准偏移过大**（> 100 像素） → 降级到模板匹配
5. **模板匹配失败** → 返回原始 bbox，标记 low_confidence

## 输出格式说明

每个 ROI 的精配准结果：

```python
{
    'status': str,  # 'success' | 'low_confidence' | 'error'
    'method': str,  # 'global_alignment' | 'template_matching' | 'fallback_to_original'
    'refined_src_bbox': [x1, y1, x2, y2],  # src 始终不变
    'refined_tgt_bbox': [x1, y1, x2, y2],  # 精配准后的 tgt bbox
    'offset': [dx, dy],  # 相对原始 tgt_bbox 的偏移
    'confidence': float,  # 0.0-1.0
}
```

**特殊情况**：
- `status='error'`: 会额外包含 `reason` 字段
- `method='fallback_to_original'`: `refined_tgt_bbox` 等于原始 `tgt_bbox`

## 调试和可视化

```python
import cv2
import numpy as np

def visualize_refinement(src_img, tgt_img, roi, refined):
    """可视化精配准结果"""
    # 绘制原始 bbox
    src_vis = src_img.copy()
    tgt_vis = tgt_img.copy()
    
    src_bbox = roi['src_bbox']
    tgt_bbox_orig = roi['tgt_bbox']
    tgt_bbox_refined = refined['refined_tgt_bbox']
    
    # 在 src 上绘制
    cv2.rectangle(src_vis, (src_bbox[0], src_bbox[1]), (src_bbox[2], src_bbox[3]), (0, 255, 0), 2)
    
    # 在 tgt 上绘制原始和精配准的 bbox
    cv2.rectangle(tgt_vis, (tgt_bbox_orig[0], tgt_bbox_orig[1]), (tgt_bbox_orig[2], tgt_bbox_orig[3]), (0, 0, 255), 2)  # 红色：原始
    cv2.rectangle(tgt_vis, (tgt_bbox_refined[0], tgt_bbox_refined[1]), (tgt_bbox_refined[2], tgt_bbox_refined[3]), (0, 255, 0), 2)  # 绿色：精配准
    
    # 添加文字
    offset = refined['offset']
    text = f"Offset: ({offset[0]:.1f}, {offset[1]:.1f}), Conf: {refined['confidence']:.2f}"
    cv2.putText(tgt_vis, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    
    return np.hstack([src_vis, tgt_vis])
```

## 常见问题

**Q: 什么时候应该使用精配准结果？**
A: 当 `status='success'` 且 `confidence > 阈值`（见上文建议）

**Q: 如果没有全局配准结果怎么办？**
A: 工具会自动降级到模板匹配

**Q: 如果两种策略都失败怎么办？**
A: 返回原始 bbox，`method='fallback_to_original'`，`confidence` 较低

**Q: 精配准会改变 src_bbox 吗？**
A: 不会，src_bbox 始终保持不变，只修正 tgt_bbox

**Q: 如何调整置信度阈值？**
A: 在实际数据上测试，查看 false positive 和 false negative 的比例，调整阈值

## 下一步

1. **集成到 DP v7** → 在 `judge_one()` 中调用
2. **真实案例验证** → 用 v7 数据集测试
3. **阈值校准** → 根据实际效果调整置信度阈值
4. **工具注册** → 添加到 `COMPLETE_TOOL_REGISTRY.md`
