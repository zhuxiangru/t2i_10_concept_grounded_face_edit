# DP7 World Knowledge — Per-ROI Judge Mini-SOP

**Scope**: 判断 ROI 里的**变化是否违反常识 / 解剖 / 物理规律**.

**触发场景**: Detector 归类 `DP7_world_knowledge`, 认为观察到:
- 生物解剖学错误 (刺猬躺在肩膀上, 手指数量错)
- 物理规律错 (影子方向错, 反射不合理)
- 语义常识错 (虎鲸像哺乳动物张牙咧嘴, 猫的表情像狗)
- 空间关系不合理 (人从窗户后面伸出来但窗户没破)

**Question**: 此 ROI 里的变化, 从**常识 / 解剖 / 物理**角度看是否合理?

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 该区域**符合常识**, 或**没有明显变化** |
| `violation` | 明显违反常识 / 解剖 / 物理规律 (且**不是指令要求的效果**) |
| `authorized` | 变化虽违反常识, 但**指令明确要求** (e.g. 指令要"add fantasy dragon on shoulder", 龙不该在肩膀就是指令允许的) |
| `unverifiable` | 判断这类违反需要专业知识, 而 crop 无法确认 |

**扣分逻辑** (Judge 层参考):
- `no_change`: DP7 = 9-10
- `violation` (轻微不合理, e.g. 表情有点怪): DP7 = 6-7
- `violation` (明显不合理, e.g. 动物位置错): DP7 = 3-5
- `violation` (严重错误, e.g. 凭空生成第 5 只手指): DP7 = 1-2
- `unverifiable`: DP7 = 7 default

---

## Anchor examples (v4.10 audit 教训)

**必须判 `violation` 的经典 case**:
- **gie_a2917** (指令: "Swap the golden mane with a European hedgehog slightly covering her left shoulder"):
  刺猬是**长条形**的, 头不该在人物**中间**, 应该在肩头位置. tgt 里刺猬头在人物中央 → `violation` certain
- **pico_0b8c** (虎鲸): 虎鲸嘴巴微弱闭合但画得像**哺乳动物龇牙咧嘴**. 世界知识错 → `violation` certain
- **gie_a603** (加人物 doing push-ups): 加入的女性做 push-up 时**腿凭空生成**或**姿势不合解剖** → `violation` certain
- **gie_e74f**: 腿凭空生成 (人从画面之外突然长出腿) → `violation` certain
- **手指数量错** (如 6 根手指): `violation` certain

**判 `no_change` 的 case**:
- 编辑后人物比例合理, 影子方向一致, 反射合理
- 加入物件符合物理 (e.g. 加了帽子且帽子放头上, 不是漂浮)

---

## Judging strategy

1. **Read the crop** 视觉观察: 有没有解剖学/物理/常识违反的地方?
2. **对比 src crop**: src 有此问题吗? 若 src 就有 → 不是编辑引入的
3. **考虑指令**: 变化是**指令要求的效果**吗? 若是 → `authorized`
4. **cv2 数字通常无用** for DP7 (常识违反不体现在 SSIM/color_dist), **靠视觉判断**

---

## Output schema

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 里 X 是 [符合常识 / 不符合], tgt crop 里 X 变为 Y, Y 是否合理: [理由]",
  "reasoning": "从解剖学/物理/常识角度, Y 是否合理. 是否为指令允许",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

**certainty 规则**:
- 明显解剖错误 (多手指, 动物身体错位) → `certain`
- 轻微不自然 (表情怪, 姿态别扭) → `plausible`
- 需要专业判断且 crop 分辨率不够 → `speculative` or `unverifiable`

---

## 关键陷阱

- **不要因为"AI 生成图必然有小 bug"就一律判 violation** — 只 flag 明显违反常识的
- **不要因为艺术风格就放宽** — stylize 图也不该有 6 根手指
- **不要用 cv2 数字下 DP7 结论** — 常识违反不体现在像素数字上
- **视觉观察必须具体**: 描述看到的解剖/物理错误 (哪里, 什么错), 不要写"感觉不对"
