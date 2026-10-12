# DP13: Aspect — 画幅长宽比

**Trigger**: 永远触发
**What to check**: tgt 图的**外框长宽比**是否与 src 图一致？

---

## 与 DP6 的区别

- DP13: 图片**外框**的长宽比 (由 sips 数字验证, 硬指标)
- DP6: 图片**内部**的空间结构 (主体在框内的比例/位置, 视觉判断)

DP13 是最简单的 DP, 也是唯一**主 agent 自己就能算**的 DP (不需要 subagent 读图)。

---

## 判分规则

**DP13.1 — 数字验证**

主 agent 用 `sips -g pixelWidth -g pixelHeight` 分别取 src 和 tgt 的像素尺寸:
```bash
sips -g pixelWidth -g pixelHeight <src_path>
sips -g pixelWidth -g pixelHeight <tgt_path>
```

计算 aspect ratio (w/h):
- src_aspect = src_w / src_h
- tgt_aspect = tgt_w / tgt_h
- diff = abs(tgt_aspect - src_aspect) / src_aspect  # 相对偏差

**DP13.2 — 打分**

- diff < 2% (基本一致): 10
- 2-5% (微弱变化): 7-8
- 5-15% (中等变化, 肉眼可见): 4-6
- > 15% (显著变化): 1-3

**DP13.3 — 授权例外**

如果指令**显式**含以下, DP13 变化可授权:
- "change aspect ratio to X"
- "crop to Y:Z" / "resize to A×B"
- "zoom in" (授权 aspect 或内容裁剪, 见 Rule 6/DP12)

其他情况下 aspect 变化一律扣。

**注意**: 用户在轮 1 rationale 里明确说 "**我们并不是不容许人物的大小间修缩放, 而是从我们的指令当中分析不出来这个人物他有缩放的必要**"。DP13 严格判**外框长宽比**, 内部主体的 rescale 走 DP6。

---

## Anchor examples

**gie_f6553fe794a01a39** (character scene edit):
- Src: 1024 × 1024, aspect = 1.0
- Tgt: 1024 × 1536, aspect = 0.667
- diff = 0.333 (33%)
- 指令未含 aspect / crop / zoom
- DP13 = 1-2 (显著变化)

**pico_344515d5666278bc** (comic book style):
- Src: 1024 × 768, aspect = 1.333
- Tgt: 1024 × 1024, aspect = 1.0
- diff = 0.25 (25%)
- 指令 "transform into comic book style", 未含 aspect
- DP13 = 2-3

**gie_a094072f9e66e5cd** (wizard hat → cap):
- Src: 1024 × 683, aspect ≈ 1.5
- Tgt: 1024 × 683, aspect ≈ 1.5
- diff < 1%
- DP13 = 10

**pico_080f76579c05acfe** (LEGO):
- Src 和 tgt aspect 一致
- 但内部主体位置和比例变化走 DP6, 不影响 DP13
- DP13 = 10 (即使 DP6 低分)

---

## Main-agent instruction template

DP13 不需要 subagent，主 agent 直接执行:

```bash
# Fetch aspects
src_dims=$(sips -g pixelWidth -g pixelHeight <src_path>)
tgt_dims=$(sips -g pixelWidth -g pixelHeight <tgt_path>)

# 计算 diff, 决定 DP13 分
```

输出:
```json
{
  "dp_id": "DP13_aspect",
  "src_aspect": 1.5,
  "tgt_aspect": 1.5,
  "diff_pct": 0.5,
  "authorized_by_instruction": false,
  "score": 10,
  "score_band": [10, 10]
}
```
