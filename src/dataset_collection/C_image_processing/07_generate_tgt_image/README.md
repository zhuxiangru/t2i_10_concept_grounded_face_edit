# 07：生成候选图、评估与循环补图

## 阅读顺序

| 入口 | 处理内容 | 复用实现 |
|---|---|---|
| [01_generate_questions.py](src/01_generate_questions.py) | 只读 06 的原图与指令，独立生成、审查并持久化题目，无需 tgt | `JudgeOnePair.generate_questions()` |
| [02_collect_and_generate_candidates.py](src/02_collect_and_generate_candidates.py) | 读取 01 出题结果，收集池中候选，补充生成 | [candidate_generator.py](src/candidate_generator.py) 的 `EditTargetImageGenerator` |
| [03_judge_and_select_best.py](src/03_judge_and_select_best.py) | 读取独立题目和候选图，回答、验证并保存最佳图 | [candidate_evaluator.py](src/candidate_evaluator.py) 的 `SelectJudge` |
| [04_loop_generate_until_pass.py](src/04_loop_generate_until_pass.py) | 评估已有候选，未选中时按轮补图再评估 | 文件内的 `GenerateAndSelectLoop`，调用上述生成器和评估器 |

各入口分别管理 JSONL。01/03 保留与 07/02、07/04 及 06/03 一致的函数顺序、通用主干和分段注释，具体出题/回答业务位于 3.3 处理真-差集处。先看各入口 `main()` 的 load → merge → split → filter，再看 3.3 的任务提交与结果写入，最后阅读对应类的方法。

01/02/03/04 都从 `forward_info.summary.instruction` 读取指令，原图字段默认是 `real_image_ref`。01 从 06 读取记录并写入 `question_generation_info`；02 使用 01 输出，因此题目字段随记录进入候选输出。复用、过滤和新处理的记录都会写入输出，延续“不删记录”的约定。出题不检查候选；回答阶段过滤空候选并保留题目字段；04 允许携带已保存题目从空候选开始补图。

## 06/07/08 美学阈值数量统计（2026-11-17）

以下统计从当前 06/04 `outputs/04_judge_and_fix_forward/**/hc_labeled.jsonl` 逐条应用 07/01 的筛选逻辑得到。除 CLIP 与人像美学分外，其余条件保持 07 当前设置：人体可见区域分类通过、人像、短边 ≥512、taxonomy 分类通过、forward verdict 为 pass。分数条件均为大于等于。

每格格式为 `CLIP阈值/人像美学阈值`。当前 06 已使用 CLIP ≥5，因此现有 06/04 产物里 `4/7` 与 `5/7` 的计数相同；若要纳入 CLIP 介于 4 和 5 的记录，需放宽并重跑 06 上游筛选。

### 数据集汇总矩阵：包含 gpt-image-edit-1.5m

| 数据集 | 5.5/7 | 5/7 | 4/7 | 5/6 |
|---|---:|---:|---:|---:|
| Pico | 293 | 605 | 605 | 1,341 |
| imgedit | 11,859 | 34,904 | 34,904 | 64,361 |
| omniedit_original | 14,046 | 15,273 | 15,273 | 17,085 |
| gpt-image-edit-1.5m | 15,342 | 15,342 | 15,342 | 15,386 |
| **合计** | **41,540** | **66,124** | **66,124** | **98,173** |

### 数据集汇总矩阵：不包含 gpt-image-edit-1.5m

| 数据集 | 5.5/7 | 5/7 | 4/7 | 5/6 |
|---|---:|---:|---:|---:|
| Pico | 293 | 605 | 605 | 1,341 |
| imgedit | 11,859 | 34,904 | 34,904 | 64,361 |
| omniedit_original | 14,046 | 15,273 | 15,273 | 17,085 |
| **合计** | **26,198** | **50,782** | **50,782** | **82,787** |

### 各数据集子集明细

| 数据集 / 子集 | 5.5/7 | 5/7 | 4/7 | 5/6 |
|---|---:|---:|---:|---:|
| gpt-image-edit-1.5m / omniedit/complex | 870 | 870 | 870 | 887 |
| gpt-image-edit-1.5m / omniedit/original | 14,151 | 14,151 | 14,151 | 14,173 |
| gpt-image-edit-1.5m / omniedit/rewrite | 311 | 311 | 311 | 315 |
| gpt-image-edit-1.5m / ultraedit | 10 | 10 | 10 | 11 |
| **gpt-image-edit-1.5m 小计** | **15,342** | **15,342** | **15,342** | **15,386** |
| imgedit / action | 2,810 | 22,326 | 22,326 | 48,142 |
| imgedit / add | 784 | 1,024 | 1,024 | 1,230 |
| imgedit / adjust_canny | 5,487 | 7,751 | 7,751 | 10,363 |
| imgedit / background | 0 | 0 | 0 | 0 |
| imgedit / content_memory | 120 | 165 | 165 | 178 |
| imgedit / content_understanding | 119 | 160 | 160 | 184 |
| imgedit / hybrid | 202 | 279 | 279 | 358 |
| imgedit / remove | 667 | 907 | 907 | 1,114 |
| imgedit / replace | 1,212 | 1,709 | 1,709 | 2,118 |
| imgedit / style_transfer | 0 | 0 | 0 | 0 |
| imgedit / version_backtracking | 458 | 583 | 583 | 674 |
| **imgedit 小计** | **11,859** | **34,904** | **34,904** | **64,361** |
| omniedit_original / complex | 2,070 | 2,259 | 2,259 | 2,505 |
| omniedit_original / original | 11,318 | 12,284 | 12,284 | 13,755 |
| omniedit_original / rewrite | 658 | 730 | 730 | 825 |
| **omniedit_original 小计** | **14,046** | **15,273** | **15,273** | **17,085** |
| Pico / multi-turn | 103 | 207 | 207 | 428 |
| Pico / preference | 23 | 66 | 66 | 176 |
| Pico / sft | 167 | 332 | 332 | 737 |
| **Pico 小计** | **293** | **605** | **605** | **1,341** |
| **合计（含 gpt-image-edit-1.5m）** | **41,540** | **66,124** | **66,124** | **98,173** |
| **合计（不含 gpt-image-edit-1.5m）** | **26,198** | **50,782** | **50,782** | **82,787** |

以上是符合 07/01 条件的输入记录数，不是 07 最终生成/选中的目标图数，也不是 08 最终通过反向指令审核的数量。07/08 的实际输出还会受到候选图生成、评估和反向指令审核结果影响。完整统计口径和明细同步记录在 06 与 08 的 README。

## 运行

配置与命令集中在 [scripts/run.sh](scripts/run.sh)。先检查绝对路径、模型、阈值和并发参数，再运行：

```bash
bash /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/scripts/run.sh pico sft
```

也支持 `pico all`、`gie omniedit/original`、`gie all`。每个 subset 默认依序执行全部四步：01 生成问题，02 生成候选图，03 回答验证并选图，04 未选中时循环补图。01 读取 06 输出；之后每阶段使用前一阶段的输出。缺少必需的输入文件时会跳过该 subset。

`run.sh` 第三个参数可指定 `01|02|03|04|all`，省略时默认为 `all`。第二个参数 `all` 表示全部子集，第三个参数 `all` 表示全部阶段，两个参数用空格分开：

```bash
bash scripts/run.sh pico sft 01   # sft 子集，仅出题
bash scripts/run.sh pico all 02   # 全部 pico 子集，仅生成候选图
bash scripts/run.sh pico sft 03   # sft 子集，仅回答验证并选图
bash scripts/run.sh pico sft 04   # sft 子集，仅循环补图
bash scripts/run.sh pico all     # 全部 pico 子集，默认执行 01 → 02 → 03 → 04
bash scripts/run.sh pico all all # 与上一条等价
```

单独运行阶段时使用已有的上游输出，不会自动补跑前置阶段；01 需要 06 输出，02 需要 01 输出，03 需要 01 题目及 02 候选，04 需要 03 输出。也可直接运行对应 Python 入口，参数见各入口的 `--help`。
两步分别使用 QUESTION_WORKERS、ANSWER_WORKERS（默认继承 WORKERS）。题目保存在 outputs/<批次前缀>/01_generate_questions/<数据集>/<子集>/hc_labeled.jsonl，与回答输出分开。题目失败后可重跑 01；回答失败后只需重跑 03。

题目保存在 01_generate_questions；候选 JSONL 沿用原有的 outputs/<批次前缀>/01_collect_and_generate_candidates 路径，以继续复用已有候选并兼容现有下游读取脚本。回答和补图分别写入 03_judge_and_select_best、04_loop_generate_until_pass；旧回答/补图输出目录不会自动搬动。

[scripts/run_online.sh](scripts/run_online.sh) 当前留空。

直接查看入口参数，不执行生成或评分：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image
export PYTHONPATH="/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter${PYTHONPATH:+:$PYTHONPATH}"
python -m src.01_generate_questions --help
python -m src.02_collect_and_generate_candidates --help
python -m src.03_judge_and_select_best --help
python -m src.04_loop_generate_until_pass --help
```

02 用 `--num_gen` 配置候选数量，04 用 `--max_images`、`--num_gen_per_round` 和 `--gen_concurrency` 配置图片总量及补图行为。样本并发由 `--workers` 控制，1 表示串行。

### 多模型随机生成

默认模型池以 `scripts/run.sh` 中的 `EDIT_MODELS` 为准，候选数量默认为 `NUM_GEN=10`。确认池中所有模型已注册后，直接运行 `bash scripts/run.sh pico all` 即可。02 和 04 每生成一张新图都会从池中独立、等概率、有放回地抽取一个模型；也可通过环境变量覆盖配置，例如在 07 目录运行：

```bash
EDIT_MODELS="gpt-image-2,gpt-image-2.5-flare" NUM_GEN=10 \
  bash scripts/run.sh pico all
```

模型名称必须是本地 `src/llm_client/model_registry.py` 可解析、且兼容当前图像编辑客户端的模型。上例模型名来自现有代码配置，实际可用性取决于服务端。重复名称会去重；10 次抽样不保证每个模型都被抽到，也不保证各模型张数相同。单张请求的内部重试沿用抽中的模型；失败图片在重跑补齐时重新抽取。

模型只用 `EDIT_MODELS` 一个变量配置：一个名称用单模型，例如 `EDIT_MODELS="gpt-image-2.5-flare" bash scripts/run.sh pico all`；多个名称用逗号分隔，每张新图随机抽一个。未设置或设为空字符串时使用脚本默认模型池。旧的 `EDIT_MODEL` 配置已移除。直接调用 Python 时，02/04 统一使用 `--models "模型A,模型B,模型C"`，单模型也通过 `--models "模型A"` 指定；不传时默认使用 `gpt-image-2.5-flare`。每张新图的 `gen<N>.prompt.json` 及 `target_image_info.candidates` 会记录实际的 `generation_model`；旧图没有模型记录时保持原样，不推测来源。

模型池模式使用固定的 `generator/mixed_models/` 图片目录；相同目录中的已有图片和已完成记录仍会复用，只有缺失图片才会抽样生成。

新样本的 02 会尝试生成 `gen1` 至 `gen10`；原有可复用池子图会额外加入候选，因此候选总数可能超过 10。生成失败时本次成功图片可能少于 10，失败会记录日志，延续原有断点恢复规则。

01 用 --question_engine、--question_review_engine 和 --max_question_revisions 配置出题。03/04 用 --judge_engine、--answer_review_engine 和 --max_answer_revisions 配置回答，支持 Q/C 阈值、辅助图格式和 JPEG 质量。04 不接受出题参数。实际参数以入口 --help 和运行脚本为准。

## 数据筛选与 RL reward 的目标区别

07 数据筛选与后续 RL reward 面向不同阶段，排序规则不能直接等同。以下记录 07 筛选的目标、经验假设和实现取舍；有关模型总体能力的描述是当前项目依据既有研究和实践形成的工作假设，论文引用时还需补上对应文献和实验范围。

### 07 筛选目标与模型假设

根据既有研究观察，当前文图编辑模型大多能完成指令要求的编辑；欠编辑仍会发生，但相对少见，早期 Qwen 系列是已观察到的例子。更普遍的问题是过编辑，不同模型的严重程度不同。因此，经过模型选型后，07 将候选模型大体能完成指定修改作为候选分布假设，同时仍保留门槛以兜住少数欠编辑和明显失败。该假设不是对每个候选的保证。

人像编辑的最终偏好还包括人脸和整体编辑结果是否美观。按当前目标，“改了该改的、不改不该改的”是实现高质量编辑的约束和手段；既不希望欠编辑，也不希望过编辑。在编辑要求已基本满足且没有欠编辑/过编辑问题的候选之间，人们会更偏好美观的结果。因此，**E（编辑视觉质量/美观度）是最终偏好目标；C（编辑正确性/完成度）和 P（保留质量）是重要边界，E 的偏好应建立在 C/P 足够好的基础上。**由于当前编辑模型通常较少欠改、较容易过改，筛选尤其需要利用 P 区分过编辑程度，倾向保留 P 较高、未经授权改动较少的图。

### 门槛与排序的实现取舍

1. 先用逐题 Q/C/E/P 门槛排除少数欠编辑和明显质量差的候选。当前参数为 Q=5、C/E/P=6；`best_qualified` 还允许恰好一道原子题缺口不超过 1 分，且所有题仍满足 Q 底线，作为评分误差容忍。它不表示该题严格达标。
2. C 门槛刻意不设得过高。当前 VLLM 评分存在偏好明显、夸张编辑而对细微编辑不够敏感的顾虑：夸张编辑可能较容易取得高 C 分，适度细微的编辑反而可能被低估。这与编辑偏好目标有冲突；若把 C 的过滤阈值抬高，可能因评估器偏差过滤掉大量实际合格样本。因此，较低的 C 门槛也承担了保留候选集规模、避免过度筛除的作用。这个顾虑针对的是当前评分器的校准风险，不等于认为 C 不重要。
3. 对通过门槛的候选，pipeline 的偏好目标是先确保基本完成要求，再圈定视觉质量较高的结果，最后在这些候选中尽量减少过编辑。C/P 是 E 偏好成立的条件和质量边界；在现有编辑模型通常已完成 C、而 P 更能区分过编辑的假设下，保留 P 较高的结果，同时最终仍以 E 所表达的人类美观偏好为目标。

当前代码的**实际 selector 顺序**是：最大逐题缺口越小越优先 → 未达标题数越少越优先 → 在这两项并列的候选中保留 E 均分处于最高值 IQR 容差带内者 → 再选 P 均分最高者。`best` 在全部完整评分候选中使用此排序；`best_qualified` 对满足严格条件或单题误差容忍的子集使用同一排序。也就是说，概念目标中的“C/P 质量边界、E 美观偏好、减少过编辑”和代码中的确定性比较顺序相关，但不是同一句规则；论文描述 pipeline 时应分别陈述目标动机和当前 selector 实现。

### 与 RL reward 的区别

RL reward 面对的是仍在学习的策略输出，不能假设它已经学会完成编辑。Reward 必须持续提供欠编辑、过编辑、非预期改动和视觉质量的比较信号；RL 不一定需要“达到门槛才可入选”的 hard gate，也不应直接复用 07 的单题容忍或候选筛选排序，需要独立定义逐题缺口、目标饱和、维度优先级及组内 advantage。

两者可共享题目语义、C/E/P 维度和逐题评分含义，但候选分布、决策目标和输出用途不同。数据筛选决定哪些现成结果可作为训练数据、其中偏好哪个；RL reward 决定策略输出如何比较以及如何构造训练更新。当前 RL reward 的缺口目标、排序/标量化和 advantage 公式尚未定稿。论文理论讨论见 v10 的 `docs/image-editing-reward-principles.md`。

### 用户原始说明

> 根据现有很多研究发现，现在的文图编辑模型，基本上都能实现编辑效果，欠编辑不达标的情况有，但是少，比如早期的千问系列。问题比较多的是过编辑，几乎所有的模型都存在这个问题，只是成都不同。因此，我们假设通过模型选型，候选编辑模型大多已完成要求的编辑。我们希望人像编辑尽可能要美观，毕竟人类偏好还是喜欢美的人脸和编辑结果。而在实现这个的过程中，改了该改的，不改不该该的，只是实现手段。不管是欠编辑还是过编辑，都是人们不希望的。如果没有欠编辑和过编辑，那么人们就更加青睐美观的。所以我们把E放到最高位置，但是这个E是比较高的C和P的前提下。我们假设C都实现了（现在的模型都倾向于做C改动，不容易欠修改，而容易过修改），因此，我们重点筛选的P要尽可能高。这是筛选pipeline的逻辑。而实现上，首先为了避免少数欠编辑和明显质量差的情况，使用 Q/C/E/P 阈值（当前 Q=5、C/E/P=6）过滤明显不合格结果，并允许一题不超过 1 分的操作性评分容忍。其次，因为现在打分的vllm便好夸张、明显的编辑，对细微的编辑非常不敏感，前者容易得到C的高分，后者容易得到C的低分，这与我们预期是矛盾的，因此要避免C的过滤阈值拉太高导致丢掉太多合格样本，所以我们对C的阈值设定并不高。这一点是从候选集大小的角度考虑的。最后，因为现在编辑模型在过编辑上问题比较突出，因此我们对P选择保留情况最好的，得分高的。但是我们的最终目标还是E，因此先剔除不合格的，再提出C不满足的，圈出一些质量较高的，之后再选出过编辑问题程度最轻的。总结一下：我们目标是在基本完成编辑要求的候选中，优先选视觉质量更好的结果；C 和 P 是重要质量边界，E 表达人像编辑整体的美观度偏好。做法是通过门槛后，当前 selector 按最大逐题缺口、未达标题数、E 均分容差组、P 均分的顺序选图。

## 输出与恢复

- `question_generation_info`：独立题目、审查状态、原图/指令、出题配置和交互记录；ready 才可用于回答。
- `target_image_info.candidates`：有序候选列表，每项保留 `image_id` 和 `image_path`。
- `select_edited_image_info`：完整题目 `question_infos`、候选评分 `results`、交互 `interactions`，以及 `judged_candidates` 和 `selected`。
- `loop_edited_image_info`：04 的累计轮数、轮次记录及待补图片编号。

`accepted` 表示选中；`exhausted` 表示正常未选中；`error` 表示运行失败。评估器返回 `(result, passed, reason)`，正常未选中时 `passed=True`。评估入口调用次数按样本统计，不等于模型 API 请求次数。

题目生成每完成一条立即 flush/fsync，并用原子恢复备份保护重跑时的历史记录。已通过审查且原图、指令、出题配置一致的题目直接复用；失败或条件变化的题目重新生成，不依赖候选数量、图片或回答状态。01 直接调用 `JudgeOnePair.generate_questions()`。

回答阶段通过 --questions_file 按 uid 读取题目，缺失、失败或原图/指令不匹配时记录 error，不会现场重新出题。旧调用不传该参数时，可复用输入或历史 select_edited_image_info 中已保存的有效题目。历史问题数据没有自动迁移到独立题目文件。

回答阶段仅将状态为 `accepted` 或 `exhausted` 且当前候选路径全部已评估的记录视为完成；正常未选中的图片无需重复评分。`error` 会在续跑时进入处理，复用已有成功结果并重试失败候选。需要全新评估时使用不含旧评分的输入和独立输出/扫描目录。

04 的 `--max_images` 是每条 case 的候选图片总数上限，包含 03 传入的已有候选，默认 20。每次补图只生成填满剩余额度的数量。达到上限仍未选中时，记录为 `loop_edited_image_info.final_status="exhausted"`，并写入 `pipeline_drop`（阶段、原因和上限）；带此标记的 exhausted 是终态，04 重跑会直接复用且不再补图。没有 `pipeline_drop` 的旧 exhausted 记录仍可续跑。`error` 会重试失败评估，并继续未完成的补图；08 识别 `pipeline_drop`，保留该记录但不生成反向指令。

例如从 10 张候选增加到 20 张，answers 复用题目和前 10 张成功答案，只回答新增图片。问题生成阶段不需要重跑。单条回答过程被中断时，未落盘的答案需要重试，但独立题目文件不会丢失。

图片复用按路径识别，不检查同一路径的文件内容变化。修改回答模型或阈值后需要全新评估时，应使用不含旧评分的输入、独立回答输出和扫描目录，可以继续指定原题目文件。不要让多个进程写同一个输出文件。

## 图片与辅助图目录

以 pico/sft、默认生成轮次为例：

```text
/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/<uid>/gen1.png
/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_auxiliary_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/<uid>/00_gen1/
```

`--auxiliary_root` 指定到 `png/`，评估器追加 `<uid>/`。逐候选 checkpoint 模式下，每个候选在其下的独立子目录中保存辅助图，避免分次评估时目录冲突；结果和交互统一写入 JSONL。

04 的补图及辅助图使用独立的 `loop/png/`。运行脚本始终使用固定的输出 JSONL、图片池及扫描目录。不要让多个进程同时写入相同的输出文件和样本辅助图目录。

每条样本完成后由主线程写入正式 JSONL；样本未完成时，通过下面的候选 checkpoint 保存已完成评分，已生成图片也可在重跑时复用。

03/04 还会将每张已成功评估的候选立即追加到 `<output_file>.candidate_checkpoint.jsonl` 并同步到磁盘。重跑时会按 uid、候选路径、题目和评估配置复用这些结果，只重试没有成功保存的候选；整条记录写入正式 JSONL 后清理对应 checkpoint。checkpoint 是运行恢复文件，不是下游输入文件；运行期间不要手动编辑或让多个进程共用同一输出路径。

## 文档与验证

- [后处理实验方案](docs/pixel_level_editing_baseline.md)：尚未接入生成流程，不代表已有真实数据效果。
- [历史文档与测试](_archive/documentation_and_tests/README.md)：旧 README、配置说明、问题清单、尺寸变更记录、数据统计及旧测试。
- [_archive/pool_migration](_archive/pool_migration/)：旧图片池迁移工具。
- [_archive/outputs](_archive/outputs/)：旧筛选输出及图片池迁移、校验和删除记录。
- [_archive/simple_generate](_archive/simple_generate/)：旧独立生成脚本及说明。

旧测试使用 mock 并依赖旧接口，已经归档，不作为当前测试入口。拆分阶段的离线回归位于 tests/test_question_answer_stages.py，可运行 python -m unittest discover -s tests -p test_question_answer_stages.py；测试使用临时文件和模拟模型，不发起真实请求。检查参数可运行上述 `--help`，检查运行脚本语法可用 `bash -n`，两者均不发起模型请求。
# 07 目标图生成

## 06/04 Review 模型统计

06/04 默认 review 组合已更新为 `gpt-6-sol,MiniMax-M3.1-Flash,deepseek-v4.1-flash`。校准集结果：MiniMax `16/16`、DeepSeek `14/16`、Gemini-3.8 `16/16`、Qwen `16/16`；中位耗时分别为 `10.2s`、`9.2s`、`11.1s`、`22.0s`。完整统计见 [FORWARD_REVIEWER_MODEL_BENCHMARK_20261107.md](../../verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/docs/FORWARD_REVIEWER_MODEL_BENCHMARK_20261107.md)。

### 06 forward Judge：2026-11-09 定向 100 条复判

从历史 Sonnet/MiniMax 分歧集中按临时脚本确定性顺序取前 100 条，以相同原图、指令和 Judge prompt 复判。正式 MiniMax 的原有结果为通过 98、不通过 2；各模型与该正式结果的一致数 / 本轮通过数 / 不通过数如下：

| 模型 | 本轮通过 | 本轮不通过 | 与正式 MiniMax 一致 |
|---|---:|---:|---:|
| MiniMax-M3.1-Flash（正式结果） | 98 | 2 | 基线 |
| DeepSeek V4.1 Flash 1017 | 94 | 6 | 94/100（94%） |
| Qwen 3.8 Flash | 99 | 1 | 99/100（99%） |
| Gemini 3.8 Flash | 97 | 3 | 97/100（97%） |
| Gemini 4 Argon | 92 | 8 | 92/100（92%） |
| GPT-6-sol | 94 | 6 | 94/100（94%） |

这是定向抽取的分歧样本，一致率不是人工准确率，也没有直接评估 07 的出题或答案审查 prompt。MiniMax 正式结果保留。逐条图像、理由和数据见 06 的 [100 条对照页](../06_match_src_image_instruction/outputs/manual/sonnet_minimax_reaudit_20261109/rerun_disagreements_20261109/all_models_100_review.html)；完整限制见 06 README。

### 04 分片运行（omniedit_original）

先合并 03 分片，再准备 04 分片。准备和运行期间不要同时运行该子集的普通 04，
也不要改写正式 03/04 文件。模型、阈值、并发和补图参数直接在 `scripts/run_04_sharded.sh` 顶部配置；
参数通过环境变量传给执行器，优先于 `run.sh` 的默认值。

```bash
# 只准备数据，不调用模型；按 UID 固定分成 15 片。
bash scripts/run_04_sharded.sh omniedit_original original prepare 15
# 在不同终端运行不同片号；失败后原命令续跑。
bash scripts/run_04_sharded.sh omniedit_original original 04 01 15
bash scripts/run_04_sharded.sh omniedit_original original 04 15 15
bash scripts/run_04_sharded.sh omniedit_original original status
# 全部分片验证通过后，按 UID 合并并备份正式输出。
bash scripts/run_04_sharded.sh omniedit_original original merge
```

`prepare` 分配全部正式 03 记录，因此显示的分片行数包含可复用和前置筛除记录，
不等于需要生成图片的数量。已有 04 结果、`.resume.jsonl` 和逐候选 checkpoint
同步分配到对应分片，运行时沿用 04 的筛选和恢复逻辑。每片写独立结果文件；
图片仍按 UID 存入原图片池。不同片号可并行，同片号有锁避免重复启动。
合并要求所有输入 UID 均有终态结果，error 或缺失记录会阻止合并。
`SHARD_WORK_ROOT` 可指定新批次目录；已合并批次不能继续写入。
当前入口支持 omniedit_original 的 original、rewrite、complex。

### 全量选择审计与更新

`python -u scripts/audit_selection.py --report-dir outputs/selection_audit_current`
扫描 gie、omniedit_original、pico、imgedit 的 03/04 正式文件和当前分片；
排除 `.pre_` 历史目录，不读取 checkpoint、resume 或备份作为正式结果。
`--formal-only` 只扫描正式结果。审计不调用模型，不修改输入 JSONL。
按 Q=5、C/E/P=6、单题缺口≤1且不低于Q的规则重算，保留缺失维度兼容。
整数评分下单题豁免就是最多一道题为5分；小数分数沿用现有缺口规则。
源图 CLIP<5.5 或人像美学<7单独计数，不替代候选评分；缺评分不能推断合格。

`summary.json` 是逐文件统计，`*.changes.jsonl` 是变化记录及候选评分。
正式文件、03/04、分片中可能重复出现同一UID，不能将这些次数作为去重样本数。
完成且输入稳定后，用同一份报告执行更新：

```bash
python scripts/apply_selection_audit.py outputs/selection_audit_current/summary.json
```

更新前检查审计完整性、文件签名和分片运行锁，仅修改报告列出的选择变化记录。
备份为输入旁的 `.audit_backup_时间戳`；更新日志为 `applied.jsonl`。
同步 best、best_qualified、selected、best_tgt_path及评分汇总，保留既有运行错误。
仅更新选择而未改变分片成员时，同步相关manifest中完全匹配的输入/输出文件签名。
请勿在更新期间启动新的03/04任务。若输入已变化，先重新审计；不要复用旧报告强行更新。
