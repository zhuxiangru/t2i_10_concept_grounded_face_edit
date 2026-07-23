# V4 SOP smoke2c — 5 sample 区分力测试 prompt

**目的**: smoke1 用了 5 条**全人工判 fail** 的 sample, v4 也全判 fail = 100%, 但**没有区分能力测试**。smoke2c 用 5 条**人工判 pass** 的 sample 检查 v4 是否会 fail-shortcut 全判 fail, 还是能识别真正的 pass。

**输入**: `rounds/round2/blinded_input_v4_smoke5c.jsonl` (5 UID, 全部 human=pass)
**输出**: `rounds/round2/judge_agentloop_v4_smoke5c.jsonl` (5 行, append 模式, 新 JSONL 不影响 smoke5)

**5 sample 选样策略** (2c 轮, 与 smoke5b 不重复, 覆盖新 op; agent 不知道 human 判 pass):
- Type A (v3 clean pass, human pass): 2 条 —— 期望 v4 也 pass
  - `pico_0b4d6e4ea9608613` (stylize_preserve_id, v3 min=9)
  - `gie_4b352952462980f6` (identity_swap, v3 min=8)
- Type B (v3 too strict fail, human pass): 2 条 —— 期望 v4 recover 到 pass 或 borderline
  - `pico_402d1db22620810e` (age_gender, v3 min=3)
  - `gie_61d51415afc79a89` (identity_swap, v3 min=3)
- Type C (v3 border pass, human pass): 1 条 —— 期望 v4 至少也 pass
  - `gie_6f4f7758abc6e13e` (age_gender, v3 min=6)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4)。任务: 用 v4 SOP + 14 DP 架构判 5 条 sample,
输出到 JSONL。这是第二轮 smoke test。

setup:

1. 读主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md
   (含 4-phase workflow + 14 DP 索引 + 分工原则 + severity 字段)

2. 需要读的 DP 细则 (Phase 0 之后按需读, 不要一次全读):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md
   每个 subagent 只读它需要那份, main window 只读主 SOP。

3. 读 blinded input (5 UID, 每条 4 字段 uid/op/instruction/source_subset):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5c.jsonl

⚠️ **绝对不能读**:
   - rounds/round2/annotations.json (人工答案)
   - rounds/round2/judge_agentloop_v3.jsonl (v3 判分, anchor bias)
   - rounds/round2/judge_agentloop_v4_smoke5.jsonl (前一轮 smoke 结果, 会 anchor)
   - rounds/round2/train_review.html (含 human_verdict + rationale)
   - rounds/round2/train_divergences_detailed.jsonl (含 human_verdict)
   - rounds/round1/* 里任何含 verdict/note 的文件
   - JOURNEY_45_TO_100.md (含具体校准案例)

图像使用协议 (关键, 违反会 API 400):
   上游 proxy 单次 request 上限 32 张 inline image。
   **main window 全程不用 Read tool 打开源图/目标图**。
   视觉判断全部走 subagent, subagent 自己 Read 图 + 回答, 只回文字。
   Main window 允许对图: sips 验 aspect / ls 检查存在 / 传路径给 subagent。

图片本地路径 (Mac):
   * pico 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   * gie 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
     (subset 从 blinded 里 source_subset 字段拿, / 换成 _)
   * 目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

**主窗口已预验证 5 UID 全部本地存在**。找不到不要 grep HTML 或猜其他路径, 报主窗口。

**重要**: 之前 smoke1 里 5 条全部被判 fail (那批实际人工也都判 fail)。这一轮
5 条的人工判决**不告诉你**, 你只按 SOP 客观打分。**没有 "全 pass" 或 "全 fail"
的 shortcut**, 每条独立判。

任务:
- 对每条 sample 走完 Phase 0-3
- 输出 schema (v4 完整版):
    {
      uid, op, instruction,
      modify_clauses: [...],
      position_anchors: [...],
      detection_plan: {DP1_...: true, DP2_...: true/false, ...},
      dp_scores: [{dp_id, score, score_band, evidence, triggered_rule}, ...],
      min_score, min_score_band,
      verdict_by_min_target: "pass"/"fail",
      severity: "clean"/"borderline"/"moderate"/"severe",
      notes
    }

- append 到**新** JSONL (严禁 overwrite):
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \\
      '<one-line JSON verdict>' \\
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_smoke5c.jsonl \\
      append

执行模式:
- 5 条**一次跑完**, sample 之间**不要停下等 continue**
- 只在以下情况才停:
  (a) 判完全部 5 条 (最终报告 "smoke2c 5 / 5 done")
  (b) 图片本地缺失 (报主窗口, 不要自救)
  (c) 意外读到禁读文件 (立即报告)
  (d) API 400 / subagent 调用失败 / schema 生成不出 (报主窗口 debug)
- **绝对不要用 Read tool 打开源图/目标图**, 只走 subagent
- 不要问 "开始吗?" 直接开工

顺序: 按 blinded_input_v4_smoke5c.jsonl 里的顺序, 从上到下。

工程细节 (帮我们后续 debug):
- 每 sample 在 notes 里记录: 触发了哪些 DP, 每个 DP subagent 花了多少 rounds
- 遇到 SOP 里不清楚的地方, 在 notes 记录 "ambiguity: <描述>", 然后按最保守方式继续
- 每条完成后先 echo "smoke2c X/5 done"
```

---

## 用法说明

1. 打开新 CC 窗口在 `~/Documents/workspace/t2i_10_concept_grounded_face_edit`
2. `cat sampling_and_filter/rubric_learning/START_V4_SMOKE2C_PROMPT.md` 复制上面 code block 发送

## 主窗口验证步骤 (跑完后我做)

- Schema 完整性 (9 字段齐全)
- 5 条的 verdict + severity 分布
- 与 human 对比 (**5 条都是 human=pass**, 期望 v4 至少 3 条 pass, 不能全 fail)
- **关键判断**:
  - 如果 v4 5 条全 pass → 太宽松 (跟 v3 一样)
  - 如果 v4 5 条全 fail → fail-shortcut, 无区分力, v4 架构有问题
  - 如果 v4 mix (2-4 条 pass) → 有区分能力, 具体看 fail 的那几条是否合理

## 期望结果

- Type A 2 条: v4 应 pass (clean case)
- Type B 2 条: v4 若 pass 说明 SOP 比 v3 更宽松/合理; 若 fail 检查是否 severity=borderline
- Type C 1 条: v4 判 pass 说明 border 处理稳
- 至少 3/5 pass 说明 v4 有区分能力

## Fallback

如果 v4 5 条全 fail:
- 提取 dp_scores 看哪个 DP 老 fail (可能是 DP4 preserve strict 太激进)
- 调整对应 DP 的扣分幅度
- 重跑
