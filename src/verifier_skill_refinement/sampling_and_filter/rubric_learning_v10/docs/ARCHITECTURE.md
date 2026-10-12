# 架构与评分规则

## 执行流程

```text
scripts/run_one_sample.sh
  → src.orchestrator.run_one_sample
  → data.pico.load_pico_samples
  → JudgeOne.judge_one_sample
      → AtomicQuestionGenerator：根据 instruction + source 生成问题
          → reviewer 检查全量清单，generator 按全部反馈修改，再 review
          → 通过或达到修改上限后固定最后一版，供全部 target 复用
      → 对每张 target：
          → AuxiliaryImageGenerator：生成或复用六张辅助图
          → judge_one_image
              → AtomicQuestionsJudge：一次请求回答全部问题
              → 校验模型返回并按原问题顺序合并
              → RubricAggregator：汇总 Q/H/E/P
      → 根据各候选 score 选出 best_tgt_path
```

调用方为每个 target 提供独立辅助图目录。请求图片顺序为 source、target、
chroma_change、overlay_brightness、canny_overlay、overlay_color、diff_heatmap、
canny_black。图像含义见[辅助图说明](AUXILIARY_IMAGES.md)。

`judge_one_image` 返回 `(results, score)`；`judge_one_sample` 返回
`(results, best_tgt_path, question_review)`，其中每个候选为：

```python
{"results": [...], "score": {"Q": True, "H": True, "E": 0.8, "P": 0.9},
 "image_paths": [src_path, tgt_path, ...]}
```

`run_one_sample` 保留上游 sample 的全部字段，再补充 Q/H 阈值、所有候选结果、
最佳图片路径、问题 review 摘要和交互日志路径。保存目录与命令见[运行说明](RUNNING.md)。
同一 sample 共用一个 `InteractionLogger`，记录问题生成、review、修改和每张候选的模型交互。
图片生成、模型请求和校验失败向上传递，运行入口在 `finally` 中保存已有交互日志。

## 问题与答案契约

Generator 只看 instruction/source；问题确定后供全部候选复用。
reviewer 同样只看 instruction/source 和当前完整问题清单，一次返回全部原子性、
E/P 标记、覆盖遗漏及重复或冲突问题。反馈格式为 `{"issues": [...]}`，空列表表示通过。
非空反馈连同当前清单进入修改提示词，generator 返回完整修订版并重新编号，再交给
reviewer 检查。默认最多修改 3 次；通过或达到上限后返回最后一版问题及 review 摘要。
达到上限仍有问题时标记 `fail`，保存未解决的反馈并继续图片评分。
设为 0 时仍检查初稿，只是不修改。每轮交互以 `revision` 记录轮次，
初稿为 0；stage 分为 `v10_determine_atomic_questions`、`v10_review_atomic_questions`
和 `v10_revise_atomic_questions`。格式修复仍由 LLM client 负责，不消耗语义修改轮次。

`determine_atomic_questions` 返回 `(question_infos, question_review)`，review 摘要为
`{"status": "pass" | "fail", "revisions": 0, "issues": [...]}`。
`revisions` 是实际修改次数，`issues` 是最后一轮反馈；完整修改过程保存在交互日志。
此状态描述问题清单质量，与候选图片的 Q/H 是否通过分别保存。

每题返回 `question_id`、`description`、`requirement_mode`（modify/keep）和 `hep_usage`。
ID 只用于关联，问题内容和允许变化写在 description 中。
`requirement_mode="modify"` 表示 M（修改），`keep` 表示保持。
`hep_usage.correctness_hard_gate=true/false` 独立决定该题是否参与硬门槛；
`edit_visual_quality` 和 `preserve_quality` 分别表示 E/P 用途。
修改/保持类型、硬门槛设置和 E/P 用途分别判断，三个布尔值至少一个为真。
逐题分类不使用 H 标志；候选级 `score["H"]` 仍表示硬门槛是否通过。

一题检查一个对象或关系的一项属性或结果；能分别成功或失败的要求必须拆题。
Generator 的 E/P 维度表用于提示覆盖范围，不直接作为四道综合题。肤色、纹理、
光照需分别判断，背景结构、构图、色调、明暗同理；不同衣物也不能共用一个分数。
同一要求只出现一次，可同时参与硬门槛和 E/P 汇总，不再额外添加重复评分的综合题。
每题独立判断三个布尔值：视觉质量题标 E，源图内容保持题标 P，不能因参与硬门槛而省略。
编辑区域内仍需保持的属性也属于 P；覆盖范围和逐题标记分别检查，不为凑类别加题。
指令允许的变化要写入受影响的问题，避免在另一题中被误判为缺陷；明确要求的变化
不能当作可选变化。提示词和格式约束以 Generator/Judge 代码为准，不再维护另一套
DP 分类、Planner 或 SOP 规则。格式校验不能保证模型生成的问题在语义上足够原子化。
reviewer 提供语义检查，但其判断也可能出错，需要结合实际生成结果核验。

Judge 对每题返回 `question_id`、`src_bbox`、`tgt_bbox`、`visual_observation`、
`reasoning`、`quality_score`、`status`（pass/fail）和 `confidence`（certain/plausible）。
逐题分数为 0–10 数值；观察和推理必须非空。校验要求题目 ID 无遗漏、重复或新增。
校验通过后直接取值，合并原问题定义并恢复输入顺序。

bbox 使用相对整图的 0–1000 整数坐标，存为 `[[x1,y1,x2,y2], ...]`。
无对应区域用 `[]`，整图用 `[[0,0,1000,1000]]`。定位用于人工核验，
不裁剪或标记发给 Judge 的图片。格式校验不能保证模型定位或评分正确。

## 汇总与选优

`RubricAggregator.hep_aggregate` 只接收已校验的结果：

| 层 | 计算规则 |
| --- | --- |
| Q | 全部题目的 quality_score ≥ Q_threshold，默认 6 |
| H | correctness_hard_gate=True 的全部题目 ≥ H_threshold，默认 7 |
| E | edit_visual_quality=True 的题目分数平均值，再除以 10 |
| P | preserve_quality=True 的题目分数平均值，再除以 10 |

无任何题目时 Q/H 均为 False；有题目但没有硬门槛题时 H 为 True。
没有 E/P 题时对应分数为 `None`。Q/H 不通过也保留 E/P 原始均分。
数值 0 表示有效的质量失败，不表示请求失败。
`score` 将汇总结果展开为 `{Q: bool, H: bool, E: float | None, P: float | None}`。

选优顺序：

1. 仅保留 Q/H 均通过的候选；没有合格候选则返回 `None`。
2. 在这些候选的有效 E 分数上计算 `IQR = percentile(75) - percentile(25)`，
   `epsilon_E = max(0.02, min(IQR, 0.10))`。
   保留 `E >= max(E_scores) - epsilon_E` 的候选；没有有效 E 时跳过这一层。
3. 选择 P 最大的候选。比较时无 P 视为 0；并列保留输入顺序中的第一张。

IQR 衡量中间一半 E 分数的分散程度。分数集中时允许差距小，分散时允许差距大，
并限制在 0.02–0.10。例如 E=[0.89, 0.90] 时容差为 0.02，两张都进入 P 比较。
只有一个 E 时容差也为 0.02。P 不再计算容差。
这些阈值是现有选择策略；统计定义本身不能证明它们最适合人工判断。

## 报告

报告只接收运行入口保存的 sample JSON，并按 candidate-index 选择候选。
`prepare_report_data.py` 提取该候选、指令和阈值；`generate_html_report.py` 共用评分、
逐题内容和页面布局；`render_images_and_bboxes.py` 展示保存的图片及定位框。
`annotation.generate_annotation_report` 使用同一渲染器并开启判决确认表单。

报告直接读取保存的分数，不调用模型、重新汇总或生成辅助图。图片丢失或损坏时
显示不可用；没有 E/P 题时显示 Not applicable。所有逐题结果都必须有数值分数。
逐题展示修改/保持类型、E/P 用途和硬门槛布尔值；保存了 `question_review` 的结果
还展示 review 状态、修改次数和最后一轮问题，方便区分清单问题与图片评分问题。
