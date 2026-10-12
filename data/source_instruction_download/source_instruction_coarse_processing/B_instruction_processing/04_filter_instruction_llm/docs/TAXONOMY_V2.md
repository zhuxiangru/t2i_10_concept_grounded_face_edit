# Taxonomy v2

**日期**: 2026-08-11  
**enum 的单一真源**: `src/taxonomy.py`（本文档是它的说明，改 enum 只改那一个文件）

---

## 设计原则

### 1. 正交性：三个独立维度

```
label = {
  "part": "编辑的部位",
  "aspect": "部位内具体编辑什么属性",
  "operation": "怎样编辑（add/remove/recolor/...）"
}
```

**为什么要正交**：旧体系把层级、属性、操作混在一起（`face_edit` 包含 `makeup`，`clothing_edit` 包含 `clothing_style`），导致标注时要同时判定"是不是脸部"和"改了哪个属性"，判断逻辑崩溃。

v2 改成：先问"编辑哪个部位"（`part`），再问"改那个部位的什么"（`aspect`），最后问"怎么改"（`operation`）。三个问题彼此独立，LLM 不会因为"改衣服颜色"就标成 `part=color`。

### 2. 多标签：一条指令可以同时编辑多个部位

```json
{
  "instruction": "Change the person's hair to blonde and add sunglasses",
  "edits": [
    {"part": "hair", "aspect": "head_hair", "operation": "recolor"},
    {"part": "accessory", "aspect": "glasses", "operation": "add"}
  ]
}
```

**为什么要多标签**：现实指令经常同时编辑多处（"换发型加眼镜"、"改衣服颜色并调整姿势"）。旧体系强制单标签，只能选其一或标成 `other`，丢信息。

### 3. 部位是统一主轴：所有编辑都从"编辑哪里"开始

无论改颜色、加物体、调姿势，都先定位部位。这让标注逻辑统一：

- ✓ "把头发染成金色" → `part=hair, aspect=head_hair, operation=recolor`
- ✓ "加一副眼镜" → `part=accessory, aspect=glasses, operation=add`
- ✓ "改变站姿" → `part=body, aspect=pose_stance, operation=adjust`

**反例（旧体系）**：`operation_type` 和 `category` 声称正交，但 `face_edit` 就是五个 `category` 的并集，根本不独立。

### 4. 被否掉的两版设计（防止重新提议）

上面三条原则是从两次失败里得出的，不是凭空定的。演化细节已归档到
`_archive/TAXONOMY_HISTORY.md`，但**否决理由必须留在这里**，否则会被重新提出来：

**旧 14 类（2026-08-03，flat list）** —— `face_expression` / `face_makeup` /
`face_feature` / `face_skin` 是 `face` 的子类却和 `face` 平级，非正交。产出它的代码
在 repo 里搜不到（agent 一次性跑的），无法复现。

**v1（2026-08-06，l1 + l2 两层）** —— 引入了层级，但 `l1` 混了**六种划分标准**：
身体部位（面部/发型/身体）、物品类型（服饰/配饰）、人数（多人）、编辑范围（背景）、
抽象属性（风格）、特殊情况（复合/非人物中心/其他）。后果是互斥性崩溃：
`"给人物换上红色外套"` 同时属于 `服饰`（物品类型）和 `body`（外套穿在身体上），
若是"波西米亚风外套"还同时属于 `风格`。

由此得出两条硬约束：

- **「多人」不是编辑类型**，它是 `person_count` 属性 —— 所以 v2 把它拆成独立字段，
  不放进 `part`。**不要再提议把它加成一个 part。**
- **「复合」是元标签**（描述"一条指令含多个编辑"），不是编辑类型 —— 所以 v2 用
  `edits` 数组表达，这就是上面第 2 条「多标签」原则的由来。

**遗留词表**：`03_filter_instruction_rule/src/filters.py` 的 `PICO_KEEP` 表仍在用旧
14 类枚举（`identity_persona` / `expression` / ...）填 `hc_pre_category` 字段。那张表
是活代码 —— 它决定 pico 记录能否判 KEEP，**不要删**；但它的 `hc_pre_*` 输出下游无人
读取（v2 标注由 LLM 独立产出）。表头注释指向的 `01_filter_user_text_experiments`
目录已不存在。

---

## Schema 定义

### 完整结构

```python
label = {
  "is_human_centric": bool,           # 是否人物相关编辑
  "edits": [                          # 多标签列表
    {
      "part": str,                    # 部位（枚举）
      "aspect": str,                  # 属性（枚举，依赖 part）
      "operation": str                # 操作（枚举）
    },
    ...
  ],
  "scope": str,                       # single / multiple（影响几个人）
  "person_count": int | null          # 画面人数（无法判断时 null）
}
```

### Part（8 个部位）

```python
PARTS = ["face", "hair", "body", "clothing", "accessory", "person", "other_human", "non_human"]
```

- `face` — 五官、皮肤、表情、妆容
- `hair` — 头发、胡须
- `body` — 身材、肢体、姿势
- `clothing` — 衣物
- `accessory` — 配饰（眼镜、帽子、首饰等）
- `person` — 整人编辑（跨部位：presence、identity、style、age、gender）
- `other_human` — 兜底（部位模糊的人物编辑）
- `non_human` — 非人物（混合指令中的背景/物体/动物等）

### Aspect（每个 part 的子类）

**face**:
```python
["makeup", "features", "skin", "expression", "other"]
```

**hair**:
```python
["head_hair", "facial_hair"]
```

**body**:
```python
["limbs", "shape", "pose_gesture", "other"]
```

**clothing**:
```python
["shirt", "dress", "pants", "skirt", "shoes", "jacket_coat", "tie", "outfit", "other"]
```

**accessory**:
```python
["hat", "glasses", "sunglasses", "necklace", "ring", "bracelet", 
 "earring", "scarf", "bag", "mask", "other"]
```

**person** (整人编辑，跨部位):
```python
["presence", "identity", "style", "age", "gender"]
```

**other_human**:
```python
[]  # 无 aspect 细分
```

**non_human** (混合指令中的非人物部分):
```python
["object", "scene", "animal", "text", "effect", "other"]
```

### Operation（9 种操作）

```python
OPERATIONS = ["add", "remove", "replace", "recolor", "reshape", 
              "restyle", "modify_attribute", "relocate", "other"]
```

- `add` / `remove` — 添加 / 删除物体或特征
- `replace` — 整体替换（如"把 T 恤换成衬衫"）
- `recolor` — 改颜色
- `reshape` — 改形状、大小
- `restyle` — 改风格（如"换成波西米亚风"）
- `modify_attribute` — 修改属性（如"调亮肤色"、"加深皱纹"）
- `relocate` — 位置调整（如"把手放到背后"）
- `other` — 兜底

### Scope & Person Count

- `scope` ∈ `["local", "global"]` — 编辑影响局部还是全局（如局部改五官 vs 全局改风格）
- `person_count` — 画面总人数（无输入图或无法判断时 `null`）

---

## 避坑经验

### 1. "身体部位词汇 ≠ 人物编辑"

Prompt 里有一条 **CRITICAL** 规则：

> Body-part words (face, hand, body, hair) do NOT automatically mean a person. Context matters.

**反例**：
```
"Slightly bend the mannequin's left knee..."     → 人偶，不是人
"Remove the glasses from the doll..."            → 玩偶
"Adjust the pose of the classic convertible..."  → 汽车姿态
```

pico 的旧 `edit_type`（如 `pose_gesture`）只描述"做了什么编辑"，不判断"对象是谁" —— 人偶摆姿势也被归进人物类。全量跑完后发现这种案例有 1,516 条（占 keep 那批的 5.9%）。

**v2 的做法**：LLM 先判断 `is_human_centric`，再标注 edits。这一步必须走 LLM，规则关键词匹配判不了。

### 2. 互斥性是强约束，不是"建议"

旧体系声称 `operation_type` 和 `category` 正交，但定义上 `face_edit` 就是五个 `category` 的并集。这导致标注时无法决策："改脸部妆容"是标 `operation_type=face_edit` 还是 `category=makeup`？

**v2 的强制性**：
- 同一个 `part` 不能出现两次（`[{part: "face", ...}, {part: "face", ...}]` 非法）
- `aspect` 必须属于对应 `part` 的子类（`{part: "face", aspect: "top"}` 非法）
- `operation` 的 `other` 兜底率 < 1%（超过说明分类不够用）

校验函数 `taxonomy.validate_label()` 硬拦这些，LLM 输出越界值会被重试。

### 3. 兜底类（`other_*`）的使用率是质量指标

全量 895,299 条标注：
- `other_human` 占比 **0.1%**（912 条）
- `operation=other` 占比 **0.1%**（865 条）
- `aspect=other_*` 占比 **< 0.5%**

**如果 `other` 超过 5%，说明分类体系遗漏了常见类别，需要扩充 enum。**

---

## 验证收获

### 两轮对拍（gemini-3.6-flash vs gpt-5.4）

**数据**：第一轮 1000 条，第二轮 500 条（聚焦 `other_human`）

| | gemini-3.6-flash | gpt-5.4 |
|---|---|---|
| 500 条耗时 | **39.9s** | ~250s（6 倍） |
| `other_human` 兜底率 | **0.2%** | 3.4% |
| `aspect=null` 率 | **0.2%** | 3.6% |
| schema 合规 | 100% | 100%（靠重试） |

**发现的问题与改法**：

1. **gpt-5.4 过度保守**：遇到"换成商务风西装"这类整体风格描述，gpt 标 `other_human`，gemini 标 `clothing/outerwear/restyle`。后者更合理 —— 虽然没说具体改什么，但明确说了"衣服"。

2. **`aspect=null` 是 bug**：prompt 要求所有 part（除 `other_human`）都必须有 aspect，但 gpt 有 3.6% 输出了 `null`。加强了校验重试逻辑。

3. **边界案例补充**：对拍暴露了"眉毛"（应该是 `hair/eyebrows`）、"袜子"（归 `clothing/other_clothing`）这类 enum 没明确覆盖的，补进 prompt examples。

### 全量质量（895,299 条）

- **0 错误**（`_error` 字段）
- **schema 100% 合规**（`validate_label()` 零拦截）
- **0 待重标**（`is_human_centric=true` 但 `edits` 为空或全落 `non_human` 的矛盾案例）
- **`other` 兜底率 < 1%**

**模型选择**：实际用的是 `gemini-3.5-flash-lite`（3.6 贵 6 倍），质量够用。只在少数条目（15 条）反复输出 `aspect='suit'`（不在 enum 里）时手动换 3.6 补漏。

---

## 使用说明

### 读取标注

```python
import json
for line in open('hc_labeled.jsonl', encoding='utf-8'):
    rec = json.loads(line)
    label = rec.get('label')  # 必须用 ["label"]，别写 .get("llm")
    if not label or not label.get('is_human_centric'):
        continue  # 跳过非人物编辑
    
    for edit in label.get('edits', []):
        part = edit['part']
        aspect = edit['aspect']
        operation = edit['operation']
        # ...
```

### 验证标注

```python
from src import taxonomy

errors = taxonomy.validate_label(label)
if errors:
    print('不合规:', errors)
```

### 统计分布

```bash
python3 stats_by_source_group.py \
  --labeled outputs/hc_labeled.jsonl \
  --unique outputs/hc_labeled.jsonl \
  --output outputs/stats_by_source.tsv
```

按 `part × aspect × operation × 数据源` 分组统计，找哪些类别样本少。

---

## 参考

- `src/taxonomy.py` — enum 单一真源 + 校验逻辑
- `src/prompt.py` — 标注 prompt（包含完整 examples）
- `tests/test_llm_filter.py` — 单测覆盖校验逻辑
