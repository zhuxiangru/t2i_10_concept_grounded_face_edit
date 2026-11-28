> 2026-10-21：01 已按原脚本做最小迁移。生成步骤直接运行 `python -m src.01_collect_and_generate_candidates`，参数不变。
> `01` 保留原有 load → merge → split → filter → 生成/写出流程；`candidate_generator.py` 只保存原样迁出的 `_verify_generated_image`、`extract_instruction`、`EditTargetImageGenerator`。
> 三份完整原脚本保存在 `src/old_01_...py`、`src/old_02_...py`、`src/old_03_...py`；02 已建立独立入口并接入评估流程增量评估；03 后续结构尚未调整。

# 07 生成编辑图（generate_tgt_image）

拿 06 定稿的正向指令，在自然图 A 上生成多张候选编辑图 A'，判定后选出最优的一张。

**上游**：`../06_match_src_image_instruction/outputs/03_judge_and_fix_forward/`
**执行粒度**：一个 subset 一次
**产出**：`outputs/<step>/<source_name>/<source_subset>/hc_labeled.jsonl`
（图本身在 `data/generated_image_pool/` 里，记录保存路径、生成提示词溯源和判定结果）

```bash
# 当前脚本默认启用 01；需要 02 时，取消对应命令块的注释。
bash scripts/run.sh pico pico/sft

# 启用 02 命令块后，运行评估
bash scripts/run.sh pico pico/sft

# 调试 rubric 场景：只跑 01，快速生成候选图（不判定）
NUM_GEN=20 bash scripts/run.sh pico pico/sft
# 产出：outputs/01_.../hc_labeled.jsonl（含 target_image_info）
# 候选图：data/generated_image_pool/.../gen<N>.png
# 等 rubric 调好后，注释掉 01 命令块、启用 02，再运行同一命令。

# 跑所有 subset
bash scripts/run.sh pico all
```

---

## 当前代码入口

生成入口为 `src/01_collect_and_generate_candidates.py`，生成逻辑在 `src/candidate_generator.py`。
评估入口为 `src/02_judge_and_select_best.py`，评估适配在 `src/candidate_evaluator.py`。
旧的统一流程入口已删除；循环入口为 `src/03_loop_generate_until_pass.py`，原始 old 脚本仍保留。

## 三步流程

| 步骤 | 做什么 | 调不调外部 API | 产出字段 |
|---|---|---|---|
| `01_collect_and_generate_candidates` | 收集池子图 + 生成 N 张候选图 | gpt-image-2 | `target_image_info` |
| `02_judge_and_select_best` | 判定所有候选图 + 选最高分 | 判定 API | `select_edited_image_info` |
| `03_loop_generate_until_pass` | (可选) 循环生成直到 pass | gpt-image-2 + 判定 API | `loop_edited_image_info` |

## 生成专用提示词（preserve_v1）

01 首次生成和 03 循环扩充共用 `src/generation_prompts.py`。输入仍然是
`forward_info.summary.instruction`，仅在调用图像模型前组装：

```text
原始 instruction（原文保留）
+ 通用保留约束
+ 能明确识别任务时的专项约束
```

通用约束要求：完整完成目标修改，同时保持不相关内容的原始颜色、肤色、色温、
明暗、对比度、光影、纹理、细节、清晰度、构图和几何结构。避免额外全图调色、
磨皮、美化、锐化、降噪和风格转换。任务明确要求改变的属性不受相应保留条款限制；
允许完成任务必需的局部形变、遮挡补全、阴影调整和边界融合。

第一版使用保守的中英文整句规则，仅识别明确的单项改发色、改衣服颜色、微笑、
摘眼镜指令。不用关键词猜测任务：复杂句、多项编辑、否定句或不能确定意图的指令
均使用通用模板。例如“将人物头发修改为粉色”追加发型、发丝和非目标色调保留条款；
“将头发改成粉色并剪短”使用通用模板，不追加锁定头发长度的条款。
不额外读取源图、不增加文本模型调用；图像生成模型照常接收源图。

数据集原始 instruction、上游已有的顶层 `generation_prompt` 字段均不改写。
02/03 判定继续使用原始 instruction。新图的 `target_image_info.candidates` 项增加：

```json
{
  "image_id": "gen1",
  "image_path": ".../gen1.png",
  "generation_prompt": "REQUESTED EDIT:\n...\n\nPRESERVATION REQUIREMENTS:\n...",
  "generation_prompt_version": "preserve_v1",
  "generation_prompt_profile": "hair_color"
}
```

`generation_prompt` 是传给图像客户端的基础提示词；客户端在尺寸/格式校验失败时
仍可能追加技术重试提示。每张新图同时保存 `gen<N>.prompt.json`，供续跑恢复溯源。
已有图若没有该文件，保持没有版本标记，不会被误记为使用新提示词生成。

修改提示词不会强制重新生成已有候选。验证新版本时可以使用独立试验目录：

```bash
GENERATION_RUN=preserve_v1 bash scripts/run.sh pico pico/sft
```

该标签同时隔离图片目录（模型目录下的 `runs/preserve_v1/{round0,loop}/png`）、
JSONL 输出（`outputs/runs/preserve_v1/<step>/...`）及跨 subset 扫描目录。
留空则沿用原有路径和复用行为；标签本身不选择提示词版本。01 仍会收集上游提供的
池子候选，比较新提示词时请按候选上的 `generation_prompt_version` 区分来源。
步骤开关以 `scripts/run.sh` 中实际注释/启用的命令块为准。

相关实验记录：[Pixel-Level Image Editing 后处理 baseline](docs/pixel_level_editing_baseline.md)，包含 GitHub 地址、四组对照设计、掩码条件、评估指标和已知局限；目前尚未接入生成流程。

## 候选收集与选择

**旧逻辑**（已废弃）：
```
池子一 → 判定 → 过了就赢 ✓
  ↓ 没过
池子二 → 判定 → 过了就赢 ✓
  ↓ 没过
生成1 → 判定 → 过了就赢 ✓
  ↓ 没过
生成2 → ...
```

**新逻辑**：
```
收集池子一 + 池子二 + 生成 N 张
    ↓
全部判完
    ↓
评估流程：Q/C 门槛 → E 容差 → P 最高
```

**好处**：
- 不会因为"第一个刚好过线"就停下，能找到更好的图
- 判定和选择分离，调试 rubric 时不用重新生成
- 支持 loop 扩展（03），exhausted 的记录可以再生成几轮

---

## 步骤详解

### **01_collect_and_generate_candidates**

收集两个池子里的现成图及生成目录中的候选，补齐缺少的生成编号（默认 N=10），写进 `target_image_info`。

**两个池子**（找图方式完全不同）：

| 池子 | 内容 | 怎么找 |
|---|---|---|
| `edited_ref` | 数据集自带的编辑图 | 上游 `reuse_info.pools.edited_ref.pool_path` |
| `source_hash` | 之前生成并由上游匹配的图 | 上游 `reuse_info.pools.source_hash.pool_path` |

**产出字段**：
```json
{
  "target_image_info": {
    "candidates": [
      {"image_id": "edited_ref", "image_path": "..."},
      {"image_id": "source_hash", "image_path": "..."},
      {"image_id": "gen1", "image_path": "...", "generation_prompt": "...", "generation_prompt_version": "preserve_v1", "generation_prompt_profile": "generic"}
    ]
  }
}
```

**不调判定 API**，只负责"有图"。

---

### **02_judge_and_select_best**

`candidate_evaluator.py` 沿用 old_02 的类名和构造接口；样本方法与 01 一样接收显式输入；`_extract_instruction` 原样迁移。
旧逐图 `do_judge()` 和 `min_score` 排序由评估流程接管。新增代码限于样本输入、增量证据读取、完成判定和结果/错误映射；这些适配不是旧代码的原样迁移。

人工 review 从新 `src/02_judge_and_select_best.py` 的 `main()` 开始：3.3 之前沿用 01 的 load → merge → split → filter → rename 顺序、变量名和写出约定。
JSONL 读写、跨 subset 扫描、merge 原样沿用；只调整评估完成判定和增加空候选过滤。

读 01 的 `target_image_info.candidates`，每条待处理记录调用一次评估流程`run_one_sample()`。
已有题目、结果和日志通过 `existing_question_infos`、`existing_results`、`existing_interactions_path` 传入。
例如 10 张增到 20 张时沿用题目，只评新增 10 张，再由评估流程从当前 20 张结果中选择。
已有条目（包括运行失败）不自动重评；只有缺少条目的候选才评估。空候选原样输出，非空候选不设数量下限。
Q 检查全部题目（默认 6），C 只检查 correctness=True 的题目（默认 7）；E/P 按对应题目平均分归一化到 0～1。
评估流程先过 Q/C，再按 E 容差筛选、选 P 最高者。达到 review 修改上限仍未通过，保存原因并使用最后结果继续。
02 不生成图片，也不复制出题、审查、聚合或选择规则。

`select_edited_image_info` 保存：

- `evaluation_config` 记录评估配置。进入 3.3 后，直接从上一轮 JSONL 的 `select_edited_image_info` 提取已有题目和候选结果，交给 `run_one_sample()` 处理；适配层不筛选或清空历史结果。
- `status`：`accepted` 正常选中；`exhausted` 正常未选中，`selected=null`；`error` 运行失败，进程退出码为 1；保留已有失败条目，不自动重评。无候选的记录由级联过滤原样保留。
- `judged_candidates`：按输入原顺序保存 `image_id`、原始 `image_path`、`candidate_index`、`score={Q,C,E,P}`。Q/C 是门槛布尔值，E/P 是 0～1 或 null，不伪造旧 min_score/verdict/severity。
- `selected`：最佳候选的身份、序号及 score，或 null。评估流程的 `best_tgt_path` 与 `best_tgt_index` 一起映射，序号对应当前候选列表。评估流程当前拒绝历史结果中的重复路径，遇到此类历史输入明确报错，不静默覆盖。
- `result_path`：评估流程完整 `result.json`，含逐题答案、bbox、分数、理由、review 状态。reporting 可直接读取，并用 `candidate_index` 指定候选。
- `interactions_path`、`evaluation_dir`：每个任务的独立交互日志与证据目录。评估异常时也保留评估流程已写出的交互；输入缺失等调用前错误没有交互日志。

续跑分两层：

- 02 的 `has_complete_field(current_record, existing_record)` 只检查已有 best 是否仍在当前候选中，以及当前所有候选是否都有评估条目。满足则直接复用 best；不读取 result.json/交互日志，不检查版本、配置或输入签名。
- 没有 best、best 已移除或有新增候选时进入 3.3。评估器在此读取历史证据，检查实际输入和配置，再将可复用的题目与逐图结果传给评估流程。已有成功或失败条目都不自动重评，只评缺失条目。

因此，正常未选中的记录再次运行也会进入 3.3，但不会重复评分已有候选。
直接复用时保留已有评估字段和证据引用，candidate_index 仍对应原结果文件；当前候选列表保留在 target_image_info 中。
历史题目或证据损坏在 3.3 中明确报错，不静默重新出题。若要重试某个失败候选，需要让记录进入 3.3，并从传入的历史结果中移除该失败条目。
跨 subset 沿用 01 的本 subset 优先规则，只复制评估字段，保留当前输入其他字段。
默认同一路径的图片未被替换，不检查文件 hash、大小或 mtime；文件缺失仍记录运行错误。
每个任务通过 `mkdtemp` 隔离目录；重复 uid、跨 subset 和重试不会覆盖证据。
`workers=1` 串行，其他值只在 02 做样本级线程并发，JSONL 由主线程汇总追加。
同一个 output_file 不支持多进程同时写入；不同 subset 应使用各自输出文件。

评估器直接导入并调用 `run_one_sample`，不提供动态加载或版本选择参数。
运行脚本已配置模块搜索路径；手动运行前设置：

```bash
export PYTHONPATH="/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter${PYTHONPATH:+:$PYTHONPATH}"
```

只运行筛选的绝对路径示例（会实际请求模型）：

```bash
python /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/src/02_judge_and_select_best.py \
  --input_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/01_collect_and_generate_candidates/pico-banana-400k/pico/sft/hc_labeled.jsonl \
  --input_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \
  --output_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/02_judge_and_select_best/pico-banana-400k/pico/sft/hc_labeled.jsonl \
  --output_scan_root /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/02_judge_and_select_best/pico-banana-400k \
  --min_short_side 1024 --min_aesthetic_clip 5.5 --min_aesthetic_portrait 6 \
  --question_engine gpt-6-luna --question_review_engine gpt-6-sol \
  --judge_engine gpt-6-luna --answer_review_engine gpt-6-sol \
  --max_question_revisions 3 --max_answer_revisions 3 \
  --Q_threshold 6 --C_threshold 7 --photo_format jpeg --jpeg_quality 90 --workers 1
```

默认辅助目录为绝对 `<output_file>.evaluations`；可用 `--auxiliary_root` 指定。
在模块目录下也可使用 `python -m src.02_judge_and_select_best` 加相同参数。
`scripts/run.sh` 保留当前 02/03 注释开关，02/03 共用全部评估配置环境变量。
离线验证（禁止网络请求）：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests
```

---

### **03_loop_generate_until_pass**

新入口 `src/03_loop_generate_until_pass.py` 沿用 02 的 load → merge → split → filter → 写出流程，允许空候选进入补图。原始 `old_03_loop_generate_until_pass.py` 保留不动。

`GenerateAndSelectLoop.process_one_record()` 先评估当前候选，再按轮次补图。生成调用 `EditTargetImageGenerator.edit_one_image()`，评估调用 `SelectJudge.judge_and_select()`，不实现评分或排序规则。评估返回 `(result, passed, reason)`；运行失败停止本条记录，正常未选中继续下一轮。

上一轮 JSONL 中的候选和完整评估结果随输入合并；已选中且候选齐全时跳过。`loop_edited_image_info` 保存轮次和每轮新增候选，`max_rounds` 为累计轮数上限，提高后可继续。生成失败保留待补齐编号；生成器直接复用盘上已存在的图片。JSONL 在每条记录结束后由主线程写入，进程在记录中途退出时，本条尚未写出的评分需要重新获取。

运行脚本中提供 03 命令块，默认注释。生成图片池与 01 分开；辅助图片池通过 `--auxiliary_root` 指定，不保存独立评估 JSON 文件。

```bash
export PYTHONPATH="/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter${PYTHONPATH:+:$PYTHONPATH}"
python /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/src/03_loop_generate_until_pass.py \
  --input_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/02_judge_and_select_best/pico-banana-400k/pico/sft/hc_labeled.jsonl \
  --output_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/03_loop_generate_until_pass/pico-banana-400k/pico/sft/hc_labeled.jsonl \
  --input_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \
  --gen_pool_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/loop/png \
  --auxiliary_root /home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_auxiliary_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/loop/png \
  --min_short_side 1024 --min_aesthetic_clip 5.5 --min_aesthetic_portrait 6 \
  --max_rounds 3 --num_gen_per_round 5 --workers 1
```

## 参数配置

### **阈值参数**（必须与 06 一致）

```bash
MIN_SHORT_SIDE=1024              # 图片短边最小值（像素）
MIN_AESTHETIC_CLIP=5.5           # CLIP 美学分最小值（1-10）
MIN_AESTHETIC_PORTRAIT=6         # VLM 人像美学分（1-10）
```

### **生成和判定参数**

```bash
NUM_GEN=10                       # 01：完成检查的候选数下限；生成时补齐 gen1..genN
Q_THRESHOLD=6                   # 02/03：全部题目的质量门槛
C_THRESHOLD=7                   # 02/03：correctness 题目的门槛
QUESTION_ENGINE=gpt-6-luna
QUESTION_REVIEW_ENGINE=gpt-6-sol
JUDGE_ENGINE=gpt-6-luna
ANSWER_REVIEW_ENGINE=gpt-6-sol
EDIT_MODEL=gpt-image-2           # 生成用的模型
GENERATION_RUN=preserve_v1       # 可选：隔离试验产出；留空沿用旧路径
```

### **loop 参数**（03 用）

```bash
MAX_LOOP_ROUNDS=3                # 最多循环几轮
LOOP_NUM_GEN=5                   # 每轮生成几张
```

### **并发参数**

```bash
WORKERS=8                        # 01/02 的并发数
LOOP_WORKERS=4                   # 03 的并发数（循环生成比较慢）
```

### **流程开关**（用于断点续传或调试）

在 `scripts/run.sh` 对应的 pico/gie 分支中，注释或取消注释完整的 01/02/03 命令块；默认只启用 01。pico 支持 `sft` 和 `pico/sft` 两种子集写法。
当前脚本默认仅启用 01；`RUN_01` / `RUN_02` / `RUN_03` 环境变量不控制这些步骤。

---

## 输入

从 06 的记录里只取三样：

| 要的 | 从哪来 |
|---|---|
| `uid` | 记录自带，决定输出文件名 |
| 自然图 A | `--input_image_dir` / 记录[`--image_key`]，**目录 + 文件名两段拼** |
| 指令 | `forward_info.summary.instruction`（06 定稿的正向指令） |

01/02/03 均从上述固定字段取正向指令，没有 `--instruction_key` 参数。
生成调用使用组装后的提示词，判定使用正向指令原文。

---

## 输出

```
outputs/
├── 01_collect_and_generate_candidates/<source_name>/<source_subset>/
│   └── hc_labeled.jsonl               原记录 + target_image_info
├── 02_judge_and_select_best/<source_name>/<source_subset>/
│   └── hc_labeled.jsonl               原记录 + target_image_info + select_edited_image_info
└── 03_loop_generate_until_pass/<source_name>/<source_subset>/
    └── hc_labeled.jsonl               原记录 + 所有字段 + loop_edited_image_info
```

**图本身不在 outputs/ 里** —— 生成的图直接落进：
```
data/generated_image_pool/<source_name>/<source_subset>/attempts/generator/gpt-image-2/round0/png/<uid>/gen<N>.png
```

池子图留在原池子里（`edited_ref_pool_dir` / `gen_pool_root`）。

**为什么不复制**：
- 判不过的图不该占盘（按 30 万条估，全复制是 400~600 GB）
- 一张编辑图会被多条记录引用（实测 5 条记录里就有两条）
- 池子和产出本来就同属这个项目，不存在只搬一半的场景

---

## 断点续传

所有三步都支持跨 subset 去重（`--output_scan_root`）：
- 读取其他 subset 的已有产出，只复用相关结果字段，保留当前原记录元数据
- 只处理差集（`to_process_records`）
- 02/03 的评估必须匹配配置、输入和证据文件；已有候选失败条目不自动重评

**判定报错 ≠ 判失败**：
- 判定报错（端点挂、超时）**不消耗任何次数**
- 报错的记录留着重跑，不会触发重新生成

---

## 质量判定

调用评估入口 `run_one_sample()`：

```python
run_one_sample(sample={"uid": uid, "instruction": instruction,
                       "src_path": source_absolute_path,
                       "tgt_paths": candidate_absolute_paths},
               auxiliary_root=task_evidence_root, **evaluation_config)
```

instruction 始终来自 `forward_info.summary.instruction` 原文；生成保留约束只用于生成模型。
出题、审查、Q/C/E/P 聚合、E 容差与 P 选择全部由评估流程负责。

---

## 下游反向指令

反向指令复核、提示词和训练对预览已迁入同级
[`08_generate_reverse_instruction`](../08_generate_reverse_instruction/README.md)。
07 负责正向生成与选图；正向生成约束 `src/generation_prompts.py` 仍由当前流程使用。
正反向指令与训练方向的详细说明见 [08 文档](../08_generate_reverse_instruction/docs/instruction_direction.md)。
旧代码、旧脚本和旧字段文档已一并迁入 08 的 `_archive/legacy_07/`。

---

## 旧版 调用量和耗时（不适用于评估流程）

| | 记录 | 判定次数 | gpt-image-2 次数 |
|---|---:|---:|---:|
| 一条最好情况 | 1 | 2（池子图就过） | 0 |
| 一条平均情况 | 1 | 12（2 池 + 10 生成） | 10 |
| 一条最坏情况（启用 03） | 1 | 32（2 池 + 10 生成 + 3 轮 × 5 张/轮） | 25 |

单价没有可靠来源，所以不在这里估钱 —— 跑完看生成了多少张、判定了多少次。

---

## 已知待办

- **旧版 历史记录：判定端点很不稳。** 实测那一轮 65% 是 `All Detector runs failed`。代码层面
  已经处理成「不消耗次数、留着重跑」，但实操上意味着**一遍跑不完**，得反复跑
  同一条命令直到所有记录都有 `select_edited_image_info`。
- **A' 的生成器是混的。** `edited_ref` 那档是 nano-banana（Gemini-2.5-Flash-Image），
  `source_hash` 和现生成的都是 gpt-image-2，三类图的风格 / 伪影分布不一样。
  对训练来说输入侧多样多半是好事（防过拟合到单一生成器的伪影），但没验证过。
- **multi-turn 的中间轮次图没下过。** `pico_download` 的 tgt 下载每条序列只下了最后
  一轮，所以 multi-turn 子记录（只做第 1 步那种）在池子一一律找不到，直接掉到
  自己生成那档。这些图 CDN 上是有的（URL 就在 `source_info.raw.files`里），
  补下一遍比一张张调 gpt-image-2 便宜得多 —— 那是 `pico_download` 的活，不是 07 的。
- **内容策略拒绝率未知。** 人像编辑（尤其涉及年龄、性别、五官增删的）会被
  400 拒，占比要跑起来看日志才知道。被拒的那一档算永久失败、
  接着试下一档，但没有降级重试或改写指令的逻辑。
- **`geometry_changed` 的记录画幅会变。** 06 保留了扩边 / 裁剪 / 缩放这类操作，
  这些记录的 A' 和 A 画幅不一致。`size=auto` 只保证跟随**原图**比例，
  指令要求改画幅时实际出来什么比例没有验证过（判定那边怎么看这种也没验过）。


## 历史图片池迁移脚本

原 `src/00*.py` 的 7 个迁移、硬链接转换与清理脚本已移到
[`_archive/pool_migration/`](./_archive/pool_migration/README.md)。
这些脚本不属于当前生成与筛选流程；归档不改变已经迁移的图片、迁移报告或图片目录。

### 评估结果的续跑来源

`select_edited_image_info` 保存 `run_one_sample()` 返回的完整结果，包括 `question_infos`、`results`，以及候选身份映射和选择状态。重启后直接从上一轮输出 JSONL 读取这些字段；不读取辅助 `result.json`，删除该辅助文件不会影响已写入 JSONL 的结果复用。

若评估入口抛出异常而未返回，本轮保留上一轮已有题目和结果，并记录 error。本次调用中尚未返回的新增评分无法写入 JSONL；需要评估入口返回部分结果才能保留它们。旧输出若只有结果路径而没有完整题目和结果，不能直接用于这种续跑方式。

### 统一结果保存

评估函数仅生成辅助图，返回完整题目、评分、选择结果和 `interactions`；02 统一写入 JSONL，不另存或读取 `result.json`、`interactions.json`。增量运行保留已有交互并追加本次交互；运行异常携带已完成结果，由外层记录 error 并保存。

`--auxiliary_root` 必须明确指定，例如 `/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_auxiliary_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/`。02 追加 uid 后传给评估函数，辅助图存放于 `<uid>/00_gen1/` 等目录，不添加随机目录层。相同样本目录不应由多个进程同时写入。

## 旧版简化生成脚本归档

`simple_generate.py`、`run_sample_for_rubric.sh` 及配套使用说明已原样移至 `_archive/simple_generate/`，仅供历史参考。当前生成使用 01，评估使用 02，循环补图使用 03。归档文档中的路径和命令保留历史写法。
