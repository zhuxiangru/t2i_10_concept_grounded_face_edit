# DP5: Body Skin Tone — 人体多部位肤色

**Trigger**: 源图含 identifiable human (只要能看到人的皮肤区域就触发)
**What to check**: 脸/颈/手臂/手 等身体各部位的肤色，是否保持源图水平？

---

## 为什么单列这个 DP

用户明确指出："**之后所有关于人像的修改，都要检查人的面部肤色、肢体肤色、颈部肤色、手部肤色等其他位置肤色的颜色变化**。因为人眼对人的颜色变化很敏感。"

Agent 常见错误：只看脸的肤色，忽略颈部/胳膊/手，导致脸没变但脖子变黑、胳膊变黄这类问题被放过。DP4 虽然覆盖但**颗粒度不够**——DP5 强制把人体肤色拆成 4-6 个 sub-region 独立检查。

---

## 判分规则

**DP5.1 — 强制 sub-region 独立检查**

对每个 visible 人物，subagent 必须**逐部位**报告：
- **face**: 面部肤色 (排除表情/朝向变化，只看色调)
- **neck**: 颈部肤色 (常被漏检)
- **arms**: 上臂/前臂肤色 (左臂 / 右臂 分别看)
- **hands**: 手部肤色
- **legs** (如可见): 大腿/小腿肤色
- **torso** (如可见, 通常被衣服遮): 露出皮肤的部分

对每部位输出：
- 变化程度: none / subtle / moderate / severe
- 变化方向: 变亮 / 变暗 / 变冷 / 变暖 / 饱和度变化

**DP5.2 — 打分**

**先合并同向同类变化**：同一人物上多个部位如果**变化方向一致** (如脸/颈/双臂都变暗 & 都偏黄) → 合并算 **1 处扣分事件**（不是 N 处）。

  原因: 编辑模型本质重绘，未保留住时常出现整体色调漂移。用户视觉判断这是**一个**"没保留住"扣分点，不是多个独立问题。

  例外: 如果方向**不一致** (如脸变冷但胳膊变暖) → 每个方向算独立扣分。

**再统计合并后的扣分事件**：
- 0 事件 → 10
- 1 subtle 事件 → 7-8
- 1 moderate 事件 → 5-6 (borderline)
- 1 severe 事件 → 4-5
- 2+ severe 事件 (方向不同或多人物) → 1-3

单个部位内**多种变化方向叠加** (如又变暗又变饱和) 视为 severe。

**DP5.3 — 授权例外**

除非指令**显式**含以下之一，否则肤色变化一律扣：
- "change skin color to X"
- "make the person darker/lighter"
- "transform into [race/ethnicity]"
- "change scene to nighttime" (授权全局变暗，但依然要看变化幅度是否合理)

**注意**：即使 DP4.3 授权了 "change scene"，DP5 仍要独立检查——因为场景光照变化对肤色的影响应该**均匀**，如果只有脖子变黑而脸没变，说明不是光照，是漂移。

---

## Anchor examples

**gie_a094072f9e66e5cd** (wizard hat):
- 部位报告:
  - face: subtle (不明显)
  - neck: severe (明显变黑很多)
  - left arm: severe (明显变黑)
  - right arm: severe (明显变黑)
  - hands: (被袖子遮)
- 3 处 severe 变化，方向**一致** (都变暗黑) → 合并 1 severe 事件
- 应用 DP5.2 合并规则: 1 severe 事件 → **DP5 = 4-5 [3, 5]**
- 用户 rationale: "扣分点" 但整体"改的地方都改对了" → 判 fail (borderline) 或 pass 都合理

**pico_469e4ae159151cd7** (facial expression):
- 部位报告:
  - face (最右人物): moderate (变黄)
  - face (老人红皮肤): moderate (变暗)
  - face (远处讲台的人): moderate (整体变暗)
  - 其他部位: 大部分被衣服遮
- 3 处 moderate → DP5 = 3-4

**gie_ffee72e587e924e7** (attire change, forest scene):
- 部位报告:
  - face: subtle (变冷)
  - neck: subtle (变冷)
  - arms: (被衣服遮)
- 都 subtle，一致方向 → DP5 = 6-7
- 但用户提到"周围银饰反光的角度也许可以容许" — 由于指令**没有**显式含 scene/lighting，DP5.3 不授权，所以仍是 6-7 而非 8+

**pico_a9fbecf1338bf290** (anime stylize):
- 部位报告: (风格化后)
  - face: severe (变卡通肤色)
  - neck: severe (变卡通)
- 但**风格化是指令要求** → DP5 不适用于风格化的显式改变部分
- **触发规则**: 如果 op 是 stylize_* 且指令含 "transform into cartoon/anime/lego/etc", DP5 只检查**风格化之外的肤色偏差** (如整体色温、局部亮暗不均)
- 此例 DP5 = 8 (风格化本身合理)

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。

Step 1 (授权检查):
指令是否**显式**含 skin color / person darker/lighter / race change / scene to nighttime？
如是，标记授权部分；如否，进入 Step 2。

Step 2 (op 类型):
op 是 stylize_* 且指令要求风格化？
如是，Step 3 只查风格化之外的肤色偏差 (如冷暖不均);
如否，Step 3 常规查所有部位。

Step 3 (逐部位对比 src vs tgt, 输出 evidence_items):
对每个 visible 人物、每个部位 (face / neck / left-arm / right-arm / hands / legs):
  {
    "location": "人物 X 的 face | neck | left-arm | right-arm | hands | legs",
    "src": "源图那个部位的肤色特征 (如 '偏暖黄褐色, 面颊略红')",
    "tgt": "目标图同部位肤色特征",
    "change_magnitude": "none | subtle | moderate | severe",
    "change_direction": "brighter | darker | cooler | warmer | saturation-shift",
    "certainty": "certain | plausible | speculative"
  }

certainty 判定 (**治幻觉**):
  - certain: 两图并列看即可辨的肤色差异
  - plausible: 仔细对比才能看出
  - speculative: 不确定, 可能是分辨率/后处理造成

**禁止**空泛的 "肤色变了" — 必须给部位 + 对比描述.

Step 4 (合并同向同类事件):
同一人物多部位变化方向一致 (脸+颈+双臂都变暗) → 合并 1 处扣分事件
方向不一致 → 每方向独立

Step 5 (加权打分):
基础扣分表 (合并后事件):
  0 事件 → 10
  1 subtle certain 事件 → 扣 2  (subtle plausible → 扣 1, speculative → 0)
  1 moderate certain 事件 → 扣 4-5 (plausible → 2-3, speculative → 0)
  1 severe certain 事件 → 扣 5-6 (plausible → 3, speculative → 0)
  2+ severe certain 事件 → 扣 7+ (plausible → 3-4)

DP5 分 = max(0, 10 - sum(加权扣分))

**禁止**因"可能是环境反射"放过 (通过 speculative 降级即可)。
```
