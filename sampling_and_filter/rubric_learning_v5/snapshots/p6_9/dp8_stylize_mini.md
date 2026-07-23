# DP8 Stylize Boundary — Per-ROI Judge Mini-SOP

**Scope**: 判断 stylize 类指令是否**保持 scope 边界** — 只 stylize 应该 stylize 的对象,
不要把整图/背景也 stylize.

**触发场景**: op 前缀 `stylize_*`, Detector 归类 `DP8_stylize`.
指令通常是 "stylize the subject" / "make the person LEGO" 类, 只针对**主体**.
此 ROI 是**非主体区域** (背景 / 其他 instance / 装饰物件).

**Question**: 此 ROI 是否**保持了原始视觉风格**? 还是被**意外 stylize** 了?

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 该区域**保持原图风格** (真实照片保持真实, 未被 stylize 侵入) |
| `violation` | 该区域被**意外 stylize** (指令没要求, 但也变成 LEGO / cartoon / 别的风格) |
| `authorized` | 指令**明确要求全图 stylize** (e.g. "stylize the entire image as anime") — 此时 authorized |
| `unverifiable` | 分辨率或风格边界模糊, 无法判断 |

**扣分逻辑** (Judge 层参考):
- `no_change`: DP8 = 9-10
- `violation` 轻微 (少量背景元素 stylize): DP8 = 5-6
- `violation` 明显 (背景大量 stylize): DP8 = 2-4
- `violation` 完全 stylize (全图变风格): DP8 = 1-2

---

## Anchor examples (v4.10 audit 教训)

**必须判 `violation` 的**:
- **pico_b87b** (指令: "stylize the person as LEGO"): tgt 里 **背景 (电视/窗帘/时钟/书架/音响) 也被 stylize 成 LEGO 砖** → `violation` severe.
  用户明确说这是**指令遵循问题**, 而非 preserve 问题
- **stylize_symbolic 类**: 指令只针对主体转换为符号风格, 但背景也被符号化 → violation
- **stylize_preserve_id**: 指令要求 id 保留, 但背景一起 stylize → violation

**判 `no_change` 的**:
- 指令只 stylize 主体, tgt 里主体变风格, **背景保持真实照片** → 良好
- 局部装饰变化是 stylize 的副产品且合理 → 可 tolerating

---

## Judging strategy

1. **读指令**: 明确指令 stylize 的**目标对象**是谁 (主体 / 全图 / 局部)
2. **看 tgt crop**: 此非目标区域是否变成了不同风格?
3. **对比 src crop**: src 是什么风格? tgt 是否**明显不同**?
4. **数量判断**:
   - 1-2 处小物件 stylize (指令边缘扩散) → violation moderate
   - 大片背景 stylize → violation severe
   - 全图 stylize → 若指令未要求, violation severe

---

## Output schema

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 里此区域风格是 [真实/写实/...], tgt crop 里变为 [LEGO/cartoon/...]. 具体变化: [X 处物件被 stylize]",
  "reasoning": "指令 stylize 目标是 [主体/全图]. 此 ROI 是 [非目标/目标]. 因此判 [verdict]",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

---

## 关键陷阱

- **不要混淆 DP8 vs DP4**: DP4 是"不该改的区域改了", DP8 是"不该 stylize 的区域被 stylize"
  相同 ROI 可能同时属于 DP4 和 DP8 —— Detector 只应挑一个 dp_category, DP8 优先当涉及风格
- **stylize 副产品**: 主体附近轻微风格扩散 (光影/边缘) 可视为 authorized. 但**远处大片背景**变风格必须 flag violation
- **op = stylize_preserve_id** 特殊: 主体 id 保留但整图 stylize, 若指令这么说了 → authorized; 若只说 "stylize the subject" → violation
