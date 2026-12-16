> 选优规则：Q=5、C=6、E=6、P=6；单候选和多候选统一。严格标准是零缺口；考虑 MLLM 评分误差，best_qualified 仅容忍一道题缺口≤1 且全题 Q≥5（该题仍记为未达标），详见 [候选图选择规范](CANDIDATE_SELECTION.md)。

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
| `answer_review_engine`、`max_answer_revisions` | 答案审查模型和最多修改次数 |
| `max_question_revisions` | 题目和标注两个阶段各自最多修改次数，默认 3；0 表示各自检查但不修改 |
| `Q_threshold`、`C_threshold` | 合格阈值，默认 5、6 |
| `photo_format`、`jpeg_quality` | 辅助图格式及 JPEG 质量，默认 jpeg、90 |

默认串行评估文件里所有有候选图的 sample。
每组先按四方面出题，再进行内容 review；允许合并、拆分、修改，通过的题目冻结。
随后固定正文，进行归类及标注 review，只修改未确认的标注。每轮仅检查待检查集合，
已确认题目作为只读上下文。达到各阶段修改上限仍未通过时继续评分，并在日志中
记录未通过原因。
默认问题生成/归类使用 `gpt-6-luna`，内容和标注 reviewer 使用 `gpt-6-sol`。
答案生成/修改模型由 `judge_engine` 配置，答案审查模型由 `answer_review_engine` 配置（默认 `gpt-6-sol`）。
通过的答案冻结；未通过的答案最多修改 `max_answer_revisions` 次（默认 3，0 表示只审查）。
达到上限后保留最后答案继续聚合，并记录未解决原因。复用最后题目和标注评审所有候选，
再根据 Q/C/E/P 选择最佳图。

终端实时显示样本进度、问题生成/review/修改轮次、候选评分进度和分数，
以及每次模型请求的开始、响应耗时和重试。相同日志追加到 `AUXILIARY_ROOT/run.log`。
单次请求等待时会显示当前阶段和连接/读取超时，不显示模型内部的生成百分比。
需要在另一个终端查看时，可运行：

```bash
tail -f outputs/pico_29/run.log
```

## 当前 pico 29 个 sample

已经核对的三份上游文件分别有 14、2、13 个已生成 sample，每组 10 个候选，
共 290 张目标图。脚本已填入这三份 JSONL 和图片根目录，默认结果目录为
`rubric_learning_v10/outputs/pico_29`。运行脚本会发起真实模型调用。

## 保存内容

```text
AUXILIARY_ROOT/
  run.log     # 运行中的阶段进度和模型请求日志
  UID/
    result.json
    interactions.json
    00_gen1/    # 第一张候选的六张辅助图；编号遵循 JSON 中的顺序
    01_gen2/
    ...
```

`result.json` 保留原始 pico 记录的全部字段，补充运行使用的 `instruction`、
`src_path`、`tgt_paths`、Q/C 阈值、所有候选的 `results`、最佳图片
`best_tgt_path` 以及 `interactions_path`。同名字段以本次运行值为准。
每个候选保留逐题 `results`、平铺的 `score={Q,C,E,P}` 和八个角色到路径的 `image_paths` 字典。
E/P 保持 0～1 范围，没有对应题目时为 `null`；Q/C 不合格也保留 E/P。
出题入口返回题目、是否通过审查和原因，不再保存额外的 `question_review` 汇总。

`interactions.json` 保存该 sample 的问题生成、review、修改和所有 Judge 请求，包括提示词、
原始回复、解析结果及图片路径；通过 stage 区分阶段，按记录顺序查看各轮调用。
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

候选索引从 0 开始。普通报告只读取已保存的结果与图片，展示 Q/C/E/P、逐题观察、
推理、定位框和已保存的问题清单 review 摘要，不调用 Judge，不重新计算评分，也不重新生成辅助图。
两个报告入口均只接收当前运行入口保存的 sample JSON；标注入口额外提供判决确认表单。

### 增量评估（Python 接口）

`run_one_sample()` 保留原有参数，新增三个可选 keyword-only 参数：

- `existing_question_infos`：非空的题目字典列表，来自上次返回值的 `question_infos`。每题包含 `question_index`、`question_subject`、`description`、`cep_usage`（correctness/edit_visual_quality/preserve_quality 三个布尔值）。
- `existing_results`：上次返回值的 `results` 列表。按 `image_paths.target` 的规范化绝对路径匹配，保留逐题答案、bbox、理由、分数、证据及日志引用。存在条目即复用，包括低分和带 `error` 的运行失败；删除某条旧结果可重试该候选。
- `existing_interactions_path`：可选，给没有候选级日志引用的旧版结果补充历史日志路径。新版结果每条自带该引用。

调用方保证原图、指令、题目和评估配置一致；不会校验图片 hash、mtime 或 size。旧结果存在但题目缺失会在模型调用前抛出 `ValueError`。`None`/空列表且没有历史结果时执行完整流程。

```python
from pathlib import Path
from src.orchestrator.run_one_sample import run_one_sample

sample = {
    "uid": "example", "instruction": "Make the person smile",
    "src_path": "/data/source.jpg",
    "tgt_paths": [f"/data/gen{i}.png" for i in range(1, 11)],
}
config = dict(Q_threshold=5.0, C_threshold=6.0,
              question_engine="gpt-6-luna", question_review_engine="gpt-6-sol",
              judge_engine="gpt-6-luna", answer_review_engine="gpt-6-sol")
first = run_one_sample(sample, Path("/data/evaluation/first"), **config)
expanded = {**sample, "tgt_paths": [f"/data/gen{i}.png" for i in range(1, 21)]}
continued = run_one_sample(
    expanded, Path("/data/evaluation/continued"), **config,
    existing_question_infos=first["question_infos"],
    existing_results=first["results"],
    existing_interactions_path=first["interactions_path"],
)
```

结果仍写入 `<auxiliary_root>/<uid>/result.json`，包含当前全部候选，顺序与当前 `tgt_paths` 一致，`best_tgt_index` 为该列表的零基序号。历史列表外候选不参与选择。`best_tgt_path=None` 是正常筛选结果，不影响复用。

每次调用的新增证据和交互日志写入独立的 `<uid>/run_*/`，候选子目录使用当前完整列表的编号。顶层 `interactions_path` 仅表示本次日志；历史交互通过候选自己的引用追溯，不复制成新交互。旧版候选若没有 `auxiliary_image_dir`，合并后的对应目录字段为 `null`，原 `image_paths` 中的证据路径完整保留。

本次运行异常会保存 `{"results": [], "score": null, "image_paths": {...}, "error": {"type": "...", "message": "..."}}`，继续处理其余候选，写完合并结果和日志后重新抛出第一个异常。历史失败直接保留，不触发异常或重评，不参与 Q/C/E/P 比较。成功历史条目的原图或候选文件缺失仍会抛出 `FileNotFoundError`。出题阶段异常仍直接抛出并保存本次日志。

原 `test()` 保持从零评估用途；同文件的 `test_incremental()` 从绝对路径的已有结果读取数据，用独立输出目录演示增加 gen11～gen20。旧版没有顶层 `question_infos` 时，该示例从第一份已有逐题答案提取题目定义；没有可提取题目会明确报错。手动示例会请求模型，本次未真实执行。

离线验证（mock 出题与逐候选评估，并禁止网络连接）：

```bash
python -m unittest discover -s rubric_learning_v10/tests -p test_incremental_offline.py
```
