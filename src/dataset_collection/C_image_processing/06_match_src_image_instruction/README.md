# 06 图文匹配（match_src_image_instruction）

## 当前 04 Review 模型

默认使用 `gpt-6-sol,MiniMax-M3.1-Flash,gemini-3.8-flash`，并按三模型 2/3 多数票通过。四模型校准结果和复现实验脚本见 [FORWARD_REVIEWER_MODEL_BENCHMARK_20261107.md](../../verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/docs/FORWARD_REVIEWER_MODEL_BENCHMARK_20261107.md)。在 16 条计分题上：MiniMax `16/16`、DeepSeek `14/16`、Gemini-3.8 `16/16`、Qwen `16/16`；中位耗时分别为 `10.2s`、`9.2s`、`11.1s`、`22.0s`。

### 2026-11-09：100 条定向复判对照

从历史 Sonnet/MiniMax 分歧集中按临时脚本的确定性顺序取前 100 条，用相同原图、指令和 Judge prompt 复判。正式 MiniMax 结果保留，比较基线是这 100 条原有的 MiniMax 结果（通过 98、不通过 2）；下表列出其他模型与该基线的一致数及本轮通过/不通过数。

| 模型 | 本轮通过 | 本轮不通过 | 与正式 MiniMax 一致 |
|---|---:|---:|---:|
| MiniMax-M3.1-Flash（正式结果） | 98 | 2 | 基线 |
| DeepSeek V4.1 Flash 1017 | 94 | 6 | 94/100（94%） |
| Qwen 3.8 Flash | 99 | 1 | 99/100（99%） |
| Gemini 3.8 Flash | 97 | 3 | 97/100（97%） |
| Gemini 4 Argon | 92 | 8 | 92/100（92%） |
| GPT-6-sol | 94 | 6 | 94/100（94%） |

这是从原始分歧集中抽取的定向样本；一致率不是人工标注准确率，也不能单独证明哪个模型更准确。正式 MiniMax 结果没有被这些复判替换。逐条证据、理由和图片见 [100 条对照 HTML](outputs/manual/sonnet_minimax_reaudit_20261109/rerun_disagreements_20261109/all_models_100_review.html)，汇总见同目录的模型 summary JSON。

把上游筛出来的 `<自然图, 编辑指令>` 对，按本项目的四大类体系重标一遍，
再读图判这张源图值不值得要、指令说的东西图里是不是真有，
最后把指令改写成与图、与最终效果都对得上的样子。

**上游**：`../05_filter_src_image/outputs/02_aesthetic_scoring/`（在本流程中按阈值筛选）
**执行粒度**：一个 subset 一次
**产出**：`outputs/<阶段号>_<阶段名>/<source_name>/<source_subset>/hc_labeled.jsonl`

## 06/07/08 美学阈值数量统计（2026-11-17）

为比较 07 的入口量，本统计从当前 `outputs/04_judge_and_fix_forward/**/hc_labeled.jsonl` 逐条复用 07/01 的筛选逻辑。除 CLIP 与人像美学分外，仍要求人体可见区域检查通过、人像、短边 ≥512、taxonomy 分类通过、forward verdict 为 pass。分数均按大于等于阈值计算。

当前 06 的输入筛选已要求 CLIP ≥5，所以现有产物里的 `4/7` 与 `5/7` 条数相同；要纳入 CLIP 4～5 的记录，须放宽 06 上游阈值并重跑。每格为 CLIP/人像美学阈值的符合条数：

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

这是符合 07/01 入口条件的记录数，不等于 07 最终生成或选出的目标图数，也不等于 08 反向审核通过数。07 和 08 README 同步记录此表及统计口径。

```bash
bash scripts/run.sh pico sft
bash scripts/run.sh pico all
```

---

## 五步

| 步骤 | 做什么 | 读图 | 粒度 | 写入字段 |
|---|---|---|---|---|
| `01_classify_instruction_in_taxonomy` | 按四大类体系重标，落不进体系的丢弃 | 否（纯文本） | 记录 | `classify_info` |
| `02_judge_image_quality` | 判源图：是不是人像、美感几分（1-10）。**不看指令** | 是 | **图** | `image_info` |
| `03_judge_valid_instruction` | 指令点名的对象在不在图里、那块区域够不够编 | 是 | 记录 | `judge_info` |
| `04_fix_invalid_instruction` | 按最终净效果 + grounding 结果改写指令；**并写出反向指令** | 是 | 记录 | `fix_info` / `reverse_info` |
| `05_verify_reverse_instruction` | 复核反向指令只看 A' 能不能执行，不干净就重写 | 是 | 记录 | `verify_info` |

五步各自独立落盘，中断了单独重跑某一步即可，**五步都带断点续传**，VLM 调用贵，
重跑不会重复调。续传依据统一为 uid，各步骤检查对应字段的完整性：

| 步骤 | 续传依据 | 完整性检查 |
|---|---|---|
| 01 | uid | `classify_info` 存在且有 `in_taxonomy` |
| 02 | uid | `image_info` 存在且有 `is_portrait` |
| 03 | uid | `judge_info` 存在且有 `verdict` + `grounding` |
| 04 | uid | `fix_info` + `reverse_info` 都存在且有 `instruction` |
| 05 | uid | `verify_info` 存在且有 `instruction` + `clean` |

**每一步读全量 → 只对"到此为止全 pass"的记录调 VLM → 全量写出。**
没过的记录照样写出去，只是不加这一步的字段 —— 所以**字段在不在，本身就是
这条记录死在哪一步的记录**。

四大类体系和五个 prompt 模板都在 `src/taxonomy.py`，是唯一维护处。

---

## 关键判定口径

这几条是反复讨论定下来的，改之前先看清楚为什么。

### 一条记录 = 一个编辑

multi-turn 的父记录挂 4-6 条指令，那是**一套连续操作做完得到一张目标图**
（`final_image_ref`），不是 4-6 个独立编辑。所以整条记录的指令合起来判，不拆。

拆开会让指令和目标图对不上 —— 只取首轮指令、却配着"六步全做完"的目标图。

父记录和子记录（`..._turn0-1`，`parent_sequence_uid` 指向父）是**两个不同的编辑**：
一个是"做完 6 步的结果"，一个是"只做第 1 步的结果"，目标图不同，都保留，不去重。

### 分步呈现，整体判定

多步指令在 prompt 里逐步列出（`step 1: ... step 2: ...`），不拼成一句。
拼起来会造出"没人会下的假指令"；分步列不影响判定粒度 —— prompt 三处都写明
`ONE edit` / `judge the sequence as one whole edit` / 回一个对象。

### 体系内 ≥1 步就留（宽口径）

6 步里只要有 1 步落在四大类内，整条记录就留下。**不要求每步都在体系内。**

### 非体系操作照原样保留

扩边、裁剪、调色、全局风格化这些即便不在四大类里，改写后的指令里**照样要写**：
它们在目标图上生效了，指令不写就和图对不上。而且编辑种类太单一会引起
灾难性遗忘，多样性要留着。

体系内的那几个点是我们**负责保证准确**的部分，其余照原样带过、不必对图核验。

### 净效果改写

多步序列里后面的步骤会覆盖前面的：

```
step 1: 转成辛普森动画风
step 2: 改成 1980 年代胶片感    ← 覆盖 step 1
```

净效果只有 1980 风，辛普森那步不能留在改写结果里。被覆盖的步号记在
`fix_info.overwritten_steps`。不冲突的步骤照常累加。

### fail 必须指名道姓

03 不许只回一个总的 pass/fail。每个体系内的点都要单独报"我在图里找的是什么、
找到没有、实际看到的是什么"，fail 时要点名哪个对象找不到 —— 04 才知道该改哪里。

校验器写死了几条硬约束，模型糊弄不过去：`grounding` 必须逐点报满、
`looked_for` 不能空、`present=false` 时 `note` 必须说图里实际是什么、
verdict 必须和逐点结果自洽（逐点都说找不到却给 pass 会被打回重试）。

### 02：CLIP 分高 ≠ 图好看

05 的 CLIP 美学分是**数值代理**：分高的图里有的很一般、有的不清晰、有的主体
压根是风景人只占一小块。这几件事只有让模型真看一眼才判得出来，所以 05 的线
放松到 5.5 多捞一些，真正的取舍交给 02 的 VLM。

02 判两件事：

1. **是不是人像** —— 风景/建筑/静物/画作里站着个小人儿，美归美，可编辑的
   区域小到没意义，不是我们要找的东西
2. **好不好看，1-10 分**

### 02 按图去重，但产出还是按 subset 分

**6,289 条记录只有 3,703 张不同的图，41% 是重复的。**

| subset | 过线记录 | 唯一图 | 独有图 |
|---|---|---|---|
| sft | 2,912 | 2,689 | 1,509 |
| preference | 629 | 623 | **0** |
| multi-turn | 2,748 | 1,727 | 1,014 |
| **合计** | **6,289** | **3,703** | — |

跨 subset 省 1,336，subset 内部省 1,250 —— 各占一半。multi-turn 自己 2,748 条
记录只有 1,727 张图（父/子记录共图），这部分跟 subset 划分没关系。
**preference 的 623 张图一张不差全在 sft 里，独有 0 张。**

磁盘上图本来就是平铺的 —— `pico_download/outputs/source_images` 底下 49,302 张，
没有 sft/preference/multi-turn 这层。按 subset 判图是拿产出结构去套一个输入侧
根本不存在的划分。

分层规则一句话：**判定跟着它依赖的东西走，产出跟着 subset 走。**

| 判定 | 依赖 | 去重范围 |
|---|---|---|
| 是不是人像、好不好看 | 只依赖图 | 整个图池（跨 subset） |
| 类别撑不撑得起来、指令说的东西在不在 | 依赖记录 | `<source_subset>` 内 |

去重范围和落盘位置是**两件事**：判定可以跨 subset 复用，文件仍然一个 subset
一份。做法是**写只写自己的，读读所有人的**：

```
outputs/02_judge_image_quality/pico-banana-400k/pico/
├── sft/         hc_labeled.jsonl   ← 2,689 张，全是自己判的
├── preference/  hc_labeled.jsonl   ← 623 张，全从 sft 拷来，判 0 次
└── multi-turn/  hc_labeled.jsonl   ← 1,727 张，判 1,014、拷 713
```

- `--output_scan_root` 指到 `<source_name>/`，启动时 glob 底下所有 `hc_labeled.jsonl`，
  从中提取 `image_info`，已判过的图直接复用
- 判完之后本 subset 的记录（含复用的）都写进自己那份 `hc_labeled.jsonl`

跑 `pico preference` 那轮 623 张全命中，**一次 VLM 都不调**。以后加 subset 也
只花新图的钱。断点续传是两层：per-subset 按 uid，缓存按图名。

冲突（同一张图在两份文件里判定不同，比如换了模型只重跑了一个 subset）：
**自己目录的优先，其余按路径排序先到先得**，日志里报冲突数。

⚠ **别并行跑几个 subset** —— 并行时互相扫不到对方还没写出的结果，共有的
1,336 张会被判两三遍。`run.sh` 里是串行的。

### 区域检查在 03，不在 02

「类别撑不撑得起来、那块区域够不够编」依赖 01 划的类别 → 依赖指令，是**记录级**的，
留在图级的 02 里就去不了重，所以在 03。

这件事一度放在 02，理由是"它不需要**指令文本**"—— 那点没错，错在它需要**类别**，
所以无论如何都是记录级的。是量出 41% 重复之后才把这件事顶出来的。

它和 03 原有的 `grounding` 并在**同一个数组**里，不并排放两个：两者本来就是同一个
列表（都是"一个体系点一条"，条数一模一样），分开写等于把 category/subcategory
写两遍。合并后每条 7 个 key：

```
grounding[i]: category / subcategory / looked_for / present / visible
            + where / how_big / workable / note
```

### 位置和大小用话说，不给 bbox

坐标和百分比模型基本靠编，"她的脸占画面高度约三分之一、在左侧偏上"这种人话
反而可核。所以 `grounding[]` 里是 `where` / `how_big` 两个自由文本字段，
prompt 里明写 "No coordinates, no bounding boxes, no percentages"。

这和"判要求，不判景别"是同一条教训的延续 —— 见下节。

### 判要求，不判景别

03 的区域检查问的是"这张图符不符合这几类编辑对原图的要求"，**不是"这张图
是特写还是半身"**。而且是**粗筛** —— 明显不行的才拒（脸只有一个小点、要改的
手根本不在画面里），拿不准就放过。

原来是让模型从 close-up / half-body / full-body 里挑一个标签，再拿标签去对
`input_requirements`。实测 5 条全判 half-body、全 ok，从没拒过谁；而模型自己
写的 `note` 分明是"从头到腰以下、讲台在前景"这种人话 —— 信息本来就在，
是被压成标签之后才失真的。

标签是**代理变量**：脸凑近镜头的全身照能做面部编辑，人站得远的半身照做不了。
"从头到腰以下的宽舞台构图"也完全可以，只要脸不至于太小。

所以 `TAXONOMY` 里四个 `input_requirements` 的措辞也一起改了 ——
里面**不出现景别词**，只说那块区域要满足什么（"脸不能太小"、"要改的部位得在
画面里"）。提了景别词模型就会顺着回一个标签。

要求挂在各自的编辑点下面，不再用 `" / "` 拼成并集 —— 以前一条
face + whole_person 的编辑只要"全身入镜"成立就放行，可全身照里脸太小根本做不了
面部编辑。

### 美感分不做判定

02 的输出里**没有 verdict** —— 硬门槛只剩 `is_portrait` 一条，再写个 verdict
是同一个信息写两遍。美感分原样存着，松紧留到 03 用 `--min_image_aesthetic` 卡。

和 05「测量与筛选分开」是同一个道理：**改一次线不用重跑一遍 VLM。**
VLM 调用是这个模块最贵的部分，阈值集中在一处，试线的成本才是秒级。

1-10 分的锚点（prompt 里逐档写死）：

| 分 | 什么样 |
|---|---|
| 1-2 | 废图：糊、曝光炸、压缩烂 |
| 3-4 | 平光、背景杂乱、构图别扭 —— 普通的烂随手拍 |
| **5** | **画面 + 人像不美不丑**：曝光正确，没毛病也没记忆点 |
| 6-7 | 明显好看：有意为之的光和构图，主体和背景分得开 |
| 8-9 | 专业级：单反人像、插画完稿、杂志封面、电影剧照、壁纸水准 |
| 10 | 站酷 / ArtStation 首页大榜那一档 |

**打的是「作为人像作品」好不好，不是「作为一张图」好不好。** 雕像、蜡像、
人偶、面具、海报/屏幕上的脸，以及模糊掉色的老照片、报纸网点翻拍，
一律压在 3 分以下 —— 一张打光极佳的大理石胸像是极好的**静物摄影**，
一张 1910 年的全家福很珍贵，但都不是我们要收的人像素材。

另外明写"判画面，不判人长得好不好看"：平凡长相拍得极好给高分，
好看的人拍成烂快照给低分。

### 指令进 prompt 会让模型倾向于说 yes —— 这个坑现在没了

**这一条记在这里是为了别再踩回去。** 指令写"把她的雀斑去掉"，模型看见这句话
就默认图里有张看得清雀斑的脸，**哪怕那是张远景风景照**。本仓库踩过一次
（景别标签那次，5 条全 ok，从没拒过谁）。

02 原来必须把指令摆进 prompt —— 不知道要编哪儿就没法判区域大小 —— 所以配了
两道防线。区域检查挪去 03 之后，**02 的 prompt 里连指令都没有了**，这个污染源
从根上消失，防线 1（明写"指令是上下文不是证据"）撤掉了。

留着的是防线 2：**JSON 里把 `photo` 排在第一个字段。** 模型按顺序生成，这就逼它
先用大白话把照片描述完，再去判。先描述后判定，比直接问 yes/no 拒得动。

03 仍然带着指令读图，那里的风险还在：prompt 里明写"Never assume something is
present because the instruction mentions it"，`looked_for` 也强制模型先写出
"我在图里找的是什么"再回答。

### 反向指令：我们真正要的是 A' → A

数据集里记的是 `I_forward`: 自然图 A → 编辑图 A'。但训练要的方向是反的 ——
**A' 进、A 出**，这样输出侧是高质量自然摄影图。所以 04 还要产出 `I_reverse`。

取反缺的信息是"A 原来长什么样"：`I_forward` 说"把头发染成亮金色"，逆指令要说
"染回……染回什么？"—— 这个答案只在 A 里。**而 A 就是 04 正在看的那张图**，
A' 压根不需要存在。这是把这活儿放进 04 的全部理由（顺带省一次图片开销，
而且逆的是**改写后**那条 forward，不是原始记录，同一次调用里天然自洽）。

三个坑，prompt 和校验器各卡了一道：

**① 恢复目标要写具体。** "恢复她原来的发色"是废话 —— 反向指令是配着 A' 用的，
读它的人**从没见过 A**，"原来的"指向一个他看不见的状态，信息量为零。必须写成
"改成深棕色、齐肩、微卷、左侧分"。

怕不像人话，就先短说再展开：`改成深棕色的齐肩发（简短断言）` +
`——微卷、左侧分、发尾略打薄（具体细节）`。prompt 里的 RULE 6 就是这条。

**这一条不用规则卡。** 试过禁词表（`restore` / `original` / `back to`），
实测两头都不准：

| 句子 | 禁词表 | 实际 |
|---|---|---|
| `turn his head back to face the camera` | 拦下 | 标准的 `face_editing/head_pose` 编辑，**误伤** |
| `bring back her natural look` | 放行 | 彻头彻尾的废指令，**漏网** |

6/6 漏网、5/5 误伤。而**误伤比漏网更糟** —— 那个词本来就没错，模型改不掉，
只会空转重试直到耗光。措辞干不干净是**语义问题**，拼写层面做不了，
只能让模型读一遍 → 这就是 05 存在的理由。

**② 指代对象按 A' 写，不能按 A 写。** 反向指令是配着 A' 用的。forward 是
"把年轻女子变成老年女子"，reverse 里绝不能出现"年轻女子"，得写"画面中的
老年女子"。**凡是被 forward 改掉的属性，都不能再当指代锚点。** 模型天然会
犯这个错，因为它眼睛看着的是 A。单独存 `subject_ref` 就是为了让这条能被检查。

**③ 可逆性要标出来。** 去雀斑、去胡茬、磨皮是**删信息的单向操作**，取反后欠定
——"加雀斑"有一千种加法，只有一种是 A。补救办法恰好也是 ①：既然在读 A，
就把 A 的细节写进去（"在鼻梁和上颧部加一层浅色雀斑"），把欠定题变良定题。
但有上限，写太细就不像人话了。补不动的标 `reversibility: low` 并说明。

另外 RULE 3 保留了扩边 / 裁剪 / 缩放，那 A' 和 A 画幅就不一样，反向多一道
复原景别。这类标 `geometry_changed: true`，**不删** —— 和"不要单一化、
防灾难性遗忘"的口径一致。

`restored_state` 逐点报（数量 == `classify_info.categories`），作用和 03 的
`grounding` 一样：**逼模型先把 A 的状态读出来再写指令**，否则它一定偷懒写
"恢复原样"。

### 05：反向指令得再读一遍图

04 写完反向指令不算完 —— 上面 ① 说的空话它照样会漏（第一次跑就写出了
"restore his cool blue-lit appearance"）。既然规则层拦不住，就让模型带着图
再读一遍，不干净就重写。这就是 05。

**为什么要读图**：修的时候得填具体值。体系内的点 04 的 `restored_state` 里有，
但非体系操作（调色、颗粒、背景物件、景别）的具体值只在 A 里，不读图补不出来。

**逐点报 + 强制引原文。** 05 最早只回一个总的 issues 列表，结果放过了
"restore a youthful feminine face" —— 形容词让整句**看起来**很具体。
改成 `taxonomy_clarity` 逐点报之后当场抓住，还额外揪出 `face_editing/age`
的"youthful"是程度词（任何词表都抓不到这个）。

`stated_as` 必须是从被审那条里**逐字引**的（Python 核对，压掉空白标点差异）——
不核对的话模型会顺手"引"一句自己重写后的漂亮句子，那就查了个寂寞。
引不出承载句却说这个点写清楚了，判自相矛盾，打回。

发现了问题却原样退回 = 没干活，也打回。真改不动就把那句删掉，那也算改。

**校验器要克制。** 试过一版更严的：多要一个 `changed` 字段、还要求每个
`clear=false` 的点在 issues 里再写一遍。模型顶不住，连着几轮回散文不回 JSON，
重试打到 4/5。字段从 15 个砍到 11 个之后就稳了。两条教训：

- **能自己算的不要问** —— `changed` 是 Python 比一下字符串的事
- **同一个发现不要让它写两遍**

第一条后来发现 04 也犯了：它一样问 `changed`，还拿模型的答案对自己算出来的
结果、不一致就打回 —— 白送一条会答错的约束，而且是最容易答错的那种（多步的
一律算改，模型没理由猜到这个约定）。现在 04 的 `changed` 也由 Python 填。
同理 02 的 `aesthetic_score` 收 `7` / `7.0` / `"7"` 三种写法，能归一化的
不打回重试。

---

## 记录上的六个字段

一条记录流过五步，最多写六个字段，互不覆盖：

```json
{
  "classify_info": {"in_taxonomy": true,
                    "categories": [{"category": "hair_editing", "subcategory": "hair_color"}],
                    "reason": "..."},
  "image_info":    {"photo": "<大白话描述这张照片是什么，必须排在第一个字段>",
                    "is_portrait": true, "portrait_note": "",
                    "aesthetic_score": 7,
                    "aesthetic_note": "soft window light, clean background separation"},
  "judge_info":    {"grounding": [{"category": "...", "subcategory": "...",
                                   "looked_for": "the speaker's right hand",
                                   "present": true, "visible": true,
                                   "where": "lower centre, on the lectern",
                                   "how_big": "about a fifth of the frame height",
                                   "workable": true, "note": "..."}],
                    "verdict": "pass", "fail_reasons": []},
  "fix_info":      {"instruction": "<改写后的 forward 指令：A → A'>",
                    "overwritten_steps": [1],
                    "dropped": [], "changed": true, "reason": "..."},
  "reverse_info":  {"instruction": "<reverse 指令：A' → A，配着 A' 读>",
                    "subject_ref": "the blonde woman seated at the café table",
                    "restored_state": [{"category": "hair_editing",
                                        "subcategory": "hair_color",
                                        "in_source": "深棕、齐肩、微卷、左侧分",
                                        "in_target": "亮金色"}],
                    "reversibility": "high", "reversibility_reason": "",
                    "geometry_changed": false},
  "verify_info":   {"instruction": "<复核后的最终 reverse 指令>",
                    "subject_ref": "...",
                    "taxonomy_clarity": [{"category": "hair_editing",
                                          "subcategory": "hair_color",
                                          "stated_as": "<从被审那条里逐字引的原句>",
                                          "clear": true, "why": "..."}],
                    "other_issues": [{"quote": "restore his cool blue-lit appearance",
                                      "kind": "self_sufficiency", "problem": "..."}],
                    "changed": true, "reason": "..."}
}
```

02 不看 `classify_info`，它只认图；
03 靠 `classify_info.categories` 知道该在图里找哪几块区域，靠 `image_info` 决定
跳不跳（`is_portrait` 为 false，或分数低于 `--min_image_aesthetic` 就跳）；
04 靠 `judge_info` 知道该往哪改（只说"fail 了"它不知道，得看到"找的是 X、实际是 Y"）；
05 靠 `fix_info` + `reverse_info` 知道 A' 长什么样（它只看得见 A）。

`other_issues.kind` 三选一：`self_sufficiency`（指向读者看不见的状态）/
`subject_ref`（拿被 forward 改掉的属性当锚点）/ `grounding`（写的目标值和图对不上）。

`fix_info.changed` 和 `verify_info.changed` 都是**校验器填的**，不在模型的回包
schema 里（理由见上面"校验器要克制"）。落盘格式不受影响，下游照常读。

**五步都不删记录。** 每一步只对"到此为止全 pass"的记录调 VLM，其余原样写出、
不加字段。所以：

| 记录长这样 | 说明 |
|---|---|
| 有 `image_info`，没 `judge_info` | 02 判不是人像，或美感分没到 `--min_image_aesthetic` |
| 有 `judge_info`，没 `fix_info` | 不会出现 —— 04 对 pass/fail 都跑（fail 的正是要修的） |
| 六个字段齐全 | 一路走到底 |

**最终训练对取 `verify_info.instruction`**（不是 `reverse_info.instruction` ——
那条还没过复核），输入图是下游合成的 A'，目标图是 `image_key` 指的那张自然图 A。
`fix_info.instruction` 是用来**合成 A'** 的，不是训练用的。

---

## 当前跑通的结果（pico-banana-400k）

⚠ **下面这轮是插入 02 之前的四步版本跑的**（2026-08-24），步骤号是旧的：
旧 02 = 现在的 03，旧 03 = 现在的 04，旧 04 = 现在的 05。
上游也还是 CLIP 线放松到 5.5 之前的 19 条。结论仍然成立，数字要重跑。

| 步骤（旧编号） | sft | preference | multi-turn | 合计 |
|---|---|---|---|---|
| 输入（05 产出） | 7 | 3 | 9 | 19 |
| 01 分类后 | 2 | 1 | 2 | **5** |
| 02 judge（今 03） | 2 | 1 | 2 | 5（全 pass） |
| 03 fix（今 04） | 2 | 1 | 2 | 5（forward 全改写） |
| 04 verify（今 05） | 2 | 1 | 2 | **5（全部重写，一条没放过）** |

01 砍掉的 14 条，绝大多数是 `person/style`（全局风格化）和 `person/presence`
（增删整个人）—— 这两类连同 clothing / accessory 都不在四大类体系内。

multi-turn 的 37 条指令只送 9 个编辑去分类（一条记录一个编辑），
后续轮次清一色是 outpaint / zoom / 换色调，不落在体系内。

### 这轮读出来的几件事

**05（当时的 04）不是摆设。** 5 条反向指令**全部被重写**，说明 04 单独跑压根压不干净。
抓到的三类，没有一类是规则层拦得住的：

| 原句 | 毛病 |
|---|---|
| `smoother youthful skin` / `a slimmer upper body` | 比较级没有参照物 —— 只拿着 A' 的人不知道跟什么比 |
| `return his upper-body pose to a composed stance` | `return` 指向看不见的先前状态。**整句没有任何禁词**（没 restore / original / back to） |
| `Tighten the framing to a wider composition` | 自相矛盾，tighten 和 wider 打架 —— 04 自己写出来的 bug |

第二条是禁词表方案的墓志铭：真正的废话可以一个禁词都不带。

**重试基本消失了。** 15 次调用只重试 1 次（preference 的 verify，且是业务性的
"你报了问题却没改"，不是格式错）。fix 那轮**零重试** —— 删掉 `changed` 之前
是 3/5、4/5 那种打法。

**`geometry_changed` 这条路走通了。** 6 步那条 A' 和 A 画幅不一致，反向指令最后
写成"speaker 在最左、从头到腰以下、右侧大片蓝光空台"—— 具体、可执行、不指向 A。

**grounding 这一步依然一条 fail 都没有**（5/5 pass）。粗筛口径更松是有意的，
但"要求"那道关至今没生效过 —— 那道关现在已经拆到 02 了，见待办。

**净效果改写依然没被触发。** 5 条里 4 条单步，唯一的 6 步记录判 `overwritten_steps: []`
（暖调 + 颗粒 + 缩放 + 扩边 + 手势 + 换讲台，确实互不覆盖，判空大概率正确）。
这个字段两轮都是空转 —— 见待办。

---

## 扩展

**加数据集**：在 `scripts/run.sh` 的 if 里加一个分支，指定 `input_file` /
`image_key` / 五个 output。`image_key` 指哪个字段是**自然摄影图** —— 有的
数据集是「用真实照片当目标、生成图当输入」构造的反向对，扩展前要先确认。

**调体系**：改 `src/taxonomy.py` 的 `TAXONOMY`。二级项带 `details`，
01 摊开整棵树让模型选，03/04 只把选中的那几个点连 details 一起摆进去
（光写类名模型不知道这个类指什么）。`input_requirements` 只有 03 用；
02 不看体系，它只认图。

**调美感线**：改 `scripts/run.sh` 顶部的 `MIN_IMAGE_AESTHETIC`（或用同名环境
变量覆盖），只重跑 03 及之后，02 的 VLM 结果不用动。

**换模型**：`scripts/run.sh` 顶部的 `ENGINE`（或同名环境变量）**只管 01/02**，
现在是 `gpt-5.6-luna`。03/04/05 不传 `--engine`，走各自模块里的 `gpt-5.4`。
模型名必须在 `src/llm_client/model_registry.py` 里注册过 —— 没注册的直接报错，
不猜 endpoint。

⚠ **换模型不会重判已经跑过的记录** —— 01 按 `by_edit.jsonl`、02 按图名认缓存、
03-05 按 uid 续传，已有的一律跳过。中途换模型会得到一份两个模型混着判的产出，
而且记录里没存是谁判的。要换就把那一步的产出目录清掉重跑（01 的
`by_edit.jsonl`、02 的 `by_image.jsonl` 都在产出目录里，一起删掉；02 只删一个
subset 的话，剩下两个的缓存还会被扫进来接着用）。

---

## 已知待办

- **02 还没跑过真实数据**。1-10 分的锚点、"作为人像作品"那条规则、`photo` 排
  第一逼它先描述后判定，都还只在设计上成立。第一轮跑完要看的是：分数分布压不压
  在中间（全给 5-6 分说明锚点没起作用）、有没有真的把风景照判成 `is_portrait:
  false`。
- **美感线取多少还没定**。`MIN_IMAGE_AESTHETIC` 现在默认 6，是照着"6-7 = 明显
  好看"的锚点拍的，没有分布支撑。等 02 的全量分数出来再定 —— 改线只重跑 03，
  成本是秒级。
- **03 变重了，这是第一轮要盯的**。区域检查并进来之后 `grounding[]` 每条 7 个
  key。仓库里记过这个坑：05 那次字段从 15 砍到 11 才止住"回散文不回 JSON"，
  重试打到 4/5。现在的规模还在安全区，但要看重试率。
- **反向指令是"预测的"**。04 写 `I_reverse` 时没见过 A'（那会儿 A' 还没生成），
  它是根据 A + forward 推出来的。真正的验收得等 A' 出来之后，拿
  `A' + I_reverse` 再让 VLM 判一次"这句话在这张图上说得通吗、`subject_ref`
  指代对得上吗"。**那是下游模块的事，06 不做。**
- **RULE 6（指代按 A' 写）没法机械校验**。校验器只能保证 `subject_ref` 非空，
  没法自动判断它用的是不是被编辑掉的属性。目前靠 prompt 约束 + 人工抽查。
- **多轮矛盾改写是盲写的**。逻辑在 04，用造的数据验证过（辛普森 → 1980 那个
  例子，正确认出 `overwritten_steps: [1]`），但真实数据**两轮都没触发到**：
  5 条里 4 条单步（该字段恒为 `[]`），唯一的 6 步记录六步互不覆盖、判空也正确。
  所以 `overwritten_steps` 至今是个空转字段 —— 留着是因为它是净效果改写唯一的
  可审计痕迹，删了就永远没法知道模型有没有偷偷把 6 步糊成一句。换大数据集后
  重新看：真跑出非空了就说明这条逻辑活着，还是全空就该考虑砍掉。
- **03 至今没出现过 fail**（两轮共 5/5 pass）。fail 分支的校验逻辑写全了但没跑过
  真实 case。而"要求"那道关从来就没生效过 —— 它现在跟 grounding 并在一起、
  由同一个 `workable` 字段承载，第一轮跑要专门看它有没有拒过东西。
- **05 只见得到 A**。它复核反向指令时 A' 还没生成，判"这个指代在 A' 里成不成立"
  靠的是读 forward 推的，和上面第三条是同一个局限。

---

## 针对特定关键词重新处理

有时需要对已有数据的特定子集重跑 03→04→05（如修复左右方向歧义、更新 prompt 规则后补跑）。

用 `scripts/run_postprocess_keywords.sh`：修改顶部的 `FILTER_KEYWORDS`、`SOURCE_NAME`、`SUBSET` 后执行：

```bash
bash scripts/run_postprocess_keywords.sh
```

流程：
1. 备份原始 03/04/05 数据到带时间戳的目录
2. 用 `grep -iE` 筛选匹配关键词的记录
3. 清除这些 uid 在缓存中的旧结果
4. 重新运行 03→04→05
5. 将新结果按 uid 合并回备份的完整数据

要从某个 uid 开始重跑某步，直接从那步的输出文件里删掉该 uid 对应的行即可，重启后断点续传会把它判为"未处理"。
