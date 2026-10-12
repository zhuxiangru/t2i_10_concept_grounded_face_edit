# Round1 无泄漏 baseline tail3_rerun 重判 prompt

**目的**：round1 baseline 117 条已 clean 判完（写入 `judge_agentloop_v3_baseline.jsonl`）。剩余 **3 条 tail** 需在**全新未污染窗口**跑完，追加到同一 JSONL，凑齐 120。

**输入**：`rounds/round1/blinded_input_v3_tail3_rerun.jsonl`（只含这 3 UID）
**输出**：**append** 到已存在 117 行的 `rounds/round1/judge_agentloop_v3_baseline.jsonl`（最终 120 行）

**关键约束**：上游 API proxy 单次 request 上限 32 张 inline image；main window 每 Read 一张源图/目标图，它就永远留在对话历史里累积，跑几条就爆 400。**这次的规矩：main window 完全不 Read 图，视觉判断全部走 subagent (Task)，subagent 只回文字**。

---

## 复制到新窗口的 prompt

```
背景：image-edit quality judge baseline 项目。当前 baseline JSONL 已判
117 条 clean sample。剩余 3 条 tail 需在全新窗口无泄漏判完, 追加到
同一 JSONL, 凑齐 120。你没做过任何 round1 判分。

**执行模式（重要）**: 3 条连续跑完, 中间不要停下等确认。
只在以下情况才 STOP:
  (a) 需要读禁读文件才能继续 → 报主窗口, 不要自救
  (b) 图片本地缺失 → 报主窗口, 不要 grep HTML 或猜其他路径
  (c) SOP 无法覆盖的真·边界情况 → 报主窗口讨论
除此之外, 3 条完整跑完再来找我。

**图像使用协议（关键, 违反会 API 400）**：
上游 proxy 单次 request 上限 32 张 inline image。**main window 全程不用
Read tool 打开源图/目标图**。视觉判断全部走 subagent (Task tool), subagent
自己 Read 图 + 回答具体问题, 只回文字给 main window。main window 拿到
subagent 的文字回答后打分。

Main window 允许对图做的操作**仅限**:
  - `sips -g pixelWidth -g pixelHeight <path>` 验 aspect (不 Read)
  - 检查文件存在 (`ls`, `stat`)
  - 传路径给 subagent
Main window **禁止**:
  - Read tool 读 .jpg / .png (会把图 bytes 塞进 main context, 累积爆 32)
  - Bash `cat` / `base64` 打开图
  - 任何把图 bytes 拉到 main context 的操作

subagent prompt 模板参考:
  "读 <src_path> 和 <tgt_path>, 回答: [具体问题]。只回文字答案, 不要
   引用 image data。"

即使 sample 只有 3 条也严格遵守此协议 —— 是习惯问题, 别偷懒。

setup：

1. 读 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V3.md
   (4-phase workflow + 3 pillars + 8 calibration rules)

2. 读 tail3_rerun blinded input (只有 4 字段 uid/op/instruction/source_subset):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round1/blinded_input_v3_tail3_rerun.jsonl

3. 判分逻辑：走 v3 SOP 的 Phase 1-4，严格按 8 条 rule。

⚠️ **绝对不能读**（含人工答案或早期判分，读了会污染）:
   - rounds/round1/annotations.json
   - rounds/round1/blinded_input_v3.jsonl (全量 120，只准读 tail3_rerun 那个)
   - rounds/round1/blinded_input_v3_tail20.jsonl / blinded_input_v3_tail2.jsonl (旧的 tail 输入, 只准读 tail3_rerun 那个)
   - rounds/round1/judge_agentloop_v3_baseline.jsonl (前 117 条 clean rows，会 anchor 你的评分习惯)
   - rounds/round1/judge_agentloop_pilot_v3.jsonl
   - rounds/round1/judge_agentloop_smoke*.jsonl
   - rounds/round1/false_fail_review.html
   - rounds/round1/divergence_review_100.html
   - rounds/round1/divergence_review*.html
   - rounds/round1/human_label_corrections_v3.json
   - JOURNEY_45_TO_100.md (含具体校准案例)

4. 图片缺失 fail-fast (关键):
   如果 sips 或 subagent 报告某张图不存在:
   - 立即 STOP, 主窗口通知
   - 绝对不要 grep/read HTML / annotations / pilot / review 文件试图找图
   - 绝对不要猜其他路径前缀
   主窗口已预验证 3 UID 全部本地存在 (_smoke_mirror 下),
   找不到就是路径拼错了, 报给主窗口修, 不要自救。

任务：
- 3 个 sample 每个走完 Phase 1-4
- **只 append 模式**, 严禁 overwrite:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \\
      '<one-line JSON verdict>' \\
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round1/judge_agentloop_v3_baseline.jsonl \\
      append
    arg3 只能是 "append", 传 "overwrite" 会毁掉前 117 条 clean rows

- schema (无 human_verdict, 盲测):
    { uid, modify_targets, preserve_targets, min_modify_score,
      min_preserve_score, verdict_by_min_target, notes }
- 边界情况 notes 记用了哪条 rule

工具 / 权限：
- **不用 Read tool 打开图** (见图像使用协议)
- Bash + sips -g pixelWidth -g pixelHeight 每 sample 强制验证 aspect
- Agent (general-purpose subagent) 做**所有**视觉判断:
  count 类 (数柱子/球员/物体) + binary presence ("是否有 X" 用具体特征
  查询, 不用宏观 "is the person preserved") + 每条 sample 的全局 pass/fail
  证据收集
  subagent 内部 Read 图, 只回文字答案给你

图像路径 (Mac 本地, 严格用这些前缀):
  * pico 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
  * gie 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
    subset 从 blinded 里 source_subset 字段拿, 把 / 换成 _
    (e.g. "omniedit/complex" → omniedit_complex; "hqedit/generate" → hqedit_generate;
     "pico/sft" 等 pico 子集不适用 gie 路径)
  * 目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

**任何情况下都不要在 `/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/` (项目源码根) 下找图**, 那里没图, 只有代码。图全在 `_smoke_mirror` 镜像下。

优先级：
- 严格盲测 > 准确 > 快
- 每 sample 3-5 min, 不要为省时间跳过 subagent 验证

盲测原则再强调：
- 不读任何禁读文件 (见上面 ⚠️ 列表)
- 就当作是完全没做过 round1 的 fresh agent
- 判分过程中如果不小心 read 了泄漏文件, 立即 STOP 并在主窗口报告

**执行模式（必读）**：
- 收到这条 prompt 后**立即开始**, 不要回复 "好的我开始了" 之类的确认
- 3 条**一次跑完**, sample 之间**不要停下等 continue/继续**
- 只在以下情况才停:
  (a) 判完全部 3 条 (最终报告 "tail 3 / 3 done")
  (b) 图片缺失 (fail-fast, 见上)
  (c) 意外读到禁读文件 (立即报告)
- **绝对不要用 Read tool 打开源图/目标图** (见图像使用协议), 只走 subagent
- 不要在这条 prompt 末尾问 "开始吗?" —— 直接开工
```

## 用法说明

1. 打开新 CC 窗口在 `~/Documents/workspace/t2i_10_concept_grounded_face_edit`
2. Shift+Tab → auto-accept edits
3. `cat sampling_and_filter/rubric_learning/START_ROUND1_BASELINE_PROMPT.md` 复制上面 code block 粘贴发送

## 预期

- 时间：10-15 分钟（3 sample × 3-5 min/sample）
- 判完后 baseline JSONL 从 117 行 → 120 行
- **期望结果**：baseline 无泄漏 agreement 在 40-55% 附近（跟 round2 的 48.1% 相似）
- **判完后**主窗口跑 agreement:
```
python3 scripts/10_compute_agreement.py \
    rounds/round1/judge_agentloop_v3_baseline.jsonl \
    rounds/round1/annotations.json \
    --divergences-out rounds/round1/divergences_baseline.jsonl
```
不用 `--corrections`, 要拿**纯 baseline**。

