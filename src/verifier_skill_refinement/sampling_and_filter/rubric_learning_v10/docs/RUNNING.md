# 运行 pico 评估与报告

`scripts/` 只放 shell 入口。评估实现位于 `src/orchestrator/run_one_sample.py`，
普通报告实现位于 `src/reporting/generate_html_report.py`。评估的路径和参数直接填写在
`scripts/run_one_sample.sh` 中，运行脚本时无需追加参数。脚本可以从任意工作目录调用；
填写的相对路径按调用时的工作目录解析。

## 输入和图片目录

评估入口接受 pico 上游 JSON（单条记录或记录列表）或 JSONL。字段直接使用生成阶段的契约：

| 字段 | 用途 |
| --- | --- |
| `uid` | sample 标识及结果目录名 |
| `forward_info.summary.instruction` | 实际用于生成候选图的指令 |
| `real_image_ref` | 相对于 `--src-root` 的原图路径 |
| `source_subset` | `pico/sft`、`pico/preference` 或 `pico/multi-turn` |
| `target_image_info.candidates[].image_path` | 候选图清单及顺序 |

未生成候选图的记录不参与评估。对 JSON 中的候选路径，保留从 subset 目录开始的
相对路径，拼接到 `--tgt-root`，因此迁移图片根目录后无需改 JSON 内的历史绝对路径。
例如 `.../pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/UID/gen1.png`
映射到 `TGT_ROOT/sft/attempts/generator/gpt-image-2/round0/png/UID/gen1.png`。
`--tgt-root` 必须指向包含 `sft`、`preference`、`multi-turn` 的目录。
只评审 JSON 明确列出的候选，不扫描额外图片。

```bash
bash scripts/run_one_sample.sh
```

先在脚本上半部分修改参数值，下半部分已逐项列出 Python 的参数名：

| shell 变量 | 用途 |
| --- | --- |
| `instruction_json_sft`、`instruction_json_preference`、`instruction_json_multi_turn` | 三份输入指令文件 |
| `src_root`、`tgt_root` | 原图和候选图根目录 |
| `auxiliary_root` | 辅助图、结果及日志的保存目录 |
| `uid` | 留空评估全部样本，填写 ID 只评估一组 |
| `question_engine`、`question_review_engine`、`judge_engine` | 问题生成、问题检查和图片评审使用的模型 |
| `max_question_revisions` | 问题最多修改次数，默认 3；0 表示检查初稿但不修改 |
| `Q_threshold`、`H_threshold` | 合格阈值，默认 6、7 |
| `photo_format`、`jpeg_quality` | 辅助图格式及 JPEG 质量，默认 jpeg、90 |

默认串行评估文件里所有有候选图的 sample。
每组先生成问题，经 reviewer 检查并按反馈修改；通过或达到上限后，
复用最后一版问题评审所有候选，再根据 Q/H/E/P 选择最佳图。
达到修改上限仍未通过时继续评分，并将未通过状态和未解决问题保存到 `question_review`。
三个模型在 shell 中默认均为 `gpt-5.6-luna`；Python 入口不指定
`--question-review-engine` 时，reviewer 使用 `--question-engine`。

## 当前 pico 29 个 sample

已经核对的三份上游文件分别有 14、2、13 个已生成 sample，每组 10 个候选，
共 290 张目标图。脚本已填入这三份 JSONL 和图片根目录，默认结果目录为
`rubric_learning_v10/outputs/pico_29`。运行脚本会发起真实模型调用。

## 保存内容

```text
AUXILIARY_ROOT/
  UID/
    result.json
    interactions.json
    00_gen1/    # 第一张候选的六张辅助图；编号遵循 JSON 中的顺序
    01_gen2/
    ...
```

`result.json` 保留原始 pico 记录的全部字段，补充运行使用的 `instruction`、
`src_path`、`tgt_paths`、Q/H 阈值、所有候选的 `results`、最佳图片
`best_tgt_path`、`question_review` 以及 `interactions_path`。同名字段以本次运行值为准。
每个候选保留逐题 `results`、平铺的 `score={Q,H,E,P}` 和八张 `image_paths`。
E/P 保持 0～1 范围，没有对应题目时为 `null`；Q/H 不合格也保留 E/P。
`question_review={status, revisions, issues}` 保存清单的最终检查状态（pass/fail）、
实际修改次数和最后一轮未解决问题，与图片 Q/H 分开记录。

`interactions.json` 保存该 sample 的问题生成、review、修改和所有 Judge 请求，包括提示词、
原始回复、解析结果及图片路径；问题循环通过 stage 和 revision 区分阶段及轮次。
过程异常直接向外抛出，已记录的交互通过 `finally`
写入日志；不会生成伪造的评分或错误候选。评估完成后先保存结果，再打印摘要。

## 只读结果生成报告

```bash
bash scripts/generate_report.sh \
  --input outputs/pico_29/UID/result.json \
  --candidate-index 0 \
  --output outputs/reports/UID_candidate0.html

python -m annotation.generate_annotation_report \
  --input outputs/pico_29/UID/result.json \
  --candidate-index 0 \
  --output outputs/reports/UID_annotation.html
```

候选索引从 0 开始。普通报告只读取已保存的结果与图片，展示 Q/H/E/P、逐题观察、
推理、定位框和已保存的问题清单 review 摘要，不调用 Judge，不重新计算评分，也不重新生成辅助图。
两个报告入口均只接收当前运行入口保存的 sample JSON；标注入口额外提供判决确认表单。
