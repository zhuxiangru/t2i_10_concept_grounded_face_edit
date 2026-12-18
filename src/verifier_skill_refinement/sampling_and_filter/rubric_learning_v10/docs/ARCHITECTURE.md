> 选优规则已更新：逐题门槛 Q=5、C=6、E=6、P=6；单候选同样使用这些门槛。best 与 best_qualified 使用同一排序；合格候选另按单题评分误差容忍条件筛选，详见 [候选图选择规范](CANDIDATE_SELECTION.md)。

# 架构与评分规则

## 执行流程

```text
scripts/run_one_sample.sh
  → src.orchestrator.run_one_sample
  → data.pico.load_pico_samples
  → run_one_sample
      → AtomicQuestionsDeterminer：串联内容生成与类型标注
          → AtomicQuestionGenerator：按四方面生成题目，审查并修改；明确 pass 后冻结
          → AtomicQuestionTypeClassifier：固定题目正文，归类并审查标注
          → 整理题目 ID 和两阶段反馈，供全部 target 复用
      → 对每张 target：
          → FullJudgeOnePair.judge_one_pair
              → AuxiliaryImageGenerator：生成或复用六张辅助图
              → FullAtomicAnswersGenerator：生成答案、审查并冻结通过答案，仅修改未通过答案
              → 校验模型返回并按原问题顺序合并
              → RubricAggregator：汇总 Q/C/E/P
      → 按同一排序计算 best 与 best_qualified；best_tgt_path 取 best_qualified
```

调用方为每个 target 提供独立辅助图目录。请求图片顺序为 source、target、
chroma_change、overlay_brightness、canny_overlay、overlay_color、diff_heatmap、
canny_black。图像含义见[辅助图说明](AUXILIARY_IMAGES.md)。

`FullJudgeOnePair.judge_one_pair` 返回一个候选结果；`run_one_sample` 返回包含
全部候选及 `best_tgt_path` 的样本结果。每个候选为：

```python
{"results": [...], "score": {"Q": True, "C": True, "E": 0.8, "P": 0.9},
 "rating": [maximum_threshold_gap, deficient_question_count, edit_visual_quality_mean, preserve_quality_mean],
 "image_paths": {"source": src_path, "target": tgt_path, "chroma_change": "...", ...}}
```

候选排序只使用 `select_candidates` 从逐题答案重新计算的 `rating()` 四元组；已保存的
`score` 汇总不参与选择，已保存的 `rating` 也不是选择输入。需要展示 Q/C/E/P 汇总时，
可从逐题答案重新计算。

`run_one_sample` 保留上游 sample 的全部字段，再补充 Q/C 阈值、所有候选结果、
最佳图片路径和交互日志路径。保存目录与命令见[运行说明](RUNNING.md)。
同一 sample 共用一个 `InteractionLogger`，记录问题生成、review、修改和每张候选的模型交互。
图片生成、模型请求和校验失败向上传递，运行入口在 `finally` 中保存已有交互日志。

## 问题与答案契约

Generator 和 reviewer 只看 instruction/source，不评判 target 质量。默认生成/归类
使用 `gpt-6-luna`，reviewer 使用 `gpt-6-sol`，可分别配置。
先按指令要求、编辑内容质量、与周围融合、源内容保持四方面各请求一次出题；
不适用的方面可返回空列表，覆盖检查在出题时完成。生成阶段仅返回题目正文与 subject，
不返回标注。初稿汇总后只允许修改 1→1、拆分 1→n、合并 n→1（n≥2，无固定上限），不再新增独立要求。

内容阶段与标注阶段各自维护待检查集合和已确认集合。第一轮检查全部题目；
之后只检查上一轮操作产生的待检查题目。逐题明确 pass 才移入已确认集合，记录
通过理由；已确认题仅作为只读上下文。内容 reviewer 只返回逐题 `question_reviews`，
每条包含 `question_index`、`status`、`reasoning` 和 `operation`。
操作包含 `type`、`input_indices`、`revision_guidance`；通过题的操作为 null。
合并计划只放在参与合并的最小编号记录中，其余参与题状态为 fail、操作为 null。
代码从失败记录提取未通过原因，从非空操作提取修改计划，不要求模型重复输出两个列表。
每个失败题必须且只能被一个操作覆盖，操作不能引用已确认题或本轮通过题。
Generator 只返回批准操作的结果，代码检查数量、字段及输入范围后应用。

两个阶段分别在 `question_review_history` 中追加每轮待审查题目和审查结果的独立副本。
每次审查都提供从最早到最近的完整历史，要求核对更早的有效要求和修改意见；
如需推翻历史判断，必须说明理由。历史仅作参考，不重新审查已冻结的题目。

问题编号由代码分配。修改保留原 index 和 subject；合并/拆分删除旧题并从历史最大
index 之后分配新编号，日志记录输入→输出关系。编号允许有空缺，永不重新编号或复用。
题目阶段结束后固定所有正文。标注阶段只能返回待检查题的 `question_index`、
`cep_usage`，不能返回正文或操作；标注 reviewer 仅返回
逐题 `question_reviews` 和字符串 `issues`。通过的标注也立即冻结。

两个阶段各自最多修改 3 次。达到上限后保留最后结果、fail 和未解决反馈，并继续
归类/图片评分。设为 0 时两阶段仍做首次检查。各阶段 `revision` 从 0 开始，
stage 区分四方面生成、内容 review/修改、归类、标注 review/修改。
格式修复仍由 LLM client 负责，不消耗语义修改轮次。

`determine_atomic_questions` 返回 `(question_infos, passed, reason)`。
两个阶段均通过时返回 `True` 和空字符串；达到上限仍未通过时返回当前题目、
`False` 和未通过原因。模型调用失败时返回空列表、`False` 和错误信息。
单对评分及样本运行流程在题目非空时继续评分并记录未通过原因；题目为空时抛出错误，停止该样本。
不再对外返回或保存 `status/revisions/issues` 审查汇总。
完整模型回复保存在交互日志，终端记录完整题目、标注、逐题理由、集合和操作关系。
冻结能限制修改范围，但不能保证冻结的模型判断正确；合并 review 不再补充出题时
遗漏的独立要求。题目是否通过审查与候选图片的 Q/C 判定是不同概念。

每题返回 `question_index`、`question_subject`、`description`和 `cep_usage`。
question_index 是样本内唯一的整数编号，用于关联；question_subject 用于展示。
跨样本使用样本标识与编号共同关联，问题内容和允许变化写在 description 中。
修改或保留的具体要求写在 description 中，不再设置二选一标签。
`cep_usage.correctness=true/false` 表示该题检查客观正确性，参与 C 阈值判断；
`edit_visual_quality` 和 `preserve_quality` 分别表示 E/P 用途。
C/E/P 用途分别判断，三个布尔值至少一个为真。
Q 是所有题目的硬门槛；候选级 `score["C"]` 表示正确性题目是否全部达到 C 阈值。

一题检查一个对象或关系的一项属性或结果；能分别成功或失败的要求必须拆题。
Generator 的 E/P 维度表用于提示覆盖范围，不直接作为四道综合题。肤色、纹理、
光照需分别判断，背景结构、构图、色调、明暗同理；不同衣物也不能共用一个分数。
同一要求只出现一次，可同时参与硬门槛和 E/P 汇总，不再额外添加重复评分的综合题。
每题独立判断三个布尔值：视觉质量题标 E，源图内容保持题标 P，不能因标注为正确性题目而省略。
编辑区域内仍需保持的属性也属于 P；覆盖范围和逐题标记分别检查，不为凑类别加题。
指令允许的变化要写入受影响的问题，避免在另一题中被误判为缺陷；明确要求的变化
不能当作可选变化。提示词和格式约束以 Generator/Judge 代码为准，不再维护另一套
DP 分类、Planner 或 SOP 规则。格式校验不能保证模型生成的问题在语义上足够原子化。
reviewer 提供语义检查，但其判断也可能出错，需要结合实际生成结果核验。

Judge 对每题返回 `question_index`、`src_bbox`、`tgt_bbox`、`visual_observation`、
`reasoning`、`quality_score` 和 `confidence`（certain/plausible）。
逐题分数为 0–10 数值；观察和推理必须非空。校验要求题目 ID 无遗漏、重复或新增。
校验通过后直接取值，合并原问题定义并恢复输入顺序。逐题不再返回 status、score 或 evidence 副本。
辅助图生成器返回工具名到路径的字典。Judge 要求恰好八个角色、文件存在，
六张辅助图的文件主名必须匹配工具名，扩展名为 .jpg 或 .png；source/target 文件名不限。
调用模型时才按固定角色顺序转换为路径列表。文件命名检查不证明内容来源。

bbox 使用相对整图的 0–1000 整数坐标，存为 `[[x1,y1,x2,y2], ...]`。
无对应区域用 `[]`，整图用 `[[0,0,1000,1000]]`。定位用于人工核验，
不裁剪或标记发给 Judge 的图片。格式校验不能保证模型定位或评分正确。

## 汇总与选优

候选选择从完整原子题重新计算，逐维度 Q/C 判定与 E/P 均分仍保留：

- 阈值：Q=5、C=6、E=6、P=6。
- 每题门槛是 Q 与该题适用 C/E/P 门槛的最大值。
- `maximum_threshold_gap`（D）是所有题最大适用门槛缺口；`deficient_question_count`（N）是低于适用门槛的不同原子题数，多维同题只计一次。
- 排序依次最小化 D、最小化 N、比较 E（IQR 容差）、比较 P。
- best 在所有完整候选中选择；best_qualified 在合格子集中用相同排序。
- 严格合格要求 D=0；仅为缓冲 MLLM 评分误差，操作性 best_qualified 另容忍 D≤1、N=1 且所有题 Q≥5。Q 是不能容忍的底线，缺口题仍记为未严格达标。
- 规则版本为 max_gap_single_defect_e_band_p_v2；旧选择结果要从逐题答案重算。

E 容差在 D、N 同时最优的候选中计算，IQR 限制为 0.02–0.10。完整公式、伪代码和边界示例见候选图选择规范。

## 报告

报告只接收运行入口保存的 sample JSON，并按 candidate-index 选择候选。
`prepare_report_data.py` 提取该候选、指令和阈值；`generate_html_report.py` 共用评分、
逐题内容和页面布局；`render_images_and_bboxes.py` 展示保存的图片及定位框。
`annotation.generate_annotation_report` 使用同一渲染器并开启判决确认表单。

报告直接读取保存的分数，不调用模型、重新汇总或生成辅助图。图片丢失或损坏时
显示不可用；没有 E/P 题时显示 Not applicable。所有逐题结果都必须有数值分数。
逐题展示 C/E/P 用途；保存了 `question_review` 的结果
还展示 review 状态、修改次数和最后一轮问题，方便区分清单问题与图片评分问题。
