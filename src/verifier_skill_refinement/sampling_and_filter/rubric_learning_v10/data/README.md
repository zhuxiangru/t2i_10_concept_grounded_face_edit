# 数据加载与准备

本目录保留当前数据准备代码；旧样本和验证结果见 [历史归档](../archive/README.md)。

| 文件 / 目录 | 作用 |
| --- | --- |
| `pico.py` | 从 pico 上游指令 JSON/JSONL 提取有候选图的 sample，并根据指定 root 定位图片 |
| `candidate_group_validator.py` | 候选清单读取、校验函数及 CLI，检查字段、图片路径、偏好标签和 train/test 分离 |
| `build_candidate_manifest.py` | 从上游生成记录构建候选清单 |

在 `rubric_learning_v10/` 下运行：

```bash
python -m data.build_candidate_manifest \
  --instruction-json /path/to/hc_labeled.jsonl \
  --src-root /path/to/source_images \
  --tgt-root /path/to/generated_image_pool/pico-banana-400k \
  --output data/candidate_groups_all.jsonl

python -m data.candidate_group_validator data/candidate_groups_all.jsonl
python -m data.candidate_group_validator --train train.jsonl --test test.jsonl --require-labels
```

构建和运行共用 pico 文件读取及图片路径解析，均支持 JSON 单条、JSON 列表和 JSONL；
`--instruction-json` 可传多个文件，图片 root 必须显式提供，不再硬编码本机路径。
构建标注清单仍跳过不足两个候选、无有效指令或缺少 source 的记录；优先使用
`forward_info.summary.instruction`，缺失时允许回退到 `instructions[0]`。
评估入口仍要求 forward 指令，且允许只有一个候选。两者都保持候选原顺序。

构建时检查图片路径；独立校验可加 `--skip-path-check` 只检查结构。
非法清单先输出错误并返回非零状态，校验通过后才打印统计。

一组候选的评估由 `src/orchestrator/run_one_sample.py` 共用一次出题结果，逐对调用 `FullJudgeOnePair.judge_one_pair` 并选择最佳候选。
Python 入口可接收 JSON（单条记录或记录列表）或一份/多份上游 JSONL。
日常运行直接修改 `scripts/run_one_sample.sh` 里的输入文件、图片 root、输出目录等变量：

```bash
bash scripts/run_one_sample.sh
```

字段与目录规则、当前 29 个 sample 的命令见 [运行说明](../docs/RUNNING.md)。
