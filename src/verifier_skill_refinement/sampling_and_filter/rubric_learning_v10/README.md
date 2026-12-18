> 当前选择规则：Q=5、C=6、E=6、P=6；D（最大缺口）→ N（缺口题数）→ E 的 IQR 邻域 → P。详见 [确定性选择算法](docs/CANDIDATE_SELECTION.md)。

# rubric_learning_v10

根据 instruction/source 按四方面生成原子问题，先审查内容、再固定正文审查标注。
每阶段维护待检查/已确认集合；已确认项冻结，后续只修正待检查项。
通过或达到各阶段修改上限后，用最后题目和标注评审所有候选 target，并保存 review 状态。
逐题标注 C/E/P 用途，修改与保留的具体要求写在题目描述中。
Judge 接收两张原图和选定的辅助图，一次返回全部题目的定位、观察、推理和逐题分数。

结果中的字段要区分三层：逐题 `quality_score` 是模型对单题的 0–10 分；`score` 是展示 Q/C/E/P 质量汇总；保存的 `rating` 是数据筛选排序用的 `(D,N,E,P)` 四元组。RL reward 使用另一套内部排序键 `(最大缺口, 有缺口题数, 缺口总和)`，既不读取 `score` 汇总，也不读取保存的四元组 `rating`。它只从逐题 `quality_score` 和统一 reward target 计算这个键。各字段和两套排序规则见下文。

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
| [Full/Simple 评分错判复核](docs/SCORING_PROMPT_MODEL_COMPARISON_20261201.md) | 人工缺陷依据、六模型 Simple＋8 图全题表、四种条件提示词修改前后对照与边界 |
| [提示词更新前人工复核](docs/manual_review.html) | 更新前的四种设置、评审模型票数及逐题回答 |
| [共享指南加强前评分基线](docs/rubric_prompt_before_5models.html) | 五模型旧规则，19/20 条件成功，418 个分数；区别于更早的 manual_review |
| [提示词修改前后逐题对照](docs/rubric_prompt_before_after_comparison_5models.html) | 五模型旧→新分数及本轮回答 |
| [提示词更新后（五模型）](docs/rubric_prompt_after_5models.html) | 新规则五模型，20 个条件、440 个分数及 Full 初次回答，未运行语义复审 |
| [提示词更新后（六模型）](docs/rubric_prompt_after_6models.html) | 增加 Qwen 3.8 27B，24 个条件、528 个分数及 Full 初次回答，未运行语义复审 |
| [GPT-6-Astra 与人工逐题复核](docs/gpt6_vs_manual_visual_review.html) | gen1 的逐题人工目视判断，以及 GPT-6 对原模型分数的接受/反对理由 |
| [架构与评分](docs/ARCHITECTURE.md) | 类职责、输入输出契约、D/N/E/P 与 IQR |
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

### 3. 外部程序怎样调用

外部使用分两种目的：

- **筛数据**：查看逐题 `quality_score` 和 `score` 的 Q/C/E/P 汇总，按数据筛选门槛判断质量；用 `select_candidates()` 返回 `best` / `best_qualified`。候选优先级按数据筛选 `rating=(D,N,E,P)` 排序。`best_qualified` 最多容忍一道不超过 1 分的缺口，且所有题仍须 Q≥5。
- **做 RL reward**：`select_candidates_rl_reward()` 从逐题 `quality_score` 和统一 reward target 计算 RL 内部排序键 `(maximum_gap, deficient_question_count, total_gap)`，再生成名次 reward。它不使用 `score` 汇总、保存的四元组 `rating`、Q/C/E/P 汇总达标状态、CEP 标签或数据筛选的单题容忍规则。所有完整评分候选都参与，包括整体质量尚未达到数据筛选门槛的候选；并列候选获得相同 reward。

一次多候选评估只需调用一次。`run_one_sample()` 的 `select_candidates_fun_handler` 默认是数据筛选器 `select_candidates()`；训练时可传入 `select_candidates_rl_reward()`，这样训练评分直接走 RL reward 规则。以下代码可保存为 evaluate.py；把图片路径、指令和模型别名换成自己的。

```python
import sys
from pathlib import Path

# vendor/ 是前文复制出的 rubric_learning_v10 包所在目录。
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
from rubric_learning_v10.src.orchestrator.run_one_sample import run_one_sample
from rubric_learning_v10.src.orchestrator.reward_selector import select_candidates_rl_reward

targets = [
    "/absolute/path/target_a.png",
    "/absolute/path/target_b.png",
    "/absolute/path/target_c.png",
]
result, success, reason = run_one_sample(
    sample={
        "uid": "example_001",
        "instruction": "Make the person smile slightly.",
        "src_path": "/absolute/path/source.jpg",
        "tgt_paths": targets,
    },
    auxiliary_root=Path("evaluation_cache/example_001"),
    mode="simple",  # 跳过答案审查；需要答案审查时用 "full"
    question_engine="my-question-model",
    question_review_engine="my-review-model",
    judge_engine="my-answer-model",
    Q_threshold=8.0,
    C_threshold=8.0,
    E_threshold=8.0,
    P_threshold=8.0,
    # 用途一：数据筛选。允许速度慢，花费高，额外的6张亮度、色差、热力等参考图辅助判断。
    # auxiliary_tools=[
    #     "chroma_change", "overlay_brightness", "canny_overlay",
    #     "overlay_color", "diff_heatmap", "canny_black",
    # ],
    # 用途二：reward/偏好比较。速度快，花费低，可以稍微损失一点精度。该值为空列表，也就是不传入额外的6张亮度、色差、热力等参考图，只根据输入图、输出图判断
    auxiliary_tools=[],
    select_candidates_fun_handler=select_candidates_rl_reward,
)
if not success:
    raise RuntimeError(reason)  # 运行/API 失败，不代表图片不合格

# 查看数据筛选用的汇总和 rating；RL reward 使用内部三元组排序键，不是这个 rating。
for i, item in enumerate(result["results"]):
    if not item or item.get("error"):
        print(i, "评估失败", item.get("error") if item else "")
        continue
    print(i, "数据筛选质量汇总 score (Q/C/E/P):", item["score"])
    print(i, "逐题原始分数（供汇总与 rating 计算）:", [answer["quality_score"] for answer in item["results"]])
    print(i, "数据筛选 rating (D, N, E, P；不是 RL 排序键):", item["rating"])

# 训练评分：result["rewards"] 与 targets 顺序一致，每张图一个标量 reward。
print("RL rewards:", result["rewards"])
```

`select_candidates_fun_handler` 默认使用 `select_candidates()` 并返回 `best` / `best_qualified`。训练时传入 `select_candidates_rl_reward()`，`run_one_sample()` 会把 reward 列表放入 `result["rewards"]`；列表与 `sample["tgt_paths"]` 顺序一致。训练入口应将 Q/C/E/P_threshold 都设为 8。数据筛选与 RL reward 使用不同的汇总和比较规则；Full/Simple 只决定答案是否经过审查，不会自动改变选择器。

不论 target 数量多少，run_one_sample 都使用调用方传入的同一组阈值；单张图不另设更高的 E/P 门槛。

### 3.1 只生成问题：数据筛选和训练评分都可以复用

**只出题时，Full 和 Simple 都会调用 question_review_engine。** 两者的区别在后面的回答阶段，不在出题阶段：

| 使用目的 | 推荐回答类 | 出题时有 review 吗？ | 回答时有 review 吗？ |
| --- | --- | --- | --- |
| 数据筛选，希望检查并修正评分依据 | `FullJudgeOnePair` | 有 | 有，由 `answer_review_engine` 审查，必要时修改答案 |
| 训练时反复评分，希望减少调用开销 | `SimpleJudgeOnePair` | 有 | 没有，回答后直接聚合分数 |

这是推荐用途，不是强制限制。Full/Simple 决定答案是否经过审查与修改，不决定下游选择策略。数据筛选查看 `score` 汇总和逐题结果，并由 `select_candidates()` 从逐题结果重算数据筛选 `rating`；训练时使用 `select_candidates_rl_reward()`，由逐题结果计算 RL 内部排序键并生成逐图 reward。两种用途不能共用 `score` 汇总、筛选达标状态或排序规则。

Full 和 Simple 的答案提示词现在共用逐题评分指南：先识别题目检查的是要求的变化、明确要求保留的属性，还是画质约束，再按 0–10 分锚点判断。对题目明确要求保留的属性，若确认存在可见且未经允许的变化，最高给 6 分；缺陷应记录在对应题目中，不能用其他方面的成功编辑抵消。这是逐题 `quality_score`；数据筛选由 `score` 汇总展示质量，并按数据筛选 `rating` 排序；RL reward 则从逐题分数计算自己的内部排序键，不使用前两种汇总或排序规则。两种模式的输出格式及答案审查流程仍按上表区分。提示词位于 `src/orchestrator/atomic_answers_generator.py`，单样本逐题对比见上方文档链接；以人工指出的缺陷检查惩罚是否到位，不以均分升降判断准确率。归档重跑仅含初次评分，不能等同完整 Full 审查流程的效果。

两种用途都可以先只生成一次问题，保存后交给回答程序：

```python
# 沿用上一节的 sys.path 设置；这里不需要目标图。
import json
from pathlib import Path
from rubric_learning_v10.src import FullJudgeOnePair

instruction = "Make the person smile slightly."
source = "/absolute/path/source.jpg"
question_maker = FullJudgeOnePair(
    question_engine="my-question-model",
    question_review_engine="my-review-model",
    max_question_revisions=3,
)
questions, passed, reason = question_maker.generate_questions(instruction, source)
if not passed:
    raise RuntimeError(reason)
Path("questions.json").write_text(json.dumps({
    "instruction": instruction,
    "source": source,
    "question_infos": questions,
}, ensure_ascii=False, indent=2), encoding="utf-8")
```

此调用会完成题目覆盖范围检查、题目内容审查，以及 C/E/P 标注与审查，不会回答目标图的问题。把这里的类换成 `SimpleJudgeOnePair` 也不会跳过审题。`max_question_revisions=0` 只是不再修改题目，仍会做审查；`question_review_engine=None` 使用默认模型，也不表示关闭审查。目前没有公开的“完全不审查、只生成题目”开关。

### 3.2 只回答：按数据筛选或训练评分选择类

先读取已通过审查的题目，然后选择回答方式。以下代码不重新出题，也不重新审题：

```python
import json
from pathlib import Path
from uuid import uuid4
from rubric_learning_v10.src import FullJudgeOnePair, SimpleJudgeOnePair
from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates
from rubric_learning_v10.src.orchestrator.reward_selector import select_candidates_rl_reward

saved = json.loads(Path("questions.json").read_text(encoding="utf-8"))
targets = ["/absolute/path/target_a.png", "/absolute/path/target_b.png"]
purpose = "filter"  # 数据筛选用 filter；训练评分用 reward

if purpose == "filter":
    answerer = FullJudgeOnePair(
        judge_engine="my-answer-model",
        answer_review_engine="my-review-model",
        max_answer_revisions=3,
    )
elif purpose == "reward":
    answerer = SimpleJudgeOnePair(judge_engine="my-answer-model")
else:
    raise ValueError("purpose must be filter or reward")

# 与每次实际图片内容对应的独立辅助图目录，避免复用旧图。
cache = Path("evaluation_cache") / uuid4().hex
pairs = {}
for i, target in enumerate(targets):
    pair, success, reason = answerer.judge_one_pair(
        instruction=saved["instruction"],
        src_path=saved["source"],
        tgt_path=target,
        auxiliary_image_dir=str(cache / str(i)),
        question_infos=saved["question_infos"],
        Q_threshold=5.0, C_threshold=6.0,
        E_threshold=6.0, P_threshold=6.0,
        auxiliary_tools=[],  # 明确不发送辅助图；需要时传入六个工具名
    )
    if not success:
        raise RuntimeError(f"候选 {i} 评估失败：{reason}")
    pairs[i] = pair

if purpose == "filter":
    selection = select_candidates(
        pairs, Q_threshold=5.0, C_threshold=6.0,
        E_threshold=6.0, P_threshold=6.0,
    )
    print("可收录的最优图：", [targets[i] for i in selection["best_qualified"]])
    # 若项目要求答案审查必须通过，另检查 pairs[i]["answer_review"]["passed"]。
else:
    rl_rewards = select_candidates_rl_reward(
        pairs, Q_threshold=8.0, C_threshold=8.0,
        E_threshold=8.0, P_threshold=8.0,
    )
    print("逐图名次 reward：", rl_rewards)
```

- 数据筛选这条路径会审查答案，但 Full 达到修改上限后仍可能用最后答案打分。因此 `success=True` 不等于答案审查通过；审查结果在 `answer_review.passed`，它与 Q/C/E/P 门槛是两个不同判断。需要严格审查通过的项目，应在筛选前额外检查这个字段。
- 训练评分这条路径省去了答案 review 和后续修改调用，但保留请求失败/格式错误的客户端重试。它以减少审查纠错机会来降低开销；实际耗时和准确率变化需要在自己的样本上验证。Simple 接收 `answer_review_engine` 也不会启用答案 review。
- 题目可供同一原图、同一指令的多个候选和多轮训练复用。原图内容或指令发生变化后重新出题；不要只按文件名判断内容是否相同。
- 上例的训练入口将统一 `Q_threshold` reward target 设为 8；C/E/P threshold 关键字仍可传入以兼容旧入口，但 RL 不读取它们。然后将逐题缺口按字典序比较，再把名次映射为每图一个标量 reward，不把三项缺口加权相加。详细规则见后面的 B 部分。

### 4. 只评一对图片并取得逐题分数

如果不需要候选选择，只需一对 source/target，可直接调用 SimpleJudgeOnePair。以下代码沿用上一节配置好的包路径；题目需先生成，同一原图和指令的多个 target 应复用同一套题目。

```python
instruction = "Make the person smile slightly."
source = "/absolute/path/source.jpg"
target = "/absolute/path/target_a.png"

from rubric_learning_v10.src import SimpleJudgeOnePair

judge = SimpleJudgeOnePair(
    question_engine="my-question-model",
    question_review_engine="my-review-model",
    judge_engine="my-answer-model",
)
questions, ready, reason = judge.generate_questions(instruction, source)
if not ready:
    raise RuntimeError(reason)

pair, success, reason = judge.judge_one_pair(
    instruction=instruction,
    src_path=source,
    tgt_path=target,
    auxiliary_image_dir="evaluation_cache/example_001/target_a",
    question_infos=questions,
    Q_threshold=5.0, C_threshold=6.0,
    E_threshold=6.0, P_threshold=6.0,
    auxiliary_tools=[
        "chroma_change", "overlay_brightness", "canny_overlay",   
        "overlay_color", "diff_heatmap", "canny_black",
    ],
)
if not success:
    raise RuntimeError(reason)
print(pair["score"])    # 数据筛选质量汇总：Q/C 达标状态及 E/P 均分（0–1）
print(pair["rating"])   # (D,N,E,P)：最大阈值缺口、缺口题数、E 均值、P 均值
print(pair["results"])  # 逐题原始分数（0–10）、观察和理由；不是 score 汇总或 reward
```

单对调用只评分，不决定是否入库，也不比较其他图。需要筛选或比较多张候选时，使用上面的 run_one_sample。

### 5. 已有评分怎样重算

如果已经保存了逐题评分，无需再次调用模型：

```python
from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates

# pair_results 是按原候选顺序保存的单图评估结果列表。
# 数据筛选：检查 Q/C/E/P 质量门槛及单题容忍；从逐题分数生成筛选结果。
single = len(pair_results) == 1
selection = select_candidates(
    dict(enumerate(pair_results)),
    Q_threshold=5.0, C_threshold=6.0,
    E_threshold=6.0,
    P_threshold=6.0,
)
print("可收录的并列最优:", selection["best_qualified"])

# RL reward：不读取 score 汇总或数据筛选 rating；从逐题结果计算 RL 内部排序键。
rl_rewards = select_candidates_rl_reward(
    {i: item for i, item in enumerate(pair_results)},
    Q_threshold=8.0, C_threshold=8.0,
    E_threshold=8.0, P_threshold=8.0,
)
print("逐图 reward:", rl_rewards)
```

`select_candidates()` 用于数据筛选并返回 `best` / `best_qualified`；`select_candidates_rl_reward()` 返回与候选输入顺序一致的标量名次 reward 列表。两者的阈值默认值不同：数据筛选默认 5/6/6/6，RL reward 默认 8/8/8/8。数据筛选时查看 `score` 质量汇总及逐题状态；selector 实际从逐题答案重算数据筛选 rating，不读取已保存的 `score` 字段。reward 不读取 `score` 汇总或数据筛选 rating，而按下节说明的 RL 内部排序键排序。

### 数据筛选 rating 与 RL 内部排序键

`score` 与 `rating` 是不同字段，不能互换：

- `score` 是面向数据筛选和质量诊断的 Q/C/E/P 汇总。Q 检查所有题是否达到 Q 阈值；C 检查标记为 correctness 的题；E/P 分别是对应题目平均分除以 10，范围为 0–1。它保留维度达标状态和均分，不能作为 RL reward。
- 数据筛选的候选 `rating` 为 `(D, N, E, P)`：D 是单题最大适用阈值缺口（0–10 分），是第一道硬性质量过滤；N 是存在缺口的不同原子题数量，用于在 D 相同的候选中提供有限的边界评分容忍；E/P 是对应题目平均分除以 10。D、N 之后才使用 E 的 IQR 邻域和 P 最高值。缺少 E 或 P 题目时相应值为 `None`。
- RL reward 不使用 `DataSelectionDNEPRatingAggregator.rating()` 返回的 `(D,N,E,P)` 四元组。它对每道题使用统一 reward target，命名计算 `maximum_gap`、`deficient_question_count`、`total_gap`，按三元组升序比较，再把名次映射到 `[0,1]`。它不使用 `score`、筛选资格、CEP 标签、E/P 均分或 `best_qualified` 容忍。
- RL 调用仍接受 C/E/P threshold 关键字以兼容既有入口，但这些参数不会进入 reward 计算；只有统一的 `Q_threshold` 作为 reward target。这样代码和返回值都明确表达 RL 与 DNEP 数据筛选的分离。

### 两个聚合器的代码级示例

数据筛选聚合器先保存有语义的中间量，再返回固定顺序的 `(D,N,E,P)`：

```python
data_rating = DataSelectionDNEPRatingAggregator(
    Q_threshold=5, C_threshold=6, E_threshold=6, P_threshold=6
).rating(rows)
# data_rating == (maximum_threshold_gap, deficient_question_count,
#                 edit_visual_quality_mean, preserve_quality_mean)
```

RL 聚合器使用另一套命名变量：

```python
reward_rating = RewardQuestionGapRatingAggregator(Q_threshold=8).rating(rows)
# reward_rating == (maximum_gap, deficient_question_count, total_gap)
```

前者回答“这个候选集合里的 Top 1 是谁”，后者回答“任意两个候选谁更优”。不要把两个返回值互换。

### 两种方法的数值例子

数据筛选例子使用 `Q=5, C=E=P=6`。假设三个候选的逐题结果已经按适用维度计算出：

| 候选 | D | N | E | P | 选择过程 |
|---|---:|---:|---:|---:|---|
| A | 0 | 0 | 0.82 | 0.70 | D/N 合格，进入 E/P 比较 |
| B | 0 | 0 | 0.80 | 0.90 | D/N 合格，进入 E/P 比较 |
| C | 1 | 1 | 0.95 | 0.99 | D 较差，先被排除 |

A、B 的 D/N 相同。若 E 的 IQR 容差把 A、B 都保留在高位邻域，则最后比较 P，选择 B；C 的 E/P 更高也不能跳过 D 过滤。

RL 例子使用统一 reward target `8`，不使用候选的 C/E/P 标签。三张图的逐题分数为：

| 候选 | 逐题分数 | 缺口 | `(maximum_gap, deficient_question_count, total_gap)` |
|---|---|---|---|
| A | 5, 8, 9 | 3, 0, 0 | `(3, 1, 3)` |
| B | 7, 7, 9 | 1, 1, 0 | `(1, 2, 2)` |
| C | 7, 8, 9 | 1, 0, 0 | `(1, 1, 1)` |

按字典序升序为 `C → B → A`。这只表达任意候选的相对优劣，随后才映射成组内标量 reward；它不会执行 DNEP 的 E IQR 和 P 选择。

### 数据筛选的动机

数据筛选的目标是从一组候选中找出最终 Top 1，而不是把每个候选转换成可独立训练的标量。根据项目对候选分布的工作假设，模型筛选后多数候选已经尝试并基本完成编辑，欠编辑相对少见，过编辑更常见。因此先用 D 排除最严重的单题短板；N 只在 D 相同的候选之间继续收紧，允许极少数边界题受到 MLLM 单题评分误差影响。这样 D、N 先保证留下的候选达到基本质量边界。

在这个候选集合中，E 表达最终的视觉质量和美观偏好。E 采用高位 IQR 邻域，而不是要求一个孤立的最高值，避免单个噪声分数决定结果；最后用 P 选择保留内容最好、过编辑最少的候选。由于评分器可能偏好明显、夸张的编辑而低估细微但适当的编辑，C/E/P 阈值和单题容忍用于挡住明显失败并控制候选保留率，不能把这套动机改写成 RL reward 的排序规则。

完整定义、公式和边界示例见 [候选图选择规范](docs/CANDIDATE_SELECTION.md)。

### 数据筛选与偏好选择规则

当前算法及伪代码详见 [候选图选择规范](docs/CANDIDATE_SELECTION.md)。

1. D 是最大适用阈值缺口，用来先过滤明显不合格候选；D 相同时，N（存在缺口的不同原子题数）越少越优先。同一道原子题即使标记多个维度，只计一道。
2. D、N 过滤后，在剩余候选中保留 E 处于高位 IQR 邻域的一组；再在该组中选择 P 均分最高者。
3. 默认逐题阈值为 Q=5、C=6、E=6、P=6。Q 是硬底线。
4. best 在所有有效评分中按以上顺序选择。best_qualified 在合格子集中使用相同顺序：D=0 为严格达标；仅为缓冲 MLLM 评分误差，也允许恰好一道原子题有不超过 1 分缺口，且全部题仍 Q≥5。该容忍不改变阈值或逐题达标状态，多题不足不容忍；同题多维标记只计一题。
5. 若全体最佳候选有两道未达标题，而另一个候选满足单题误差容忍条件，best 与 best_qualified 可以不同。best_tgt_path/index 仍来自 best_qualified。

E 容差在 D、N 同时最优的集合内计算：IQR 限制在 0.02～0.10（0–10 分尺度为 0.2～1.0）。容差依赖候选集合，不应用普通排序代替。完整公式和边界示例见候选图选择规范。

### C. 修改/扩展应该改哪里

| 要改的行为 | 文件 / 函数 | 影响范围 |
| --- | --- | --- |
| 检查哪些编辑要求、题目文本及其 C/E/P 标记 | `src/orchestrator/atomic_questions_generator.py`、`atomic_questions_type_classifier.py`；由 `atomic_questions_determiner.py` 调度 | 评分依据改变，需要重新出题及评分 |
| Full/Simple 共用评分指南、各自的回答提示词或逐题答案格式 | `src/orchestrator/atomic_answers_generator.py` 的 `_SHARED_SCORING_GUIDE`、`FullAtomicAnswersGenerator`、`SimpleAtomicAnswersGenerator` | 共用指南的修改同时影响两种模式；各自提示词和输出格式需分别检查 |
| Q/C 门槛聚合及 E/P 均分（`score`）；数据筛选排序元组（`rating`） | `src/orchestrator/rubric_aggregator.py` 的 `DataSelectionDNEPRatingAggregator.rating()` 和 `RewardQuestionGapRatingAggregator.rating()` | `score` 用于筛选质量诊断；selector 从逐题答案重算四元组 `rating`，不读取已保存汇总 |
| E 的 IQR 容差、最大缺口/未达标题数/E/P 比较顺序 | `src/orchestrator/dataset_selector.py` 的 `compute_epsilon_E()`、`preferred_indices()` | 只用于当前数据筛选比较；RL reward 使用独立 selector |
| `best` / `best_qualified` 的候选集合划分与四项门槛应用 | `src/orchestrator/dataset_selector.py` 的 `select_candidates()` | 从逐题评分计算 D/N/E/P；全题严格达标或满足单题误差容忍条件的候选进入 best_qualified |
| 完整入口的阈值配置、候选结果传递和选择器注入 | `src/orchestrator/run_one_sample.py` 的 `select_candidates_fun_handler` | 默认调用数据 selector 并传入 Q/C/E/P 阈值；也可传入 RL selector，返回逐图 reward 列表 |
| 对外单对图片接口、返回字段 | `src/orchestrator/judge_one_pair.py` 的 `SimpleJudgeOnePair` | 第三方 import 接口；兼顾已有调用方 |
| RL 内部排序键与名次 reward | `src/orchestrator/reward_selector.py` 的 `select_candidates_rl_reward()` | 不读取 `score` 汇总、数据筛选资格或保存的四元组 `rating`；从逐题答案计算 `maximum_gap`、`deficient_question_count`、`total_gap` 并映射为 `[0,1]` reward；不读取 CEP 标签或 E/P 均分 |

改门槛时优先传参数；改比较策略时新增单独策略并显式选择，避免无意改变数据筛选。为规则修改添加离线测试，至少覆盖 Q 未通过、C 未通过、E/P 单题不达标但均分达标、缺失 E/P、平局、单候选及候选集合变化。比较时记录题目、阈值、模型配置、候选集合和代码版本，以便重算和复核。

## 辅助图提及统计与默认选择建议

对 07/04 结果中的 2,517,583 条逐题回答及评分依据统计了六种辅助图的明确提及频率。色度变化图（`chroma_change`）在 17.77% 的回答中被提及，亮度叠加图（`overlay_brightness`）为 13.14%；其余工具提及率均低于 1%：Canny 边缘叠加 0.66%、差异热力图 0.31%、颜色叠加 0.03%、黑底 Canny 边缘 0.01%。

因此，调用时可以按 token 预算缩减辅助图：默认优先选择提及率最高的前两种，即 `chroma_change` 和 `overlay_brightness`；需要更广的边缘/差异信息时，可选前四种，再加 `canny_overlay` 和 `diff_heatmap`。`overlay_color` 与 `canny_black` 在评分依据中很少被明确引用，可按需省略。此建议依据的是结果中的提及频率，作为节省 token 的选择提示，不代表对工具效果的因果验证。

统计脚本、逐 category/subcategory CSV 与完整分析表见 [07/04 辅助图提及统计](../../../dataset_collection/C_image_processing/07_generate_tgt_image/docs/aux_tool_statistic/aux_tool_mention_distribution.md)。
