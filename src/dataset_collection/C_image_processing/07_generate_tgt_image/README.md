# 07 生成编辑图（generate_tgt_image）

拿 06 定稿的正向指令，在自然图 A 上生成多张候选编辑图 A'，判定后选出最优的一张。

**上游**：`../06_match_src_image_instruction/outputs/03_judge_and_fix_forward/`
**执行粒度**：一个 subset 一次
**产出**：`outputs/<step>/<source_name>/<source_subset>/hc_labeled.jsonl`
（图本身在 `data/generated_image_pool/` 里，记录保存路径、生成提示词溯源和判定结果）

```bash
# 当前脚本默认启用 01；需要 02/03 时，取消对应命令块的注释。
bash scripts/run.sh pico pico/sft

# 启用 02/03 命令块后，运行判定和 loop 扩展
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
选 min_score 最高的那张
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

读 01 的 `target_image_info`，全部判完，选 `min_score` 最高的那张。

**判定标准**：`min_score >= 7`（可通过 `MIN_SCORE` 参数调整）

| min_score | verdict | 收不收 |
|---|---|---|
| ≥ 8 | pass / clean | 收 |
| = 7 | pass / borderline | 收 |
| 5~6 | border-pass（没抓到确定的违规） | **不收** |
| ≤ 4 | fail | 不收 |

**产出字段**：
```json
{
  "select_edited_image_info": {
    "status": "accepted",  // 或 "exhausted" / "no_candidates" / "all_judge_failed"
    "judged_candidates": [
      {"image_id": "edited_ref", "image_path": "...", "judge": {...}},
      {"image_id": "gen1", "image_path": "...", "judge": {...}},
      ...
    ],
    "selected": {
      "image_id": "gen3",
      "image_path": "...",
      "min_score": 8.5,
      "verdict": "pass",
      "severity": null
    }
  }
}
```

**status 说明**：
- `accepted`：选中了一张（`min_score >= 阈值`）
- `exhausted`：全部判完，但都低于阈值
- `no_candidates`：01 没生成任何候选图
- `all_judge_failed`：所有候选图的判定都报错（端点问题）

---

### **03_loop_generate_until_pass**（可选）

如果 02 的结果是 `exhausted`（有图但都低于阈值），03 可以循环生成直到 pass。

**策略**（问题 B 选项 3）：
- **不改任何参数**，只依赖模型的随机性
- 每轮生成 M 张（默认 M=5），判定，追加到候选列表
- 重新从所有候选图中选最高分
- 最多 N 轮（默认 N=3）

**产出字段**：
```json
{
  "loop_edited_image_info": {
    "final_status": "accepted",  // 或 "exhausted" / "skip"
    "rounds": [
      {"round": 1, "new_candidates": [...], "best_score": 6.5, "selected": null},
      {"round": 2, "new_candidates": [...], "best_score": 7.2, "selected": {...}}
    ],
    "n_rounds_run": 2
  }
}
```

**何时启用**：
```bash
# 先在 run.sh 中启用 02 和 03 命令块
bash scripts/run.sh pico pico/sft
```

---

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
MIN_SCORE=7                      # 02：判定通过的最低分数（整数）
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

在 `scripts/run.sh` 对应数据集分支中，注释或取消注释 01/02/03 命令块。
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
- 读取其他 subset 的已有产出，复用完整的记录
- 只处理差集（`to_process_records`）
- 与 06 的流程完全一致

**判定报错 ≠ 判失败**：
- 判定报错（端点挂、超时）**不消耗任何次数**
- 报错的记录留着重跑，不会触发重新生成

---

## 质量判定

用的是 `rubric_learning_v6` 那套 ROI 级判定：

```python
judge_one(uid, op, instruction, src_path, tgt_path,
          task_context="precision_edit")
```

| 参数 | 给的是 |
|---|---|
| `instruction` | `forward_info.summary.instruction` 原文（不追加生成保留约束）|
| `src_path` | 自然图 A |
| `tgt_path` | 候选图 A'（池子里的原路径，或生成的路径）|
| `op` | 记录的 `hc_pre_operation_type` |

**瓶颈是判定，不是生成**：
- 一次判定：~184 s（p50），内部 ~16 次 MLLM 调用
- 生成一张：~12 s

---

## 方向：这一步合成的是**输入侧**那张图

整条流水线一共四样东西，很容易拿混：

| | 是什么 | 谁产的 | 干嘛用 |
|---|---|---|---|
| A | 自然摄影图 | 上游数据集 | 训练时的**目标图** |
| A' | 编辑图 | **07（就是这一步）** | 训练时的**输入图** |
| `forward_info.summary.instruction` | forward: A → A' | 06 的 03 | **生成前追加保留约束，判定使用原文** |
| `verify_info.instruction` | reverse: A' → A | 06 的 04 | 训练时喂给模型的 prompt |

我们要的训练对是 **A' 进、A 出** —— 这样输出侧是高质量自然摄影图，而不是
生成图。数据集里原本只有 forward，所以 06 额外产了一条 reverse；07 负责把
forward 真的执行出来，把 A' 这张图补齐。

---

## 调用量和耗时

| | 记录 | 判定次数 | gpt-image-2 次数 |
|---|---:|---:|---:|
| 一条最好情况 | 1 | 2（池子图就过） | 0 |
| 一条平均情况 | 1 | 12（2 池 + 10 生成） | 10 |
| 一条最坏情况（启用 03） | 1 | 32（2 池 + 10 生成 + 3 轮 × 5 张/轮） | 25 |

单价没有可靠来源，所以不在这里估钱 —— 跑完看生成了多少张、判定了多少次。

---

## 已知待办

- **判定端点很不稳。** 实测那一轮 65% 是 `All Detector runs failed`。代码层面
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
