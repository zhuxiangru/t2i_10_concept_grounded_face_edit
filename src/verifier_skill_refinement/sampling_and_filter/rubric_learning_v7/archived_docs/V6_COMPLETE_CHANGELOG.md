# rubric_learning_v6 — 完整改动记录

**创建时间**：2026-08-17  
**基于版本**：v5 P6.28  
**改动性质**：补全缺失的维度检查 + 修复关键判据遗漏

---

## 执行摘要

v6 是对 v5 mini SOP 体系的完善，解决了三个系统性问题：
1. **缺失的维度检查**：DP2/DP10/DP13 完全缺失或未注册
2. **遗漏的关键判据**：DP1.4 风格化判据、DP3 隐式单指关键词列表
3. **设计原则明确**：SOP 只负责"判什么、怎么判、打几分"，复杂逻辑抽成独立模块

---

## 问题发现过程

### 发现 1：DP13 存在但未注册（2026-08-17）

**现象**：
`tools/mllm_crop_judge.py` 的 `DP_MINI_SOP` 字典中注释写着 `# 待补: DP2_position, DP10_perspective, DP13_aspect`，但 `sop/dp13_aspect_mini.md` 文件已经存在（113 行）。

**影响**：
所有 DP13 (画幅比例) 检查被跳过，orchestrator 标记 `"skipped": "no_mini_sop"`。如果数据里有画幅变化（比如 16:9 变成 1:1），这个维度完全不会被判分。

**根本原因**：
v5 重构时计划补全 DP13 但未完成，文件创建了但忘记注册。

### 发现 2：DP2 和 DP10 完全缺失（2026-08-17）

**现象**：
档案 `rubric_learning_archive/RULES_V4/` 下有完整的 DP2_position_anchor.md (92 行) 和 DP10_perspective_geometry.md (177 行)，但 v5 的 sop 目录里完全没有这两个文件。

**影响**：
- **DP2 (position anchor)**：位置锚点检查完全不运行。指令说 "change the left person's hat"，如果 Detector 定位到了右边的人，Judge 不会发现这个错误。
- **DP10 (perspective geometry)**：透视几何检查完全不运行。用户明确反馈的案例（长椅线条右侧和左侧不在一条直线上、支架长度和原图不一样）无法被检测到。

**用户真实案例**：
- **pico_e777d37dfe789cf6** (Oktoberfest 案例)：指令说 "give the far right man a Bavarian hat"，需要 DP2 检查位置锚点是否匹配。
- **gie_e9332f9bcba38994** (长椅案例)：用户明确指出 "长椅的线条右侧和左侧不在一条直线上"，需要 DP10 检查透视几何。

**根本原因**：
v5 重构时可能认为这两个维度触发频率低或判断难度高，优先迁移了高频维度（DP1/3/4/5/6/7/8/9），把 DP2/10 留到后面补，然后忘了。

### 发现 3：DP1.4 风格化判据遗漏（2026-08-17）

**现象**：
完整版 DP1 有 DP1.4 段落（第 65-93 行），专门针对 "stylized" / "stylize" 等模糊风格词的判据。v5 的 `dp1_execution_mini.md` (83 行) 完全没有这段内容。

**关键判据内容**：
- 指令未指定具体风格（如 cartoon / oil painting）时，不能用 Laplacian variance 单一门限硬扣 certain
- 只要 tgt 有任何 stylization 迹象（色块化/高对比度/饱和度提升/边缘简化），就应该宽松判断
- 这是 v4.7 专门修复的 bug

**用户真实案例**：
- **pico_7dff9f12c4cadba9** (v4.6 smoke5b case 2)：
  - 指令: "Zoom in on the person's stylized face"
  - Tgt Lap var = 272（在照片范围内）
  - v4.6 误判: "not stylized (Lap var 272)", certain, 扣 5 分
  - 用户反馈: "风格化很难说是什么样的, 因为指令也没说"
  - v4.7 修正: 指令未指定具体形式 → 判据放宽，certainty 降到 plausible

**影响**：
如果没有 DP1.4，Judge 会对所有 "stylized" 指令（未指定具体风格）误判为 certain violation，造成系统性误报（FP）。

**根本原因**：
v5 精简 DP1 时，只保留了通用的判断策略和 anchor examples，删除了编号判据（DP1.1/1.2/1.3/1.4）。DP1.4 是 v4.7 的 bug fix，删除后这个 bug 会重现。

### 发现 4：DP3 隐式单指关键词列表不完整（2026-08-17）

**现象**：
完整版 DP3 有详细的隐式单指关键词列表（第 32-41 行）：
- "the person / the woman / the man / the child / the boy / the girl"
- "the singer / the guitarist / the dancer / the driver" 等行为定语
- "the person who is X-ing" / "X-ing 的人 / 唱歌的人 / 骑车的人"
- "this / that + noun" (this man, that dog)
- "his / her / their X" (his hat, her dress)
- "the [color] [noun]" (the red shirt guy)
- 中文: "这个人" / "那个人" / "X 的人" / "穿 Y 的人"

v5 的 `dp3_scope_mini.md` 只提到了示例性的几个词："the person" / "唱歌的人" / "这个人"。

**关键判据内容（DP3.1b - v4.9 新增）**：
定冠词 + 描述性 anchor 也必须触发单 instance 隔离检查。

**用户真实案例**：
- **pico_abbc10e8bfe25320** (v4.9, stylize_preserve_id)：
  - 指令: "change the person's smile" (含定冠词 "the person" + 描述 "smile")
  - Src 图里 > 1 个人
  - v4.8.2 判 pass min=7 — subagent 没触发 DP3.1（指令无 "only" quantifier）
  - v4.9 修正: "the person" 是隐式单指，必须触发 DP3.1b
  - 用户 rationale: "指令只要求改这个人的微笑. 其他没说要改."
  - 期望 verdict: fail moderate (其他人也被改了)

**影响**：
Judge 可能不知道其他形式（如 "this man" / "his hat" / "the red shirt guy"）也应该触发单 instance 隔离检查，导致 "指令说改这个人，改了所有人" 类问题被漏检（FN）。

**根本原因**：
v5 精简 DP3 时，用概括方式（"显式量词" / "隐式单指"）替代了详细的关键词列表。DP3.1b 是 v4.9 修复 v4.8.2 train96 实证发现的问题（3 条 stylize_preserve_id 全 miss），关键词列表的完整性很重要。

---

## v6 改动清单

### 改动 1：注册 DP13 到 DP_MINI_SOP 字典

**文件**：`tools/mllm_crop_judge.py`

**改动**：
```python
# v5 (第 28-38 行)
DP_MINI_SOP = {
    "DP1_execution": "dp1_execution_mini.md",
    "DP3_scope": "dp3_scope_mini.md",
    "DP4_preserve": "dp4_preserve_mini.md",
    "DP5_body_skin": "dp5_body_skin_mini.md",
    "DP6_spatial": "dp6_spatial_mini.md",
    "DP7_world_knowledge": "dp7_world_knowledge_mini.md",
    "DP8_stylize": "dp8_stylize_mini.md",
    "DP9_local_texture": "dp9_local_texture_mini.md",
    # 待补: DP2_position, DP10_perspective, DP13_aspect
}

# v6
DP_MINI_SOP = {
    "DP1_execution": "dp1_execution_mini.md",
    "DP3_scope": "dp3_scope_mini.md",
    "DP4_preserve": "dp4_preserve_mini.md",
    "DP5_body_skin": "dp5_body_skin_mini.md",
    "DP6_spatial": "dp6_spatial_mini.md",
    "DP7_world_knowledge": "dp7_world_knowledge_mini.md",
    "DP8_stylize": "dp8_stylize_mini.md",
    "DP9_local_texture": "dp9_local_texture_mini.md",
    "DP2_position": "dp2_position_mini.md",
    "DP10_perspective": "dp10_perspective_mini.md",
    "DP13_aspect": "dp13_aspect_mini.md",
}
```

**影响**：DP13 检查从此生效，画幅比例变化会被检测到。

### 改动 2：创建 DP2 position mini SOP

**文件**：`sop/dp2_position_mini.md` (新建，94 行)

**内容要点**：
- **Scope**: 检查 Phase 0 (Detector) 定位的 ROI 是否是指令说的那个 instance
- **触发条件**: 指令含空间/位置词（left/right/center/far/behind/front 等）
- **判断标准**: src 锚点对象 == tgt 被修改对象 → authorized；不同对象 → violation
- **位置词精确匹配标准**: "far left" / "far right" → 必须是最边缘的，"center" → 必须是视觉中心
- **Anchor example**: pico_e777d37d (Oktoberfest)

**精简策略**：
从完整版 92 行精简到 94 行（几乎同长），因为核心逻辑就是这些，无法进一步精简。保留了完整的判断策略和 anchor example。

### 改动 3：创建 DP10 perspective mini SOP

**文件**：`sop/dp10_perspective_mini.md` (新建，176 行)

**内容要点**：
- **Scope**: 检查 tgt 图的透视线、几何结构是否与 src 图一致
- **触发场景**: src 图含明显透视线或几何结构（家具/建筑/长条物件）
- **四类几何检查**: 直线连续性、平行线保持、灭点一致性、相对比例
- **授权例外**: 指令显式含 change perspective / camera angle / viewpoint / zoom
- **Anchor example**: gie_e9332f9b (长椅)

**精简策略**：
从完整版 177 行保持到 176 行（几乎未精简），因为四类几何检查是核心逻辑，每类都有具体的扣分标准，无法进一步精简。保留了完整的判断策略和 anchor example。

### 改动 4：补充 DP1.4 风格化判据

**文件**：`sop/dp1_execution_mini.md` (从 83 行增加到 88 行)

**新增内容**（插入在 "Judging strategy" 之后、"Output schema" 之前）：
```markdown
## 特殊情况：风格化 (stylized) 类指令 (v4.7 bug fix)

**触发条件**: 指令含 "stylized" / "stylize" / "make it stylish" / "artistic" 等模糊风格词，但未指定具体风格（如 cartoon / oil painting / anime）

**问题**: 模型容易用 Laplacian variance 单一门限判断，但这在指令未指定具体风格时不成立

**正确判据**:

场景 A：指令含具体风格词（如 cartoon / oil painting）
- 可以用 Lap var + 结构特征综合判断
- 未达到该具体风格 → violation, certainty = certain

场景 B：指令只含模糊风格词（如 "stylized"），未指定具体形式
- ❌ 不能用 Lap var 单一门限硬扣 certain
- ✅ 只要 tgt 有任何 stylization 迹象 → certainty = certain，不扣分或轻扣 1-2 分
- 如果 tgt 完全 photorealistic → certainty = plausible，扣 2-3 分
- 必须在 reasoning 里注明: "指令未指定 stylized 具体形式，判据放宽"

**Anchor case**: pico_7dff9f12c4cadba9
```

**精简策略**：
从完整版 29 行精简到约 30 行，保留了核心逻辑（场景 A/B 分类、Lap var 的使用限制、anchor case），删除了详细的技术解释。

### 改动 5：补充 DP3 隐式单指关键词列表

**文件**：`sop/dp3_scope_mini.md` (65 行，未增加行数，只替换触发场景段落)

**原内容**：
```markdown
**触发场景**: 指令使用单一 anchor (显式 "the woman on the left" / "single X" /
"one Y", 或隐式 "the person" / "唱歌的人" / "这个人") 指向单个 instance
```

**新内容**：
```markdown
**触发场景**: 指令使用单一 anchor 指向单个 instance, 但 src 图里有 ≥ 2 个同类 instance. 此 ROI 是其中未被指令指定的那个.

**单一 anchor 包括**:
- 显式量词: "single X" / "one Y" / "the woman on the left"
- 隐式单指: "the person" / "the singer" (行为定语) / "his hat" / "this man" / "the red shirt guy" (描述性定语)
- 中文: "这个人" / "那个人" / "唱歌的人" / "穿红衣服的人"
```

**精简策略**：
从完整版的详细列表（10+ 条）精简到 3 条（显式量词、隐式单指、中文），每条给出代表性示例。避免 SOP 过长影响模型记忆，同时保留核心概念。

---

## v6 检查 DP5-9 的结论

在补全 DP1-3/10/13 后，我们系统性检查了 DP5-9 的 mini 版本，评估是否有遗漏的关键判据。

### DP5 (Body/Skin Tone) - 无需补充

**完整版特点**：DP5.1 强制 sub-region 逐部位检查（face/neck/arms/hands/legs/torso）

**Mini 版本的处理**：
- 用概括方式："肤色 / 身材比例 / 五官几何 / 手指数量"
- 包含丰富的 Anchor examples（gie_4b15a7 人变瘦、pico_7899ea 肤色变黄）

**评估结论**：
强制逐部位列举会让 SOP 变长且不灵活。Judge 在看到人体 crop 时会自然观察这些部位，Anchor examples 比详细的部位列表更有效。**无需补充**。

### DP6 (Spatial Ratio) - 无需补充

**完整版特点**：DP6.0b（视觉估算可靠性阈值：< 5% = 测量噪声，只能 speculative）

**Mini 版本已包含**：
- 第 15 行：`< 5% 变化` = `no_change`
- 第 32 行：`5-15% 缩放` = `violation` 轻微
- 明确警告：crop padding 部分容易误判

**评估结论**：关键判据已包含。**无需补充**。

### DP7 (World Knowledge) - 无需补充

**完整版特点**：DP7.1 生物形态、DP7.2 物理动作

**Mini 版本已包含**：
- 触发场景明确（生物解剖学/物理规律/语义常识/空间关系）
- 丰富的 Anchor examples（gie_a2917 刺猬、pico_0b8c 虎鲸）

**评估结论**：Mini 版本已经涵盖关键概念，Anchor examples 比编号规则更有效。**无需补充**。

### DP8 (Stylize Boundary) - 无需补充

**完整版特点**：DP8.1 风格化范围、DP8.2 服装/装饰元素的结构保留

**Mini 版本已包含**：
- 触发场景明确（stylize ops）
- 判断标准清晰（只 stylize 指令要求的对象）
- Anchor example（pico_b87b 背景也被 stylize 成 LEGO）

**评估结论**：**无需补充**。

### DP9 (Local Texture) - 无需补充

**完整版特点**：DP9.1 逐项列举独特 texture/pattern 元素

**Mini 版本的处理**：
- 没有强制"逐项列举"结构化输出
- 而是用判断策略："视觉对比 crop，表面光泽度/材质感/微细节"
- 包含 Anchor examples（锤子反光丢失、服装光泽变哑光）

**评估结论**：
逐项列举是完整版为了确保不遗漏，但在 mini SOP 里会增加复杂度。Judge 在看到 crop 时会自然观察纹理变化。**无需补充**。

### DP4 (Preserve) - 比完整版更先进

**v5 P6.14 的架构改进**：
- 授权判断从 Judge 层分离到 Phase C.5 规则层（避免 Judge 过度推理 authorized）
- Salience 分层（v4.11 + v5 内建）
- Global tone/lighting drift 强制规则（v5 P6.3b）
- Similarity Metrics 辅助（v5 P6.14）

**评估结论**：
DP4 mini 版本包含了 v5 的架构改进，比完整版 RULES_V4 更先进。**无需补充**。

---

## v6 设计原则（用户 2026-08-17 拍板）

> **"检查维度一个都不能少，但单个判断要简化，复杂的逻辑抽成独立模块"**

**不是**：为了精简 prompt 删减检查  
**而是**：所有检查都运行，但每个检查的 SOP 保持简洁聚焦

**具体执行**：
1. **所有 DP1-14 都必须有 mini SOP 并注册**（v6 完成了 DP1-10/13，DP11/12/14 待架构改动）
2. **Mini SOP 专注"判什么、怎么判、打几分"**，去掉冗长的跨 DP 职责划分说明
3. **关键判据必须保留**（如 DP1.4 风格化、DP3.1b 隐式单指、DP10 几何细则）
4. **复杂逻辑抽成独立模块**（如多步推理、工具验证、授权判断 → Phase C.5 规则层）
5. **用 Anchor examples 而非编号规则**：真实案例比抽象的 "DP5.1/5.2" 更容易让模型理解和记住
6. **概括式描述避免 SOP 过长**：强制逐部位/逐项列举会让 SOP 变长，影响模型记忆

---

## v6 覆盖的检查维度（11 个）

| DP | 名称 | 行数 | v6 状态 |
|---|---|---|---|
| DP1 | Instruction Execution | 88 | ✅ 含 DP1.4 风格化判据 |
| DP2 | Position Anchor | 94 | ✅ 新增 |
| DP3 | Scope Boundary | 65 | ✅ 补充隐式单指关键词 |
| DP4 | Preserve | 250 | ✅ v5 架构改进（比完整版更先进） |
| DP5 | Body/Skin | 81 | ✅ v5 遗留，检查后确认足够 |
| DP6 | Spatial Ratio | 119 | ✅ v5 遗留，检查后确认足够 |
| DP7 | World Knowledge | 82 | ✅ v5 遗留，检查后确认足够 |
| DP8 | Stylize | 76 | ✅ v5 遗留，检查后确认足够 |
| DP9 | Local Texture | 75 | ✅ v5 遗留，检查后确认足够 |
| DP10 | Perspective | 176 | ✅ 新增 |
| DP13 | Aspect Ratio | 113 | ✅ v5 已有，v6 注册 |

---

## v6 vs v5 的改进

| 方面 | v5 问题 | v6 解决 |
|---|---|---|
| **维度完整性** | DP2/DP10 完全缺失，DP13 未注册 | 11 个完整维度，全部注册 |
| **关键判据** | DP1.4 风格化判据遗漏（v4.7 bug fix 会重现） | 补充 DP1.4 |
| **隐式单指** | DP3 只给示例，关键词列表不完整 | 补充精简版关键词列表 |
| **用户案例覆盖** | Oktoberfest 位置错位、长椅几何扭曲无法检测 | DP2/DP10 补全后可检测 |
| **Skip 比例** | DP2/10/13 全 skip | Skip 大幅减少 |

---

## 预期影响

**定量预期**：
- **Skip 比例下降**：v5 中所有 DP2/10/13 的 case 都被 skip，v6 会实际打分
- **FN (false negative, 漏检) 下降**：DP2/10 的补全会捕获之前漏掉的位置错位和几何扭曲
- **FP (false positive, 误报) 可能略升**：新增维度可能带来新的误判，但用户目标是"优先降低 FN，FP 可以接受"

**定性预期**：
- 用户明确反馈的错误类型（位置错位、几何扭曲、画幅变化、风格化误判）会被检测到
- DP1.4 风格化判据会减少 stylize 类指令的误报（系统性 FP 下降）
- DP3.1b 隐式单指会减少 "改这个人，改了所有人" 类漏检（系统性 FN 下降）

---

## 测试计划

**测试数据集**：train96

**关键指标**：
1. Binary accuracy（pass/fail 二分准确率）
2. FP 数量（误判为 fail 的）
3. FN 数量（漏判为 pass 的） — **用户最关心**
4. 按 DP 维度统计触发率（特别是 DP2/10/13 是否真的被触发）

**对比 baseline**：v5 P6.28 (70.7% accuracy, FP=13, FN=14)

**成功标准**：
- FN 下降（漏检减少）
- DP2/10/13 触发率 > 0（证明补全有效）
- FP 略升可以接受（用户目标是"优先降低 FN"）

---

## 后续工作（v6 稳定后）

v6 补全了所有 per-ROI 维度检查（DP1-10/13）。下一步根据实测结果，考虑是否需要架构改动来实现 DP11/12/14。

见 [[V6_FUTURE_ARCHITECTURE_PLAN.md]] 关于 DP11/12/14 的详细规划。

---

## 2026-08-25：LLM 客户端解析层修复（中转站 `<CPA_DONE>` 哨兵）

> 这一节和上面的 SOP 补全无关，是基础设施层的独立问题。放在同一份文档里是因为
> 它直接决定了上面那些 DP 检查**有没有机会跑到**。

### 现象

大批量跑判定时，约 1/3 的 case 以 `Phase A failed: All Detector runs failed` 告终
（`reverified_pass_v6.jsonl` 实测：7291 行里 **4763 行 `verify_error`（65.3%），
仅 2528 行 `ok`（34.7%）**——即三分之二的样本压根没拿到判定）。日志链路：

```
llm_client.py:241   content = message["content"]
llm_client.py:_safe_json_loads   返回 None      → 「JSON解析失败: {」
roi_validator.py:59  isinstance(None, dict) 为假 → 「output must be JSON object, got NoneType」
llm_client.py:317   带错误提示重发，上限 5 次     → 「Parse retry n/5」
llm_client.py:146   总失败 > max(max_web_retries, 20) → RuntimeError
```

看起来像"端点挂了"或"模型不听话"，实际都不是。

### 排查中被证伪的两个假设

| 假设 | 证伪依据 |
|---|---|
| 中转站把 reasoning 通道当 content 返回，代码少了 `reasoning_content` 兜底 | 实测 `api.vectorengine.cn`（`gpt-5.4` 真正的注册端点）和 `us.nbwcode.top` 两边，`message` 的 key 都只有 `['role','content']`，**不存在 `reasoning_content` 字段**，加兜底无物可读 |
| `max_tokens` 截断 | 真实 Detector 调用 `completion_tokens` 仅 646–791，上限 32768，`finish_reason` 全为 `stop` |

排查副产品：`gpt-5.4` 的端点选择走的是 `tools/llm_client/model_registry.py`，
不是 `config.py` 的 `MODEL_API_INFO_DICT`（后者已不参与 `_pick_endpoint`）。
早期在错误端点上测出的"一切正常"是无效结论。

### 根本原因

**中转站会在正文之后追加 `<CPA_DONE>` 哨兵**（不传 `response_format` 时出现，
传了就没有）。撞上 `_safe_json_loads` 的策略3：

```python
# 旧代码
elif text.startswith('{') or text.startswith('['):
    pass   # "直接尝试解析，不做额外处理"
```

于是 `json.loads('{"verdict":"violation"}\n<CPA_DONE>')` 必然抛错 → 返回 None。

**为什么时好时坏**：只有当模型恰好用 ` ```json ` 围栏包裹时才躲过——策略1 会把
围栏外的哨兵一起剥掉。模型是否加围栏是随机的，于是失败率呈现成"API 抖动"的样子。

日志签名：`JSON解析失败: {` 后跟美化过的 JSON 正文（旧 annotate 日志里 163 次）。

### 次要原因：重试 hint 自己会把预算烧光

两处叠加导致**字段乒乓**：

1. `crop_judge_validator.py` 首错即返，`error_msg` 永远只点名一个缺失字段
2. `_build_error_hint_prompt` 只转述该错误 + 贴回上次残缺输出，**从不复述完整必填字段表**

模型于是"补上被点名的、丢掉另一个"，实测日志中连续 4 轮完美交替后打满：

| 时间 | 报错 | 上次输出实际包含 |
|---|---|---|
| 16:57:19 | missing `visual_observation` | verdict, certainty, **reasoning** |
| 16:57:39 | missing `reasoning` | verdict, certainty, **visual_observation** |
| 16:58:33 | missing `visual_observation` | verdict, certainty, **reasoning** |
| 16:58:57 | missing `reasoning`（第5次） | verdict, certainty, **visual_observation** |

`roi_validator.py` 同样首错即返，且是逐 ROI 的首错——10 个 ROI 只报 `rois[0]`
的第一个问题，重试预算全耗在挤牙膏上。

另有两类观察到的坏输出：纯思考叙述（`I'm mapping the target subjects first...`）
和裸值（只回一个 `authorized`）。旧 hint 把散文原样贴回去当"上次输出片段"，
等于**示范给模型看**，反而助推它继续写散文。

### 改动

| 文件 | 改动 |
|---|---|
| `tools/llm_client/llm_client.py` `_safe_json_loads` | 重写：字符串感知的平衡括号提取（正确跳过字面量内的括号与转义），对每个 `{`/`[` 起点尝试解析，取**成功且跨度最长**的候选。同时挡住尾部哨兵和思考过程里的杂散 `{`。取最长而非首个/末个，是为了不被杂散括号劫持 |
| `validators/crop_judge_validator.py` | 一次报全部问题 + 附 `REQUIRED_HINT` 必填字段表 |
| `validators/roi_validator.py` | 同上；ROI 级问题一次报至多 6 条（`_MAX_REPORTED`），超出部分计数提示 |
| `_build_error_hint_prompt` | 上次输出无任何 `{` 时不再回贴原文，改为硬指令；正常错误则明确"保留已正确字段，不要为补一个而删另一个" |
| 两个 `refine` 函数 | 新增 `[FINISH]` 记录 `finish_reason`/`usage`（此前全文件零处引用，导致"没吐 JSON"和"被截断"在日志里无法区分）；`[PAYLOAD]` 由 `info` 降为 `debug` |

### 关于 `response_format={"type":"json_object"}`

实测该端点支持，且加上后哨兵消失。但**没有设为默认**：

- `tools/mllm_roi_detect.py:173` 明确注释不用 json_object，为的是让模型先 CoT
  再吐 ` ```json ` 块，CoT 是质量杠杆
- Judge schema 中 `verdict` 排在 `reasoning` 之前，强制立即出 JSON 等于**逼模型
  先下结论后补理由**，是质量倒退

改为**升级档**：首轮维持调用方设定；仅当模型整段没吐 JSON 时，下一轮才加
`response_format=json_object`（日志标 `[ESCALATE]`），只在已失败的轮次上付代价。
`parse_retry_count` 重置进入新一轮 web retry 时，该升级也一并回退，重新给 CoT 机会。

### 验证

- `_safe_json_loads` 14 种脏输入用例（裸 JSON+哨兵 / 美化 JSON+哨兵 / 围栏+哨兵 /
  prose+杂散`{` / 字符串内含大括号 / 转义引号 / 尾逗号 / 顶层数组 / 纯散文 / 空 /
  裸值）：14/14
- 两个 validator 的 `__main__` smoke 全过，乒乓场景已复现并确认修复
- 活体：真实 `call_mllm_refine` 路径跑 12 条 train96 Detector，**12/12 成功，
  零 `JSON解析失败`**（另有 3 次 vectorengine 读超时，属真网络抖动，重试自愈）

### 留给下次的提醒

再遇到"解析失败但内容看起来是好的 JSON"，先怀疑**中转站往正文里掺了东西**，
把原始回包整段打出来看尾巴，不要只看 `content[:200]`。同类哨兵未来可能换名字。

---

## 文件清单

v6 新增/修改的文件：
- `tools/mllm_crop_judge.py`：注册 DP2/10/13
- `sop/dp1_execution_mini.md`：补充 DP1.4 风格化判据（83 → 88 行）
- `sop/dp2_position_mini.md`：新建（94 行）
- `sop/dp3_scope_mini.md`：补充隐式单指关键词列表（65 行，未增加行数）
- `sop/dp10_perspective_mini.md`：新建（176 行）
- `sop/dp13_aspect_mini.md`：v5 已有，v6 注册（113 行）
- `VERSION_RATIONALE.md`：v6 版本说明（简版）
- `V6_COMPLETE_CHANGELOG.md`：本文档（完整改动记录）
- `V6_FUTURE_ARCHITECTURE_PLAN.md`：DP11/12/14 架构规划（待创建）

2026-08-25 解析层修复涉及：
- `tools/llm_client/llm_client.py`：`_safe_json_loads` 重写 + `_extract_balanced`/`_best_json_in` 新增 + hint 改造 + `[FINISH]`/`[ESCALATE]` 日志 + `[PAYLOAD]` 降级
- `validators/crop_judge_validator.py`：一次报全 + `REQUIRED_HINT`
- `validators/roi_validator.py`：一次报全 + `_MAX_REPORTED`
- `tools/path_resolver.py`：新建，`resolve_paths()` 从 `scripts/test_roi_detect_smoke5b.py` 抽出（原本是生产依赖却住在 smoke test 里）
- `tests/`：新建，smoke test 从 `scripts/` 移入
- `scripts/_archive_v5_legacy/`：59 个 v5 消融/一次性脚本 + `deprecated/` 归档，`scripts/` 由 68 个文件收敛到 6 个

---

**文档作者**：Claude Code (claude-fable-5)  
**创建时间**：2026-08-17  
**最后更新**：2026-08-25（解析层修复，Claude Opus 5）  
**对话历史**：本文档基于 2026-08-17 的完整对话记录，包含问题发现、改动决策、用户反馈的全过程。
