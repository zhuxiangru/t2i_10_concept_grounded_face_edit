# V4 SOP smoke test — 5 sample 试跑 prompt

**目的**: 验证 v4 SOP + 14 DP 架构的工程链路 (Phase 0 分类器 / subagent 分发 / Phase 2 汇总 / severity 计算) 是否正常工作。5 sample 覆盖不同 op 和 DP 触发场景。**这是 smoke test, 不是 agreement 评估**——重点是"流程走通没", 不是"分对不对"。

**输入**: `rounds/round2/blinded_input_v4_smoke5.jsonl` (5 UID)
**输出**: `rounds/round2/judge_agentloop_v4_smoke5.jsonl` (5 行, append 模式)

**5 sample 覆盖的关键 DP**:
- `gie_587e17043d5dbe0f` (body_edit): DP1 target 消失 + DP11 幻觉复验
- `gie_ade53d12455fe95e` (clothing_edit): DP3 form 溢出
- `gie_a2917bfcbe01de3d` (hair_edit): DP7 世界知识 (v4 全新)
- `gie_747c459bcb8a8106` (multi_person_edit): DP3 + DP6 + DP12 组合
- `gie_e9332f9bcba38994` (age_gender): DP4 显著色调 + DP10 透视

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4)。任务: 用 v4 SOP + 14 DP 架构判 5 条 sample,
输出到 JSONL, 主窗口后续验证工程链路是否正常。

setup:

1. 读主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

   (含 4-phase workflow + 14 DP 索引 + 分工原则 + severity 字段)

2. 需要读的 DP 细则 (Phase 0 之后按需读, 不要一次全读):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

   每个 subagent 只读它需要那份, main window 只读主 SOP。

3. 读 blinded input (5 UID, 每条 4 字段 uid/op/instruction/source_subset):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5.jsonl

⚠️ **绝对不能读**:
   - rounds/round2/annotations.json (人工答案)
   - rounds/round2/judge_agentloop_v3.jsonl (v3 判分, anchor bias)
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

- append 到 JSONL (严禁 overwrite):
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \\
      '<one-line JSON verdict>' \\
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_smoke5.jsonl \\
      append

执行模式:
- 5 条**一次跑完**, sample 之间**不要停下等 continue**
- 只在以下情况才停:
  (a) 判完全部 5 条 (最终报告 "smoke 5 / 5 done")
  (b) 图片本地缺失 (报主窗口, 不要自救)
  (c) 意外读到禁读文件 (立即报告)
  (d) API 400 / subagent 调用失败 / schema 生成不出 (报主窗口 debug)
- **绝对不要用 Read tool 打开源图/目标图**, 只走 subagent
- 不要问 "开始吗?" 直接开工

顺序: 按 blinded_input_v4_smoke5.jsonl 里的顺序, 从上到下。

工程细节 (帮我们后续 debug):
- 每 sample 在 notes 里记录: 触发了哪些 DP, 每个 DP subagent 花了多少 rounds
- 遇到 SOP 里不清楚的地方, 在 notes 记录 "ambiguity: <描述>", 然后按最保守方式继续
- 每条完成后先 echo "smoke X/5 done"
```

---

## 用法说明

1. 打开新 CC 窗口在 `~/Documents/workspace/t2i_10_concept_grounded_face_edit`
2. `cat sampling_and_filter/rubric_learning/START_V4_SMOKE_PROMPT.md` 复制上面 code block 发送

## 预期

- 时间: 30-45 分钟 (5 sample × 6-9 min/sample, 14 DP 触发场景多)
- 判完后主窗口验证:
  1. 5 行 JSONL, schema 完整含 detection_plan/dp_scores/severity
  2. 与 walk-through 结果对比: 5 条都应判 fail
  3. severity 分布: 应有 severe (sample 5/6/7/8) + moderate (sample 4)
  4. subagent 调度: 每 sample 触发 8-12 个 DP (根据 op)

## Fallback plan

如果 subagent 输出 schema 错乱 (类似 round1 baseline 那 3 条):
- 保留 JSONL 数据不动
- 主窗口做 schema remap (类似 pre_schema_fix.bak)
- 更新 12_append_verdict.py 加 schema 验证 gate 防止未来重复

如果触发 API 400 image cap:
- 检查是不是 main window 误用 Read tool 打开图
- Prompt 里加更硬的 fail-fast 约束
