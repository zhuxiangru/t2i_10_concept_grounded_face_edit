# DP 重构上下文交接提示词

将下面整段复制到新窗口，继续进行 `t2i_10_concept_grounded_face_edit` 的 DP rubric 重构。

```text
我们继续进行 t2i_10_concept_grounded_face_edit 的 DP rubric 重构。

请先阅读以下文档：

1. rubric_learning_v7/DP_BOUNDARY_WORKFLOW_PLAN.md
2. rubric_learning_v7/RL_RUBRIC_EXPLAINED.md
3. rubric_learning_v7/RL_RUBRIC_REDESIGN_PLAN.md
4. rubric_learning_v7/CONCRETE_CHECK_ITEM_SPEC.md
5. rubric_learning_v7/SMALL_BATCH_CHECK_ITEM_PILOT_PLAN_20260913.md
6. rubric_learning_v7/annotation/ATOMIC_A_REVIEW_20260913.md
7. rubric_learning_v7/annotation/TOOL_EXPLORATION_MATRIX_20260913.md
8. rubric_learning_v7/annotation/TOOL_COVERAGE_REPORT_20260913.md
9. rubric_learning_v7/annotation/TOOL_VALIDATION_AND_ANNOTATION_COST_20260913.md
10. rubric_learning_v7/tools/IMAGE_EVIDENCE_TOOLS.md

当前共识：

- 新 DP 当前只产生 evidence，不产生新架构质量分。
- 五个产生图片质量分的主类是 DP5、DP4、DP6、DP9、DP13。
- DP1/2/3/7/8/10/11/12/14 是任务组织、对象绑定、规则、证据和复核流程，不独立产生图片质量分。
- DP15 minimal edit 不独立评分。
- 原子检查项是稳定的语义单位；它可以写成 VQA 形式，但 VQA 只是执行层。
- 执行器可以是确定性规则、几何工具、MLLM-VQA、人工或混合。
- `requirement_mode` 使用 `modify`、`keep`、`flexible`。
- `hep_usage` 使用 `hard_gate`、`edit_quality`、`preserve_quality`。
- 每张候选独立判断，不在评分过程中做 pairwise。
- 同一事实由多个 ROI 或工具发现时合并成一个 `atomic_defect`。
- `unknown`、`error`、`needs_review`、`unavailable` 不能伪装成数值分。
- 0–10 分、`severity`、`confidence`、H/E/P 阈值尚未冻结。
- 明确 zoom/crop 的任务，局部判断只使用人工确认的 `aligned_sift_zoom` 或 `aligned_yunet_zoom`。
- `similarity` 只在明确头部旋转/倾斜时作为辅助，旋转角度不代表任务授权。
- 原坐标的六种共享证据在 zoom 任务中只能作诊断。
- 旧 DP 的 classifier、ROI、judge、validator 可以作为 evidence 执行器探索，但不能迁移旧分数。
- 旧 DP 的 `gpt-6-astra` 调用目前返回 HTTP 503，因此不要伪造 MLLM 语义结果。

当前阶段：

我们正在做 A 轮小批边界验证，目标是确认检查项边界、expectation、对象绑定和工具路由，不是评分。

优先候选：

1. `pico_sft_231245_v0 / gen1`
2. `pico_sft_236537_v0 / gen1`
3. `pico_76403_attemptA_v0 / gen2`
4. `pico_76403_attemptA_v0 / gen3`
5. `pico_70304_attemptA_v0 / gen5`
6. `pico_sft_245385_v0 / gen1`

建议先处理前 3 张，再决定是否继续后 3 张。

请不要先做 HTML，也不要一次性标注 350 条。先按以下顺序工作：

1. 阅读文档并复述当前状态。
2. 盘点上述 6 个候选已有的图像、配准和共享 evidence。
3. 对每张候选提出少量原子检查项，区分 `modify`、`keep`、`flexible`。
4. 为每条检查项写清 `subject`、`property`、`scope`、`main_dp`、`expectation`、`applicability`。
5. 标出过粗、过细、重复或边界不清的项目。
6. 明确每条检查项适合由规则、几何工具、MLLM-VQA、人工或混合执行。
7. 只产生 evidence 方案，不填写质量分、`severity`、`confidence` 或 H/E/P 聚合。
8. 对助手自己的观察必须标记为“建议”，等待人工确认，不能冒充人工标注。
9. 最后给出下一小步，而不是直接扩大到全部样本。

不要访问 `rubric_learning_v6/snapshots`，不修改数据集、配置或评分代码。
```

## 当前交接补充

- 已有 A 轮记录：`/home/featurize/v7_atomic_A_annotations.jsonl`。
- 该文件约有 350 条检查项记录，其中 129 条已有状态、221 条尚未填写；这不是 350 张图片。
- 29 个 source/instruction 组已经完成阶段 0 工具预检，候选图约 290 张。
- 主要工具和工具边界记录在 `rubric_learning_v7/tools/IMAGE_EVIDENCE_TOOLS.md`。
- 不要把工具的 `estimated`、`unavailable` 或 `error` 状态直接解释为图片质量结论。
- 当前不需要继续生成 HTML；先完成小批检查项边界和 evidence 路由验证。
