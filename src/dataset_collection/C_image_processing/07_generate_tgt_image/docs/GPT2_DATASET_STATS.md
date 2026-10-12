# GPT-Image-2 数据集统计

## 总体概况

| 指标 | 数量 |
|------|------|
| 总记录数 | 47,797 |
| 有 GPT-Image-2 target 图片 | 47,797 (100%) |
| 有 Taxonomy v2 标注 | 47,797 (100%) |
| is_human_centric | True (100%) |

## Part 分布

| Part | 数量 | 占比 | 主要来源（Verifier 类别） |
|------|------|------|---------------------------|
| face | 4,549 | 9.5% | face_edit(2802), pose_action(572), stylize_preserve_id(282) |
| hair | 4,447 | 9.3% | hair_edit(4051), face_edit(82), age_gender(76) |
| body | 5,951 | 12.5% | body_edit(2886), pose_action(2093), other_human(379) |
| clothing | 6,952 | 14.5% | clothing_edit(4035), identity_swap(1150), accessory_edit(439) |
| accessory | 6,906 | 14.4% | accessory_edit(3554), other_human(1485), body_edit(470) |
| person | 18,951 | 39.6% | multi_person_edit(4143), stylize_symbolic(4037), stylize_preserve_id(3349) |
| other_human | 41 | 0.1% | other_human(13), pose_action(9), body_edit(8) |
| non_human | 0 | 0.0% | - |
| **总计** | **47,797** | **100.0%** | |

## 详细分类映射

### Part → Verifier Category 映射

**FACE (4,549 条)**

| Verifier Category | 数量 | 占比 |
|-------------------|------|------|
| face_edit | 2,802 | 61.6% |
| pose_action | 572 | 12.6% |
| stylize_preserve_id | 282 | 6.2% |
| identity_swap | 252 | 5.5% |
| body_edit | 246 | 5.4% |
| other_human | 216 | 4.7% |
| age_gender | 62 | 1.4% |
| stylize_symbolic | 37 | 0.8% |
| multi_person_edit | 34 | 0.7% |
| accessory_edit | 23 | 0.5% |
| hair_edit | 14 | 0.3% |
| clothing_edit | 9 | 0.2% |

**HAIR (4,447 条)**

| Verifier Category | 数量 | 占比 |
|-------------------|------|------|
| hair_edit | 4,051 | 91.1% |
| face_edit | 82 | 1.8% |
| age_gender | 76 | 1.7% |
| identity_swap | 52 | 1.2% |
| accessory_edit | 41 | 0.9% |
| stylize_preserve_id | 39 | 0.9% |
| multi_person_edit | 33 | 0.7% |
| clothing_edit | 25 | 0.6% |
| body_edit | 18 | 0.4% |
| other_human | 18 | 0.4% |
| pose_action | 11 | 0.2% |
| stylize_symbolic | 1 | 0.0% |

**BODY (5,951 条)**

| Verifier Category | 数量 | 占比 |
|-------------------|------|------|
| body_edit | 2,886 | 48.5% |
| pose_action | 2,093 | 35.2% |
| other_human | 379 | 6.4% |
| stylize_symbolic | 104 | 1.7% |
| stylize_preserve_id | 96 | 1.6% |
| identity_swap | 83 | 1.4% |
| multi_person_edit | 81 | 1.4% |
| face_edit | 62 | 1.0% |
| age_gender | 54 | 0.9% |
| clothing_edit | 47 | 0.8% |
| hair_edit | 39 | 0.7% |
| accessory_edit | 27 | 0.5% |

**CLOTHING (6,952 条)**

| Verifier Category | 数量 | 占比 |
|-------------------|------|------|
| clothing_edit | 4,035 | 58.0% |
| identity_swap | 1,150 | 16.5% |
| accessory_edit | 439 | 6.3% |
| body_edit | 340 | 4.9% |
| other_human | 293 | 4.2% |
| hair_edit | 262 | 3.8% |
| pose_action | 160 | 2.3% |
| multi_person_edit | 153 | 2.2% |
| age_gender | 43 | 0.6% |
| face_edit | 37 | 0.5% |
| stylize_preserve_id | 29 | 0.4% |
| stylize_symbolic | 11 | 0.2% |

**ACCESSORY (6,906 条)**

| Verifier Category | 数量 | 占比 |
|-------------------|------|------|
| accessory_edit | 3,554 | 51.5% |
| other_human | 1,485 | 21.5% |
| body_edit | 470 | 6.8% |
| hair_edit | 425 | 6.2% |
| clothing_edit | 352 | 5.1% |
| pose_action | 273 | 4.0% |
| identity_swap | 175 | 2.5% |
| face_edit | 85 | 1.2% |
| multi_person_edit | 72 | 1.0% |
| stylize_preserve_id | 9 | 0.1% |
| stylize_symbolic | 3 | 0.0% |
| age_gender | 3 | 0.0% |

**PERSON (18,951 条)**

| Verifier Category | 数量 | 占比 |
|-------------------|------|------|
| multi_person_edit | 4,143 | 21.9% |
| stylize_symbolic | 4,037 | 21.3% |
| stylize_preserve_id | 3,349 | 17.7% |
| age_gender | 3,038 | 16.0% |
| identity_swap | 2,672 | 14.1% |
| pose_action | 893 | 4.7% |
| other_human | 568 | 3.0% |
| clothing_edit | 121 | 0.6% |
| body_edit | 70 | 0.4% |
| accessory_edit | 39 | 0.2% |
| face_edit | 12 | 0.1% |
| hair_edit | 9 | 0.0% |

## 数据源分布

| Source Subset | 数量 | 占比 |
|---------------|------|------|
| omniedit/original | 11,495 | 24.0% |
| pico/sft | 10,832 | 22.7% |
| omniedit/complex | 9,832 | 20.6% |
| hqedit/generate | 6,141 | 12.8% |
| pico/multi-turn | 3,970 | 8.3% |
| omniedit/rewrite | 3,486 | 7.3% |
| pico/preference | 1,520 | 3.2% |
| ultraedit | 521 | 1.1% |

## 类别划分说明

### 为什么 person 数量最多？

**person (18,951 条)** 占比 39.6%，远高于其他 part，原因是：

1. **数据生成时的均衡采样策略**
   - Verifier 流程对 12 个类别各采样了 ~4000-5000 条
   - 这 12 个类别包括：face_edit, hair_edit, body_edit, clothing_edit, accessory_edit, pose_action, age_gender, identity_swap, multi_person_edit, stylize_symbolic, stylize_preserve_id, other_human

2. **Taxonomy v2 的重新分类**
   - 使用 LLM 标注将 12 个 verifier 类别重新映射到 7 个 taxonomy v2 part
   - **person 聚合了 5 个 verifier 类别**：
     - `multi_person_edit` (4,143 条) — 多人编辑
     - `stylize_symbolic` (4,037 条) — 风格化（符号化）
     - `stylize_preserve_id` (3,349 条) — 风格化（保留身份）
     - `age_gender` (3,038 条) — 年龄/性别变化
     - `identity_swap` (2,672 条) — 身份替换
   
3. **其他 part 的构成**
   - `face` (4,549) ≈ 1 个主类别 (face_edit: 2,802)
   - `hair` (4,447) ≈ 1 个主类别 (hair_edit: 4,051)
   - `body` (5,951) ≈ 2 个类别 (body_edit: 2,886 + pose_action: 2,093)
   - `clothing` (6,952) ≈ 1.5 个类别 (clothing_edit: 4,035 + 其他)
   - `accessory` (6,906) ≈ 1.5 个类别 (accessory_edit: 3,554 + 其他)

### 分类依据

**Verifier Category（数据生成时）**
- 基于编辑意图和目标的功能分类
- 12 个类别，每个均衡采样 ~4000-5000 条
- 目的：覆盖人物编辑的各种场景

**Taxonomy v2 Part（LLM 重新标注）**
- 基于编辑作用的身体部位/属性
- 7 个 part：face, hair, body, clothing, accessory, person, other_human
- 目的：统一数据标注体系，支持细粒度的编辑分类

**匹配方式**
- 通过 `(instruction, source_subset)` 双重匹配
- 确保每条 GPT-Image-2 图片唯一对应一条标注记录
- 匹配率：91.6% (52,549/57,371)

## 数据质量

- ✅ 每条记录都有 GPT-Image-2 生成的 target 图片
- ✅ 每条记录都有 Taxonomy v2 的结构化标注
- ✅ 所有记录 is_human_centric = True
- ✅ 数据源多样：覆盖 omniedit, pico, hqedit, ultraedit 4 个数据集
- ✅ 唯一匹配：通过 (instruction, source_subset) 确保一对一映射

## 文件位置

**数据文件**
- `outputs/gpt2_labeled.jsonl` — 47,797 条完整记录

**图片位置**
- `src/verifier_skill_refinement/sampling_and_filter/outputs/{category}/attempts/generator/gpt-image-2/round0/png/{uid}.png`
- 每条记录的 `gpt2_image` 字段包含完整路径

**相关文档**
- `docs/TAXONOMY_V2.md` — Taxonomy v2 分类体系说明
- `docs/GPT2_DATASET_STATS.md` — 本文档
