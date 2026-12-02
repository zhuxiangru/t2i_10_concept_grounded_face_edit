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
| [Full/Simple 评分错判复核](docs/SCORING_PROMPT_MODEL_COMPARISON_20261201.md) | 人工缺陷依据、六模型 Simple＋8 图全题表、四种条件提示词修改前后对照与边界 |
| [提示词更新前人工复核](docs/manual_review.html) | 更新前的四种设置、评审模型票数及逐题回答 |
| [共享指南加强前评分基线](docs/rubric_prompt_before_5models.html) | 五模型旧规则，19/20 条件成功，418 个分数；区别于更早的 manual_review |
| [提示词修改前后逐题对照](docs/rubric_prompt_before_after_comparison_5models.html) | 五模型旧→新分数及本轮回答 |
| [提示词更新后（五模型）](docs/rubric_prompt_after_5models.html) | 新规则五模型，20 个条件、440 个分数及 Full 初次回答，未运行语义复审 |
| [提示词更新后（六模型）](docs/rubric_prompt_after_6models.html) | 增加 Qwen 3.8 27B，24 个条件、528 个分数及 Full 初次回答，未运行语义复审 |
| [GPT-6-Astra 与人工逐题复核](docs/gpt6_vs_manual_visual_review.html) | gen1 的逐题人工目视判断，以及 GPT-6 对原模型分数的接受/反对理由 |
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

### 3. 外部程序怎样调用

外部使用分两种目的：

- **筛数据**：只收 Q/C/E/P 四项都达标的图，用 best_qualified。
- **做 reward/偏好比较**：即使候选都不达标，也比较相对质量，用 best 和每张图的 rating。

一次多候选评估就会同时返回这两种结果，不需要为两个目的各跑一遍。以下代码可保存为 evaluate.py；把图片路径、指令和模型别名换成自己的。

```python
import sys
from pathlib import Path

# vendor/ 是前文复制出的 rubric_learning_v10 包所在目录。
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
from rubric_learning_v10.src.orchestrator.run_one_sample import run_one_sample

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
    Q_threshold=6.0,
    C_threshold=7.0,
    E_threshold=7.0,
    P_threshold=7.0,
    # 用途一：数据筛选。允许速度慢，花费高，额外的6张亮度、色差、热力等参考图辅助判断。
    # auxiliary_tools=[
    #     "chroma_change", "overlay_brightness", "canny_overlay",
    #     "overlay_color", "diff_heatmap", "canny_black",
    # ],
    # 用途二：reward/偏好比较。速度快，花费低，可以稍微损失一点精度。该值为空列表，也就是不传入额外的6张亮度、色差、热力等参考图，只根据输入图、输出图判断
    auxiliary_tools=[],
)
if not success:
    raise RuntimeError(reason)  # 运行/API 失败，不代表图片不合格

# 看每张图的分数和逐题分数。
for i, item in enumerate(result["results"]):
    if not item or item.get("error"):
        print(i, "评估失败", item.get("error") if item else "")
        continue
    print(i, "Q/C/E/P:", item["score"])
    print(i, "逐题分数:", [answer["quality_score"] for answer in item["results"]])
    print(i, "偏好比较用 rating:", item["rating"])

# 用途一：数据筛选。只收全部门槛通过的并列最优图。
qualified_paths = [targets[i] for i in result["best_qualified"]]
print("可收录:", qualified_paths)

# 用途二：reward/偏好比较。选择所有成功评分候选中的相对最优图。
reward_paths = [targets[i] for i in result["best"]]
print("相对最优:", reward_paths)
```

如果返回 best=[1]、best_qualified=[]，意思是第二张相对最好，但没有图达到入库要求。并列最优会全部返回；编号对应 targets 的原顺序，不是完整排名。success=True 表示评估正常完成，不保证有合格图。

**筛数据用 best_qualified；reward 比较用 best 和 rating。** 前者要求四项门槛都通过；后者保留未达标图，用来比较谁相对更好。两种结果来自同一次评估。

只有一张 target 时，run_one_sample 自动把 E/P 门槛提高到 8 分；两张及以上使用传入值。Q/C 始终使用传入值。

### 3.1 只生成问题：数据筛选和训练评分都可以复用

**只出题时，Full 和 Simple 都会调用 question_review_engine。** 两者的区别在后面的回答阶段，不在出题阶段：

| 使用目的 | 推荐回答类 | 出题时有 review 吗？ | 回答时有 review 吗？ |
| --- | --- | --- | --- |
| 数据筛选，希望检查并修正评分依据 | `FullJudgeOnePair` | 有 | 有，由 `answer_review_engine` 审查，必要时修改答案 |
| 训练时反复评分，希望减少调用开销 | `SimpleJudgeOnePair` | 有 | 没有，回答后直接聚合分数 |

这是推荐用途，不是强制限制。Simple 的分数也能交给 `select_candidates()` 筛数据，Full 的分数也能用于 reward 比较。**Full/Simple 决定是否审查答案；best_qualified/best 决定是否先要求图片合格。** 这两件事分别配置。

Full 和 Simple 的答案提示词现在共用逐题评分指南：先识别题目检查的是要求的变化、明确要求保留的属性，还是画质约束，再按 0-10 分锚点判断。对题目明确要求保留的属性，若确认存在可见且未经允许的变化，最高给 6 分；缺陷应记录在对应题目中，不能用其他方面的成功编辑抵消。两种模式的输出格式及答案审查流程仍按上表区分。提示词位于 `src/orchestrator/atomic_answers_generator.py`，单样本逐题对比见上方文档链接；以人工指出的缺陷检查惩罚是否到位，不以均分升降判断准确率。归档重跑仅含初次评分，不能等同完整 Full 审查流程的效果。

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
from rubric_learning_v10.src.orchestrator.preference import preferred_indices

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
        Q_threshold=6.0, C_threshold=7.0,
        E_threshold=7.0, P_threshold=7.0,
        auxiliary_tools=[],  # 明确不发送辅助图；需要时传入六个工具名
    )
    if not success:
        raise RuntimeError(f"候选 {i} 评估失败：{reason}")
    pairs[i] = pair

if purpose == "filter":
    selection = select_candidates(
        pairs, Q_threshold=6.0, C_threshold=7.0,
        E_threshold=7.0, P_threshold=7.0,
    )
    print("可收录的最优图：", [targets[i] for i in selection["best_qualified"]])
    # 若项目要求答案审查必须通过，另检查 pairs[i]["answer_review"]["passed"]。
else:
    ratings = {i: pair["rating"] for i, pair in pairs.items()}
    print("每张图的比较信息：", ratings)
    print("相对最优图：", [targets[i] for i in preferred_indices(ratings)])
```

- 数据筛选这条路径会审查答案，但 Full 达到修改上限后仍可能用最后答案打分。因此 `success=True` 不等于答案审查通过；审查结果在 `answer_review.passed`，它与 Q/C/E/P 门槛是两个不同判断。需要严格审查通过的项目，应在筛选前额外检查这个字段。
- 训练评分这条路径省去了答案 review 和后续修改调用，但保留请求失败/格式错误的客户端重试。它以减少审查纠错机会来降低开销；实际耗时和准确率变化需要在自己的样本上验证。Simple 接收 `answer_review_engine` 也不会启用答案 review。
- 题目可供同一原图、同一指令的多个候选和多轮训练复用。原图内容或指令发生变化后重新出题；不要只按文件名判断内容是否相同。
- 上例直接调用单图接口和筛选函数，所以 E/P 始终使用显式传入的 7 分，不应用 `run_one_sample()` 的单候选 8 分特例。reward 的比较信息不是单个数值总分，详细比较规则见后面的 B 部分。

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
    Q_threshold=6.0, C_threshold=7.0,
    E_threshold=7.0, P_threshold=7.0,
    auxiliary_tools=[
        "chroma_change", "overlay_brightness", "canny_overlay",   
        "overlay_color", "diff_heatmap", "canny_black",
    ],
)
if not success:
    raise RuntimeError(reason)
print(pair["score"])    # Q/C 是否达标；E/P 平均分（0–1）
print(pair["rating"])   # 用于 reward/偏好比较
print(pair["results"])  # 每题分数（0–10）、观察和理由
```

单对调用只评分，不决定是否入库，也不比较其他图。需要筛选或比较多张候选时，使用上面的 run_one_sample。

### 5. 已有评分怎样重算

如果已经保存了逐题评分，无需再次调用模型：

```python
from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates
from rubric_learning_v10.src.orchestrator.preference import preferred_indices

# pair_results 是按原候选顺序保存的单图评估结果列表。
# 严格筛选：内部检查 Q/C/E/P 每一道对应题目的分数。
single = len(pair_results) == 1
selection = select_candidates(
    dict(enumerate(pair_results)),
    Q_threshold=6.0, C_threshold=7.0,
    E_threshold=8.0 if single else 7.0,
    P_threshold=8.0 if single else 7.0,
)
print("可收录的并列最优:", selection["best_qualified"])

# reward 比较：不要求候选先通过门槛。
ratings = {
    i: item["rating"]
    for i, item in enumerate(pair_results)
    if item and not item.get("error") and item.get("rating") is not None
}
print("相对最优:", preferred_indices(ratings))
```

select_candidates 需要每道题的原始分数，因为均分可能掩盖某道低分题；preferred_indices 只按分层偏好规则比较，不执行入库门槛。

### 数据筛选规则

run_one_sample 先排除运行失败或没有逐题答案的候选，再检查：

1. Q：每道题都达到 Q_threshold。
2. C：每道 correctness=True 的题都达到 C_threshold；没有 C 题时该项通过。
3. E/P：各自标记的每一道题都达到对应门槛；缺少 E 或 P 题时该项不通过。
4. 只在全部通过者中应用下文的偏好规则，得到 best_qualified。

best_qualified 是原候选编号中的并列最优列表，不是完整排名。best 是所有成功评分候选中的相对最优，可能包含不合格图。筛选数据只使用 best_qualified。

直接调用 SimpleJudgeOnePair 或 select_candidates 时，E/P 阈值就是传入值；单候选自动提高到 8 分的规则只由 run_one_sample 实施。

### B. reward：几张图都不完美时，怎样比较谁更好

这里的用途是：**给同一条指令生成几张图，比较哪张更好，即使它们都没达到数据入库要求。**

例如，三张图都没把手画好，数据筛选可以全部拒绝；但比较时仍可以选出问题相对最小的一张。代码分两步：

- `RubricAggregator.rating()`：根据每道题的分数，算出后面比较需要的信息。
- `preferred_indices()`：比较这些信息，返回最好的一张或并列最好的几张。

**当前没有一个“总分 = 多少”的 reward 函数。** 返回的是比较所需的信息和胜出图的编号。如果训练程序要求每张图必须有一个数值 reward，需要另外定义转换方法，不能把这些信息直接相加。

#### 先弄清楚：Q、C、E、P 不是四道独立的题

每张图会回答同一套题，每道题得到 0～10 分：

- **Q 看全部题目**：是否有哪道题低于基本要求？下面默认每题至少 **6 分**。
- **C 看“编辑做对了没有”的题**：下面默认这些题每题至少 **7 分**。
- **E 看编辑区域质量题的平均分**。
- **P 看应该保留的内容是否保持不变的题，其平均分是多少**。

一道题可以同时用于 C、E、P 中的多项，但一定参与 Q。`score.Q`、`score.C` 返回的是通过/不通过，不是“Q 得了 7 分、C 得了 8 分”。下文说“C 题 6～7 分”，指的是用于 C 判断的那些题目的实际分数。

下面例子统一使用 Q=6、C=7 的门槛。E/P 为了便于阅读写成 **0～10 分的平均分**；代码返回时会除以 10，例如表里的 E=7.8 对应 `score.E=0.78`。

#### 第一步：有没有题低于 6 分？先把最严重的问题比清楚

先比较每张图**最低的题目分数**，最低分更高的优先。如果最低分相同，再比较所有低于 6 分的题，一共还差多少分才到 6；总共差得少的优先。高分题不能抵消低分题。

**例 1：几张图都有题低于 6 分，甚至所有题都低于 6 分。**

| 候选图 | 同三道题的分数 | 最低分 | 低于 6 分的部分合计还差多少 |
| --- | --- | ---: | ---: |
| A | 3、5、5 | 3 | 3+1+1=5 |
| B | 4、4、4 | 4 | 2+2+2=6 |
| C | 4、5、5 | 4 | 2+1+1=4 |

比较过程：

1. A 最低只有 3 分，先淘汰。虽然 B 的总差分比 A 多，但这里**先救最差的一项**。
2. B、C 的最低分都是 4，再比总差分：C 差 4 分，B 差 6 分，所以 **C 胜出**。
3. C 仍有题低于 6 分，比较到这里就结束，**不再用 C/E/P 决定胜负**。

如果再加入 D，三题得分为 5、4、5，那么它与 C 都是最低 4 分、总共差 4 分，结果是 **C、D 并列**。即使它们的 E/P 不同，当前规则也不会继续打破这个平局。

如果其中一张图所有题都达到 6 分，它会优先于任何还有题低于 6 分的图。只有留下来的图全部达到 Q 门槛，才进入下一步。

#### 第二步：所有题至少 6 分后，再比较 C 题离 7 分还差多少

只检查 C 题，把每道题不足 7 分的部分相加，合计差得少的优先。7 分以上的部分不加奖励，也不能抵消另一道 C 题的不足。

**例 2：几张图的 C 题都在 6～7 分之间。** 假设其他题都达到 6 分，不影响第一步。

| 候选图 | 同三道 C 题的分数 | 距离每题 7 分，合计还差多少 | 结果 |
| --- | --- | ---: | --- |
| A | 6、6、7 | 1+1+0=2 | 淘汰 |
| B | 6、7、7 | 1+0+0=1 | 留下 |
| C | 7、6、7 | 0+1+0=1 | 留下 |

B 和 C 都比 A 好。B、C 仍有一道 C 题不合格，但它们的差分相同，**这里会继续比较 E/P**。这与第一步不同：有低于 6 分的题时，一旦 Q 的比较打平就停止；Q 已过、C 未过时，C 打平后仍会继续。

假设 B 的 E=8.0、P=8.0，C 的 E=8.1、P=7.0：两者 E 很接近，会一起进入 P 比较，最后 **B 胜出**。它仍然没有通过数据筛选，因为有一道 C 题只有 6 分；“比另一张更好”和“可以入库”是两回事。

如果只有两张图、每张只有一道 C 题，分别得 6.2 和 6.8 分，那么离 7 分分别差 0.8 和 0.2，直接选 **6.8 分的那张**，不用再靠 E/P 打破平局。

#### 第三步：Q/C 都过了，先看 E 是否接近，再用 P 选

**例 3：几张图的所有题都在 7～8 分，C 题也在 7～8 分。**

这时 Q=6 和 C=7 都已满足。在 Q/C 这两步里，7 分和 8 分一样都是通过，**不会因为 C 题从 7 涨到 8 就单独获得额外奖励**。但如果这道题也标记为 E 或 P，它的分数仍会影响对应的 E/P 平均分。

接下来按 E/P 比：

| 候选图 | C 题分数 | E 平均分 | P 平均分 |
| --- | --- | ---: | ---: |
| A | 8、8 | 7.8 | 7.1 |
| B | 7、7 | 7.7 | 7.9 |

这个例子中，C 题与 E/P 题分开列出，所有题都在 7～8 分。A、B 的 E 只差 0.1 分，落在允许的接近范围内；因此两张都留下来比较 P。B 的 P 更高，**B 胜出**，尽管 A 的 C 题分数更高、E 也略高。

如果 E 差距明显，则不能靠 P 补回来。例如：

| 候选图 | E 平均分 | P 平均分 |
| --- | ---: | ---: |
| A | 9.0 | 7.0 |
| B | 7.0 | 10.0 |

这里 E 的接近范围是 1.0 分，只有 E 至少 8.0 的图能留下，所以 **A 胜出**；B 即使 P=10，也已在 E 这一步淘汰。

**“E 接近”具体怎么算？** 对经过 Q/C 比较后留下的图，取 E 分数的第 75 百分位减去第 25 百分位，再把结果限制在 0.2～1.0 分之间。E 距离最高 E 不超过这个数的图，才进入 P 比较。代码用 0～1 分表示 E，所以对应公式是 `epsilon_E = max(0.02, min(IQR(E), 0.10))`。

在这些 E 接近的图里，P 最高者胜出；P 也相同则并列。**这不是把 E 和 P 加起来，也不是先把 E 排第一、只有 E 完全相同才比较 P。**

#### 实际怎么调用

先按前面的 `SimpleJudgeOnePair` 示例完成评分。同一原图和指令的候选必须共用一套题目、同一套评分配置。将每张图返回的 `result` 按顺序放入 `pair_results`，再执行：

```python
from rubric_learning_v10.src.orchestrator.rubric_aggregator import RubricAggregator
from rubric_learning_v10.src.orchestrator.preference import preferred_indices

# pair_results = [result_a, result_b, result_c]
# 也可以直接使用 run_one_sample() 返回的 sample_result["results"]。
scorer = RubricAggregator(Q_threshold=6.0, C_threshold=7.0)
ratings = {}
for index, result in enumerate(pair_results):
    if not result or result.get("error") or not result.get("results"):
        continue  # 请求失败不等于图片很差，应重试或排除。
    ratings[index] = scorer.rating(result["results"])

winners = preferred_indices(ratings)
print("胜出的候选编号：", winners)
# [1] 表示第二张最好；[0, 2] 表示第一、第三张并列最好。
# [] 表示没有任何有效评分。
```

这里不用 `best_qualified` 过滤候选，也不要求 E/P 的每道题先达到入库门槛。`rating()` 负责算数，`preferred_indices()` 负责按照上述步骤比较；如果已经拿到同配置的 `result["rating"]`，也可以直接组成 `ratings`。

想用代码查看每一步所用的数字，可以打印：

```python
for index, rating in ratings.items():
    (q_worst_gap, q_total_gap), c_total_gap, e, p = rating
    print(
        index,
        "Q 最差一题距 6 分还差", q_worst_gap,
        "Q 全部不达标题合计差", q_total_gap,
        "C 全部不达标题距 7 分合计差", c_total_gap,
        "E 平均分", None if e is None else e * 10,
        "P 平均分", None if p is None else p * 10,
    )
```

上面的“6 分、7 分”对应示例门槛；改参数后也应同步修改打印说明。不要自己对 `rating` 做 `sum()` 或 `sorted()`，它们不会执行前面规定的比较步骤。

#### 需要注意的边界，以及怎么改

- **只返回最好的几张，不返回完整排名。** `[0, 2]` 只表示第一、第三张并列最好，不能据此判断其他图之间谁更好。
- **比较范围会影响 E 的接近范围。** 加入或移除候选后，E 的百分位数可能变化。只比较 A/B 时传入 `{0: ratings[0], 1: ratings[1]}`；这个结果描述的是这两张之间的比较，不一定等同于它们在更大集合中的入选情况。
- **缺少 E/P 题时**：如果剩余图中有 E 分数，没有 E 的图会在 E 步骤被排除；如果所有图都没有 E，就跳过 E。没有 P 的图按 P=0 比较。数据筛选则要求 E、P 都有对应题目并达标。
- **要改“先比谁、打平怎么办、E 多接近算接近”**：改 `src/orchestrator/preference.py`。它也被数据筛选调用，修改会影响两种用途；如果只想改变 reward 的规则，就新增一个单独的比较函数。
- **要改“差分怎么算、E/P 怎样取平均”**：改 `src/orchestrator/rubric_aggregator.py` 的 `rating()` 及其调用的计算函数。
- **训练程序要求单个数字 reward 时**：在调用方新增 `reward_adapter.py`，明确怎样把评分或胜负转换为数字。当前没有预设这一转换。例如把赢家记为 1、其他记为 0，是你新增的规则，会丢掉差距大小；不能把这个二值结果称为本接口原本提供的总分。并列赢家之间不要人为制造输赢。

所有规则修改都应保留上述三类案例作为回归测试，避免文档说一种比较方法、代码实际执行另一种。

### C. 修改/扩展应该改哪里

| 要改的行为 | 文件 / 函数 | 影响范围 |
| --- | --- | --- |
| 检查哪些编辑要求、题目文本及其 C/E/P 标记 | `src/orchestrator/atomic_questions_generator.py`、`atomic_questions_type_classifier.py`；由 `atomic_questions_determiner.py` 调度 | 评分依据改变，需要重新出题及评分 |
| Full/Simple 共用评分指南、各自的回答提示词或逐题答案格式 | `src/orchestrator/atomic_answers_generator.py` 的 `_SHARED_SCORING_GUIDE`、`FullAtomicAnswersGenerator`、`SimpleAtomicAnswersGenerator` | 共用指南的修改同时影响两种模式；各自提示词和输出格式需分别检查 |
| Q/C 门槛聚合、E/P 均分、E/P 逐题通过、缺口定义 | `src/orchestrator/rubric_aggregator.py` 的 `cep_aggregate()`、`score()`、`rating()` | 数据筛选和 reward 共用；通常可用已有完整答案重新聚合 |
| E 的 IQR 容差、Q/C/E/P 比较顺序、缺失值和平局 | `src/orchestrator/preference.py` 的 `compute_epsilon_E()`、`preferred_indices()` | 数据选优和 reward 比较共用；只改一个用途时应另建策略函数 |
| `best` / `best_qualified` 的候选集合划分与四项门槛应用 | `src/orchestrator/dataset_selector.py` 的 `select_candidates()` | 统一从逐题评分检查 Q/C/E/P，独立调用也不会漏筛 E/P |
| 完整入口的阈值配置、单候选 E/P=8、候选结果传递 | `src/orchestrator/run_one_sample.py` 的有效阈值及第 4 步 | 直接影响数据入口 `best_qualified`；不改变直接调用 Simple 的阈值 |
| 对外单对图片接口、返回字段 | `src/orchestrator/judge_one_pair.py` 的 `SimpleJudgeOnePair` | 第三方 import 接口；兼顾已有调用方 |
| 标量 reward、PPO/GRPO/DPO 对接 | 第三方新增 `reward_adapter.py` / 训练适配层 | 明确定义与现有结构化评分的转换；本仓库没有现成训练适配器 |

改门槛时优先传参数；改比较策略时新增单独策略并显式选择，避免无意改变数据筛选。为规则修改添加离线测试，至少覆盖 Q 未通过、C 未通过、E/P 单题不达标但均分达标、缺失 E/P、平局、单候选及候选集合变化。比较时记录题目、阈值、模型配置、候选集合和代码版本，以便重算和复核。
