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

## 数据筛选与 reward / 偏好比较：两种不同用法

两种用途都可以用上面的 `SimpleJudgeOnePair` 得到逐题答案，但后续处理不同：

| 用途 | 候选范围 | 使用的结果 | 是否允许最终无候选 |
| --- | --- | --- | --- |
| 数据筛选 | 先剔除运行失败，再要求 Q/C/E/P 全部达标 | `best_qualified`：合格集合中的并列最优索引 | 是，`[]` 表示没有可接收的候选 |
| reward / 偏好比较 | 保留所有评分成功、答案非空的候选，包括不合格候选 | `rating` + `preferred_indices()`：当前集合的并列最优索引 | 没有有效评分时为 `[]`；全部不合格也可以比较 |

比较的前提是**同一原图、同一指令、同一套题目、同一评分配置**。不把不同任务的分数直接混成候选集合；不同任务的题目数量和约束不同，缺口之和也不一定可比。运行/API 失败应重试或剔除，不应当成图片质量低而赋零分。

### A. 数据筛选：怎样得到 best_qualified

`run_one_sample()` 是带出题、候选评分和筛选的完整入口，可使用 Simple 模式：

```python
from rubric_learning_v10.src.orchestrator.run_one_sample import run_one_sample

sample_result, success, reason = run_one_sample(
    sample={
        "uid": "example_001",
        "instruction": instruction,
        "src_path": source,
        "tgt_paths": ["/absolute/path/target_a.png", "/absolute/path/target_b.png"],
    },
    auxiliary_root=Path("evaluation_cache") / uuid4().hex,
    mode="simple",
    question_engine="my-question-model",
    question_review_engine="my-review-model",
    judge_engine="my-answer-model",
    Q_threshold=6.0, C_threshold=7.0,
    E_threshold=7.0, P_threshold=7.0,
)
if not success:
    raise RuntimeError(reason)
best_qualified = sample_result["best_qualified"]
if not best_qualified:
    print("无合格目标图：丢弃或继续生成候选")
else:
    for index in best_qualified:
        print("合格并列最优：", sample_result["tgt_paths"][index])
```

规则按以下顺序执行：

1. 排除有 `error` 或没有逐题答案的候选。
2. Q：每一道题的分数都必须 ≥ `Q_threshold`。
3. C：每一道 `correctness=True` 的题都必须 ≥ `C_threshold`。没有 C 题时当前代码的 `all()` 判定为通过。
4. E/P：各自对应的**每一道题**都必须达到相应阈值，不能只检查均分；没有对应 E 或 P 题时，该层不通过。
5. 在全部达标的集合中，按下文 E 容差 → P 的偏好规则选优，返回全部平局索引。

**单候选特例**：`run_one_sample()` 在 `len(tgt_paths)==1` 时将 E/P 门槛设为 **8.0**，覆盖传入的 E/P 值；两个及以上候选使用传入值。直接调用 `SimpleJudgeOnePair` 没有这个覆盖规则。Q/C 不受该特例影响。

`best_qualified` 是原 `tgt_paths` 的索引列表，不是分数，不是完整排名，也不是全部合格候选列表。并列项保留输入顺序，排在前面不代表质量更好。`best_tgt_index` / `best_tgt_path` 只是第一项的便捷展示；无合格项时为 `None`。正常完成但无人达标时，`success` 仍为 `True`。

**统一筛选入口**：`dataset_selector.select_candidates(candidate_results, ...)` 接收「原候选索引 → 单候选评估结果」，内部从逐题答案计算 rating 并检查全部 Q/C/E/P 门槛。`run_one_sample()` 把所有候选结果与有效阈值传给它，不再预先丢弃不合格候选。因此 `best` 表示全体评分成功候选中的最优，`best_qualified` 表示全部门槛通过者中的最优，两者可能不同；`best` 非空不能作为接收数据的依据。

旧版 `select_candidates(ratings)` 只检查 Q/C，是遗留接口缺陷。仅有 rating 的 E/P 均分无法恢复各题最低分，因此新接口不再接受四元组输入。已有调用方应改传完整单候选结果；只做 reward 比较时继续使用 `preferred_indices(ratings)`。已有答案可直接离线重算筛选，无须再次请求模型：

```python
from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates

# pair_results 与原候选索引对齐，例如 sample_result["results"]。
# 运行失败的元素可用 None 或含 error 的结果表示。
single = len(pair_results) == 1
selection = select_candidates(
    dict(enumerate(pair_results)),
    Q_threshold=6.0, C_threshold=7.0,
    E_threshold=8.0 if single else 7.0,
    P_threshold=8.0 if single else 7.0,
)
best = selection["best"]
best_qualified = selection["best_qualified"]
```

`select_candidates()` 本身始终使用显式传入的阈值；示例主动复现 `run_one_sample()` 的单候选规则。如果项目不需要这个特例，直接为 E/P 传固定阈值即可。

### B. reward：保留未达标样本，比较结构化 rating

当前实现提供的是**结构化 reward / 偏好信号**，没有实现 PPO/GRPO 等训练框架，也没有定义一个可直接用于训练的标量 reward。`result["score"]` 不是总分，`result["rating"]` 也不能直接 `sum()` 或直接当作 Python 元组排序；直接元组排序与这里的偏好规则不同。

`RubricAggregator.rating(answers)` 返回：

```text
((Q_max_gap, Q_sum_gap), C_sum_gap, E, P)
Q_max_gap = max(max(0, Q_threshold - 每题分数))
Q_sum_gap = sum(max(0, Q_threshold - 每题分数))
C_sum_gap = sum(max(0, C_threshold - C题分数))
E、P = 对应题目均分 / 10；缺少对应题目时为 None
```

Q/C 缺口越小越好；达到门槛后缺口归零，不因超过 Q/C 门槛继续奖励。E/P 越大越好，比较时按以下层级处理：

1. 按 `(Q_max_gap, Q_sum_gap)` 字典序取最小值：先比较最严重缺口，再比较总缺口。
2. 若最优候选仍有 Q 缺口（`Q_max_gap > 0`），**立即返回这一层全部平局**，不再比较 C/E/P。
3. Q 全部通过后，保留 `C_sum_gap` 最小的候选；即使最小 C 缺口仍大于零，当前实现也继续比较 E/P。
4. 在剩余候选的有效 E 上计算 `epsilon_E = clip(IQR(E), 0.02, 0.10)`，保留 `E >= max(E) - epsilon_E` 的候选。如果存在有效 E，缺失 E 的候选淘汰；全部缺失 E 时跳过该层。
5. 在 E 近优集合中取 P 最大者；P 缺失按 0 处理，保留全部平局。

因此 E 略低但仍在容差内的候选，可以凭更高 P 胜出。E 容差取决于**经过 Q/C 层之后的当前候选集合**；增加或移除候选可能改变结果。该函数是组内选优器，不是与候选集合无关的两两比较器，也不返回完整排名。

第三方可以复用一次逐题评分，分别生成数据筛选与 reward 结果：

```python
from rubric_learning_v10.src.orchestrator.preference import preferred_indices
from rubric_learning_v10.src.orchestrator.rubric_aggregator import RubricAggregator

# pair_results 来自多次 judge.judge_one_pair()，或 sample_result["results"]。
# 这里不使用 best_qualified 限制候选，不检查图片是否达标。
agg = RubricAggregator(Q_threshold=6.0, C_threshold=7.0)
ratings = {
    index: agg.rating(entry["results"])
    for index, entry in enumerate(pair_results)
    if entry and not entry.get("error") and entry.get("results")
}
winners = preferred_indices(ratings)
print("结构化 reward：", ratings)
print("当前组的并列最优：", winners)

# 仅比较 A/B 时，用只包含这两项的集合；结果只适用于这个二元集合。
if 0 in ratings and 1 in ratings:
    pair_winners = preferred_indices({0: ratings[0], 1: ratings[1]})
    # [0]：A 优；[1]：B 优；[0, 1]：平局。
    print("A/B 偏好：", pair_winners)
```

例如，ratings 为 `{0: ((0, 0), 0, 0.90, 0.70), 1: ((0, 0), 0, 0.89, 0.95)}` 时，两项 E 差距在 0.02 的最小容差内，P 更高的候选 1 胜出。若两项都具有相同的正 Q 缺口，则它们会在 Q 层平局，即使 E/P 不同。

需要训练框架的单值 reward 时，应在第三方新增明确的标量映射函数（例如 `reward_adapter.py`），自行约定值域、缺失值、运行失败、平局与组内归一化；这是额外设计，不能宣称等价于当前分层偏好。若将 `winners` 转为 chosen/rejected，记录生成偏好的候选集合及配置；不要把并列最优彼此标成输赢，也不要据此推导未比较候选的完整排序。

### C. 修改/扩展应该改哪里

| 要改的行为 | 文件 / 函数 | 影响范围 |
| --- | --- | --- |
| 检查哪些编辑要求、题目文本及其 C/E/P 标记 | `src/orchestrator/atomic_questions_generator.py`、`atomic_questions_type_classifier.py`；由 `atomic_questions_determiner.py` 调度 | 评分依据改变，需要重新出题及评分 |
| Simple 回答提示词、逐题答案格式或评分描述 | `src/orchestrator/atomic_answers_generator.py` 的 `SimpleAtomicAnswersGenerator` 及所用提示词 | 改变模型输出；Full 也在同文件，注意区分 |
| Q/C 门槛聚合、E/P 均分、E/P 逐题通过、缺口定义 | `src/orchestrator/rubric_aggregator.py` 的 `cep_aggregate()`、`score()`、`rating()` | 数据筛选和 reward 共用；通常可用已有完整答案重新聚合 |
| E 的 IQR 容差、Q/C/E/P 比较顺序、缺失值和平局 | `src/orchestrator/preference.py` 的 `compute_epsilon_E()`、`preferred_indices()` | 数据选优和 reward 比较共用；只改一个用途时应另建策略函数 |
| `best` / `best_qualified` 的候选集合划分与四项门槛应用 | `src/orchestrator/dataset_selector.py` 的 `select_candidates()` | 统一从逐题评分检查 Q/C/E/P，独立调用也不会漏筛 E/P |
| 完整入口的阈值配置、单候选 E/P=8、候选结果传递 | `src/orchestrator/run_one_sample.py` 的有效阈值及第 4 步 | 直接影响数据入口 `best_qualified`；不改变直接调用 Simple 的阈值 |
| 对外单对图片接口、返回字段 | `src/orchestrator/judge_one_pair.py` 的 `SimpleJudgeOnePair` | 第三方 import 接口；兼顾已有调用方 |
| 标量 reward、PPO/GRPO/DPO 对接 | 第三方新增 `reward_adapter.py` / 训练适配层 | 明确定义与现有结构化评分的转换；本仓库没有现成训练适配器 |

改门槛时优先传参数；改比较策略时新增单独策略并显式选择，避免无意改变数据筛选。为规则修改添加离线测试，至少覆盖 Q 未通过、C 未通过、E/P 单题不达标但均分达标、缺失 E/P、平局、单候选及候选集合变化。比较时记录题目、阈值、模型配置、候选集合和代码版本，以便重算和复核。
