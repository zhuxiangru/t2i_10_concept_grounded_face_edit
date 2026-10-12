# V4.1 SOP smoke test — 重跑 smoke5b 验证幻觉治理

**目的**: v4.1 引入证据强度分层 (certain / plausible / speculative) + DP11 独立复核变化 claim + DP4.3 三层授权。用相同 5 条 sample (smoke5b UID) 复跑, 直接对比 v4 vs v4.1 幻觉率。

**输入**: `rounds/round2/blinded_input_v4_smoke5b.jsonl` (5 UID, 与之前一致)
**输出**: `rounds/round2/judge_agentloop_v4_1_smoke5b.jsonl` (新 JSONL, 不覆盖 v4)

**期望**:
- v4 smoke5b: 0/5 agreement, 大量 subagent 幻觉
- v4.1 smoke5b: 更多 pass (至少 1-2 条), evidence_items 结构化, 幻觉多数被 DP11 降级为 speculative

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.1)。任务: 用 v4.1 SOP + 14 DP + certainty
分层架构判 5 条 sample。这是 v4.1 的第一次真跑, 验证幻觉治理效果。

setup:

1. 读主 SOP (v4.1, 含 certainty 加权规则):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. 需要读的 DP 细则 (Phase 0 之后按需读):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

3. 读 blinded input:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5b.jsonl

⚠️ **绝对不能读**:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v3.jsonl (v3)
   - rounds/round2/judge_agentloop_v4_smoke5*.jsonl (v4 结果, anchor bias)
   - rounds/round2/v4_smoke5*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - JOURNEY_45_TO_100.md

图像使用协议 (关键):
   main window 全程不 Read 图, 视觉判断走 subagent。

图片本地路径 (Mac):
   pico 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 对每条 sample 走完 Phase 0-3
- **重点**: preserve 类 subagent (DP4/DP5/DP9/DP10) 必须为每个扣分点输出
  evidence_item, 含:
    location / src / tgt / certainty (certain/plausible/speculative) /
    deduction / weighted_deduction
- **DP11 必须独立复核** 前面 subagent 的每个 evidence_item, 输出 verifications
  和 corrections_to_upstream。DP11 复核完成后, upstream DP 分数用**校正后**的
  weighted_deduction 重算, min_score 用校正后的。

输出 schema (v4.1 完整):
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
      dp11_corrections: [ // DP11 复核后的调整
        {target_dp, evidence_id, old_certainty, new_certainty,
         old_weighted_deduction, new_weighted_deduction}, ...
      ],
      min_score, min_score_band,
      verdict_by_min_target,
      severity: "clean" / "borderline" / "moderate" / "severe",
      notes
    }

- append 到**新** JSONL (v4.1 新文件, 不影响 v4):
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \\
      '<one-line JSON verdict>' \\
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_1_smoke5b.jsonl \\
      append

执行模式:
- 5 条一次跑完
- 每 sample echo "v4.1 smoke X/5 done"
- notes 记录:
  - 触发了哪些 DP
  - DP11 校正了几个 evidence (幻觉降级数)
  - 校正前后 min_score 变化
- 遇到 SOP 不清楚的地方 记 "ambiguity: <描述>"

关键: 之前的 v4 有严重视觉幻觉问题 (subagent 说变化实际没变化)。
v4.1 用 certainty 分层 + DP11 独立复核治理。每个 evidence 必须:
- 有具体 location (不能是"面部"这种模糊描述)
- 有 src/tgt 对比描述 (不能只写"变了")
- 有 certainty 判定 (你多有把握)
```

---

## 用法

新 CC 窗口 → `cat sampling_and_filter/rubric_learning/START_V4_1_SMOKE_PROMPT.md` → 复制发送

## 预期

- 时间: 30-45 分钟
- v4.1 的 evidence_items 应该比 v4 少 50%+ (幻觉被 DP11 降级)
- 至少 1-2 条 pass (对比 v4 全 fail)
