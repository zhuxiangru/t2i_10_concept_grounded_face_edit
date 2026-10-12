# 任务：rubric v7 → v8，让 rubric 能从多张候选图里选出最好的一张

## 你在哪、读什么

工作目录：`/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/`

现有版本：`rubric_learning_v7/`（基于 v6，只加了 DP15 一条链）。`rubric_learning_v8/` 还不存在。

## 方法论要求（这几条不是客套，是硬要求）

1. **完整读代码，不要靠 grep 猜。** 要判断一个函数干什么，就把它从头读到尾。grep 只用来定位，不用来下结论。
2. **以磁盘上的数据为准。** 文档、注释、docstring、README 都可能是过期的。凡是「某字段叫什么」「某文件在不在」「某数量是多少」，一律实际打开文件、实际数一遍，不要引用文档里的说法。
3. **引用要给 `文件:行号`**，让人能点开核对。
4. **不确定就说不确定。** 宁可说「这点我没验证」，也不要给一个听起来合理但没查过的答案。
5. **改动前先说清现状。** 不要直接开始改文件。

---

## 背景：为什么现在能做这件事了

`rubric_learning_v7/README.md:19-21` 原文：

> Candidate grouping and top-1 selection are intentionally not implemented yet.
> There are no candidate samples or agreed human preference labels to define
> that interface against. They should be added after the data discussion.

v7 当初就是卡在「没有候选图」停下的。现在这个前置条件满足了：

**上游 07 步已经跑完，候选图在盘上。** 位置：

```
/home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/
  outputs/01_collect_and_generate_candidates/pico-banana-400k/pico/{sft,preference,multi-turn}/hc_labeled.jsonl
```

图片池（每个 uid 一个目录，图片命名 `gen<N>.png`）：

```
/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/{sft,preference,multi-turn}/attempts/generator/gpt-image-2/round0/png/<uid>/gen<N>.png
```

源图（自然图 A）：

```
/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/<real_image_ref>
```

**第一件事就是去实际读这些文件**，搞清楚 JSONL 每条记录的真实结构。特别是：
- 候选图列表在哪个字段下、每个候选的结构长什么样（不要相信我这里的描述，去读真实数据）
- 指令在哪个字段（提示：是 `forward_info.summary.instruction`，但请自己验证）
- 源图字段名是什么、怎么拼出源图的完整路径
- 一条记录有几张候选图、是否有记录候选图为 0

07 那边有个模块叫 `01_collect_and_generate_candidates.py`，是**格式的唯一权威来源**，它写出的字段就是标准。要理解字段含义就读它。**但绝对不要修改它** —— 这是硬约束。

---

## 待办一：DP15 的 SOP 文件有两份，搞清楚该留哪份

盘上有两份 `dp15_minimal_edit_mini.md`，都是 332 行，但 **md5 不同**：

| 路径 | mtime | 标题 | 判定单位 |
|---|---|---|---|
| `.../07_generate_tgt_image/src/sop/dp15_minimal_edit_mini.md` | Sep 1 07:18 | `Per-ROI Judge Mini-SOP` | 每个 ROI |
| `rubric_learning_v7/sop/dp15_minimal_edit_mini.md` | Sep 1 10:32 | `Full-image Judge Mini-SOP` | 每对 source/target 跑一次 |

已知情况：
- v7 那份**更晚**，而且是**被代码实际加载的那份**（`rubric_learning_v7/tools/mllm_crop_judge.py:6` 的注释说每个 DP 从 `sop/dp{N}_*.md` 读自己的 mini-SOP —— 请读代码验证实际的加载路径逻辑，注释可能不准）。
- 07 那份在 07 目录里**没有任何代码引用**（在 `07_generate_tgt_image/src` 下 grep `sop` 和 `dp15` 都是 0 命中）。

要做的：
1. `diff` 这两份的**全部**差异，不只是标题。
2. 判断 07 那份（per-ROI 版）里有没有 v7 那份（全图版）**丢掉的判据、anchor example、边界情况**。旧变体里常有后来被误删的有价值内容。
3. 给结论：v7 那份是否需要吸收 07 那份的某些内容；07 那份是否该删。
4. **不要直接删** 07 那份。列出你的判断和依据，等确认。

---

## 待办二：v8 的主体 —— 从 N 张候选图里选 top-1

现在的 rubric 是「判一对 source/target 合不合格」。`rubric_learning_v7/orchestrator/judge_one.py`（855 行）是单对的入口。

v8 要的是「给一组候选图排序、选出最好的一张」。这不是同一件事，要想清楚以下问题，**每个都要先读代码再回答**：

### 2.1 现有打分能不能直接用来排序

读 `orchestrator/aggregator.py`（338 行），搞清楚：
- 最终分是怎么聚合出来的（v7 README 说是 min-of-DP，请验证）
- min-of-DP 的值域和粒度是什么。**这是关键问题**：如果分数是 1-10 的整数，而且瓶颈维度决定总分，那么 10 张候选图很可能**大面积同分**。同分了怎么选？
- 有没有比 min 更细的信息可用来 tie-break（各 DP 的原始分、置信度、判词）

### 2.2 选图需要什么新机制

至少要考虑（不限于）：
- **同分怎么破**：tie-break 的依据是什么？次低分？特定 DP 优先？还是需要一个候选图之间**互相比较**的新判定（pairwise）？
- **绝对判定 vs 相对判定**：现在每张图是独立打分的。选最好的一张，可能需要把多张图放在一起让 judge 直接比。这两种路线的成本和可靠性差别很大，要分析清楚再选。
- **全挂了怎么办**：如果 10 张全部不合格，是选一个"最不差的"，还是返回"无可用候选"？这个决定会影响下游。
- **成本**：一条记录 10 张候选图，每张跑一遍完整 DP1-15 是多少次 MLLM 调用？全量数据下总成本是多少？有没有分级策略（先便宜地筛掉明显差的，再对剩下的精判）？

### 2.3 数据和评测入口是缺的

- `rubric_learning_v7/data/config.py` 只有 10 行，`TRAIN_MANIFEST = None`、`TEST_MANIFEST = None`。
- v6 有 `scripts/run_train96.py`、`rounds/`、`snapshots/`，**v7 全都没有** —— v7 没有跑批入口，只有 `judge_one` 这个单对函数。请自己核实 v7 的 `scripts/` 下有什么。
- 所以 v8 需要：候选图分组的 manifest 格式、一个能跑批的入口、结果落盘格式。

### 2.4 没有人工标注

v7 README 说缺 "agreed human preference labels"。现在依然没有。所以要回答：**在没有人工偏好标签的情况下，怎么知道 v8 选得对不对？** 这个问题必须有答案，否则 v8 做完了也无法验证。可能的方向（自己判断可行性，别照抄）：先小样本人工看、用数据集自带的 A' 作参照、一致性检验。

---

## 交付要求

**不要一上来就改代码。** 先给一份现状与方案，包含：

1. **候选图数据的真实结构** —— 基于实际读到的 JSONL，给出字段路径和一条真实记录的样子（图片路径可以省略中间目录，但字段名必须是真的）。
2. **两份 dp15 SOP 的完整差异**和留哪份的判断。
3. **min-of-DP 能否直接排序的结论** —— 特别是同分率。如果能，实际跑几条候选图统计一下同分情况，用数据说话。
4. **v8 的设计方案** —— 选图机制、成本估算、要新增/修改哪些文件。
5. **怎么验证 v8 选得对** —— 在没有人工标签的前提下。
6. **不确定的地方单独列一节**，标明为什么不确定、需要什么信息才能确定。

v8 的建立方式（从 v7 复制一份，还是在 v7 上直接改）也请给建议 —— 注意 v6→v7 的先例是**整目录复制**，v7 只改了 5 个文件。这种做法的代价和好处都要说。