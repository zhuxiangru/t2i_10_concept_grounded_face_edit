# 样本盘点与第一轮人工标注计划

**更新日期**：2026-09-11  
**版本**：SAMPLE-PLAN-20260911-2  
**状态**：执行计划；v7 组级盘点、HumanCentricEdit 补充盘点和第一轮边界审查已完成，候选级人工 A 轮标注尚未开始  
**范围**：盘点现有 v7 可用样本，并用 HumanCentricEdit 的 source-target 配对补充“加帽子”和“轻微微笑”相关的语义边界，再分阶段准备人工标注。本文不修改代码、配置或数据集，不访问 `rubric_learning_v6/snapshots`。

截至 2026-09-11 的只读盘点结果见 [v7 样本盘点报告：两类试点](SAMPLE_INVENTORY_REPORT.md)。

## 1. 目标和阶段边界

本计划只解决一件事：确认两类试点的原子检查项边界是否清楚。

```text
现有样本盘点
  → 选择代表性 source + instruction 组
  → 核对目标对象、可见范围和候选覆盖
  → 用试点清单检查拆分／合并边界
  → 记录待决定项
  → 冻结第一版检查项
  → 再进行分数和 H/E/P 标注
```

第一阶段不做以下事情：

- 不改代码、配置、数据集或现有图片；
- 不访问 `rubric_learning_v6/snapshots`；
- 不先确定全局 0–10 分锚点、H 阈值、E/P 容差或 RL reward；
- 不把候选排序直接当作单项分数；
- 不因为 ROI 或视觉工具数量增加检查项。

## 2. 盘点单位和素材要求

盘点单位是一个 **source + instruction 组**，不是一张候选图。一个组至少应能关联：

| 信息 | 用途 | 第一阶段是否必需 |
|---|---|---|
| `group_id` | 跨文件稳定引用 | 是 |
| source 图 | 绑定对象和原始属性 | 是 |
| instruction | 解析 M/K/F 与 expectation | 是 |
| candidate 图列表 | 检查执行结果的变化范围 | 是 |
| candidate 数量 | 判断组内覆盖 | 是 |
| source 标识 | 统计独立 source 数量 | 是 |
| 目标对象描述或已有绑定 | 固定检查对象 | 优先；缺失时记录待绑定 |
| 文件尺寸 | 识别 DP13 适用信息 | 优先 |
| 六种共享证据 | 检查证据路由和缺陷去重 | 第一轮可选，后续必需 |

没有现成目标绑定时，可以在盘点时建立临时对象引用，但必须记录为待确认信息。只看候选图而没有 source 和 instruction，不能用于冻结检查项。

### 2.1 补充的 source-target 配对素材

HumanCentricEdit 的元数据和图片目录作为补充盘点源：

```text
/home/featurize/work/HumanCentricEdit/HumanCentricEdit_files/output/metadata.json
/home/featurize/work/HumanCentricEdit/HumanCentricEdit_files/output/source_images/
/home/featurize/work/HumanCentricEdit/HumanCentricEdit_files/output/target_images/
```

该源包含 4500 个独立的 source + instruction + target 配对，类别为 face 3300、body 900、accessory 300。它用于发现属性覆盖、保护范围和 expectation 变体；它没有同一 source 的候选集合，不能用于候选选择、pairwise 偏好或 E/P 排序。补充素材的事实盘点、尺寸异质性和视觉抽查见 [样本盘点报告第 8 节](SAMPLE_INVENTORY_REPORT.md#8-humancentricedit-补充素材盘点)。

## 3. 第一阶段盘点字段

盘点报告对每个组记录：

```yaml
group_id:
task_type:
instruction:
source_ref:
source_id:
candidate_refs: []
candidate_count:
target_ref:
target_binding_status: confirmed | provisional | missing
visible_subjects:
visible_protected_objects:
candidate_coverage:
  requested_change: present | absent | mixed | unclear
  collateral_change: present | absent | mixed | unclear
  structural_or_fusion_issue: present | absent | mixed | unclear
  unknown_case: present | absent | unclear
pilot_relevance: high | medium | low
selection_notes:
```

这些字段只用于盘点和抽样，不产生质量分。`candidate_coverage` 记录的是是否包含某种现象，不是候选好坏标签。

## 4. 试点选择规则

从现有样本中优先选择 6–10 个组，尽量满足：

1. 两类任务都有覆盖；每类至少有若干独立 source + instruction 组。
2. 每组有多个候选，能够比较“未执行、基本符合、过度或结构错误”等不同情况。
3. 目标对象在 source 中可识别，面部或头部区域有足够可见内容。
4. 同时覆盖目标改变、受保护属性变化和编辑融合问题。
5. 至少有一组包含非目标人物或其他受保护实体，用来测试对象组范围。
6. 候选数量差异不改变清单；数量只影响是否有足够例子可观察。

如果 v7 候选清单没有“加帽子”或“轻微微笑”任务，应先使用补充配对中的相邻任务做语义边界审查：HumanCentricEdit `t04` 含 27 个 baseball-cap 配对，`t11` 含 warm broad smile 和 surprised 配对。补充配对能填补“加帽子”的直接语义覆盖，但其明显 broad smile 不能替代 v7 的轻微程度样本。只有在边界审查后仍缺少特定程度、遮挡或失败状态时，才需要用户补充定向样本。

## 5. 第一轮边界审查

第一轮对选中组套用 [具体检查项规范与试点清单](CONCRETE_CHECK_ITEM_SPEC.md) 中的候选项。每项只判断定义质量，不填数值分：

| 字段 | 记录内容 |
|---|---|
| `check_id` | 是否能在同组所有候选中复用 |
| `item_boundary` | keep / split / merge / remove / unclear |
| `subject_scope` | 对象或关系是否唯一、稳定 |
| `property_scope` | 是否只有一个属性或约束 |
| `expectation_clarity` | 是否能写出满足、失败、未知 |
| `main_dp` | 是否有唯一主责分类 |
| `requirement_mode` | modify / keep / flexible 是否明确 |
| `applicability` | 是否能区分不适用与无法判断 |
| `notes` | 需要补充或拆分的事实 |

第一轮的完成条件是：每条保留项都有独立判断理由；每条拆分或合并建议都指向明确的属性、对象或关系；同一事实在不同 ROI 下仍只保留一个检查单位。

## 6. 人工标注分三轮进行

### 6.1 A 轮：边界和状态

A 轮只标：

```text
group_id
candidate_id
check_id
applicability
status: pass | fail | unknown | needs_review | not_applicable
reason
evidence_refs
atomic_defect_id
```

`score` 在 A 轮保持 `null`。这一轮的目标是发现检查项定义和证据解释的问题。

### 6.2 B 轮：单项分数校准

只有检查项冻结后才进行 B 轮。对覆盖不同质量层次的候选记录：

```text
score: 0–10
severity
confidence
reason
```

每个检查项至少需要清楚的高质量、轻微偏差、明显偏差和失败例子；若样本中没有未知或遮挡情况，应单独记录覆盖缺口。部分样本由两名标注者重复标注，用来发现锚点歧义。

### 6.3 C 轮：H/E/P 和候选选择

B 轮分数稳定后，再标记：

- 哪些检查项是 `hard_gate`；
- E 使用哪些编辑侧检查项；
- P 使用哪些保持侧检查项；
- 必查项未知时的待复核结果；
- 仅在 H 合格且 E 接近最高的候选中是否偏好更高 P。

C 轮不改变底层单项分数。H、E、P 都读取同一份候选结果。

## 7. 需要人工提供的最小标签格式

如果已有人工判断，优先提供 A 轮标签，格式可以是表格：

| group_id | candidate_id | check_id | applicability | status | reason | atomic_defect_id |
|---|---|---|---|---|---|---|
|  |  |  |  |  |  |  |

若直接提供 B 轮标签，再增加 `score`、`severity` 和 `confidence`。未知、调用错误和待复核项目的 `score` 保持为空；真实不适用项目记录原因。

人工理由应描述观察到的事实，例如“帽子悬在头顶上方约一段空隙”，而不是只写“质量差”。同一事实由多张证据图发现时使用同一个 `atomic_defect_id`。

## 8. 决策门和后续输出

### 门 1：样本覆盖

确认两类试点是否有足够的 source、候选和现象覆盖。若缺失，先记录缺口，不用分数补偿。

### 门 2：检查项边界

确认每条检查项能独立判断、主责 DP 唯一、M/K/F 明确，并且不受 ROI 数量影响。未通过的项回到试点清单修订。

### 门 3：执行方式

边界冻结后，再为每条检查项绑定 MLLM-VQA、确定性规则、几何工具、人工复核或混合执行方式。VQA 问题从 expectation 生成。

### 门 4：分数与 H/E/P

执行方式稳定后，才细化分数锚点、severity、confidence、H 阈值、E/P 汇总和近优容差。

本轮盘点应产生两个文档结果：

1. 样本盘点表：列出全部可见组、任务类型、候选覆盖和缺口；
2. 试点边界记录：列出选中组中每条检查项的保留、拆分、合并或待确认结论。

盘点和 A 轮标注完成后，再决定是否需要补充定向样本；在此之前不要求用户一次性提供完整人工评分集。
