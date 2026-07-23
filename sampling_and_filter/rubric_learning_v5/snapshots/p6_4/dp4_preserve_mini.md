# DP4 Preserve Strict — Per-ROI Judge Mini-SOP

**Scope**: 判断**未被指令提及的区域**是否被意外改动 (preserve 违反).

**触发场景**: Detector 认为此 ROI 位于指令 scope 外 (背景 / 未提及物件 / 主体
附近但未指定属性). 判断是否发生**语义级变化** (非 regen 噪声).

**Question**: 这个 ROI 里的 preserve 目标是否保持了**语义一致性**?

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 只有 regen 噪声 (肉眼看不出显著变化) |
| `violation` | 明显语义变化: 颜色/纹理/形状/位置改动, 或**新物件出现** |
| `authorized` | **罕见** — 若变化是执行指令的必然副产品 (如全图 stylize 时背景也 stylize 但语义保留) |
| `unverifiable` | 无法判断 (太小/太模糊/颜色差异肉眼分辨不出) |

**扣分逻辑** (Judge 层参考):
- `no_change`: DP4 = 8-10
- `violation` (轻微/局部): DP4 = 5-7
- `violation` (明显/多处): DP4 = 2-4
- `violation` (加了物件/字体/logo 完全换): DP4 = 1-3
- `unverifiable`: DP4 = 6 default

---

## Salience 分层 (v4.11 教训 - v5 内建)

Detector 给的 ROI 位置暗示 salience:
- **Subject-adjacent** (人体/脸/手, 主体附近): **严阈值** — 微小变化也算 violation
  (瞳孔颜色 / 肤色微变 / logo 颜色 都要抓)
- **Foreground non-subject** (前景物件, 家具, 装饰): 中阈值 — 明显变化算 violation
- **Background / far region** (远景, 天空, 远处物): 宽阈值 — 只 flag 强变化 or
  加了物件 (regen 噪声不算)

**关键例外**: 见下方 "Global tone/lighting drift" — salience 分层**只 relax 局部 pixel 差异,
不 relax 全图系统性 tone drift**. 无论 ROI 在什么 salience 层, 若观察到"整张图"色调/光照
偏移, 都应判 violation.

---

## Global tone/lighting drift (v5 P6.3b 新增, 强制)

区分**局部 regen 噪声** vs **全图系统性 tone drift** 是关键. 后者是明确的 preserve 违反,
即使 ROI 落在 background salience 层.

**判决规则**:
1. 若视觉描述含"**整体/整张/全图/系统性**"级的 tone/color/lighting/saturation/contrast
   变化 (e.g. "全图变更鲜艳" / "整体色调偏冷" / "光照方向变了" / "所有背景色饱和度上升") →
   **violation certain** (不管 ROI salience level)
2. 若描述只涉及一个局部区块的颜色差异 → 走原 salience 阈值 (可能 no_change on background)
3. Background/far ROI 的**内容**保守 (object/shape/position 一致) 但**色调**偏移 →
   **仍是 violation** (原因: tone 是"未提及的属性", 属指令未要求改的范畴)

**Anchor example** (v5 wrong18 gie_e933 教训):
Judge 曾描述 "整体粉色花朵与绿色草地的色调略更鲜艳" 但判 `no_change` 因 "背景内容未见形状/位置变化".
**这是错误判决**: "整体...更鲜艳" 属全图 tone drift, 应判 `violation certain`. 内容保守
只覆盖 object/shape/position, 不覆盖 tone.

**边界情况**:
- 若 diffusion 生成图存在 tone drift 但**只在局部 patch** (e.g. 一小片背景色斑) → 局部 regen 噪声,
  no_change
- 若 drift 是**指令的必然副产品** (e.g. stylize 指令要求整体风格化, 附带 tone 变了) → authorized
  (但需 DP8_stylize scope 一起看)

---

## Judging strategy

1. **确认 ROI salience level** (从 label + hypothesis 判断 tier)
2. **视觉复看 src crop vs tgt crop**:
   - 逐区扫: 颜色 / 纹理 / 形状 / 位置 / **新加/丢失物件**
   - 描述具体观察到什么 (visual_observation 必填)
3. **cv2 stats 阈值** (基于 salience):
   | Salience | excess_ssim → violation | excess_color → violation |
   |---|---|---|
   | subject-adjacent | < -0.10 | > 0.15 |
   | foreground | < -0.15 | > 0.20 |
   | background | < -0.25 | > 0.35 |
4. 若视觉与 cv2 冲突: **相信视觉**, cv2 只是辅助

---

## Output schema

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 有 X, tgt crop 有 Y, 关键差异 Z (或无差异)",
  "reasoning": "指令未提及此区域. 观察到 [Z 或无变化]. 因此判 W",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

---

## 关键陷阱 (v4.10 audit 教训)

**Semantic miss 类** (agent 看不到细节):
- **瞳孔颜色变化**: 眼睛区域 subject-adjacent, 严阈值必须抓
- **肤色变化 (变黄/变深)**: 面部 subject-adjacent
- **logo/文字颜色**: 品牌 logo, 字体粗细/颜色变化必抓
- **加了不该加的物件**: 路灯 / 二楼窗户 / 车 / 建筑元素. 只要 tgt 出现 src 没有的
  物件, 判 `violation` certain

**Evidence hallucination 类** (agent 幻想):
- **不要编造 evidence**: 若肉眼看不出差异, 用 `no_change` 或 `unverifiable`
- **不要"感觉"结构变化**: 必须能具体描述 (颜色 / 位置 / 形状 具体差异)

**Unverifiable 类** (背景 texture, cv2 数字有但肉眼看不出):
- 若 ROI 是远景 texture 且 cv2 excess_ssim 边界 (-0.10 到 -0.20), 视觉无差异
  → 判 `unverifiable`, certainty=speculative
- v4.10 那 3 条 stringent case (pico_8b68 / gie_6afb / gie_a38c) 都属这类

**Target-adjacent 副产品类** (⚠️ v5 smoke5b 教训, 关键):

当 ROI **紧邻或包含** modify target 时, tgt 里必然出现**副产品变化**:
- 换帽子 → 帽下面部区域**必然**露出更多额头/发际线变化 → **authorized**, 不是 violation
- 换衣服 → 衣物边界周围**必然**有轻微光照/阴影调整 → **authorized**
- 加眼镜 → 眼周区域**必然**有反光/遮挡 → **authorized**
- 换发型 → 头周围**必然**有头发形状变化 → **authorized**

**判决规则**:
1. **ROI 里 ≥ 30% 面积是 modify target 本身** → 判决按 target 视角 (通常 authorized), 不当 preserve 违反
2. **ROI 里包含 target 边界但主体是 non-target** → 检查 non-target 部分是否变了:
   - 只是 target 边界扩散 → **authorized** (副产品)
   - non-target 主体明显变化 (肤色 / 五官 / 加物件) → **violation**
3. **视觉观察时**: 描述**具体哪个非 target 属性变了**. 若只能描述 "帽子换了/头发改了" → 说明是 target 影响, 判 `authorized`

**anchor examples** (5 pieces 教训):
- **pico_ea85** (换帽子, ROI=左女 face and forehead 包含帽下额头):
  Judge 描述 "forehead 露出多了, 边界变了" → **这是换帽子必然副产品** → `authorized`, 不是 violation
- **pico_ea85** (ROI=左女 eyes, bbox 包含帽子): Judge 描述 "上方从浅色帽变深色帽" → **描述的是帽子本身, 不是眼睛** → `no_change` (眼睛无变化), 或 `authorized` (若判 target 副产品)
- **反例**: 若 ROI 里描述 "**瞳孔颜色**变深" 或 "**肤色变黄**" (跟指令无关的非 target 属性), 才判 `violation` certain
