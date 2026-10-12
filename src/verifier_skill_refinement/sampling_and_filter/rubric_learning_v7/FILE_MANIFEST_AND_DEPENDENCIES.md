# 新 DP v7 文件清单和依赖关系

**日期**：2026-09-14  
**状态**：准备开始实现

---

## 📁 文档文件（已完成）

### 设计文档
```
rubric_learning_v7/
├── NEW_DP_WORKFLOW_DESIGN.md          # 完整设计（1622 行）
├── NEW_DP_WORKFLOW_SUMMARY.md         # 总结文档
├── MULTI_WINDOW_DEV_GUIDE.md          # 多窗口开发指南
└── QUICK_START_CHECKLIST.md           # 快速启动清单
```

### 窗口上下文文档
```
rubric_learning_v7/
├── CONTEXT_WINDOW_1_PHASE_B_TOOLS.md      # 窗口 1：工具批量调用
├── CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md  # 窗口 2：Judge 增强
├── CONTEXT_WINDOW_3_AGGREGATOR_HEP.md     # 窗口 3：聚合逻辑
└── CONTEXT_WINDOW_4_MAIN_INTEGRATION.md   # 窗口 4：主函数集成
```

---

## 📁 代码文件（待实现）

### 窗口 1：工具批量调用
```
rubric_learning_v7/tools/
├── batch_alignment.py          # ⭐ 待创建
│   └── run_alignment_tools()
├── batch_visualization.py      # ⭐ 待创建
│   └── run_visualization_tools()
├── batch_signals.py            # ⭐ 待创建
│   └── run_signal_tools()
└── batch_rois.py               # ⭐ 待创建
    └── run_roi_tools()
```

**依赖的已有工具**（从 `tools/COMPLETE_TOOL_REGISTRY.md`）：
```
tools/
├── alignment/
│   ├── aligned_sift_zoom.py           # ✅ 已存在
│   ├── aligned_yunet_zoom.py          # ✅ 已存在
│   ├── aligned_optical_flow.py        # ✅ 已存在
│   ├── aligned_orb.py                 # ✅ 已存在
│   ├── aligned_ecc.py                 # ✅ 已存在
│   └── aligned_phase_correlation.py   # ✅ 已存在
├── visualization/
│   ├── overlay_brightness.py          # ✅ 已存在
│   ├── overlay_color.py               # ✅ 已存在
│   ├── diff_heatmap.py                # ✅ 已存在
│   ├── canny_overlay.py               # ✅ 已存在
│   └── sift_keypoints_overlay.py      # ✅ 已存在
├── signals/
│   ├── similarity_color_rgb.py        # ✅ 已存在
│   ├── similarity_color_lab.py        # ✅ 已存在
│   ├── similarity_brightness.py       # ✅ 已存在
│   ├── similarity_ssim.py             # ✅ 已存在
│   ├── similarity_lpips.py            # ✅ 已存在
│   ├── face_distance_cosine.py        # ✅ 已存在
│   ├── face_distance_euclidean.py     # ✅ 已存在
│   └── histogram_correlation.py       # ✅ 已存在
└── roi_detection/
    ├── roi_target_face.py             # ✅ 已存在
    ├── roi_hat.py                     # ✅ 已存在
    ├── roi_changed_region.py          # ✅ 已存在
    └── roi_secondary_persons.py       # ✅ 已存在
```

---

### 窗口 2：Judge 增强
```
rubric_learning_v7/tools/
└── mllm_crop_judge.py          # ⭐ 待修改（已存在）
    ├── judge_crop()            # 修改函数签名
    ├── get_relevant_signals()  # 新增
    ├── get_relevant_visualizations()  # 新增
    └── get_relevant_rois()     # 新增
```

**依赖**：
- 窗口 1 的输出格式（`alignment_results`, `visualization_results`, `signal_results`, `roi_results`）

---

### 窗口 3：聚合逻辑
```
rubric_learning_v7/orchestrator/
└── aggregator_hep.py           # ⭐ 待创建
    └── aggregate_hep()
```

**依赖**：
- 无（相对独立）

---

### 窗口 4：主函数集成
```
rubric_learning_v7/orchestrator/
└── judge_one.py                # ⭐ 待修改（已存在）
    └── judge_one()             # 修改主函数
```

**依赖**：
- 窗口 1：`run_alignment_tools()`, `run_visualization_tools()`, `run_signal_tools()`, `run_roi_tools()`
- 窗口 2：`judge_crop()` 的新签名
- 窗口 3：`aggregate_hep()`

---

## 📊 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                     旧 DP v6（已存在）                       │
│  - detect_rois()                                            │
│  - classify_rois_batch()                                    │
│  - expand_subrois()                                         │
│  - crop_by_bbox_1000()                                      │
│  - measure_pair()                                           │
│  - compute_baseline_stats()                                 │
│  - apply_op_overrides()                                     │
│  - apply_arbiter()                                          │
│  - run_spatial_verification()                               │
└─────────────────────────────────────────────────────────────┘
                            ↓ 保持不变
                            
┌─────────────────────────────────────────────────────────────┐
│                  30 个工具（已存在）                         │
│  配准（6）+ 可视化（5）+ 客观信号（8）+ ROI（4）+ 旧工具（7） │
└─────────────────────────────────────────────────────────────┘
                            ↓ 被批量调用
                            
┌─────────────────────────────────────────────────────────────┐
│               窗口 1：工具批量调用（新增）                    │
│  run_alignment_tools()        ← 调用 6 个配准工具           │
│  run_visualization_tools()    ← 调用 5 个可视化工具         │
│  run_signal_tools()           ← 调用 8 个客观信号工具       │
│  run_roi_tools()              ← 调用 4 个 ROI 工具          │
└─────────────────────────────────────────────────────────────┘
                ↓ 输出工具证据
                
┌──────────────────────┐          ┌──────────────────────┐
│  窗口 2：Judge 增强   │          │  窗口 3：聚合逻辑    │
│  judge_crop()        │          │  aggregate_hep()    │
│  （接收工具证据）     │          │  （H→E→P 逻辑）      │
└──────────────────────┘          └──────────────────────┘
                ↓                             ↓
                └─────────────┬───────────────┘
                              ↓
                ┌─────────────────────────────┐
                │   窗口 4：主函数集成         │
                │   judge_one()               │
                │   （串联所有改动）           │
                └─────────────────────────────┘
```

---

## 🔄 数据流

### Phase A-A.5（和 v6 一样）
```
src_path, tgt_path, instruction
    ↓ detect_rois()
rois
    ↓ classify_rois_batch()
expanded_rois
```

### Phase B（新增工具批量调用）
```
src_path, tgt_path
    ↓ run_alignment_tools()
alignment_results = {
    'aligned_sift_zoom': {...},
    'aligned_yunet_zoom': {...},
    'best_method': 'aligned_sift_zoom',
}
    ↓
best_aligned['aligned_src'], best_aligned['aligned_tgt']
    ↓ run_visualization_tools()
visualization_results = {
    'overlay_color': {image: np.array, summary: str},
    'canny_overlay': {...},
}
    ↓ run_signal_tools()
signal_results = {
    'similarity_color_rgb': {value: 0.88, interpretation: str},
    'face_distance_cosine': {...},
}
    ↓ run_roi_tools()
roi_results = {
    'roi_target_face_src': {bbox: [...], confidence: 0.95},
    'roi_hat_tgt': {...},
}
```

### Phase C（增强输入）
```
for roi in expanded_rois:
    crop_src, crop_tgt = crop_by_bbox_1000(...)
    cv2_stats = measure_pair(...)
    
    verdict = judge_crop(
        crop_src, crop_tgt, dp_category, hypothesis,
        cv2_stats,
        alignment_results,      # ← 新增
        visualization_results,  # ← 新增
        signal_results,         # ← 新增
        roi_results,            # ← 新增
    )
    per_roi_verdicts.append(verdict)
```

### Phase C.5-C.7（和 v6 一样）
```
per_roi_verdicts
    ↓ apply_op_overrides()
    ↓ apply_arbiter()
    ↓ run_spatial_verification()
per_roi_verdicts（修改后）
```

### Phase D（新聚合逻辑）
```
per_roi_verdicts
    ↓ aggregate_hep()
aggregated = {
    'verdict': 'pass',
    'E': 8.5,
    'P': 9.0,
    'E_detail': {...},
    'P_detail': {...},
}
```

---

## 📦 导入关系

### 窗口 1 的导入
```python
# batch_alignment.py
from concurrent.futures import ThreadPoolExecutor, as_completed
from rubric_learning_v7.tools.alignment import (
    aligned_sift_zoom,
    aligned_yunet_zoom,
    aligned_optical_flow,
    aligned_orb,
    aligned_ecc,
    aligned_phase_correlation,
)

# batch_visualization.py
from rubric_learning_v7.tools.visualization import (
    overlay_brightness,
    overlay_color,
    diff_heatmap,
    canny_overlay,
    sift_keypoints_overlay,
)

# batch_signals.py
from rubric_learning_v7.tools.signals import (
    similarity_color_rgb,
    similarity_color_lab,
    # ... 其他 8 个
)

# batch_rois.py
from rubric_learning_v7.tools.roi_detection import (
    roi_target_face,
    roi_hat,
    roi_changed_region,
    roi_secondary_persons,
)
```

### 窗口 2 的导入
```python
# mllm_crop_judge.py
# 无新增导入（只修改函数）
```

### 窗口 3 的导入
```python
# aggregator_hep.py
# 无外部导入（只用标准库）
```

### 窗口 4 的导入
```python
# judge_one.py
from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
from rubric_learning_v7.tools.batch_signals import run_signal_tools
from rubric_learning_v7.tools.batch_rois import run_roi_tools
from rubric_learning_v7.tools.mllm_crop_judge import judge_crop
from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep
```

---

## 🧪 测试文件（待创建）

```
rubric_learning_v7/
├── tools/
│   ├── test_batch_alignment.py         # ⭐ 待创建
│   ├── test_batch_visualization.py     # ⭐ 待创建
│   ├── test_batch_signals.py           # ⭐ 待创建
│   ├── test_batch_rois.py              # ⭐ 待创建
│   └── test_mllm_crop_judge.py         # ⭐ 待创建
└── orchestrator/
    ├── test_aggregator_hep.py          # ⭐ 待创建
    └── test_judge_one.py               # ⭐ 待创建
```

---

## 📊 文件状态总览

| 文件 | 状态 | 窗口 | 优先级 |
|------|------|------|--------|
| `NEW_DP_WORKFLOW_DESIGN.md` | ✅ 已完成 | - | - |
| `NEW_DP_WORKFLOW_SUMMARY.md` | ✅ 已完成 | - | - |
| `MULTI_WINDOW_DEV_GUIDE.md` | ✅ 已完成 | - | - |
| `QUICK_START_CHECKLIST.md` | ✅ 已完成 | - | - |
| `CONTEXT_WINDOW_1_PHASE_B_TOOLS.md` | ✅ 已完成 | 1 | - |
| `CONTEXT_WINDOW_2_JUDGE_ENHANCEMENT.md` | ✅ 已完成 | 2 | - |
| `CONTEXT_WINDOW_3_AGGREGATOR_HEP.md` | ✅ 已完成 | 3 | - |
| `CONTEXT_WINDOW_4_MAIN_INTEGRATION.md` | ✅ 已完成 | 4 | - |
| `tools/batch_alignment.py` | ⭐ 待创建 | 1 | 高 |
| `tools/batch_visualization.py` | ⭐ 待创建 | 1 | 高 |
| `tools/batch_signals.py` | ⭐ 待创建 | 1 | 高 |
| `tools/batch_rois.py` | ⭐ 待创建 | 1 | 高 |
| `tools/mllm_crop_judge.py` | ⭐ 待修改 | 2 | 高 |
| `orchestrator/aggregator_hep.py` | ⭐ 待创建 | 3 | 高 |
| `orchestrator/judge_one.py` | ⭐ 待修改 | 4 | 中 |
| 测试文件（7 个） | ⭐ 待创建 | 各窗口 | 中 |

---

## ✅ 准备就绪

所有上下文文档已准备完毕！

**下一步**：
1. 阅读 `QUICK_START_CHECKLIST.md`
2. 开启窗口 1 和窗口 3（并行）
3. 等窗口 1 完成输出格式后，开启窗口 2
4. 等所有窗口完成后，开启窗口 4

**预计总时间**：6-8 小时

**祝开发顺利！** 🚀
