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

**DP3.1 — 单 instance 隔离**
如果指令 anchor 指向单个 instance (single/one/the far X):
- 其他相同类别 instance (如"其他人"、"其他手套"、"其他杯子") 必须保持原样
- 检查：源图里所有同类 instance 在 tgt 图里的对应位置，除指令指定的那个外，其他都不动
- 有 1 个额外 instance 被改 → 扣 2 分
- 有 2+ 个额外 instance 被改 → DP3 ≤ 3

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
