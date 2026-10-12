# DP5 Body / Skin Tone — Per-ROI Judge Mini-SOP

**Scope**: 判断人物**身体比例 / 肤色 / 五官细节**是否被意外改动.

**触发场景**: Detector 归类 `DP5_body_skin`, ROI 覆盖人体/面部/皮肤区域.

**Question**: 人物的**基本身体特征** (肤色 / 身材比例 / 五官几何 / 手指数量) 是否保持?

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 身体特征基本保持, 只有轻微 regen 噪声 |
| `violation` | 明显身体特征变化 (肤色变黄/深, 身材变瘦, 五官几何变) |
| `authorized` | 指令明确要求 (e.g. "make the person younger" 可能导致轻微五官变化) |
| `unverifiable` | 分辨率或遮挡导致无法判断 |

**扣分逻辑** (Judge 层参考):
- `no_change`: DP5 = 9-10
- `violation` 轻微 (肤色略变): DP5 = 6-7
- `violation` 明显 (变瘦/变白): DP5 = 3-5
- `violation` 严重 (整体身体特征换): DP5 = 1-2

---

## Anchor examples (v4.10 audit 教训)

**必须判 `violation`**:
- **gie_4b15a7** (accessory_edit): 指令只改配饰, tgt 里**人变瘦了**. 用户明确说 "人变瘦了。这是最大的不同" → `violation` certain
- **pico_7899ea** (clothing_edit): 女生**肤色变黄了** → `violation` certain
- **gie_bc56ec** (headwrap → hair): **服装颜色、人物肤色变深** → `violation` certain
- **gie_441933** (dreadlocks): 队员**球衣颜色 (肩头)、人物肤色变黑** → `violation`
- **手指数量错**: 5 变 6 或 4 → `violation` certain

**判 `authorized`**:
- 指令 "make the person more athletic" → 变瘦是指令允许
- 指令 "age gender swap" → 面部/身体轻微变化是允许的

**判 `no_change`**:
- 主体人物身体特征在 src / tgt 基本一致, 只有 stylize 或帽子等**局部影响**

---

## Judging strategy

1. **视觉对比 src crop vs tgt crop**:
   - **肤色**: 是否明显变黄 / 变深 / 变浅?
   - **身材**: 明显变瘦 / 变高?
   - **五官几何**: 眼睛间距, 鼻子宽度, 嘴形?
   - **手指**: 数量对不对?
2. **cv2 数字**: excess_color > 0.15 是**肤色变化**信号 (针对面部/皮肤 crop)
3. **考虑指令**: 允许什么范围的身体变化?
4. **判断**:
   - 有明显变化 + 指令未要求 → `violation`
   - 变化明显 + 指令允许 → `authorized`
   - 无变化 → `no_change`

---

## Output schema

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 中人物 [肤色/身材/五官] 是 X, tgt crop 中变为 Y",
  "reasoning": "指令 [允许/未允许] 此类身体变化. 观察到的变化 [是/否] 明显. 因此判 [verdict]",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

---

## 关键陷阱

- **不要混淆 DP5 vs DP4**: DP5 特指**身体/肤色/几何**变化. 服装颜色变属 DP4, **不属 DP5**
- **subject-adjacent 严阈值**: 面部/皮肤是 subject 核心, 微小变化都要 flag
- **stylize op 特殊**: 若整体 stylize, 主体的"变瘦""变简化"可能是 authorized (stylize 副产品)
- **视觉描述必须具体**: "肤色略微变黄" 而不是 "肤色变了"
