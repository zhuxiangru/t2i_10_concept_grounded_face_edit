# V4.2 case1 只跑 pico_ea851cc14578371b — 验证 DP11.1b 数字复测

**目的**: v4.1 判 case 1 (pico_ea85) fail severe (min=3, DP6=3), 关键 evidence 是
"主体放大 10-15% (certain)"。用户目测看不出。独立复测 (Anthropic Agent 工具) 结果
是 ~10% (plausible), 位于 SOP 阈值边界。

v4.2 加了 **DP11.1b 数字复测强制规则**: 上游 evidence 含具体百分比/数字时,
DP11 subagent 必须独立测量, 阈值边界或差 >20% 都降 certainty。

**期望**: v4.2 case 1 应该从 v4.1 fail severe → **fail moderate 或 border pass**
(因为 DP6-e2 certain→plausible, weighted_deduction 5→3, DP6 从 3 变 5)。

**输入**: `rounds/round2/blinded_input_v4_2_case1only.jsonl` (1 UID)
**输出**: `rounds/round2/judge_agentloop_v4_2_case1only.jsonl` (1 行, append 模式)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.2)。任务: 用 v4.2 SOP + 14 DP + certainty
+ DP11.1b 数字复测架构判 1 条 sample。这是 v4.2 DP11.1b 规则的验证测试。

setup:

1. 读主 SOP (v4.2, 含 certainty 加权规则 + Phase 2 汇总):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. 需要读的 DP 细则 (按需, DP11 必读 — 含 DP11.1b 新规则):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

   **DP11.1b 是关键新规则**: 上游 evidence 若含具体百分比/数字, DP11 subagent
   必须独立测量, 与上游数字对比:
   - 相对差 ≤20%: match
   - 相对差 20-50%: 降 certainty 一级
   - 相对差 >50% 或方向反: 降到 speculative
   - 阈值边界 (如 SOP 10-15% 判 fail, 实测 ~10%): 强制降 certain → plausible

3. 读 blinded input:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_2_case1only.jsonl

⚠️ **绝对不能读**:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3/v4/v4.1)
   - rounds/round2/v*_review.html (含之前的 review)
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json (用户裁决)

图像使用协议:
   main window 全程不 Read 图。视觉判断走 subagent。

图片本地路径:
   源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_ea851cc14578371b.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/accessory_edit/attempts/generator/gpt-image-2/round0/png/pico_ea851cc14578371b.png

任务:
- 走完 Phase 0-3
- **重点**: 如果任何 preserve 类 subagent (DP4/DP5/DP6/DP9/DP10) 给出的
  evidence 含**具体数字/百分比** (如 "17-19%", "10-15%", "距顶 X px"),
  DP11 subagent **必须**独立看两图, 自己给出数字, 走 DP11.1b 数字复测流程。

- **输出 schema (v4.2, 每个 evidence_item 加 dp11 复测字段)**:
    {
      uid, op, instruction,
      modify_clauses, position_anchors,
      detection_plan: {...},
      dp_scores: [
        {
          dp_id, score, score_band,
          raw_score, raw_deductions_sum,
          evidence_items: [
            {location, src, tgt, certainty, deduction, weighted_deduction}, ...
          ],
          triggered_rule
        }, ...
      ],
      dp11_verifications: [
        {
          evidence_id, upstream_claim, upstream_certainty,
          dp11_src_actual, dp11_tgt_actual,
          dp11_measured_src, dp11_measured_tgt, dp11_magnitude,
          numeric_verification: "n/a|match|off_by_moderate|off_by_severe|threshold_edge",
          verification: "Confirm|Downgrade-plausible|Downgrade-speculative|Reverse",
          revised_certainty
        }, ...
      ],
      dp11_corrections: [
        {target_dp, evidence_id, old_certainty, new_certainty,
         old_weighted_deduction, new_weighted_deduction}, ...
      ],
      min_score, min_score_band,
      verdict_by_min_target,
      severity,
      notes  // 记录 DP11.1b 是否触发, 触发了几次, 每次结论
    }

- append 到**新** JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \\
      '<one-line JSON verdict>' \\
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_2_case1only.jsonl \\
      append

执行模式:
- 1 条一次跑完
- 完成后 echo "v4.2 case1 done"
- notes 记录:
  - DP11.1b 触发了几次 (哪些上游 evidence 含数字)
  - 每次独立测量结果 vs 上游数字
  - 降级前后 min_score 变化
```

---

## 用法

新 CC 窗口 → `cat sampling_and_filter/rubric_learning/START_V4_2_CASE1_PROMPT.md` → 复制 code block 发送

## 预期

- 时间: 15-20 分钟
- 关键看: DP6-e2 是否触发 DP11.1b, 独立测量结果, certainty 是否降级
- 如果 DP6-e2 从 certain(5) → plausible(3), DP6 从 3 → 5, min_score 变 5, verdict 可能变 border-pass
