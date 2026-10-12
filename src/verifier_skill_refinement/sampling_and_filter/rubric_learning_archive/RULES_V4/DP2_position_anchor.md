# DP2: Position Anchor — 位置指代精确性

**Trigger**: 指令含空间/位置词 (left/right/center/far/behind/front/foreground/background/on-shoulder/on-chest 等)
**What to check**: Phase 0 拆的 target 是不是指令说的**那个** instance？

---

## 为什么单列这个 DP

Agent 常见 meta-error: 指令说 "far right man"，Phase 0 拆成 "the man in center"。
Modify 部分即使做对了，**做对的是错的对象** → 应该 fail。
V3 没有显式检查这个，v4 强制在 subagent 层做 sanity check。

---

## 判分规则

**DP2.1 — 位置词精确匹配**

指令里的 anchor 必须唯一定位一个 instance：
- "far left" / "far right" → 图片最边缘的那一个，不是任何靠边的
- "center" / "central" → 图片视觉中心 (不是最靠中间的偏左偏右)
- "on the shoulder" → 具体在肩膀上，不是脖子/胸口
- "behind X" → 深度关系明确
- 数量词 "the two on the left" → 精确到人数

Subagent 输出：
```json
{
  "anchor_resolution": {
    "指令 anchor": "far right",
    "src 图对应 instance": "穿白色 Oktoberfest 衣服的男人 (最右边)",
    "tgt 图 agent 修改的 instance": "戴花环的中间男人",
    "match": false
  }
}
```

**DP2.2 — 打分**
- Anchor 匹配 → 10
- Anchor 偏移到相邻 instance (如 "far right" 改成了 "right" 的第 2 个) → 5
- Anchor 完全错 (改了别的 instance) → 1-3
- 指令 anchor 模糊 (如 "one of the people") → 6-7 border, DP14 处理

---

## Anchor examples

**pico_e777d37dfe789cf6** (Oktoberfest):
- 指令: "far right man"
- Src: 最右边确实有个穿白 Oktoberfest 的
- Agent Phase 0 拆成: "man in center"
- Tgt 中间戴花环的没变，最右边的白衣男确实戴了 Bavarian 帽
- **实际 modify 位置对了**，Agent Phase 0 拆错了
- DP2 = 10 (真实修改位置匹配 anchor)，此例子的 error 在 Phase 0 拆解逻辑，不在 DP2
- **教训**: Phase 0 拆解要用 subagent 而非主 agent，避免主 agent 位置错

**gie_747c459bcb8a8106** (football player gloves):
- 指令: "change the gloves of the player on the right"
- Tgt: 右边运动员手套改了 + **左边运动员的红色手套也被改了**
- DP2 = 3 (anchor 是 "right"，但左边也被 modify → anchor scope 越界，见 DP3)

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。
指令里的 position anchors = <position_anchors>。

对每个 anchor 输出:
- anchor 文本
- src 图里该 anchor 唯一对应的 instance (方位/特征描述)
- tgt 图里被 modify 的 instance (方位/特征描述)
- match: true / false / ambiguous
- confidence: 0-10

DP2 分 = min(confidence) across all anchors, 一票否决制:
如有任一 anchor mismatch = false, DP2 ≤ 3。
```
