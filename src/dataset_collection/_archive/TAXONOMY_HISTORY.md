# Taxonomy 演化史

本文档记录项目 taxonomy 的完整演化路径，避免 3 个月后无人知道当前体系的来源。

---

## 时间线

### 2026-07-31：`taxonomy_extract.jsonl`（最早的祖先，已归档）

**归档位置**：`src/dataset_collection/_archive/data_review_simple/taxonomy_extract.jsonl`
（5,081 条，按 `op_bucket` 分层抽样的人工审阅样本，非全量标注产物）

**结构**：`{op_bucket, ds, ins, extract{region, target, attribute, is_makeup, makeup_kind, operation}}`

两点值得记住：

1. **它是代码里 legacy 映射的词表来源。** `src/taxonomy.py` 的
   `LEGACY_OPERATION_TO_ASPECT`（`identity_swap` / `stylize_preserve_id` /
   `stylize_symbolic`）三个键全部来自这个文件的 `op_bucket` 取值。改那个映射表前
   先看这里的原始语义。

2. **它 07-31 就已经是「单一主轴 + 正交字段」了** —— `region` 管对象、`operation`
   管操作，正是 v2 在 08-11 才重新确立的设计原则。中间的 v1（08-06）反而退回了
   混合六种划分标准的 l1 并被废弃。**这个方向一开始就是对的，绕了一圈才回来。**

不可直接复用：`region` 的取值（`pose_expression` / `whole_person` /
`background_other` / `eyes`）在 v2 的 `PARTS` 里都不存在，需逐条重映射。

---

### 2026-08-03 ~ 08-05：旧 14 类 taxonomy（agent 临时产出）

**来源**：`01_filter_user_text_experiments` 阶段，用 agent 对指令打标，产出了 169MB 的 `taxonomy_labeled.jsonl`。

**结构**（14 类 flat list）：
```
face_expression, face_makeup, face_feature, face_skin, 
hair_color, hair_style, hair_length, 
body_pose, body_gesture, 
clothing_style, clothing_color, 
accessory, 
background, 
other
```

**问题**：
1. **非正交**：`face_expression` / `face_makeup` / `face_feature` / `face_skin` 是 `face` 的子类，却和 `face` 平级
2. **代码不可考**：产出这些标注的代码在 repo 里搜不到，很可能是 agent 一次性跑的，无法复现
3. **无法扩展**：flat 结构加新类就得改 prompt，且类目越多越容易漏标

**归档位置**：`src/dataset_collection/02_construct_taxonomy/outputs/05_taxonomy_from_01/`

---

### 2026-08-06：TAXONOMY_v1.md（首次系统化尝试）

**位置**：`docs/TAXONOMY_v1.md`

**结构**（两层：l1 粗分类 + l2 细分类）：
```
l1: 面部, 发型, 身体, 服饰, 配饰, 多人, 背景, 风格, 其他, 复合, 非人物中心
l2: (每个 l1 下有若干细分，如 面部 → 五官/表情/妆容/肤质/...)
```

**改进**：
- 引入层级结构，部分解决了旧 14 类的非正交问题
- 增加了 `多人` / `复合` / `非人物中心` 等顶层分类

**根本问题**（导致 v1 被废弃）：
1. **l1 混了六种划分标准**：
   - 身体部位（面部/发型/身体）
   - 物品类型（服饰/配饰）
   - 人数（多人）
   - 编辑范围（背景）
   - 抽象属性（风格）
   - 特殊情况（复合/非人物中心/其他）
   
   导致互斥性崩溃：一条指令 `"给人物换上红色外套"` 同时属于 `服饰`（物品类型）和 `body`（外套穿在身体上）还可能带 `风格`（如果是"波西米亚风外套"）。

2. **"多人" 不是编辑类型**：它是 `person_count` 属性，不应该和 `面部` / `发型` 这些编辑对象并列。

3. **"复合" 是元标签**：描述"一条指令含多个编辑"，不是编辑类型本身。

---

### 2026-08-11 ~ 08-12：Taxonomy v2（当前版本）

**设计原则**：
- **主轴单一**：`part` 只回答"编辑作用在什么对象上"（face / hair / body / clothing / accessory / person / non_human / other_human）
- **正交字段独立**：人数 → `person_count`，操作类型 → `operation`，局部/全局 → `scope`
- **多标签**：一条指令含 N 个编辑就输出 N 个 `{"part": ..., "aspect": ..., ...}` 对象

**完整定义**：`src/taxonomy.py` + `docs/TAXONOMY_V2.md`

**输出结构**：
```jsonc
{
  "is_human_centric": true,
  "person_count": "single" | "multiple" | "crowd",
  "edits": [
    {
      "part": "face" | "hair" | "body" | "clothing" | "accessory" | "person" | "non_human" | "other_human",
      "aspect": "makeup" | "expression" | "skin" | ...,  // 根据 part 而定
      "operation": "add" | "remove" | "change" | "restyle" | "adjust" | "replace" | "swap" | "transfer",
      "scope": "local" | "global"
    }
  ],
  "reject_reason": null | "not_edit" | "ambiguous" | ...
}
```

**与旧体系的映射**：
- `src/taxonomy.py::LEGACY_14_TO_V2` 提供了旧 14 类 → v2 的映射表
- `taxonomy.map_legacy(old_category)` 可将历史标注转换成 v2 结构

**当前状态**：
- ✅ Prompt 已稳定（`src/prompt.py`）
- ✅ 校验已完善（`src/validators.py`，enum 越界直接打回）
- ✅ 验证轮通过（gemini-3.6-flash vs gpt-5.6-luna，1000 条对拍，一致率 96.9%）
- 🔄 全量标注中（87 万条唯一指令，预计 2026-08-13 深夜完成）

---

## 为什么记录这些

三个月后重新看代码时，你需要知道：

1. **当前的 taxonomy v2 不是凭空设计的**，而是从旧 14 类（agent 产出）→ v1（首次系统化）→ v2（修正互斥性）三轮迭代出来的
2. **旧标注数据的归档位置**：`02_construct_taxonomy/outputs/05_taxonomy_from_01/taxonomy_labeled.jsonl`（169MB）
3. **旧 → 新的转换函数**：`src/taxonomy.py::map_legacy()`，用于将历史产物并入新 pipeline
4. **v1 为什么被废弃**：互斥性问题（一条指令同时属于多个 l1）和层级混乱（"多人" 不是编辑类型）

---

## 参考文档

- `docs/TAXONOMY_V2.md` — 当前 taxonomy 的完整定义与设计理由
- `src/taxonomy.py` — enum 单一真源 + 校验逻辑 + 旧体系映射
- `02_construct_taxonomy/outputs/05_taxonomy_from_01/README.md` — 旧产物的归档说明
- `docs/TAXONOMY_v1.md` — 已废弃的 v1 定义（保留作为设计演化的记录）
