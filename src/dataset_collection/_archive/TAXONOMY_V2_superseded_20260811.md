# Taxonomy v2

**日期**: 2026-08-11
**enum 的单一真源**: `src/taxonomy.py`（本文档是它的说明，改 enum 只改那一个文件）

---

## 为什么重做

项目里并存两套 taxonomy，结构上都不成立。

### 旧 14 类（`01_filter_user_text_experiments/src/s03_llm_filter/hc_filter_prompt.py`）

prompt 里写着 `operation_type` "Orthogonal to `category`"，但实际定义是：

```
operation_type = face_edit  ->  "makeup, facial-feature shape, skin/beauty,
                                 facial-hair, expression"
category       ∈ {makeup, facial_feature, skin_beauty, facial_hair, expression}
```

`face_edit` 就是这五个 category 的并集。往下逐条对：`hair_edit` ⊇ hair、
`accessory_edit` ⊇ accessories、`clothing_edit` ⊇ clothing、`body_edit` ⊇ body_shape、
`pose_action` ⊇ pose_gesture、`age_gender` ⊇ age_change、`multi_person_edit` ⊇ multi_person。

**它是 category 的父层，不是正交轴。** 唯一多出的信息是把 `identity_persona` 拆成
identity_swap / stylize_preserve_id / stylize_symbolic。让模型输出两遍同一个轴，
既浪费 token，又制造一整类无法判定对错的标签（`category=hair` + `operation_type=face_edit`
既不能说它对也不能说它错）。

### TAXONOMY_v1（`docs/TAXONOMY_v1.md`）

主结构是对的 —— 部位层次 × 真正交的 `operation` 轴。但一级类目混了六种划分标准：

| l1 | 划分标准 |
|---|---|
| 面部 / 毛发 / 身体 | 人体**部位** |
| 服装 / 配饰 | **穿戴物** |
| 姿态表情 | **状态** |
| 年龄性别 | **跨部位属性** |
| 整人 | **编辑范围** |
| 多人 | **人数** |
| _DROP_ 非人物 | **数据取舍**，根本不是编辑类型 |

一个分类层级要成立必须满足「同一划分标准 → 互斥 → 穷尽」。标准不统一，互斥性就必然崩：

- **多人 × 任何部位类**：「人数」和「改哪里」是两个独立问题，一条指令当然可以同时有答案
- **年龄性别 × 面部/毛发**：变老 = 皮肤起皱 + 头发变白 + 脸型变化。年龄是这些部位变化的
  **因**，不是与它们并列的另一个部位
- **整人/风格化 × 面部/毛发/服装**：动漫化同时改脸、发、衣
- **_DROP_ × 所有**：它逼模型在「这是什么编辑」和「这条要不要」之间做单选

v1 只对「五官形态 vs 表情」写了判据（永久形态 vs 瞬时状态）—— 全文唯一显式处理重叠的
地方，说明作者意识到了问题，但只补了这一个洞。

l2 另有三个问题：

1. **层级深度不齐**：服装/配饰没有 l2（直接列到具体单品），多人/其他连 l2 都没有
2. **同一父节点下 l2 划分标准不统一**：身体 → {四肢(部位), 体型(属性)}；
   整人 → {增删人(数量), 换身份(身份), 风格化(风格)}
3. **跨级标准打架**：l1 按部位分，但 `姿态表情` 的 l2 = {表情(脸), 姿势(身)} 又按部位分

第 3 条解释了既有回标里为什么 `pose_gesture` / `facial_hair` / `skin` / `stylize`
会被当成 l1 输出 —— 两级用同一个标准，层级对模型不自明。

---

## v2 的结构

**主轴只保留「编辑作用在什么对象上」，其余全部拆成独立的正交字段。**

### 条目级（每条指令一个）

```jsonc
{
  "is_human_centric": true | false,          // 替代 _DROP_：「要不要这条」不是「这是什么编辑」
  "person_count": "single" | "multi" | "unknown",   // 替代「多人」l1
  "edits": [ ... ],                          // 多标签，见下
  "reject_reason": string | null             // is_human_centric=false 时必填
}
```

### 编辑级（一条指令含几个编辑就出几个）

```jsonc
{
  "part":      "face" | "hair" | "body" | "clothing" | "accessory" | "person" | "other_human",
  "aspect":    <part 对应的二级，见下表；判不出来时 null>,
  "operation": "add" | "remove" | "replace" | "recolor" | "reshape"
             | "restyle" | "modify_attribute" | "relocate" | "other",
  "scope":     "local" | "global"            // 替代「整人」承担的范围含义
}
```

**多标签**是有意的：一条指令经常含多个编辑（`"Change her attire ... and adjust her
hairstyle ..."` 既是服装又是毛发）。单标签下"哪个更主要"没有客观依据，必然标不一致
且丢掉一半信息。既有回标给这条只打了 `l1=clothing`。

### part × aspect

| part | aspect | 该层的划分标准 |
|---|---|---|
| **face** | `makeup` 妆容 / `features` 五官形态 / `skin` 肤质 / `expression` 表情 / `other` | 面部的哪个方面 |
| **hair** | `head_hair` 头发 / `facial_hair` 胡须 | 长在哪 |
| **body** | `limbs` 四肢 / `shape` 体型 / `pose_gesture` 姿势手势 / `other` | 身体的哪个方面 |
| **clothing** | `shirt` / `dress` / `pants` / `skirt` / `shoes` / `jacket_coat` / `tie` / `outfit` / `other` | 哪件单品 |
| **accessory** | `hat` / `glasses` / `sunglasses` / `necklace` / `ring` / `bracelet` / `earring` / `scarf` / `bag` / `mask` / `other` | 哪件单品 |
| **person** | `presence` 增删/移动整个人 / `identity` 换身份 / `style` 风格化 / `age` 年龄 / `gender` 性别 | 对整个人做什么 |
| **other_human** | 必须为 null | 兜底 |

---

## 与 v1 的具体差异

| v1 | v2 | 理由 |
|---|---|---|
| l1 `姿态表情` | 拆到 `face/expression` 和 `body/pose_gesture` | 它的 l2 本来就按部位分，与 l1 标准重复。降级后主轴彻底统一成「部位」 |
| l1 `多人` | 条目级字段 `person_count` | 人数与改哪里正交，一条指令可以同时有两个答案 |
| l1 `年龄性别` | `person/age`、`person/gender` | 跨部位属性，作用对象是整个人 |
| l1 `整人` | `part=person` + 编辑级 `scope` | 「整人」既指对象也指范围，拆成两件事 |
| l1 `_DROP_ 非人物` | 条目级 `is_human_centric` | 不是编辑类型，是数据取舍 |
| l2 `增删人` | `person/presence` | 见下方「验证轮改的东西」 |
| 服装/配饰的单品列表标为三级 | 直接就是它们的 l2 | v1 里这两类没有二级，凭空多一层空档 |
| l3 | 本轮不做 | v1 的 l3 在既有回标里 100% 为空。真正需要 l3 的 makeup 12 类 / skin 7 类，v1 自己标注为「现数据无，靠自造」—— 那是 08 的事 |
| `operation` 轴 | 原样保留 | v1 里唯一正交且定义清楚的部分 |

---

## 既有回标为什么不能复用

`02_construct_taxonomy/outputs/05_taxonomy_from_01/taxonomy_labeled.jsonl`
有 620,097 条已打标记录（gpt-image 342,575 / imgedit 238,939 / pico 38,583），
按指令文本 join 能覆盖 hc_pending 唯一指令的 51.5%。但：

- **l1 出现 23 个值**（定义只有 11 个）：多出来的是串层值（`pose_gesture` / `facial_hair` /
  `skin` / `stylize` / `add_remove_person` / `gender_change` / `single_person`）和临时
  drop 变体（`_drop_` / `drop` / `non_human` / `_non_human_` / `object` / `animal`）
- **operation 出现 35 个值**（定义只有 9 个）：模型自由发挥写了 `lower` / `raise` /
  `rotate` / `tilt` / `swap` / `zoom` / `lean` / `reach` / `hold` 等 26 个额外值
- **l3 几乎全空**：除 whole_person(82.4% 空) 和 face(22.9% 空)，其余 l1 全部 100% 空
- 其 README 自己写着「产出代码不可考」「以后会用规范化的代码在 02 重建」

前两条说明**当时没有把输出约束到 enum**。v2 因此把校验做成硬约束：
`src/taxonomy.py` 是唯一定义处，`src/validators.py` 挂在 `call_llm_refine` 的
`post_verification_func` 上，越界值直接打回重试；`tests/test_llm_filter.py` 里有专门
针对这 35 个 operation 和串层 l1 的回归断言。

---

## 验证轮改的东西

上全量前跑了两轮验证，改出两处 —— 这也是为什么必须先验证再上 878K。

### 改动一：`person/presence`（40 条冒烟就发现）

**36% 的编辑落在 `other_human`，无一例外全是「增删/移动整个人」**
（"remove the crowd of people"、"Remove the woman and the pottery wheel"、
"Swap the positions ... placing the young girl"）。

原因是我砍掉 v1 的 `增删人 add_remove_person` 时，理由是「那是 person_count +
operation=add/remove 的事」—— 但没给「人作为对象被增删」在 `part` 轴上留落点。
`person` 的 aspect 只有 identity/style/age/gender。

**修法**：给 `person` 加 `presence`。「对整个人做什么」这个标准下，
存在与否与身份/风格/年龄/性别是并列的。修完 `other_human` 归零。

### 改动二：新增人物的定语不算独立编辑（1,000 条对拍发现）

两个模型（gemini-3.6-flash / gpt-5.4）标同一批指令，分歧集中在**拆分粒度**而非
类目边界：

```
"Add a mountain biker ... wearing a red jersey"
  gemini  : [person]                                    <- 加一个人 = 1 个编辑
  gpt-5.4 : [accessory, clothing, other_human, person]  <- 把这个人的穿着也拆成独立编辑
```

Rule 2 原本只写了「不要推断副作用」（用变老举例），没覆盖「新加入一个人、并描述
他长什么样」这种情况。**修法**：在 prompt 里写死判据 ——

> 指令改的是**画面里已有的人**（用具体 part），还是**带进来一个新人**
> （一律 person/presence，无论怎么描述他）。

### 两轮对拍数据

同一批唯一指令，两个模型各标一遍，看一致率（不看分布是否均衡）：

| 指标 | 第一轮（1,000 条） | 第二轮（500 条，改动二之后） |
|---|---|---|
| is_human_centric 一致 | 91.5% | **93.6%** |
| person_count 一致 | 88.4% | 88.8% |
| part 集合完全一致 | 76.6% | **82.6%** |
| part 集合 Jaccard 均值 | 68.8% | **76.0%** |
| 编辑条数一致 | 75.9% | **80.8%** |
| gpt-5.4 的 `other_human` 占比 | 7.3% | **3.4%** |
| gpt-5.4 的 `aspect=null` 占比 | 7.6% | **3.6%** |

最常打架的 part 对：`body↔other_human` 14→3、`other_human↔person` 10→2、
`body↔person` 13→8。

两轮都是 schema 100% 合规（1000/1000 与 500/500，零降级、零错误）—— 校验层
把 gpt-5.4 产出的 `part='object'`、`aspect='coat'`、`aspect='other'`(用于 person)
这类越界值全部拦下并重试成功。

### 模型选择

| | gemini-3.6-flash | gpt-5.4 |
|---|---|---|
| 500 条耗时 | **39.9s** | ~250s（6 倍） |
| `other_human` 兜底率 | **0.2%** | 3.4% |
| `aspect=null` 率 | **0.2%** | 3.6% |
| schema 合规 | 100% | 100%（靠重试） |

上表是当时对拍的原始数据（gemini-3.6-flash 优于 gpt-5.4）。

**但全量实际用的是 `gemini-3.5-flash-lite`** —— 3.6 贵得多，而 lite 在 87.5 万条上
跑出来质量够用（0 错误、schema 100% 合规）。所有脚本的 `--engine` 默认值都是
`gemini-3.5-flash-lite`，别改。3.6 只在少数条目反复过不去时手动指定着补漏
（实测有 15 条 lite 死活输出 `aspect='suit'`，换 3.6 一次就过）。
