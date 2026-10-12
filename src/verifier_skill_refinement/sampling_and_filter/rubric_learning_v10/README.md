# rubric_learning_v10

根据 instruction/source 生成原子问题，经 reviewer 检查并按反馈修改，
通过或达到修改上限后，用最后一版问题评审所有候选 target，并保存 review 状态。
逐题区分修改/保持类型、E/P 用途和独立的 `correctness_hard_gate` 布尔设置。
Judge 接收两张原图和六张辅助图，一次返回全部题目的定位、观察、推理和评分。
Q/H 决定候选是否合格，E 近优筛选后选择 P 最高的图片。

先修改 `scripts/run_one_sample.sh` 中的路径、模型和阈值，再运行脚本。
脚本已填好当前 pico 29 组数据的地址；`uid=""` 运行全部，填写 ID 则只运行一组。

```bash
bash scripts/run_one_sample.sh

bash scripts/generate_report.sh \
  --input /path/to/evaluation_results/UID/result.json \
  --candidate-index 0 --output report.html
```

| 文档 | 内容 |
| --- | --- |
| [运行说明](docs/RUNNING.md) | pico 29 组数据、输入路径和保存结果 |
| [架构与评分](docs/ARCHITECTURE.md) | 类职责、输入输出契约、Q/H/E/P 与 IQR |
| [辅助图](docs/AUXILIARY_IMAGES.md) | 六图的含义、边界和 CLI |
| [人工标注](annotation/README.md) | 逐题、两两偏好、工具帮助和判决确认 |
| [数据准备](data/README.md) | 候选清单的构建和校验 |
| [历史归档](archive/README.md) | 旧样本、验证结果、人工标注包与回放 |
| [样本盘点](docs/SAMPLE_INVENTORY.md) | 样本覆盖与检查项边界记录 |
| [人工观察](docs/HUMAN_TOOL_REVIEW_20261002.md) | 2026-10-02 标注来源和分析 |
| [研究说明](docs/RESEARCH_NOTES.md) | 方法定位、未验证假设和后续研究 |

## 离线测试

在本目录运行 `python -m pytest -q tests`；上一级目录运行
`python -m pytest -q rubric_learning_v10/tests`。

| 文件 | 覆盖 |
| --- | --- |
| `test_atomic_questions_generator.py` | 生成/review/修改循环、source-only 提示词、格式反馈、失败传播 |
| `test_atomic_questions_judge.py` | Judge 请求、完整回答、坐标与解释字段 |
| `test_rubric_aggregator.py` | 门槛和 E/P 均分 |
| `test_judge_one_sample.py` | 单图/sample 编排、真实辅助图接入、选优和失败传播 |
| `test_run_one_sample.py` | pico 路径、清单构建与校验、候选完整性、持久化、日志 |
| `test_auxiliary_images.py` | 六种算法、图片顺序、文件复用和 CLI |
| `test_reporting.py` | 两种报告入口、只读结果、图片/定位展示、缺图提示 |
| `test_annotation.py` | 标注包、偏好排名、HTTP 路由、导出/恢复和 JS 交互 |

模型请求使用替身，图片和报告文件使用临时目录；不调用真实模型、不依赖本机样本。
两个 `.cjs` 文件由 pytest 调用，需要 Node.js；它们执行真实交互逻辑，替换浏览器
DOM/storage，不验证浏览器布局。测试通过不代表模型定位和评分准确。
