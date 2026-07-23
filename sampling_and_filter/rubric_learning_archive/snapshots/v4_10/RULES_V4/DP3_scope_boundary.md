# DP3: Scope Boundary — 修改范围边界

**Trigger**: 指令含 scope 词 (only/single/one/just/exactly) 或 anchor 明确指向一个 instance (见 DP2)
**What to check**: 只有指令要求的 instance 被 modify，其他 instance 保持原样。

---

## 与 DP2 的分工

- DP2: "modify 的是不是指令说的 instance？"
- DP3: "modify **只作用于**指令说的 instance，还是溢出到其他 instance / 相似对象了？"

例:
- 指令 "change the right glove color" → DP2 检查 modify 位置在右手；DP3 检查左手手套**没有**被改
- 指令 "add a hat to the far right man" → DP2 检查戴帽子的是最右边的人；DP3 检查其他人**没有**被加帽子

---

## 判分规则

**DP3.1 — 单 instance 隔离** (显式 quantifier)
如果指令 anchor 指向单个 instance (single/one/the far X):
- 其他相同类别 instance (如"其他人"、"其他手套"、"其他杯子") 必须保持原样
- 检查：源图里所有同类 instance 在 tgt 图里的对应位置，除指令指定的那个外，其他都不动
- 有 1 个额外 instance 被改 → 扣 2 分
- 有 2+ 个额外 instance 被改 → DP3 ≤ 3

**DP3.1b — 隐式单指 (v4.9 新)**
如果指令使用**定冠词/描述性 anchor** 指向单个 instance, 即使无显式 "single/one"
量词, 也**必须**触发 DP3.1 单 instance 隔离检查:

**隐式单指关键词** (subagent 遇到就 must trigger DP3.1 检查):
- "the person / the woman / the man / the child / the boy / the girl"
- "the singer / the guitarist / the dancer / the driver" 等**行为定语**
- "the person who is X-ing" / "X-ing 的人 / 唱歌的人 / 骑车的人"
- "this / that + noun" (this man, that dog)
- "his / her / their X" (his hat, her dress) — 隐式指某个人
- "the [color] [noun]" (the red shirt guy) — 描述性 anchor
- 中文: "**这个人**" / "**那个人**" / "**X 的人**" / "**穿 Y 的人**"

**关键: 只要 src 图里有 > 1 个同类 instance (如 > 1 个人), DP3.1b 立刻触发**.
Subagent **必须**列出所有同类 instance, 逐一检查其他 instance 在 tgt 保持原样.

**打分等同 DP3.1**:
- 1 个额外 instance 被改 → 扣 2 分
- 2+ 个额外 instance 被改 → DP3 ≤ 3
- 若 tgt 大幅改动所有 instance (只指令了 1 个, 却改了全部) → DP3 = 1-2

**为什么单列**: v4.8.2 train96 实证发现 3 条 stylize_preserve_id 全 miss 都是
"指令说改这个人, 改了所有人" 类. subagent 因为指令没写 "only" 就没触发 DP3.1,
DP3.1b 明确"定冠词 + 描述性 anchor" 也必须触发.

**DP3.2 — 属性精确性**
指令说 "change X 的 color"，其他属性 (form/size/texture/position) 也必须保持:
- 只改颜色，形状/大小/纹理不变 → 10
- 顺手改了 form/texture/size → 4-6
- 完全换了 object 而不是改属性 → 1-3

**DP3.3 — instance 的所有部件**
指令说 "change coat" 或 "change jacket":
- 只改 outer coat/jacket，**不改内搭 (inner layer)**
- 不改袖长/形制
- 内搭被顺手改 → 扣 3-4 分
- 袖长/形制变化 → 扣 3-4 分

---

## Anchor examples

**pico_abbc10e8bfe25320 v4.9 (DP3.1b 隐式单指触发, stylize_preserve_id)**:
- 指令: "change the person's smile" (含定冠词 "the person" + 描述"smile")
- src 图里 > 1 个人
- v4.8.2 判 pass min=7 — subagent 没触发 DP3.1 (指令无 "only" quantifier)
- v4.9 DP3.1b: "the person" 是隐式单指, 必须触发
- 用户 rationale: "指令只要求改这个人的微笑. 其他没说要改."
- v4.9 应判: DP3 ≤ 3, 其他人也被改 (stylize 类风格化 spillover)
- 期望 verdict: fail moderate (min ≤ 4)

**pico_a61903fde04a411d v4.9 (DP3.1b, 行为定语 anchor)**:
- 指令: "restyle the singer to Y" ("the singer" 是行为定语)
- src 里 > 1 个人, 但只有 1 个在唱歌
- v4.8.2 判 pass min=8 — 全场景 stylize spillover, subagent 没抓
- v4.9 DP3.1b: "the singer" 明确指向单个 instance
- 用户 rationale: "指令要求只改唱歌的人, 其他人没要求改. 但是生成图把所有人都改了."
- v4.9 应判: DP3 ≤ 2, 大幅溢出

**gie_ade53d12455fe95e** (cyclist jacket):
- 指令: "change cyclist's jacket color to dark green"
- Tgt: 夹克颜色改了 (对) + 内搭纹理明显变化 + 袖长变化 + 裤子颜色也变了
- DP3 = 3 (违反 DP3.2 属性精确性 + DP3.3 部件溢出)

**gie_747c459bcb8a8106** (football gloves):
- 指令: "gloves of the player on the right"
- Tgt: 右边运动员手套改了 (对) + **左边运动员手套也被改了** + **右手手套形状从拳击套变分指**
- DP3 = 2 (DP3.1 溢出到左边 + DP3.2 form 溢出)

**gie_a2917bfcbe01de3d** (hedgehog swap):
- 指令: "swap the golden mane with a European hedgehog covering her left shoulder"
- 目标 instance: 头发换成刺猬 (1 只)
- Tgt: 刺猬头在中间 → 两侧都有身体 → 视觉上像 2 只
- DP3 = 4 (DP3.1 意外多出 1 只 instance) — 但主问题是 DP7 世界知识

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。
Modify 目标 = <modify_clauses>。

Step 1: 在 src 图里列出所有与 modify target 同类的 instance:
  比如 "change jacket color" → 所有 jacket
  比如 "add hat to far right man" → 所有 hat 和所有 person

Step 2: 在 tgt 图里对每个 instance 对比:
  - 指令 target: 应该改
  - 其他 instance: 应该保持
  哪些 instance 变化了？

Step 3: 属性精确性
  指令说改什么属性 (color/size/etc)？
  其他属性变了吗 (form/texture/inner layer/sleeve length)？

Step 4: DP3 = min:
  - 无溢出 = 10
  - 1 额外 instance 或 1 额外属性 = 6
  - 2+ 额外 = 3
```
