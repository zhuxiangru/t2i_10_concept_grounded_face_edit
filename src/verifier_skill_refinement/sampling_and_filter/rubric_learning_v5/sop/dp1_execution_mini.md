# DP1 Instruction Execution — Per-ROI Judge Mini-SOP

**Scope**: You are judging whether an edit instruction was **executed** in a
specific target region. You see two image crops (src = original, tgt = edited)
plus the instruction and Detector hypothesis for this ROI.

**Question**: Did the tgt crop **fully satisfy the specific requirement** for
this region? Not just "something changed" — but the concrete outcome described
in the instruction is clearly achieved?

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `authorized` | 此 ROI 对应的指令条款**具体且完整地实现**: 不光变化方向对，**描述的具体结果**清晰可见 |
| `violation` | 指令**未执行** / **半执行** / **过度执行** / **执行错方向** |
| `no_change` | 指令说要改这里, 但 tgt 里**无任何变化** (完全 under-executed) |
| `unverifiable` | 因风格化/低分辨率/遮挡, 无法判断是否执行 |

**`authorized` 的严格标准 (P6.11)**:
- 指令说"bold sans-serif font" → tgt 字体必须明显比 src 更粗、且无衬线 → 若看不出差异则 `violation`
- 指令说"medieval knight armor" → tgt 必须有明显盔甲/头盔造型 → 若只是"有变化/类似服装" 则 `violation`
- 指令说"change to white background" → tgt 背景必须明显是白色 → 若还有其他颜色/图案则 `violation`
- **只有"方向对"不够** — 具体描述的视觉结果必须清晰可见

**例外 (合理宽松)**:
- 指令描述模糊 (e.g. "make it more expressive", "vibrant scene") → 有明显变化方向即可判 `authorized`
- 风格化/艺术性指令 → 最终效果有较大解释空间，宽松判

---

## Judging strategy

1. **提取此 ROI 对应的具体指令条款** (Detector hypothesis 已经聚焦)
2. **在 tgt crop 里找具体视觉证据**:
   - 指令描述的**具体结果** (specific outcome) 是否清晰可见?
   - **不要**只问"有没有变化" — 要问"描述的结果实现了吗?"
   - 变化明显 + **具体要求满足** → `authorized`
   - 变化明显 but **具体要求未满足** (方向对但结果错/不够) → `violation`
   - 无变化 → `no_change`
   - 无法判断具体结果 → `unverifiable`
3. **cv2 stats 只作辅助**: excess_ssim < -0.15 说明有明显变化; ≈ 0 且视觉无差异 → `no_change`

---

## Output schema

```json
{
  "verdict": "authorized | violation | no_change | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 里看到 X, tgt crop 里看到 Y, 关键差异是 Z",
  "reasoning": "instruction 要具体结果 A, tgt 里观察到 B (满足/不满足), 因此判定 C",
  "severity_hint": "clean | borderline | moderate | severe (可选)"
}
```

**certainty 规则**:
- 视觉信号强 + 具体结果清晰 → `certain`
- 视觉信号弱或具体结果模糊 → `plausible`
- 只能猜 → `speculative`

---

## 关键陷阱 (P6.11 新增 anti-patterns)

**❌ "方向对 = authorized" 陷阱 (最常见错误)**:
- 指令 "bold sans-serif font" → tgt 里字体存在但看起来和 src 一样细 → **不是** authorized，是 violation
- 指令 "medieval knight armor" → tgt 里人物确实穿了服装变化，但没有盔甲/头盔 → **不是** authorized
- 指令 "carved stone relief" → tgt 里有装饰物但看起来像平面画作 → **不是** authorized
- 指令 "Funko-Pop–style toy figure" → tgt 里雕像有某些变化但没有 Funko-Pop 特征圆头/大眼 → **不是** authorized

**✓ 正确判断思路**:
- 先问: "指令描述的具体视觉特征是什么?" (bold/sans-serif / knight armor / carved stone / Funko-Pop)
- 再问: "tgt crop 里这些特征清晰可见吗?"
- 清晰可见 → `authorized`; 不可见/模糊 → `violation` 或 `unverifiable`

**其他陷阱**:
- **不要看 cv2 数字下结论**: excess_ssim=-0.03 不代表"没变化"
- **必须视觉复看两个 crop**: `visual_observation` 必填非空，描述具体看到什么
- **不要编 evidence**: 若看不出, 用 `unverifiable`; 不要凭空说"字体变粗了"
