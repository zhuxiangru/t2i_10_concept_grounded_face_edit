# rubric_learning_v10

根据 instruction/source 按四方面生成原子问题，先审查内容、再固定正文审查标注。
每阶段维护待检查/已确认集合；已确认项冻结，后续只修正待检查项。
通过或达到各阶段修改上限后，用最后题目和标注评审所有候选 target，并保存 review 状态。
逐题标注 C/E/P 用途，修改与保留的具体要求写在题目描述中。
Judge 接收两张原图和六张辅助图，一次返回全部题目的定位、观察、推理和评分。
Q/C 决定候选是否合格，E 近优筛选后选择 P 最高的图片。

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
| [Forward reviewer 模型对比](docs/FORWARD_REVIEWER_MODEL_BENCHMARK_20261107.md) | 16 条人工标签校准集，以及 2026-11-09 从 06 历史分歧集中抽取的 100 条定向复判对照表 |
| [架构与评分](docs/ARCHITECTURE.md) | 类职责、输入输出契约、Q/C/E/P 与 IQR |
| [辅助图](docs/AUXILIARY_IMAGES.md) | 六图的含义、边界和 CLI |
| [人工标注](annotation/README.md) | 逐题、两两偏好、工具帮助和判决确认 |
| [数据准备](data/README.md) | 候选清单的构建和校验 |
| [历史归档](archive/README.md) | 旧样本、验证结果、人工标注包与回放 |
| [样本盘点](docs/SAMPLE_INVENTORY.md) | 样本覆盖与检查项边界记录 |
| [人工观察](docs/HUMAN_TOOL_REVIEW_20261002.md) | 2026-10-02 标注来源和分析 |
| [研究说明](docs/RESEARCH_NOTES.md) | 方法定位、未验证假设和后续研究 |

各评估模块的 `test()` 提供固定输入示例，修改图片路径和模型后直接运行，
例如 `python src/orchestrator/judge_one_pair.py`。示例评估一对固定图片，
调用真实功能，输出保存在 `outputs/manual/`；涉及模型的示例会发送实际请求。

## 第三方程序接入 SimpleJudgeOnePair

第三方只需要提供正向编辑指令、原图和目标图，通过 Python import 获取评估结果，无须运行本仓库的数据采集流水线。`SimpleJudgeOnePair` 会生成并审查题目、生成辅助图、回答一次并聚合分数；它跳过的是**答案审查与修改**。构造函数中的 `answer_review_engine`、`max_answer_revisions` 仅作接口兼容，在 Simple 模式中不生效。评估需要访问你配置的视觉模型 API，不是纯本地模型推理。

### 1. clone 后保留哪些代码

推荐将 v10 的整个 `src/` 复制到第三方项目中的独立包名下，避免与第三方自己的 `src` 包冲突：

```bash
git clone https://github.com/zhuxiangru/t2i_10_concept_grounded_face_edit.git
mkdir -p my_app/vendor/rubric_learning_v10
cp -R t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/src \
  my_app/vendor/rubric_learning_v10/src
```

复制后的运行目录：

```text
my_app/
├── evaluate.py
└── vendor/
    └── rubric_learning_v10/
        └── src/
            ├── __init__.py
            ├── orchestrator/       # 题目、答案、聚合、辅助图及 tools/
            └── utils/              # 模型客户端、配置、日志及坐标工具
```

图中省略了 `src/` 内其他目录；直接保留完整 `src/` 最省事。仅接入本接口时，代码依赖范围是 `src/__init__.py`、完整 `src/orchestrator/` 和完整 `src/utils/`，保留其中的 `__init__.py` 和 `orchestrator/tools/`。`src/data/`、`src/reporting/` 不属于这个接口的调用依赖，可以不带入，但删掉后不能使用它们提供的数据加载和报告功能。不要只复制 `judge_one_pair.py`：它有相对导入，且 Simple 与 Full 共用题目生成、模型客户端和聚合模块。

不需要仓库根目录的 `data/`、`src/dataset_collection/`、v5–v9、v10 的 `outputs/`、`archive/`、`annotation/`、`tests/`、`scripts/` 或第三方图像编辑子模块；也不需要已有 JSON/JSONL 数据、registry 数据或模型权重。完成复制及下述配置后，独立副本可以脱离原 clone 目录运行；原 clone 中其他部分可以不保留。建议同时留存 v10 README 和所用 Git commit，便于追踪接口版本。

### 2. 安装依赖、配置 API

建议 Python 3.10 或更新版本。以下依赖覆盖本接口的导入和图片处理路径；仓库根 `requirements.txt` 没有完整列出这组依赖。

```bash
python -m pip install requests Pillow rich numpy opencv-python-headless
cd my_app
cp vendor/rubric_learning_v10/src/utils/llm_clients/config.example.py \
   vendor/rubric_learning_v10/src/utils/llm_clients/config.py
cp vendor/rubric_learning_v10/src/utils/llm_clients/model_registry.example.py \
   vendor/rubric_learning_v10/src/utils/llm_clients/model_registry.py
```

复制命令用于首次配置，不要覆盖已有本地配置。编辑 `model_registry.py` 的 `MODEL_REGISTRY`，为题目生成、题目审查和答案生成各指定可用的模型名、`base_url`、`api_key`；需要时使用 `model` 字段把本地别名映射为服务商的真实模型名。下面代码中的 `my-question-model`、`my-review-model`、`my-answer-model` 都是需要你自行注册的别名，不是内置可直接请求的模型。三个别名可以指向同一个支持图像输入的模型，也可使用不同模型。

保留模板中的解析函数。`config.py` 提供请求超时、图像模式、温度等客户端配置；本地配置文件必须存在，只有环境变量而没有这两个模块不能完成当前代码的导入。模板里的凭据是占位符。第三方项目应自行将这两个本地配置文件加入 `.gitignore`，不要提交真实密钥。

### 3. import 并取得分数

将以下内容保存为 `my_app/evaluate.py`，修改图片路径、指令及模型别名后执行 `python evaluate.py`：

```python
import sys
from pathlib import Path
from uuid import uuid4

# 加入包的父目录 vendor，而不是 vendor/rubric_learning_v10/src。
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
from rubric_learning_v10.src import SimpleJudgeOnePair

instruction = "Make the person smile slightly."
source = str(Path("/absolute/path/source.jpg").resolve())
target = str(Path("/absolute/path/target.png").resolve())
judge = SimpleJudgeOnePair(
    question_engine="my-question-model",
    question_review_engine="my-review-model",
    judge_engine="my-answer-model",
    max_question_revisions=3,
)

questions, ready, reason = judge.generate_questions(instruction, source)
if not ready:
    raise RuntimeError(f"题目生成或审查失败：{reason}")

# 每个图像对/内容版本使用独立目录：已有同名辅助图会被复用。
aux_dir = Path(__file__).resolve().parent / "evaluation_cache" / uuid4().hex
result, success, reason = judge.judge_one_pair(
    instruction=instruction,
    src_path=source,
    tgt_path=target,
    auxiliary_image_dir=str(aux_dir),
    question_infos=questions,  # 必填；judge_one_pair 不会自动出题
    Q_threshold=6.0,
    C_threshold=7.0,
    E_threshold=7.0,
    P_threshold=7.0,
    photo_format="jpeg",
    jpeg_quality=90,
    auxiliary_tools=None,     # None：默认六张；[]：不使用辅助图
)
if not success or result is None:
    raise RuntimeError(f"评估失败：{reason}")

print(result["score"])       # 例如 {"Q": True, "C": True, "E": 0.8, "P": 0.9}
print(result["rating"])      # ((Q最大缺口, Q缺口之和), C缺口之和, E, P)
for answer in result["results"]:
    print(answer["question_index"], answer["quality_score"], answer["reasoning"])
```

如果保留原仓库布局，不复制源码，则将上例 `sys.path.insert` 的目录改为 clone 下的 `src/verifier_skill_refinement/sampling_and_filter`，import 语句不变：

```python
sys.path.insert(0, "/absolute/path/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter")
from rubric_learning_v10.src import SimpleJudgeOnePair
# 等价的具体模块入口：
# from rubric_learning_v10.src.orchestrator.judge_one_pair import SimpleJudgeOnePair
```

当前没有为 v10 配置独立的 pip 安装包；不要假设 `pip install rubric_learning_v10` 或 `pip install -e .` 可用。上面的包父目录也可以通过 `PYTHONPATH` 配置。对于第三方程序，推荐带 `rubric_learning_v10` 前缀的导入，避免 `from src import ...` 命中其他项目的同名包。

### 4. 返回值及复用边界

- `(result, success, reason)` 中的 `success=True` 只表示评估完成，不代表图片合格；失败时先处理 `reason`，不要读取空结果。
- `score.Q`：全部题目是否都达到 Q 阈值；`score.C`：标记 `correctness=True` 的题目是否都达到 C 阈值。两者是布尔值，不是数值总分。
- `score.E`、`score.P`：分别取编辑质量题、保留质量题的平均分后除以 10，范围为 0–1；没有对应题目时为 `None`。每道题的 `quality_score` 范围为 0–10。
- `score` 不包含 E/P 的逐项通过标记。若要按全部四道门槛决定是否合格，需使用相同阈值重新聚合，见下例；不能用均分达标代替所有子项达标。
- `rating` 是用于比较的结构化结果，不是单一总分。`answer_review.passed` 在 Simple 模式固定为 `None`，因为没有进行答案审查。
- 相同原图和相同指令的多个 target 应共用 `generate_questions()` 返回的题目，可由调用方保存并再次传入；原图内容或指令改变时重新出题。每个 target 使用独立辅助图目录，替换图片内容后不要复用旧缓存目录。
- 辅助工具可选 `chroma_change`、`overlay_brightness`、`canny_overlay`、`overlay_color`、`diff_heatmap`、`canny_black`。不生成目标图；调用方提供的 source 和 target 都必须是已存在的图片文件，辅助图目录必须可写。

```python
from rubric_learning_v10.src.orchestrator.rubric_aggregator import RubricAggregator

aggregator = RubricAggregator(
    Q_threshold=6.0, C_threshold=7.0, E_threshold=7.0, P_threshold=7.0,
)
layers = aggregator.cep_aggregate(result["results"])
qualified = all(layers[name]["qualified"] for name in ("Q", "C", "E", "P"))
print("全部门槛通过：", qualified)
```

这里直接调用 `SimpleJudgeOnePair`，阈值就是传入值。`run_one_sample()` 是另一层候选评估入口，其单候选 E/P=8 规则不适用于上述直接调用示例。
