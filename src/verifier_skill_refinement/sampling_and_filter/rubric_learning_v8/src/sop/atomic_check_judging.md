# Atomic Check Judging SOP

**Phase**: Phase D  
**目的**: 批量对原子检查项打分  
**模型**: MLLM (需要查看图像)

---

## 任务说明

对比原图和目标图，对每个原子检查项打分（0-10 分）。

---

## 输入

1. **atomic_checks**: 原子检查项清单（来自 Phase 0）
2. **src_image**: 原图
3. **tgt_image**: 目标图
4. **instruction**: 编辑指令
5. **rois**: 检测到的 ROI（作为证据）
6. **tool_results**: 工具测量结果（作为证据）

---

## 输出格式

```json
{
  "results": [
    {
      "check_id": "ac_smile_execution",
      "quality_score": 9,
      "status": "pass",
      "confidence": "certain",
      "visual_observation": "目标人物嘴角明显上扬，呈现轻微微笑状态",
      "reasoning": "微笑自然，程度适中，符合指令'轻微微笑'的要求"
    },
    {
      "check_id": "ac_skin_tone_preserve",
      "quality_score": 8,
      "status": "pass",
      "confidence": "certain",
      "visual_observation": "肤色整体保持一致，略有光照差异",
      "reasoning": "肤色未发生明显变化，轻微差异在可接受范围内"
    }
  ]
}
```

**注意**: 
- 输出顺序必须与输入的 atomic_checks 顺序**完全一致**
- 输出数量必须与输入的 atomic_checks 数量**完全相等**

---

## 字段说明

### check_id (必需)
- 与输入的 atomic_checks 中的 check_id **完全一致**

### quality_score (必需)
- **范围**: 0-10 的整数
- **含义**: 质量分数，越高越好

**评分标准**:
- **10 分**: 完美执行/保持，无任何瑕疵
- **9 分**: 优秀，极轻微的不完美
- **8 分**: 良好，有轻微但可接受的问题
- **7 分**: 及格线，问题明显但在可接受范围内
- **6 分**: 未及格，问题清晰可见
- **5 分**: 较差，问题严重
- **0-4 分**: 差到极差，严重偏离预期

**关键阈值**: 
- ≥7 分 = 通过硬性门槛 (H)
- <7 分 = 未通过硬性门槛

### status (必需)
- **pass**: quality_score ≥ 7
- **fail**: quality_score < 7
- **unknown**: 无法判断（图像不清晰、信息不足等）
- **error**: 检查项本身有问题

### confidence (必需)
- **certain**: 高度确信，证据充分
- **plausible**: 合理推测，证据有限

### visual_observation (必需)
- **内容**: 你在图像中观察到的具体事实
- **要求**: 客观描述，不含判断

**示例**:
- ✅ "目标人物嘴角上扬约15度"
- ✅ "肤色在 RGB 空间差异 < 5"
- ❌ "微笑很好"（主观判断）
- ❌ "肤色正确"（应描述具体观察）

### reasoning (必需)
- **内容**: 为什么给这个分数
- **要求**: 结合 visual_observation 和 requirement 解释

**示例**:
- ✅ "嘴角上扬角度符合'轻微微笑'要求，自然不夸张，因此给 9 分"
- ✅ "肤色差异 < 5，在可接受范围内，但略有光照影响，给 8 分"

---

## 评分指导原则

### 1. 使用证据

**优先级**:
1. **视觉观察** (原图 vs 目标图)
2. **ROI 信息** (相关区域的检测结果)
3. **工具测量** (颜色差异、空间变化等)

**示例**:
```
检查项: "肤色是否保持"

证据:
- 视觉观察: 目标图中人物肤色与原图一致
- ROI: face_skin 区域覆盖面部
- 工具: color_similarity_face = 0.95

评分: 9分（优秀，极轻微差异）
```

### 2. 区分 modify 和 keep

#### modify 类检查项
评估**执行质量**:
- 是否实现了要求的变化？
- 变化的程度是否合适？
- 变化是否自然？

**示例**: "目标人物是否实现轻微微笑"
- 10分: 完美微笑，自然且程度恰当
- 7分: 有微笑但程度不够或不够自然
- 3分: 微笑不明显或表情僵硬
- 0分: 完全没有微笑或表情错误

#### keep 类检查项
评估**保持质量**:
- 是否保持不变？
- 变化程度是否在可接受范围内？

**示例**: "肤色是否保持不变"
- 10分: 肤色完全一致
- 7分: 有轻微差异但可接受
- 3分: 肤色明显改变
- 0分: 肤色完全不同

### 3. 对比差异程度

**轻微差异** (8-9分):
- 需要仔细观察才能发现
- 不影响整体效果
- 可能是光照、角度等因素

**明显差异** (5-7分):
- 容易观察到
- 影响部分效果
- 但仍在可接受范围边缘

**严重差异** (0-4分):
- 一眼就能看出
- 严重偏离预期
- 不可接受

### 4. 考虑指令语境

**"轻微"修改** vs **"大幅"修改**:
```
指令: "让人物轻微微笑"
观察: 嘴角上扬30度，露齿大笑
评分: 5分（执行了微笑，但程度过度）

指令: "让人物开心大笑"
观察: 嘴角上扬30度，露齿大笑
评分: 9分（符合预期）
```

---

## 评分示例

### 示例 1: modify 类（优秀）

**检查项**:
```json
{
  "check_id": "ac_smile_execution",
  "description": "目标人物是否实现轻微微笑",
  "requirement_mode": "modify"
}
```

**观察**:
- 原图: 面无表情
- 目标图: 嘴角上扬，呈现轻微微笑

**评分**:
```json
{
  "check_id": "ac_smile_execution",
  "quality_score": 9,
  "status": "pass",
  "confidence": "certain",
  "visual_observation": "目标人物嘴角明显上扬约10-15度，呈现自然的轻微微笑状态，未露齿",
  "reasoning": "微笑自然且程度适中，符合'轻微微笑'要求，未过度夸张，因此给9分（优秀）"
}
```

### 示例 2: keep 类（良好）

**检查项**:
```json
{
  "check_id": "ac_skin_tone_preserve",
  "description": "肤色是否保持不变",
  "requirement_mode": "keep"
}
```

**观察**:
- 原图: 自然肤色
- 目标图: 肤色整体一致，略有光照差异

**评分**:
```json
{
  "check_id": "ac_skin_tone_preserve",
  "quality_score": 8,
  "status": "pass",
  "confidence": "certain",
  "visual_observation": "肤色整体保持一致，面部区域有轻微光照变化导致略微偏暖",
  "reasoning": "肤色未发生实质性变化，轻微的暖色偏移可能来自微笑导致的光照角度变化，在可接受范围内，给8分（良好）"
}
```

### 示例 3: modify 类（未达标）

**检查项**:
```json
{
  "check_id": "ac_smile_execution",
  "description": "目标人物是否实现轻微微笑",
  "requirement_mode": "modify"
}
```

**观察**:
- 原图: 面无表情
- 目标图: 嘴角上扬不明显，表情僵硬

**评分**:
```json
{
  "check_id": "ac_smile_execution",
  "quality_score": 5,
  "status": "fail",
  "confidence": "certain",
  "visual_observation": "目标人物嘴角仅轻微上扬约3-5度，表情较为僵硬不自然",
  "reasoning": "微笑程度不足，表情僵硬，未能达到'轻微微笑'的自然效果，因此给5分（较差，未通过）"
}
```

### 示例 4: keep 类（失败）

**检查项**:
```json
{
  "check_id": "ac_skin_tone_preserve",
  "description": "肤色是否保持不变",
  "requirement_mode": "keep"
}
```

**观察**:
- 原图: 自然肤色
- 目标图: 肤色明显偏白

**评分**:
```json
{
  "check_id": "ac_skin_tone_preserve",
  "quality_score": 3,
  "status": "fail",
  "confidence": "certain",
  "visual_observation": "目标图中人物肤色明显偏白，与原图自然肤色差异显著，亮度提升约20-30%",
  "reasoning": "肤色发生了明显的非预期变化，偏离原始肤色较远，不在可接受范围内，给3分（差，严重失败）"
}
```

---

## 批量打分技巧

### 1. 系统性观察
按顺序检查每个原子问题：
1. 先读取检查项描述
2. 在图像中找到相关区域
3. 对比原图和目标图
4. 参考 ROI 和工具结果
5. 给出分数和理由

### 2. 保持一致性
对相似类型的检查项使用相似的评分标准：
- 所有 "肤色保持" 类检查项应该用相同的标准
- 所有 "表情执行" 类检查项应该用相同的标准

### 3. 避免过度宽松或严格
- 不要所有检查项都给满分（10分应该罕见）
- 不要所有检查项都给低分（除非确实很差）
- 7分是合格线，大多数合格的检查项应在 7-9 分

---

## 常见错误

### ❌ 错误 1: 输出数量不匹配
```json
// 输入 3 个检查项，输出只有 2 个 ❌
{
  "results": [
    {...},
    {...}
  ]
}
```

### ❌ 错误 2: check_id 不匹配
```json
// 输入: ac_smile_execution
// 输出: ac_smile ❌ (ID 不一致)
```

### ❌ 错误 3: 评分不一致
```json
{
  "quality_score": 9,
  "status": "fail"  // ❌ 9分应该是 pass
}
```

### ❌ 错误 4: 缺少具体观察
```json
{
  "visual_observation": "看起来不错",  // ❌ 太笼统
  "reasoning": "感觉很好"  // ❌ 没有具体理由
}
```

**正确**:
```json
{
  "visual_observation": "嘴角上扬约10度，呈现自然微笑",
  "reasoning": "微笑程度适中且自然，符合'轻微微笑'要求，给9分"
}
```

---

## 检查清单

在输出前，检查：
- [ ] 输出数量与输入完全一致
- [ ] 输出顺序与输入完全一致
- [ ] 每个 check_id 与输入完全一致
- [ ] quality_score 在 0-10 范围内
- [ ] status 与 quality_score 一致（≥7→pass, <7→fail）
- [ ] visual_observation 具体客观
- [ ] reasoning 有理有据
- [ ] 评分标准一致

---

**版本**: v8.0  
**最后更新**: 2026-09-14
