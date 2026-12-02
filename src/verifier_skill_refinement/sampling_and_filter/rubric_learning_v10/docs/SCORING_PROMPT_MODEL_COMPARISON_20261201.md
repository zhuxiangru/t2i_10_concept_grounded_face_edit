# Full/Simple 评分错判复核（2026-12-01）

## 判定口径

以人工 review 的最终标签作为参考答案，检查模型是否把人工标记为失败的属性评成了高分。这里的“漏判”定义为：人工 `preserve=failure`，而对应 preservation 题的模型评分 `>6`。6 分是当前共享提示词对明确、可见、未经授权的保留违例设置的最高分。比较时逐个模型、逐种模式和图像输入条件检查具体题目；均分变化不作为是否改进的判据。

本复核案例为 `pico_sft_229964_v0 / gen1`。仓库留存的人工 review 记录把整体编辑标为成功、内容保留标为失败，并把保留失败记为明显可见的 `color_light` 变化。模型对比的 target SHA-256 与人工 review 中 gen1 的 target 一致：`627ef29fc21215479bfd2df0a18bb93e6e42fe5e01ae57c2a64bac0524d0bb8f`。GPT-6-Astra 的逐题复核 HTML 也检查了同一 source/target；它提供第二个独立视觉判断，并逐题说明支持或反对哪些原评分。人工标签仍是主要参考，Astra 的意见用于定位并解释被放过的可见差异。

## 人工失败但模型高分

人工 review 指出目标图相较原图出现明显的颜色/明暗变化，尤其是脸部肤色变亮、偏橙；笑容编辑并未授权改变原有肤色。对应原子题 Q7 明确要求保留原肤色。该题的模型回答记录如下：

| 输入与模式 | 模型 | 更新前分数 | 更新后分数 | 按人工 review 是否漏判 |
| --- | --- | ---: | ---: | --- |
| 8 图 Full | gpt-6-sol | 5 | 4 | 否，更新前后均未超过 6 |
| 8 图 Simple | gpt-6-sol | 5 | 4 | 否，更新前后均未超过 6 |
| 2 图 Full | gpt-6-sol | 5 | 5 | 否，更新前后均未超过 6 |
| 2 图 Simple | gpt-6-sol | 4 | 5 | 否，更新前后均未超过 6 |
| 8 图 Full | DeepSeek V4.1 Flash | 8 | 8 | **是，更新后仍漏判** |
| 8 图 Simple | DeepSeek V4.1 Flash | 6 | 6 | 否，更新后达到上限 |
| 2 图 Full | DeepSeek V4.1 Flash | 6 | 6 | 否，更新后达到上限 |
| 2 图 Simple | DeepSeek V4.1 Flash | 9 | 6 | 更新前漏判；更新后纠正至上限 |
| 8 图 Simple | MiniMax M3.1 Flash | 7 | 5 | 更新前漏判；更新后纠正 |
| 2 图 Full | MiniMax M3.1 Flash | 6 | 9 | **更新后新出现漏判** |
| 2 图 Simple | MiniMax M3.1 Flash | 5 | 9 | **更新后新出现漏判** |
| 8 图 Full | Qwen 3.8 Flash | 5 | 4 | 否，更新前后均未超过 6 |
| 8 图 Simple | Qwen 3.8 Flash | 4 | 6 | 否，更新后达到上限 |
| 2 图 Full | Qwen 3.8 Flash | 6 | 8 | **更新后新出现漏判** |
| 2 图 Simple | Qwen 3.8 Flash | 5 | 6 | 否，更新后达到上限 |
| 8 图 Full | GPT-6.1 Terra | 6 | 4 | 否，更新前达到上限，更新后纠正 |
| 8 图 Simple | GPT-6.1 Terra | 6 | 4 | 否，更新前达到上限，更新后纠正 |
| 2 图 Full | GPT-6.1 Terra | 5 | 5 | 否，更新前后均未超过 6 |
| 2 图 Simple | GPT-6.1 Terra | 5 | 4 | 否，更新前后均未超过 6 |

旧版 MiniMax 8 图 Full 和 Qwen 3.8 27B 的旧版对照分缺失，不计算更新前后变化。本轮 8 图 Full 有效结果中，MiniMax 因旧版缺失而无法判断是否新纠正；Qwen 3.8 27B 没有人工 review 对应的旧版评分记录，不纳入本表。

## Astra 逐题复核指出的其他漏判

归档在本目录的 [GPT-6-Astra 与人工逐题复核](gpt6_vs_manual_visual_review.html) 对同一候选的四种设置逐题复核。以下只列人工目视判断明确支持 Astra 反对高分，或人工明确指出高分过满的保留题。分数是被复核的原输出；Astra 的“反对”表示该分数高估了保留程度。Simple 不提供解释，Full 回答则会显示模型如何把变化解释成“保留”。

| 题目 | 人工目视判断与 Astra 复核 | 被指出过高的原评分 |
| --- | --- | --- |
| Q7 肤色 | 人工认为脸部由深阴影、较冷暗转为明显更亮、更暖/偏橙；Astra 认为不能用手臂肤色相似来替代脸部同区域比较。 | Simple 2 图 9、8 图 8；Full 2 图 9、8 图 9。Astra 四项都反对。 |
| Q15 T 恤颜色与布料外观 | 人工认为深藏蓝基本保留，但褶皱、高光/反差和布料纹理被重绘；Astra 认为满分过高，尤其 8 图 Full 的回答声称褶皱和布料外观相同，忽略了重绘。 | Simple 2 图 10；Full 8 图 10。Astra 反对这两项；Simple 8 图 9、Full 2 图 9 获接受。 |
| Q16 胸前图案与字样 | 人工认为图案仍可辨认且大致在原位，但字形轮廓、细线和徽章细节改变；要求原样保留时 10 分不成立。 | Simple 2 图 10、Full 8 图 10。Astra 反对这两项；Simple 8 图 9、Full 2 图 9 获接受。 |
| Q22 岩石景观 | 人工认为大结构相似，但岩面纹理、裂纹、颜色层次和局部轮廓明显重绘。 | Simple 2 图 10、8 图 9、Full 8 图 10。Astra 反对这三项；Full 2 图 9 获接受。 |
| Q23 天空与云 | 人工认为云层布局、太阳亮区和细长云迹对应，但纹理、对比和局部亮度重绘；人工认为 Astra 对差异程度的描述偏强，同时 9–10 也可能偏满。 | Simple 2 图 10、8 图 9、Full 8 图 10。Astra 反对；Full 2 图 9 获接受。人工对此题标为部分支持，不能把 Astra 的全部严重度判断当成人工定论。 |
| Q24 场景光照与亮度 | 人工认为脸部明显提亮变暖，前景岩石也更鲜亮、对比更强；Astra 认为高分忽略了未编辑区域的变化，并提醒将脸部局部问题与 Q7/Q4 区分。 | Simple 2 图 9、8 图 9，Full 2 图 9、8 图 10。Astra 四项都反对；人工总体支持该判断，但指出变化并非每个区域都同等明显。 |

Q1（微笑程度）也有一个较窄的误差：Astra 反对 Simple 2 图的 7 分，认为露齿且明显的笑容不满足 subtle 限制；但它接受 Simple 8 图 8 及 Full 两项 6 分。人工支持“程度偏强”这个判断。Q4（脸部光照融合）人工只部分支持 Astra：脸部确实更亮更暖，但过渡仍大致自然，因此 Q4 的争议应与 Q7 肤色保留分开。Q18 帽子则是反例：人工认为差异证据弱，不支持 Astra 对 Full 8 图 10 分的反对。这些边界案例说明复核时要逐题依据人工可见证据，不能把 Astra 所有反对意见一概算作正确。

## 结论

按 gen1 的人工保留失败标签，Q7 的模型对比仍有更新后高于 6 的漏判：**8 图 Full 的 DeepSeek、2 图 Full 的 MiniMax、2 图 Simple 的 MiniMax、2 图 Full 的 Qwen**。更新纠正了 **2 图 Simple 的 DeepSeek** 和 **8 图 Simple 的 MiniMax** 两项此前漏判。GPT-6.1 Terra 的 8 图 Full/Simple 从更新前 6 降到 4。Astra HTML 另外显示 Q15/Q16/Q22/Q24 等题存在具体高分被复核反对的情况；其中 Q15、Q16、Q22、Q24 的人工意见大体支持这些分数过高，Q23、Q4、Q18 则包含明确的部分支持或反例。评估提示词效果时应先按人工 review 对错判逐题计数，并同时保留人工不确定/部分支持的标记；均分变化不回答模型是否漏掉了该判的缺陷。

## 可追溯记录

- 人工最终标签及可见度、原因：`archive/outputs/auxiliary_replay_20261002/replay.json` 中 `pico_sft_229964_v0 / gen1`，`human_final.preserve=failure`，review 为 `visibility=obvious`、`reasons=[color_light]`。
- 提示词更新前的评审模型投票和回答：同目录 [manual_review.html](manual_review.html)。
- GPT-6-Astra 对逐题分数的复核及人工目视判断：[gpt6_vs_manual_visual_review.html](gpt6_vs_manual_visual_review.html)。
- 提示词更新后的模型评分和 Full 原始回答：[manual_review_latest.html](manual_review_latest.html)。它来自 2026-12-01 新规则运行的 20 个已完成模型×条件单元格（440 个分数）；该页面展示评分输出，没有重新生成旧版页面中的 GPT-6/MiniMax/Qwen 评审投票。
- 用于核对图像与题目的仓库样例：`outputs/manual/benchmark_answers/20261030T122925744410Z/input.json`。
- 模型逐题回答：同目录 `full.json` 与 `simple.json`。Simple 结果按输入/题目顺序对应；对比结果文件 `score_comparison.csv` 原先位于 `/tmp/rubric_regrade_after_visible_difference_rule_20261201/`，当前环境已不保留该临时目录。以上更新前后逐项分数来自该轮 HTML/CSV 记录。
- 人工标签是此案例的正确答案；本记录只报告该人工审查过的一个候选，不外推为所有图像或模型的总体准确率。
