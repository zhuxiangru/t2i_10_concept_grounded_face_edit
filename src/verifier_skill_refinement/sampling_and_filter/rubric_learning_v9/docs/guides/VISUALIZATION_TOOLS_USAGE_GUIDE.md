# 可视化工具使用指南

**日期**: 2026-09-17  
**状态**: ✅ 已实现  
**目的**: 说明各类可视化工具的适用场景和使用策略

---

## 概述

在Phase D判断原子检查项时，系统会生成多种可视化工具帮助LLM judge做出准确判断。本文档说明：
1. 每个工具的用途和适用场景
2. 如何根据检查项智能选择工具（未来优化方向）
3. 当前的实现状态

---

## 可视化工具清单

### 1. 阴阳图 (Color Overlay / `overlay_color`)

**生成方式**: 源图和目标图50%混合叠加

**主要用途**: 
- 检测位置偏移、错位
- 观察构图变化
- 识别重影现象

**适用检查类型**: 
- ✅ P类检查（Preserve，保持类）
- 例如："背景是否保持不变"、"非目标区域是否未移动"

**判断依据**:
- 如果叠加后出现明显重影/色彩条纹 → 说明位置发生了偏移
- 如果叠加后图像清晰 → 说明几何位置保持一致

---

### 2. 亮度变化图 (Brightness Change / `overlay_brightness`)

**生成方式**: 计算亮度差异，红色=变亮区域，蓝色=变暗区域

**主要用途**:
- 检测明暗对比变化
- 识别光照变化
- 检查阴影是否保持

**适用检查类型**:
- ✅ E类检查（Edit，编辑类）：检查编辑效果的光照自然度
- ✅ P类检查：检查非目标区域的光照是否保持

**判断依据**:
- 红色区域 → 该区域变亮了
- 蓝色区域 → 该区域变暗了
- 如果非目标区域出现大面积红/蓝 → 说明光照未保持

---

### 3. 色度变化图 (Chroma Change / `chroma_change`)

**生成方式**: 计算色彩饱和度变化，暖色=饱和度变化大

**主要用途**:
- 检测色彩饱和度变化
- 识别"滤镜化"或"色彩风格变化"

**适用检查类型**:
- ✅ E类检查：检查编辑效果的色彩自然度
- ✅ P类检查：检查非目标区域的色彩是否保持（特别是肤色）

**判断依据**:
- 暖色区域（红/黄）→ 该区域饱和度变化大
- 冷色区域（蓝/绿）→ 该区域饱和度变化小
- 如果非目标区域出现大面积暖色 → 说明色彩风格被改变

---

### 4. 差异热力图 (Difference Heatmap / `diff_heatmap`)

**生成方式**: 计算像素级差异，红色=变化大，蓝色=变化小

**主要用途**:
- 快速定位变化区域
- 全局变化检测
- 判断变化是否集中在目标区域

**适用检查类型**:
- ✅ 所有类型（H/E/P）
- 通用工具，适用于任何检查项

**判断依据**:
- 红色区域 → 该区域发生了显著变化
- 蓝色区域 → 该区域基本保持不变
- 如果红色区域超出ROI → 说明非目标区域也被修改了

---

### 5. 50%叠图 (Alpha Blend / `overlay_color`)

**生成方式**: 源图和目标图按50%透明度叠加

**主要用途**:
- 检测细微的几何变化
- 观察错位和重影
- 检查构图是否保持

**适用检查类型**:
- ✅ P类检查：检查非目标区域的几何位置是否保持

**判断依据**:
- 如果叠加后出现明显重影 → 说明位置发生了偏移
- 如果叠加后边缘模糊 → 说明形状发生了变化

---

### 6. Canny边缘叠加 (Edge Overlay / `canny_overlay`)

**生成方式**: 源图边缘显示为绿色，目标图边缘显示为红色，叠加显示

**主要用途**:
- 检测结构和边缘变化
- 判断轮廓是否保持
- 识别扭曲和变形

**适用检查类型**:
- ✅ E类检查：检查编辑后的结构是否自然（例如五官边缘）
- ✅ P类检查：检查非目标区域的结构是否保持

**判断依据**:
- 绿色线条（仅源图有）→ 该边缘在目标图中消失了
- 红色线条（仅目标图有）→ 该边缘是新增的
- 黄色线条（重叠）→ 该边缘位置保持一致

---

### 7. Canny边缘对比 (Edge Comparison / `canny_black`)

**生成方式**: 黑底显示边缘，红色=仅源图有，青色=仅目标图有，白色=共享边缘

**主要用途**:
- 更清晰地对比边缘变化
- 识别新增或消失的结构
- 检查边缘一致性

**适用检查类型**:
- ✅ E类检查：检查编辑效果的结构完整性
- ✅ P类检查：检查非目标区域的结构是否保持

**判断依据**:
- 红色边缘 → 源图有但目标图没有（结构丢失）
- 青色边缘 → 目标图有但源图没有（新增结构）
- 白色边缘 → 两图共享（结构保持）

---

### 8. SIFT特征点匹配 (Feature Matching / `sift_keypoints_overlay`)

**生成方式**: 显示源图和目标图之间的SIFT特征点对应关系

**主要用途**:
- 验证对齐质量
- 检查几何变换
- 识别匹配失败的区域

**适用检查类型**:
- ✅ P类检查：验证非目标区域的几何保持

**判断依据**:
- 匹配线平行且均匀 → 几何保持良好
- 匹配线交叉或发散 → 存在几何变形
- 匹配点稀疏 → 可能存在纹理变化或对齐失败

---

### 9. ROI标注 (ROI Annotation)

**生成方式**: 在原图上用彩色框标注检测到的关注区域

**主要用途**:
- 标注目标区域（例如面部、帽子、头发）
- 提示judge应该关注哪些区域
- 辅助judge理解检查项的范围

**适用检查类型**:
- ✅ 所有类型（H/E/P）
- 通用工具，适用于任何检查项

**判断依据**:
- ROI框内的变化 → 可能是预期的编辑效果
- ROI框外的变化 → 可能违反了preserve要求

---

## 使用场景总结表

| 工具类型 | 主要用途 | 适用检查类型 | 典型示例 |
|---------|---------|------------|---------|
| **阴阳图** | 检测位置偏移、构图变化 | P类（preserve） | "背景是否保持不变" |
| **亮度变化图** | 检测明暗对比变化 | E类和P类 | "光照是否自然"、"阴影是否保持" |
| **色度变化图** | 检测色彩饱和度变化 | E类和P类 | "肤色是否保持自然"、"色彩风格是否保持" |
| **差异热力图** | 快速定位变化区域 | 所有类型 | 全局变化检测 |
| **50%叠图** | 检测细微的几何变化 | P类 | "非目标区域是否保持" |
| **Canny边缘叠加** | 检测结构和边缘变化 | E类和P类 | "边缘是否扭曲"、"轮廓是否保持" |
| **Canny边缘对比** | 更清晰地对比边缘 | E类和P类 | "结构完整性"、"边缘一致性" |
| **SIFT特征匹配** | 验证对齐质量 | P类 | "几何变换是否正确" |
| **ROI标注** | 标注关注区域 | 所有类型 | 提示judge关注范围 |

---

## 当前实现状态

### ✅ 已实现

1. **所有工具无条件生成** (`src/orchestrator/judge_one.py:375`)
   - 调用 `run_visualization_tools()` 生成所有7个可视化工具
   - 调用 `run_roi_tools()` 生成ROI标注

2. **详细的工具说明** (`src/atomic_checks/manager.py:472-480`)
   - 每个工具都有中英文说明
   - 说明包含emoji、用途、颜色含义
   - 这些说明通过 `{viz_summary}` 插入到LLM judge的prompt中

3. **图片传递给LLM** (`src/atomic_checks/manager.py:516-522`)
   - 所有可视化图片保存到临时文件
   - 所有图片路径（原图 + ROI标注 + 7个可视化图）传给 `call_mllm_refine()`
   - LLM judge可以看到所有图片和说明

---

## 未来优化方向

### 方案A：按检查项描述智能决策 ⭐ 推荐

根据检查项的描述（`check_description`）中的关键词，智能选择需要的可视化工具。

**实现思路**:

```python
def decide_visualization_tools(check_description):
    """根据检查项描述决定需要哪些可视化工具
    
    Args:
        check_description: 检查项的描述文本
        
    Returns:
        set: 需要生成的工具名称集合
    """
    tools_needed = set()
    
    keywords = check_description.lower()
    
    # 总是需要ROI标注
    tools_needed.add('roi_annotation')
    
    # 涉及位置、对齐、构图 → 阴阳图、叠图
    if any(kw in keywords for kw in ['position', 'alignment', 'composition', 'background', 
                                      '位置', '对齐', '构图', '背景']):
        tools_needed.add('overlay_color')
        tools_needed.add('alpha_blend')
    
    # 涉及颜色、肤色、色调 → 色彩对比图
    if any(kw in keywords for kw in ['color', 'skin tone', 'brightness', 'saturation',
                                      '颜色', '肤色', '色调', '亮度', '饱和度']):
        tools_needed.add('overlay_brightness')
        tools_needed.add('chroma_change')
    
    # 涉及边缘、形状、结构 → Canny
    if any(kw in keywords for kw in ['edge', 'shape', 'structure', 'boundary', 'distort',
                                      '边缘', '形状', '结构', '轮廓', '扭曲']):
        tools_needed.add('canny_overlay')
        tools_needed.add('canny_black')
    
    # 涉及几何、变形、对齐 → SIFT
    if any(kw in keywords for kw in ['geometry', 'transform', 'alignment', 'warp',
                                      '几何', '变形', '对齐']):
        tools_needed.add('sift_keypoints_overlay')
    
    # 所有检查都生成热力图（开销小，通用性强）
    tools_needed.add('diff_heatmap')
    
    return tools_needed
```

**优点**:
- ✅ 更精准：只提供相关的可视化辅助
- ✅ 更高效：减少不必要的计算和图片传输
- ✅ 更清晰：judge看到的都是有用信息，减少信息过载

**缺点**:
- ⚠️ 需要维护关键词列表
- ⚠️ 可能遗漏某些边缘场景

---

### 方案B：按检查类型（M/K/F）决策

根据检查项的类别（`check_category`: modify/keep/flexible）决定工具集。

**实现思路**:

```python
def decide_visualization_tools_by_category(check_category):
    """根据检查类别决定需要哪些可视化工具
    
    Args:
        check_category: 'modify' (E类) / 'keep' (P类) / 'flexible' (F类)
        
    Returns:
        list: 需要生成的工具名称列表
    """
    if check_category == 'modify':  # E类检查（编辑质量）
        return [
            'roi_annotation',
            'diff_heatmap',
            'canny_overlay',
            'canny_black',
            'overlay_brightness',
            'chroma_change',
        ]
    elif check_category == 'keep':  # P类检查（保持质量）
        return [
            'roi_annotation',
            'overlay_color',
            'alpha_blend',
            'diff_heatmap',
            'overlay_brightness',
            'chroma_change',
            'sift_keypoints_overlay',
        ]
    elif check_category == 'flexible':  # F类检查（灵活判断）
        return [
            'roi_annotation',
            'diff_heatmap',
        ]
    else:
        # 默认：所有工具
        return [
            'roi_annotation',
            'overlay_color',
            'diff_heatmap',
            'canny_overlay',
            'canny_black',
            'overlay_brightness',
            'chroma_change',
            'sift_keypoints_overlay',
        ]
```

**优点**:
- ✅ 简单：基于已有的类别标签
- ✅ 稳定：不依赖文本关键词

**缺点**:
- ⚠️ 粒度粗：同一类别的检查项可能需要不同的工具
- ⚠️ 不够精准：可能生成不必要的工具

---

### 方案C：全部生成（当前方案）

所有检查项都生成所有可视化工具。

**优点**:
- ✅ 简单：无需任何决策逻辑
- ✅ 不会遗漏：所有可能有用的工具都提供了

**缺点**:
- ⚠️ 计算开销大：每次judge都要生成7个可视化图
- ⚠️ 信息过载：LLM judge需要处理很多可能无关的图片
- ⚠️ API成本高：传输大量图片给LLM

---

## 推荐方案

**短期（当前）**: 保持方案C（全部生成）
- 理由：系统刚实现，需要观察各工具的实际效果
- 监控：记录哪些工具在判断中被实际使用

**中期（优化）**: 实现方案A（智能决策）
- 理由：平衡精准度和效率
- 实施：基于短期的观察结果，优化关键词列表

**长期（进阶）**: LLM自主决策
- 让LLM在判断前先决定需要哪些工具
- 动态生成，按需调用

---

## 实现位置

### 当前代码

1. **工具调用**: `src/orchestrator/judge_one.py:375`
   ```python
   visualization_results = run_visualization_tools(aligned_src, aligned_tgt)
   ```

2. **工具说明**: `src/atomic_checks/manager.py:472-480`
   ```python
   viz_tools = [
       ('overlay_color', '🎨 50%叠图 (Color Overlay): ...'),
       ('overlay_brightness', '💡 亮度变化图 (Brightness Change): ...'),
       ...
   ]
   ```

3. **传递给LLM**: `src/atomic_checks/manager.py:516-539`
   ```python
   all_image_paths = [src, tgt, src_with_rois, tgt_with_rois] + viz_paths
   result = call_mllm_refine(prompt=prompt, image_paths=all_image_paths, ...)
   ```

### 如果要实现方案A

修改 `src/orchestrator/judge_one.py`，在调用 `run_visualization_tools()` 前，先决定需要哪些工具：

```python
# 在Phase C中
needed_tools = set()
for check in atomic_checks:
    tools = decide_visualization_tools(check['description'])
    needed_tools.update(tools)

# 只生成需要的工具
visualization_results = run_visualization_tools(
    aligned_src, aligned_tgt, 
    tools_to_run=list(needed_tools)  # 需要修改 run_visualization_tools() 接口
)
```

---

## ROI缩放问题 ⏳ TODO

### 当前状态

1. **ROI检测**: 基于**原始图像**（`src_path`, `tgt_path`）
   - `src/orchestrator/judge_one.py:398`: `roi_results = run_roi_tools(src_path, tgt_path)`

2. **可视化工具**: 使用**对齐后的图像**（`aligned_src`, `aligned_tgt`）
   - `src/orchestrator/judge_one.py:375`: `visualization_results = run_visualization_tools(aligned_src, aligned_tgt)`

3. **ROI标注**: 在**对齐后的图像**上标注ROI
   - `src/atomic_checks/manager.py:425-440`: 使用 `roi_refined` 中的坐标

### 潜在问题分析

#### 场景1：等比例缩放 ✅
如果 `aligned_src` 和 `aligned_tgt` 只是原图的**等比例缩放**：
- ROI的**相对位置（比例坐标）**不需要变换
- 当前实现应该没问题

#### 场景2：裁剪或非等比缩放 ⚠️
如果alignment过程涉及**裁剪、旋转、透视变换**：
- 可能需要变换矩阵将ROI坐标映射到aligned空间
- 需要进一步验证

### 决策：暂不修改

**原因**:
- 当前不确定alignment的具体变换类型（等比例缩放 vs 裁剪/旋转）
- 不清楚是否真的存在ROI位置偏差问题
- 即使需要修改，也不清楚正确的修改方案

**策略**:
1. ✅ **记录为TODO**，先不改动代码
2. ⏳ **观察实际使用中是否出现问题**
3. ⏳ **如果出现ROI标注位置明显错误，再诊断和修复**

### 未来可能的修复方案

**如果确认需要修改**，可以考虑：

**方案A：在judge_one.py中变换ROI坐标**
```python
# 伪代码
if alignment_results.get('best_method'):
    transform_matrix = alignment_results[best_method].get('transform_matrix')
    if transform_matrix is not None:
        # 将ROI坐标通过变换矩阵映射到aligned空间
        rois_aligned = transform_rois(rois, transform_matrix)
    else:
        # 假设是等比例缩放
        scale_x = aligned_width / original_width
        scale_y = aligned_height / original_height
        rois_aligned = scale_rois(rois, scale_x, scale_y)
```

**方案B：直接在aligned图像上检测ROI**
```python
# 修改 detect_rois() 接受 numpy array 而不是文件路径
rois = detect_rois(
    src_image=aligned_src,  # numpy array
    tgt_image=aligned_tgt,  # numpy array
    instruction=instruction,
    op=op,
)
```

---

**TODO状态**: ⏳ 待观察  
**优先级**: P2 (非阻塞)  
**触发条件**: 发现ROI标注位置明显错误时

---

## 总结

1. ✅ **可视化工具已经完整实现**，LLM judge能看到所有图片和说明
2. ✅ **工具说明已经详细**，包含用途、颜色含义、使用场景
3. ⭐ **建议按表格记录使用场景**（已在本文档中记录）
4. ⏳ **未来优化方向**：按检查项智能选择工具（方案A）
5. ⚠️ **ROI缩放问题**：如果只是等比例缩放，当前实现应该没问题；如果涉及裁剪/旋转，需要进一步检查

---

**文档版本**: 1.0  
**最后更新**: 2026-09-17  
**作者**: Development Team