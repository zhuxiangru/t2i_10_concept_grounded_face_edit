# 小批量检查项与工具校验计划

**日期**：2026-09-13（初稿）/ 2026-09-18（状态更新）  
**版本**：SMALL-BATCH-PILOT-20260913-1  
**状态**：📋 历史参考 - 计划内容已在 V9 开发中执行或调整  
**目标**：用少量候选验证原子检查项边界、执行方式和证据可用性，逐步进入分数校准；不一次性标注 350 条，也不把旧 DP 分数直接迁移到新架构。

本文承接 [DP taxonomy 与工作流](DP_BOUNDARY_WORKFLOW_PLAN.md)、[具体检查项规范](CONCRETE_CHECK_ITEM_SPEC.md) 和 [样本盘点计划](SAMPLE_INVENTORY_AND_ANNOTATION_PLAN.md)。本计划只增加试点方法和记录方式，不修改配置、数据集或原始图片，不访问 `rubric_learning_v6/snapshots`。

## 1. 先区分“工具测量”和“质量评分”

现有工具的输出分成三层，不能把第一层和第二层直接叫作质量分：

| 层 | 工具或方式 | 可以产生什么 | 当前不能产生什么 |
|---|---|---|---|
| 客观事实 | 文件尺寸读取、DP13 检查、`composition_scale`、YuNet 人脸关键点、SIFT zoom/similarity、六种共享证据、OpenCV SSIM/色差/ORB | 尺寸、框、关键点、变换、残差、差异图和可复核状态 | 不判断指令是否满足，不产生 DP5/DP4/DP9 质量分 |
| 结构化语义判断 | 从 expectation 生成的 MLLM-VQA、确定性规则、人工复核 | 对一条原子检查项给出 `pass/fail/unknown/needs_review`、理由和证据 | 在检查项和分数映射尚未冻结前，不应输出新的 0–10 分 |
| 评分与选择 | 单项 0–10 映射、severity、H/E/P 聚合 | 在 B/C 轮冻结后产生单项分和候选选择结果 | 不能用旧 DP 总分或临时候选排序代替 |

具体边界如下：

- DP13 的像素尺寸、宽高比和文件可读性可以先测量事实；是否映射到 0–10 分，要等 DP13 检查项 expectation 和锚点确定。
- 明确要求放大、镜头靠近或裁切时，`zoom` 是主要几何证据；`similarity` 仅在头部倾斜或轻微旋转时作为辅助。旋转不自动转为违规或分数。
- YuNet 五点关键点配准可以生成局部人脸的 zoom/similarity 对齐预览；它的 `estimated` 仍是几何假设，不能代替 DP5 的语义判断，也不能证明全图保护区域都对齐。
- 六种共享证据和 OpenCV 数值只在坐标可比的任务或诊断场景中用于定位和解释事实；明确 zoom/crop、镜头靠近、close-up、crop 或 reframe 任务的局部保持与编辑比较只能引用人工确认的 `aligned_sift_zoom`、`aligned_yunet_zoom` 或授权旋转时的 `aligned_x_similarity`。同一事实由多个工具发现时只保留一个检查项和一个 `atomic_defect_id`。
- 现有 `judge_crop` 能产生旧流程的 `violation/authorized/no_change/unverifiable`，但尚未绑定新检查项的 expectation、单项分数和 H/E/P。因此首批只把它作为候选执行器验证，不直接当作新分数。

## 2. 分阶段工作流

```text
29 组工具预检
  → 选 3–4 组、每组 2–3 张候选
  → 对共同清单逐项产生事实和状态
  → 人工校验少量结果
  → 修订拆分／合并、scope、expectation 和执行方式
  → 冻结第一版清单
  → B 轮只给覆盖不同质量层次的少量候选打 0–10 分
  → C 轮再确定 H/E/P 和候选选择
```

### 2.1 阶段 0：全组工具预检，不做人工质量标注

输入是 `data/candidate_groups_all.jsonl` 的 29 个 source + instruction 组。只记录以下字段：

```yaml
group_id:
instruction_trigger:
candidate_count:
source_size:
candidate_size_summary:
composition_scale_applicable: yes | no | unclear
composition_scale_status_summary:
yunet_registration_applicable: yes | no | unclear
yunet_status_summary:
sift_zoom_status_summary:
sift_similarity_status_summary:
dp13_facts_available: yes | partial | no
coverage_gap:
```

阶段 0 的输出是工具覆盖报告，不写 `score`、`severity`、`confidence`、H/E/P 或候选好坏。只有 instruction 明确出现整体放大、镜头靠近、裁切等构图要求时，才运行构图尺度和相关配准；其他组不因“有工具可用”而强行运行。

### 2.2 阶段 A：首批人工校验

首批上限为 **4 组、每组 3 张候选，最多 12 张候选**。优先选择：

| 组 | 首批检查范围 | 工具证据 | 目的 |
|---|---|---|---|
| `pico_sft_231245_v0` | 表情方向／程度、嘴部结构、肤色保持、未授权面部属性、融合 | 面部 crop、六种共享证据；不强行使用 zoom | 检查微笑 M 项和保持 K 项是否能独立判断 |
| `pico_76403_attemptA_v0_turn0-1` | 同上 | 面部 crop、六种共享证据 | 检查另一种 joyful smile 的程度边界 |
| `pico_76403_attemptA_v0` | 表情、帽子外观、帽子—头部关系、裁切构图、肤色／面部保持、融合 | `composition_scale`；YuNet/SIFT zoom；局部比较只看 aligned zoom 叠图；原坐标六图仅作诊断 | 压力测试复合任务中的拆分和执行路由 |
| `pico_70304_attemptA_v0` | 手臂位置、手部结构、冬衣／帽子外观、帽子—头部关系、场景变化、裁切构图、面部保持、融合 | `composition_scale`；YuNet/SIFT zoom；局部比较只看 aligned zoom 叠图；原坐标六图仅作诊断 | 检查场景重绘下的 DP5／DP4／DP6 边界；不作为独立帽子质量基准 |

每张候选首批只记录 A 轮字段：

```yaml
group_id:
candidate_id:
check_id:
applicability:
status: pass | fail | unknown | needs_review | not_applicable
reason:
evidence_refs:
atomic_defect_id:
tool_observation_refs:
```

`score`、`severity`、`confidence` 和 H/E/P 字段保持 `null`。人工只需校验少量最有信息量的候选：明显符合、明显不符合和一个边界或未知候选；不要求立即完成每组 10 张。

### 2.3 阶段 A′：边界修订

人工校验后按三类问题修订：

1. **检查项边界**：一个项目是否实际包含两个不同属性；若不同事实需要不同理由、证据、主责 DP 或 H/E/P 用途，拆分。
2. **expectation**：是否写清对象、基准、方向、程度、允许变化和质量底线；若人工理由出现“差不多”“不太自然”而无法落到事实，先补 expectation 例子。
3. **执行方式**：工具只能提供什么事实；MLLM、规则和人工分别负责什么判断；工具失败时必须保留 `unknown/error/needs_review`，不能补一个数值分。

修订形成新清单版本后，对受影响的首批候选统一补查。不能只修改触发争议的那一张图，也不能改变同组其他候选的检查项分母。

### 2.4 阶段 B：小规模分数校准

只有阶段 A′ 冻结第一版清单后才开始。每个已冻结检查项选择 4–8 张候选，覆盖：

- 高质量满足；
- 轻微偏差；
- 明显偏差；
- 失败或结构性错误；
- 若样本存在，再加入未知／遮挡／待复核。

这一阶段才填写 `score`、`severity`、`confidence`。分数是**单项分**，不是 DP5 总分，也不是候选之间的 pairwise 排名。若人工对同一候选的分差反复超过约定范围，先修订锚点或 expectation，再扩大样本。

### 2.5 阶段 C：H/E/P 和候选选择

B 轮锚点稳定后，才确定：

- 哪些检查项进入 H，以及未知和待复核如何阻断或转人工；
- 哪些 `modify` 项进入 E；
- 哪些 `keep` 项进入 P；
- E/P 的等权平均、空值和近优候选处理；
- 通过 H 后是否需要在 E 接近最高的候选中比较 P。

C 轮读取已有单项结果，不重新评分，不新增 DP 主类总分。

## 3. 首批工具预检的判定标准

工具预检只回答“证据能否帮助人工更快定位和复核”，不回答“图片质量是否合格”。首批工具结果满足以下条件即可进入人工校验：

1. 输出有明确 `status`，未知、错误和不可用不伪装成数值；
2. 输出能指向一个对象、区域或几何事实；
3. 证据不会把多个 ROI 或多个工具发现的同一事实重复计权；
4. 对 zoom 任务，`zoom` 与 YuNet zoom 的适用范围清楚；原坐标六种共享图不用于局部判断，局部只能看 aligned zoom，similarity 的旋转只在明确授权时作为辅助观察；没有 aligned 支持就保留 `unavailable`/`needs_review`；
5. 工具输出能让人工写出具体理由，而不是只显示一个不可解释的总分。

若某工具在首批中不能稳定满足这些条件，先将其标为 `unavailable` 或 `needs_review`，再决定是否需要调整模型、增加 YuNet/MediaPipe 后端或改进路由；不在 A 轮临时加入复杂阈值。

## 4. 记录与停止条件

每个小批次结束后记录：

```yaml
batch_id:
groups:
candidates_reviewed:
items_reviewed:
items_split:
items_merged:
items_unclear:
executor_changes:
tool_unavailable_cases:
new_sample_needed:
next_batch:
```

出现以下任一情况就暂停扩大样本：

- 同一检查项在两个候选上需要不同定义；
- 人工理由连续依赖“整体质量”“不自然”等无法核对的描述；
- 工具检测对象与人工绑定不一致；
- 同一原子缺陷被多个检查项重复记录；
- `unknown` 和 `needs_review` 的边界无法说明；
- 需要补充独立帽子、遮挡或特定程度样本。

首批目标不是得到准确率，而是确定清单是否能复用、工具是否减少寻找区域的时间，以及哪些边界必须在进入 B 轮前修订。
