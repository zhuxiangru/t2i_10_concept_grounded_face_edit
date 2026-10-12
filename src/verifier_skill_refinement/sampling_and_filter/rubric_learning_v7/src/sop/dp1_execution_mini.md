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

## 特殊情况：风格化 (stylized) 类指令 (v4.7 bug fix)

**触发条件**: 指令含 "stylized" / "stylize" / "make it stylish" / "artistic" 等**模糊风格词**，但**未指定具体风格**（如 cartoon / oil painting / anime / watercolor / pixel art / sketch / manga）

**问题**: 模型容易用 Laplacian variance（图像清晰度指标）单一门限判断 "photo (Lap>150) → stylized (Lap<50)"，但这在指令未指定具体风格时不成立：
- 厚重油画风的 Lap var 可能 200-500（跟照片重合）
- 卡通实心色块 Lap var 20-100（跟糊掉的照片重合）
- Lap var 不能唯一确定 "stylized 程度"

**正确判据**:

### 场景 A：指令含**具体风格词**（如 cartoon / oil painting / anime 等）
- 可以用 Lap var + 结构特征（色块 vs 高频细节）综合判断
- 未达到该具体风格 → `violation`, certainty = certain

### 场景 B：指令**只含模糊风格词**（如 "stylized"），未指定具体形式
- ❌ **不能用 Lap var 单一门限**硬扣 certain
- ✅ 只要 tgt 有**任何** stylization 迹象：
  - 色块化 / 高对比度 / 色彩饱和度提升 / 边缘简化 / 纹理简化
  - → certainty = certain，不扣分或轻扣 1-2 分
- 如果 tgt 完全 photorealistic（跟 src 视觉无异）：
  - certainty = plausible（不是 certain）
  - 扣 2-3 分（不是 5 分）
- **必须在 reasoning 里注明**: "指令未指定 stylized 具体形式，判据放宽"

**Anchor case**: pico_7dff9f12c4cadba9
- 指令: "Zoom in on the person's stylized face"
- Tgt Lap var = 272（在照片范围内）
- ❌ v4.6 误判: "not stylized (Lap var 272)", certain, 扣 5 分
- ✅ v4.7 修正: 指令未指定具体风格 → 判据放宽，certainty 降到 plausible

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

**四个字段 `verdict` / `certainty` / `visual_observation` / `reasoning` 必须同时出现**，
缺一个都会被 validator 打回重试。`severity_hint` 可选。

**Certainty 校准**:
- **certain**: 能清楚看到指令要求的具体结果是否实现
- **plausible**: 变化方向对，但具体结果有争议或难以完全确认
- **speculative**: 无法判断（遮挡/模糊/风格化导致难以辨认）
