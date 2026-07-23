# DP8: Stylize Boundary — 风格化的作用边界

**Trigger**: op 是 `stylize_*` 或指令含 "transform into <style>" (如 anime / cartoon / lego / cyberpunk / oil painting)
**What to check**: 风格化**只作用在指令指定的对象/整体**，不额外改变服装元素/背景细节/主体位置。

---

## 为什么单列这个 DP

用户明确指出："**风格化只作用于指令 target, 其他区域保持 non-stylized**"，还有"**指令是要求风格化，但没要求自己随意修改服装元素**"。

Stylize op 的常见陷阱：模型认为"风格化"是全图颜色/纹理都大改的许可证，顺手把:
- 背景虚化 (景深变化)
- 服装的 form/pattern 从有规则变无规则或反过来
- 主体位置微调

V4 强制**风格化只在指令要求的层面**，服装/物件的**原始 pattern/texture 结构**要保留。

---

## 判分规则

**DP8.1 — 风格化范围**

指令若说 "transform the child into LEGO":
- 允许风格化: 儿童的头/身/服装 (由 LEGO 世界知识决定)
- **不允许风格化**: 背景 (植被/墙/篱笆) 除非指令明确
- 背景被虚化 / 变卡通 / 变风格化 = 扣 3-4

指令若说 "transform the image into anime":
- 允许全图风格化 (image = 全图)
- 但**内部对象的独立 identity 特征** (纹身/logo/pattern) 仍要保留 → 走 DP9

**DP8.2 — 服装/装饰元素的结构保留**

即使风格化，服装/装饰的**结构** (色块分布/纹理规律/形制) 应符合原图：
- 原图有**杂乱不规则**纹路 (如手绘/织物纹理) → tgt 不能变成**规则**纹路
- 原图有**规则**纹路 (如方格/条纹) → tgt 应保持规则性
- 原图**多层服装** (外套 + 内搭) → tgt 应保留层次

违反: 扣 2-3

**DP8.3 — 主体位置/比例保留**

风格化不授权 rescale/reposition。走 DP6。

**DP8.4 — 背景保留**

风格化 target 只限指令指定的对象时:
- 背景必须保持原样 (植被/建筑/装饰的色彩、清晰度、位置)
- 背景被 blur / 变风格化 / 变色 = 扣 3-4

---

## Anchor examples

**pico_080f76579c05acfe** (LEGO child):
- 指令: transform the **child** into LEGO
- 允许: 儿童变 LEGO
- **不允许**: 背景植被/墙/篱笆虚化 (指令没说)
- 违反 DP8.4: 扣 3-4
- DP8 = 6-7

**pico_a9fbecf1338bf290** (anime stylize):
- 指令: transform the **person** into anime style
- 服装的围巾: 原图**杂乱不规则纹路**, tgt 变**规则纹路**
- 违反 DP8.2 结构保留
- DP8 = 6-7 (用户说 "3-4 或 5-6 都可以")

**pico_8988f5ea706aa6f7** (anime stylize man):
- 指令: transform into anime, preserve identity/expression/pose
- Tgt: 眼睛看向下 → 变看向镜头 (违反 identity/expression 里的**表情** sub-clause)
- DP8 本身 = 9 (整体风格化 OK)
- 但眼神方向问题走 DP1 (指令要求 preserve expression) 或 DP4 (未提及应保留)

**pico_344515d5666278bc** (comic book style group photo):
- 指令: transform group photo into comic book style
- 授权全图风格化
- 但用户 note "画幅不对" → 走 DP13/DP6
- DP8 = 8-9 (风格化本身合理)

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。

Step 1 (风格化范围):
指令要求风格化的 target 是什么?
- "transform the child" → 单个对象
- "transform the image / photo" → 全图
- "transform into [style]" 无明确 target → 默认全图

Step 2 (逐区判断):
根据 target, 划分 tgt 图为**允许风格化**和**不允许风格化**区域。

Step 3 (打分):
不允许风格化区域是否被 stylize (blur / 变卡通 / 变色):
- 无 = 10
- 有背景轻微 blur = 8
- 有背景明显 stylize = 4-5
- 全背景 blur / 全变风格化 = 2-3

允许风格化区域内的**结构保留**:
- 原图不规则纹路变规则纹路 = 扣 2
- 服装多层次变单层 = 扣 1-2
- Logo/pattern 完全消失 (归 DP9 处理, DP8 不重复)

DP8 分 = 上述扣分累积后 max(0, 10 - sum)

**注意**: 风格化本身的质量 (线条清晰度/色块合理) 不归 DP8, 归 DP1。
```
