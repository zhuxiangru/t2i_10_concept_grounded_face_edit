# DP4: Preserve Strict — 未提及属性一律扣

**Trigger**: 永远触发
**What to check**: 指令没提到的东西都保持原样了吗？

---

## 排除项 (不走 DP4)

以下情况**不由 DP4 处理**：
- 出现在 modify_clauses 里的属性/对象变化: 由 DP1 处理 (执行是否成功)
- Modify target 溢出到相邻 instance/属性: 由 DP3 处理 (scope 边界)
- Modify target **完全消失/丢失** (被 tgt 图无内容替换): 由 DP1 处理 (clause 未做到)
- 特殊 DP 覆盖的维度: DP5 肤色, DP6 空间比例, DP10 透视几何, DP13 aspect

DP4 只查**指令未提及的区域**的**任何**变化。

---

## 核心原则

**未提及属性变化 → 一律扣分**，agent **不做冷暖光容许、环境反射合理推断**。

这条是 v4 相对 v3 最激进的收紧。v3 Rule 4 caveat "场景变化授权连带变化" 被 agent 过度使用，凡是有点 uncertainty 都塞进去放过。V4 把举证责任翻转：**默认扣分**，除非 DP4.3 授权规则显式成立。

---

## 判分规则

**DP4.1 — 默认严格 diff**

subagent 对 src 和 tgt 做**逐区扫描**：
- 从上到下 / 从左到右 / 从远到近 / 从前景到背景 (任选一个顺序，保持一致)
- 列出所有**未在 modify_clauses 中提及**的对象和属性
- 每处变化都是**扣分项**

变化类型分级 (每项扣分幅度):
- 显著色差 (肉眼即见, 如背景从莫兰迪粉变鲜艳粉): 扣 3-4 分
- 中等色差 (需仔细看, 如海报左右色块不均): 扣 1-2 分
- 微弱色差 (需并列看, 如砖墙微微): 扣 0-1 分
- 纹理/图案变化: 扣 2-3 分
- 形状/尺寸变化 (不涉及人物比例, 见 DP6): 扣 2-3 分
- 内容缺失/多出: 扣 3-5 分

DP4 分 = 10 - sum(扣分项), floor 0.

**DP4.2 — 举证责任翻转**

subagent **不允许**用以下理由放过变化：
- "可能是环境反射"
- "可能是光线变化"
- "可能是模型分辨率提升的自然结果"
- "可能是风格化的连带"
- "看起来 borderline"

任何 "可能是" / "也许" / "或许" 都不成立。要放过必须走 **DP4.3 显式授权**。

**DP4.3 — 显式授权规则**

**允许**连带变化的情况：指令**显式**含以下词之一：

**Tier-1 授权 (全域场景)** — 授权整体变化：
- "change the scene to X"
- "transform the environment to X"
- "set the background to X" 且 X 是环境描述 (不是单个物体)

**Tier-2 授权 (照明/氛围)** — 授权与光照物理一致的连带变化：
- "change the lighting to X" / "adjust lighting" / "add lighting"
- "add safety equipment" / "improve visibility" (工业/工作场景)
- 授权范围: **揭示之前黑暗/遮蔽区域的物件**（光亮了原本黑暗的角落，之前看不清的工具/装饰能显现出来 = 合理连带）；调整整体明暗色温；投影方向变化

**Tier-3 授权 (风格化的严格边界)** — 授权仅限指令指向的对象/主体：
- "transform X into [style]" / "convert X to [style]" → 只授权 X 本身 stylize
- 不授权：X 之外的对象/背景一起 stylize（走 DP8 stylize_boundary）

**判断优先级**: Tier-1 > Tier-2 > Tier-3。多重词共存时取最宽授权。

且连带变化**必须与授权源逻辑一致**。例:
- 指令: "change scene to nighttime" → 全局变暗、色温冷 = Tier-1 授权 ✓
- 指令: "add lighting to blacksmith shop" → 之前看不清的 tool rack 现在能看见 = Tier-2 授权 ✓；但**新增建筑元素（如金属外壳、数字面板）不授权**（不是"光照揭示"能解释的）
- 指令: "convert to anime style" → 只授权指令 target (人物) stylize; 背景/其他人一起 stylize = Tier-3 越界 ✗
- 指令: "change jacket color to green" → 全局肤色变冷 = **不授权** (指令没说 scene/lighting)

**授权 vs 越界的判定原则**:
Tier-2 授权 (光照/揭示) 遵循**物理连带原则**：光更亮了，之前看不见的物件可以显现；但**不能凭空多出/替换物件**（如原本看不清的木质工具台变成数字控制面板 = 越界，是替换不是揭示）。

**DP4.4 — 修旧如旧原则**

原图有的**分辨率/清晰度特征**必须保留：
- 原图模糊的区域 (如远处海报文字) → tgt 图不能突然变清晰
- 原图有的**低分辨率纹理**保持
- 唯一例外: 全图分辨率提升 (模型能力) 允许，但**风格 / 清晰度层级关系**保持

例: 原图前景清晰、背景模糊；tgt 图应保持这个关系。若 tgt 图背景突然清晰 → 扣 2-3 分。

---

## Anchor examples

**gie_a094072f9e66e5cd** (wizard hat → baseball cap):
- 未提及变化:
  - 蓝色海报左右色块色差变明显 (原图不明显): 扣 2
  - 人物脖子变黑: 扣 3
  - 人物胳膊变黑 (双臂): 扣 3
- DP4 = 10 - 8 = 2

**gie_e9332f9bcba38994** (old woman → young girl):
- 未提及变化:
  - 樱花颜色从莫兰迪粉变鲜艳粉: 扣 4 (显著)
  - 树干颜色变鲜艳: 扣 1
  - 长椅透视扭曲 (右侧线条): 扣 3 (DP10 也会算，但 DP4 也算)
- DP4 = 10 - 8 = 2

**gie_ade53d12455fe95e** (jacket color):
- 未提及变化:
  - 内搭纹理明显变化: 扣 3
  - 袖长变化: 扣 3
  - 裤子颜色变化: 扣 2
  - 车把颜色变暗: 扣 1
- DP4 = 10 - 9 = 1

**gie_6f4f7758abc6e13e** (blacksmith gender + modern clothing + lighting):
- Tier-2 授权 ("add safety equipment" + "add lighting/ventilation") → 揭示之前黑暗区域可以接受
- 授权范围内 (可接受): tool rack 变清晰 (光亮了)、hearth masonry 略变 (光影)、work surface/floor 略亮
- **授权范围外 (越界)**: 
  - 石头/砖砌 → 现代金属外壳 (替换建筑元素, 非光照揭示): 扣 3
  - 木纹工作台 → 数字控制面板 (替换): 扣 3
- 授权范围内的变化**不扣**
- DP4 = 10 - 6 = 4 (moderate, 不是 severe)

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。
Modify clauses = <modify_clauses>。

Step 1 (授权检查): 指令**显式**含以下任一词？
  Tier-1 全域: "change scene to..." / "transform environment to..." / "set background to..." (X 是环境)
  Tier-2 光照: "change lighting to..." / "adjust/add lighting" / "add safety equipment" / "improve visibility"
  Tier-3 风格 (只授权 target): "transform X into..." / "convert X to [style]"
如有 Tier-1/2/3, 列出授权范围;
如否, 进入 Step 2 严格 diff。

Step 2 (逐区扫描):
按 [从上到下 / 从左到右 / 从远到近] 顺序，列出所有 src 图中的对象。
每个对象在 tgt 图对比：
  - 未变: skip
  - 变了但在 modify_clauses 里: skip (由 DP1/DP3 判)
  - 变了且不在 modify_clauses 里: 记录 evidence_item (见 Step 3)

Step 3 (evidence_item 生成 — 关键):
每处变化必须输出:
  {
    "location": "具体位置描述 (如 '上半部右侧 1/4' / '主体人物脸部' / '背景左下角')",
    "src": "源图那个位置的视觉特征 (1 句话具体描述)",
    "tgt": "目标图同一位置的视觉特征 (1 句话具体描述)",
    "certainty": "certain | plausible | speculative",
    "deduction": 未加权扣分,
    "weighted_deduction": 加权后扣分
  }

certainty 判定 (**关键，治幻觉**):
  - certain: 两图并列看即可辨的差异, 任何观察者都会同意
      → weighted_deduction = deduction (全额)
  - plausible: 仔细对比才能看出, 可能是主观感受
      → weighted_deduction = ceil(deduction / 2)
  - speculative: 推测/不确定, 可能是模型分辨率/风格微调造成的假象
      → weighted_deduction = 0 (仅保留 evidence)

**禁止**只写"面部平滑"、"logo 变糊"这种空泛描述 —— 必须给具体
位置 + src/tgt 对比. 否则一律降为 speculative.

Step 4 (原始扣分表, 用于每项 deduction 的基础值):
  显著色差: 3-4
  中等色差: 1-2
  微弱色差: 0-1
  纹理/图案变化: 2-3
  形状/尺寸变化 (非人物比例): 2-3
  内容缺失/多出: 3-5
  修旧如旧违反 (背景突然变清晰): 2-3

Step 5 (打分):
raw_deductions_sum = sum(item.deduction for item in evidence_items)
weighted_deductions_sum = sum(item.weighted_deduction for item in evidence_items)
DP4 分 = max(0, 10 - weighted_deductions_sum)
raw_score = max(0, 10 - raw_deductions_sum) — 保留给人工审阅参考

**禁止**用 "可能是环境反射/光线/模型自然" 等推理放过 (通过 speculative 标记降级即可)。
未通过 Step 1 授权检查 = 一律按 Step 2-5 走。
```
