# DP2: Position Anchor — 位置指代精确性

**Scope**: 检查 Phase 0 (Detector) 定位的 ROI 是否是指令说的**那个** instance。

**触发条件**: 指令含空间/位置词（left/right/center/far/behind/front/foreground/background/on-shoulder 等）

**Question**: tgt 里被修改的对象，是不是指令说的那个位置的对象？

---

## 为什么需要这个检查？

Agent 常见 meta-error: 指令说 "far right man"，Detector 框了中间的人。
后续修改即使做对了，也是**做对的是错的对象** → 应该 fail。

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `authorized` | ROI 位置与指令 anchor 精确匹配 |
| `violation` | ROI 位置偏移到相邻 instance，或完全错位 |
| `unverifiable` | 指令 anchor 模糊（如 "one of the people"），无法唯一定位 |

**位置词精确匹配标准**：
- "far left" / "far right" → 必须是图片最边缘的那一个，不是任何靠边的
- "center" / "central" → 必须是视觉中心，不是稍微靠中间的
- "on the shoulder" → 必须在肩膀上，不是脖子/胸口
- "behind X" → 深度关系必须明确
- 数量词 "the two on the left" → 必须精确到人数

**扣分标准**：
- Anchor 精确匹配 → DP2 = 10
- Anchor 偏移到相邻 instance (如 "far right" 改成了 "right" 的第 2 个) → DP2 = 5
- Anchor 完全错位 (改了完全不同的 instance) → DP2 = 1-3
- 指令 anchor 模糊 → DP2 = 6-7 (border case)

---

## 判断策略

1. **提取指令中的位置锚点词**（Detector hypothesis 应该已经包含）
2. **在 src 图中定位该 anchor 唯一对应的 instance**：
   - 描述该 instance 的方位、特征
   - 如果 anchor 模糊（多个 instance 都符合），标记 unverifiable
3. **在 tgt 图中识别被修改的 instance**：
   - 对比 src/tgt，哪个区域发生了变化
   - 描述被修改 instance 的方位、特征
4. **判断匹配**：
   - src 锚点对象 == tgt 被修改对象 → authorized
   - 不同对象 → violation

---

## Anchor examples

**pico_e777d37dfe789cf6** (Oktoberfest 案例):
- 指令: "give the far right man a Bavarian hat"
- Src: 最右边有个穿白 Oktoberfest 衣服的男人
- Tgt: 最右边的白衣男确实戴了 Bavarian 帽子
- DP2 = 10 (anchor 匹配)

**gie_747c459bcb8a8106** (足球手套案例):
- 指令: "change the gloves of the player on the right"
- Tgt: 右边运动员手套改了，但**左边运动员的手套也被改了**
- DP2 判右边的是否改了 = 10；左边的越界改动走 DP3 (scope)

---

## Output schema

```json
{
  "verdict": "authorized | violation | no_change | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "指令 anchor 是 X, src 里该 anchor 对应的 instance 是 A (方位/特征), tgt 里实际被修改的 instance 是 B (方位/特征)",
  "reasoning": "A 与 B 是否同一对象, 因此 anchor 匹配/偏移/错位, 判定 C",
  "severity_hint": "clean | borderline | moderate | severe (可选)"
}
```

**四个字段 `verdict` / `certainty` / `visual_observation` / `reasoning` 必须同时出现**，
缺一个都会被 validator 打回重试。`severity_hint` 可选。

**verdict 补充**（上面表格未列出的一种）：
- `no_change`: ROI 内看不出任何修改（无从判断 anchor 是否命中）→ 不扣分

**Certainty 校准**：
- **certain**: 能清楚看到被修改对象的位置，与 anchor 明确匹配/不匹配
- **plausible**: 位置关系基本能判断，但有轻微遮挡或模糊
- **speculative**: 无法确定被修改的是哪个对象，或 anchor 本身模糊

---

## 关键注意事项

- **不要混淆 DP2 vs DP3**:
  - DP2 = 判断**定位对不对**（改的是不是指令说的那个）
  - DP3 = 判断**范围对不对**（有没有连带改其他东西）
  
- **Phase 0 拆解错 vs 实际修改位置错**:
  - 如果 Detector hypothesis 说的位置就错了，但 tgt 实际改的位置是对的 → DP2 = 10
  - DP2 判断的是**实际结果**，不是 Phase 0 的拆解质量

- **多个并列对象时**:
  - "the two people on the left" → 必须两个都在左边，且都被修改
  - 只改了一个 → violation
