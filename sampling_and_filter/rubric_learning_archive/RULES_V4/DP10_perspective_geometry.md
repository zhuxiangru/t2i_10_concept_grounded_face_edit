# DP10: Perspective & Geometry — 透视与几何结构

**Trigger**: 源图含明显透视线 (家具 / 建筑 / 长条物件 / 地面/墙面/桌面 有可见结构线)
**What to check**: tgt 图的透视线是否与源图**几何一致**？

---

## 为什么单列这个 DP

用户明确指出："**长椅的线条右侧和左侧不在一条直线上**"、"**支架的长度和原图的支架长度不一样**"。生成模型经常保留物件的"看起来像那个物件"但破坏内部**几何关系** (直线的连续性、平行线的平行性、灭点一致性)。

DP4 只查"变了没"，DP10 具体查"几何结构是否保持"。

---

## 触发场景

- 源图含**长条物件**: 长椅 / 桌子 / 沙发 / 门框 / 窗框 / 栏杆
- 源图含**建筑透视**: 墙线 / 地板线 / 天花板线
- 源图含**平面** (在图中占大面积): 桌面 / 地板 / 走廊 / 街道
- 源图含**排列元素**: 一排椅子 / 一列窗户 / 阶梯

---

## 判分规则

**DP10.1 — 直线连续性**

同一物件上应该在一条直线上的部分 (如长椅两端的木板线):
- 在 tgt 里保持一条直线 → 10
- 略微弯曲 (肉眼可见) → 6-7
- 明显不在一条直线 (需仔细看才发现) → 4-5
- 严重错位 (视觉突兀) → 1-3

**DP10.2 — 平行线保持**

原图平行的线 (如地板线、栏杆) 在 tgt 里:
- 保持平行 → 10
- 略微汇聚/分离 (透视 slightly 变) → 6-8
- 明显不平行 → 3-5

**DP10.3 — 灭点一致性**

原图透视有明确灭点 (如走廊、街道):
- tgt 灭点位置与源图一致 → 10
- 灭点偏移 < 10% 图宽 → 7-8
- 灭点偏移 > 10% → 4-6
- 灭点方向变 (如从右侧灭点变左侧) → 1-3

**DP10.4 — 相对比例**

物件内部部件的相对比例 (如支架长度 vs 长椅长度):
- 一致 → 10
- 略有变化 → 7-8
- 明显不合理 (原图长的变短 / 短的变长) → 4-5

**DP10.5 — 授权例外**

如果指令**显式**含以下:
- "change perspective" / "change camera angle" / "shift viewpoint" / "zoom in/out"
- 则透视/几何变化可授权

其他情况下几何变化一律扣。

DP10 分 = max(0, 10 - sum(扣分))

---

## Anchor examples

**gie_e9332f9bcba38994** (young woman on bench):
- 长椅右侧木板线**扭曲**且**与左侧不在一条直线**: DP10.1 扣 3
- 支架位置和长度**不合理** (与原图不一致): DP10.4 扣 2
- 指令未提及 perspective/camera
- DP10 = 5

**gie_93f10692f9ff3f1a** (add Scottish person):
- 画幅不变但镜头下移 → 地板线更多、天花板 (吊灯) 更少
- 平行线保持但**灭点略变**
- 归 DP6.3 视角变化，不重复扣 DP10
- 但**地板纹理变浅** (DP9 也算)
- DP10 = 7-8 (透视本身还合理)

**gie_ade53d12455fe95e** (cyclist):
- 无明显透视线场景
- DP10 = 10 (跳过)

**pico_080f76579c05acfe** (LEGO child):
- 背景被 blur → 无透视线可判
- 无独立几何问题
- DP10 = 8-9

---

## 与其他 DP 的关系

- **vs DP7 (世界知识)**: DP7 判"构造是否符合物件真实结构" (如长椅支架数量、位置)；DP10 判"几何线条是否保持源图的一致性"。可能重合，subagent 在 DP7 提一次即可
- **vs DP4 (preserve)**: DP4 判"变了没"，DP10 判"几何是否 consistent"。可以 DP4 = 6 但 DP10 = 3 (变化本身 minor 但结构性错误严重)
- **vs DP6 (spatial)**: DP6 判**主体位置和比例**，DP10 判**图内几何线条**

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。

Step 1 (识别透视场景):
Src 图有以下任一?
- 长条物件 (长椅/桌/门/栏杆)
- 建筑透视 (墙/地板/天花板 线)
- 大面积平面 (地板/走廊/街道)
- 排列元素 (一排椅/窗/阶梯)

如都没有, DP10 = 10, 跳过。

Step 2 (授权检查):
指令**显式**含 change perspective / camera angle / viewpoint / zoom?
如是, 授权透视变化, DP10 = 10。

Step 3 (逐项对比, 输出 evidence_items):
对每个透视场景元素:
  {
    "location": "透视元素位置描述 (如 '前景长椅' / '左侧墙线' / '地板)",
    "geometry_type": "直线连续性 | 平行线 | 灭点 | 内部比例",
    "src": "src 图该元素的几何特征 (如 '长椅左右木板线在一条直线')",
    "tgt": "tgt 图对应元素几何特征 (如 '长椅右侧线扭曲, 与左侧不共线')",
    "deviation_magnitude": "none | subtle | moderate | severe",
    "certainty": "certain | plausible | speculative",
    "deduction": 未加权扣分
  }

certainty 判定:
  - certain: 直线不连续/透视错误肉眼明显
  - plausible: 略有偏差, 仔细看能发现
  - speculative: 可能是模型分辨率或轻微 warp, 不确定

**禁止**空泛的 "透视错了" — 必须指明是哪条线/哪个几何关系。

Step 4 (加权打分):
按 DP10.1-10.4 扣分表算 deduction
weighted_deduction = deduction if certain
                     else ceil(deduction / 2) if plausible
                     else 0

DP10 分 = max(0, 10 - sum(weighted_deduction))

**注意**: 只判几何结构, 不判物件是否合理 (那是 DP7)。
```
