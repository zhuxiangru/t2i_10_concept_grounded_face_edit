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

**怎么调用筛选函数**：把每张候选图的完整评分结果传给 `select_candidates()`，其中要包含每道题的分数。函数会检查 Q、C、E、P 四项门槛，并返回：

- `best`：所有评分成功的候选中，哪些最好，即使它们还不合格。
- `best_qualified`：所有门槛都通过的候选中，哪些最好。做数据筛选时使用这个结果。

必须保留每道题的分数，因为均分达标不代表每道题都达标。例如 E 的两道题分别得 6 分和 10 分，均分是 8 分，但要求每题至少 7 分时，这张图仍然不合格。

`run_one_sample()` 已经包含上述筛选步骤。如果已经保存了候选图的评分结果，也可以直接用下面的代码重新筛选，不需要再次调用模型。只想比较候选优劣、不要求全部门槛通过时，使用下一节的 reward 比较方法。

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
| Simple 回答提示词、逐题答案格式或评分描述 | `src/orchestrator/atomic_answers_generator.py` 的 `SimpleAtomicAnswersGenerator` 及所用提示词 | 改变模型输出；Full 也在同文件，注意区分 |
| Q/C 门槛聚合、E/P 均分、E/P 逐题通过、缺口定义 | `src/orchestrator/rubric_aggregator.py` 的 `cep_aggregate()`、`score()`、`rating()` | 数据筛选和 reward 共用；通常可用已有完整答案重新聚合 |
| E 的 IQR 容差、Q/C/E/P 比较顺序、缺失值和平局 | `src/orchestrator/preference.py` 的 `compute_epsilon_E()`、`preferred_indices()` | 数据选优和 reward 比较共用；只改一个用途时应另建策略函数 |
| `best` / `best_qualified` 的候选集合划分与四项门槛应用 | `src/orchestrator/dataset_selector.py` 的 `select_candidates()` | 统一从逐题评分检查 Q/C/E/P，独立调用也不会漏筛 E/P |
| 完整入口的阈值配置、单候选 E/P=8、候选结果传递 | `src/orchestrator/run_one_sample.py` 的有效阈值及第 4 步 | 直接影响数据入口 `best_qualified`；不改变直接调用 Simple 的阈值 |
| 对外单对图片接口、返回字段 | `src/orchestrator/judge_one_pair.py` 的 `SimpleJudgeOnePair` | 第三方 import 接口；兼顾已有调用方 |
| 标量 reward、PPO/GRPO/DPO 对接 | 第三方新增 `reward_adapter.py` / 训练适配层 | 明确定义与现有结构化评分的转换；本仓库没有现成训练适配器 |

改门槛时优先传参数；改比较策略时新增单独策略并显式选择，避免无意改变数据筛选。为规则修改添加离线测试，至少覆盖 Q 未通过、C 未通过、E/P 单题不达标但均分达标、缺失 E/P、平局、单候选及候选集合变化。比较时记录题目、阈值、模型配置、候选集合和代码版本，以便重算和复核。
