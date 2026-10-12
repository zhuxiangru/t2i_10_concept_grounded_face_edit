# DP10: Perspective & Geometry — 透视与几何结构

**Scope**: 检查 tgt 图的透视线、几何结构是否与 src 图一致。

**触发条件**: src 图含明显透视线或几何结构（家具/建筑/长条物件/地面墙面有可见结构线）

**Question**: tgt 图的几何关系（直线、平行线、灭点、比例）是否与 src 保持一致？

---

## 为什么需要这个检查？

用户明确反馈："**长椅的线条右侧和左侧不在一条直线上**"、"**支架的长度和原图不一样**"。

生成模型经常保留物件的"看起来像那个物件"，但破坏内部**几何关系**：
- 直线的连续性断裂
- 平行线不再平行
- 灭点偏移
- 内部比例错误

DP4 (preserve) 只查"变了没"，DP10 具体查"几何结构是否保持"。

---

## 触发场景

以下场景需要检查 DP10：
- **长条物件**: 长椅/桌子/沙发/门框/窗框/栏杆/支架
- **建筑透视**: 墙线/地板线/天花板线/走廊/街道
- **大面积平面**: 桌面/地板/墙面（在图中占明显面积）
- **排列元素**: 一排椅子/一列窗户/阶梯

**如果 src 图不含上述元素** → DP10 = 10，跳过详细检查

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 几何结构保持一致，无明显偏差 |
| `violation` | 几何结构出现明显偏差（见下方四类检查） |
| `authorized` | 指令明确要求改变透视/视角（见授权例外） |
| `unverifiable` | 分辨率/模糊/遮挡导致无法判断几何关系 |

---

## 四类几何检查

### 1. 直线连续性

同一物件上应该在一条直线上的部分（如长椅两端的木板线）：
- 在 tgt 里保持一条直线 → no violation
- 略微弯曲（仔细看能发现） → 轻微 violation，扣 1-2 分
- 明显不在一条直线（肉眼可见扭曲） → 中等 violation，扣 3-4 分
- 严重错位（视觉突兀） → 严重 violation，扣 5+ 分

### 2. 平行线保持

原图平行的线（如地板线、栏杆）在 tgt 里：
- 保持平行 → no violation
- 略微汇聚/分离（透视略变） → 轻微 violation，扣 1-2 分
- 明显不平行 → 中等 violation，扣 3-4 分

### 3. 灭点一致性

原图透视有明确灭点（如走廊、街道）：
- tgt 灭点位置与 src 一致 → no violation
- 灭点偏移 < 10% 图宽 → 轻微 violation，扣 1-2 分
- 灭点偏移 > 10% → 中等 violation，扣 3-4 分
- 灭点方向变（如从右侧变左侧） → 严重 violation，扣 5+ 分

### 4. 相对比例

物件内部部件的相对比例（如支架长度 vs 长椅长度）：
- 比例一致 → no violation
- 略有变化（< 10%） → 轻微 violation，扣 1-2 分
- 明显不合理（原图长的变短 / 短的变长，> 20%） → 中等 violation，扣 3-4 分

---

## 授权例外

如果指令**显式**含以下关键词，则几何/透视变化可授权：
- "change perspective"
- "change camera angle" / "different angle"
- "shift viewpoint" / "change viewpoint"
- "zoom in" / "zoom out"（可能改变透视感）

**其他情况下几何变化一律扣分**（即使指令改了内容，几何结构也应保持）

---

## 打分公式

DP10 分 = max(0, 10 - sum(weighted_deduction))

Weighted deduction:
- certain violation: 全额扣分
- plausible violation: 扣分 / 2（向上取整）
- speculative: 不扣分

---

## Anchor examples

**gie_e9332f9bcba38994** (年轻女性长椅案例):
- 长椅右侧木板线**扭曲**且**与左侧不在一条直线** → 直线连续性 violation，扣 3 分
- 支架位置和长度**不合理**（与原图不一致） → 相对比例 violation，扣 2 分
- 指令未提及 perspective/camera
- DP10 = 5

**gie_93f10692f9ff3f1a** (苏格兰人案例):
- 画幅不变但镜头下移 → 地板线更多、天花板更少
- 平行线保持但**灭点略变** → 轻微 violation，扣 1-2 分
- 地板纹理也变了（DP9 也会扣）
- DP10 = 7-8

---

## 判断策略

1. **识别透视场景**：
   - src 图有长条物件/建筑透视/大面积平面/排列元素吗？
   - 如果都没有 → DP10 = 10，跳过

2. **检查授权**：
   - 指令**显式**含 change perspective / camera angle / viewpoint / zoom 吗？
   - 如果是 → authorized，DP10 = 10

3. **逐项对比**（针对每个透视元素）：
   - 直线是否保持连续？
   - 平行线是否保持平行？
   - 灭点是否偏移？
   - 内部比例是否一致？
   
4. **输出 evidence**：
   - 每个 violation 必须指明**具体是哪条线/哪个几何关系**
   - 禁止空泛的"透视错了" — 必须说清楚是什么错了

---

## Output schema

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src 图几何特征 [描述]，tgt 图对应特征 [描述]",
  "reasoning": "具体哪条线/哪个关系出现偏差，偏差程度",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

**Certainty 校准**：
- **certain**: 直线不连续/透视错误肉眼明显，无需仔细辨认
- **plausible**: 略有偏差，仔细看能发现，但不是立即跳出来的错误
- **speculative**: 可能是模型分辨率或轻微 warp，不确定是否真的错了

---

## 与其他 DP 的关系

- **vs DP7 (世界知识)**: 
  - DP7 判"构造是否符合物件真实结构"（如长椅应该有几个支架）
  - DP10 判"几何线条是否保持 src 的一致性"
  - 可能重合，在 DP7 提过的不在 DP10 重复扣

- **vs DP4 (preserve)**: 
  - DP4 判"变了没"
  - DP10 判"几何是否 consistent"
  - 可以 DP4 = 6 但 DP10 = 3（变化本身 minor 但结构性错误严重）

- **vs DP6 (spatial)**: 
  - DP6 判**主体位置和比例**（主体在画面里的相对大小）
  - DP10 判**图内几何线条**（背景/物件的内部几何关系）
