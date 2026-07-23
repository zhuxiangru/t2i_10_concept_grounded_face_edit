# V4.8.2 smoke5b 5 条 — schema 枚举硬约束 + validator 拒写

**目的**: v4.8.1 tool 实数达标但 4/5 subagent 擅自改 schema (0-1 尺度, "reject"
"critical" 自由文本). v4.8.2 加两道防线:
1. PROMPT_JUDGE_V4.md Phase 3 明确列 verdict/severity/certainty 枚举 + 整数 0-10 约束
2. 12_append_verdict.py schema validator: 违规直接 exit 3 拒写, subagent 必须
   修正后重试

**参照 ground truth**: v4.6 smoke5b 5/5 (user_decisions_1783886146634.json),
v4.8 smoke5b 5/5 (JOURNEY 归档). v4.8.2 目标: 保持 5/5 + 全部 schema conformant.

**输入**: `rounds/round2/blinded_input_v4_smoke5b.jsonl` (复用)
**输出**: `rounds/round2/judge_agentloop_v4_8_2_smoke5b.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.8.2)。任务: 用 v4.8.2 SOP 判 5 条 sample.

v4.8.2 vs v4.8.1 关键区别 (3 处防漂移):
1. Schema 枚举硬约束 (PROMPT_JUDGE_V4.md Phase 3 顶部):
   - verdict_by_min_target ∈ {"pass", "fail", "border-pass", "border-fail"}
   - severity ∈ {"clean", "borderline", "moderate", "severe"}
   - min_score / score: 整数 0-10 (不允许 0-1 尺度 / 小数 / 字符串)
   - certainty ∈ {"certain", "plausible", "speculative"}
   - dp_scores[].dp_id 必填

2. **常见诱惑映射表** (PROMPT_JUDGE_V4.md Phase 3 中段, 关键):
   若你想写非枚举值 (如 "reject" / "critical" / 0-1 尺度), SOP 里有映射表告诉
   你正确写法. **写 JSON 前先查映射表**, 别自由发挥.
   - "reject" / "reject_due_to_X" → "fail" + 理由入 notes
   - "critical" → "severe"
   - "mild" / "minor" → "borderline" 或 "clean"
   - "high" → "severe" 或 "moderate"
   - 0-1 尺度 (如 0.2) → 乘 10 保持整数 (2)
   - 小数 (如 6.5) → 上取整或下取整整数

3. 12_append_verdict.py 加 schema validator:
   - 违反枚举 / 整数约束 / 缺 dp_id → exit code 3, 拒绝写入
   - 你必须看到 "wrote <uid> -> ... (append)" 才算成功
   - 若报 SCHEMA VALIDATION FAILED, 看错误信息 → 查 SOP 映射表 → 修正 JSON 重试

沿用 v4.8.1 全部 (DP11.4 tool 实数, DP11.3 caveat 严格, DP1.4 stylization,
out_of_frame, DP6.0b, baseline 归一化).

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP (v4.8.2 Phase 3 顶部读枚举硬约束):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (v4.8.1 DP11.4 tool 实数):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

4. Blinded input (5 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5b.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json (全部)
   - rounds/round2/judge_agentloop_v*.jsonl (v3-v4.8.1 全部)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/
   - rounds/round0/annotations.json  rounds/round1/annotations.json
   - rounds/round2/agreement*.json
   - rounds/round2/divergences_v3.jsonl
   - rounds/round2/diff_report.md
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json
   - snapshots/
   - data_split_v1.json

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 5 条走 Phase 0-3, DP11.2b/2c 跑 cv2 出实数 (Bash 输出模板 v4.8.1)
- 每条完成 append. 若 append 报 SCHEMA VALIDATION FAILED:
  * 看错误信息 (必然告诉你哪里错了)
  * 修正 JSON, 再 append
  * 不能改 script, 不能改路径, 不能跳过

- 输出 schema (v4.8.2 完整, 严格枚举):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: { ..., out_of_frame_regions: [...] },
      dp_scores: [
        { dp_id: "DP<N>_<name>",  // 必填
          score: <int 0-10>, score_band: [<int>, <int>],
          triggered_rule, raw_score, raw_deductions_sum,
          evidence_items: [
            { location, src, tgt,
              certainty: "certain"|"plausible"|"speculative",  // 严格枚举
              deduction, weighted_deduction, caveat }, ...
          ]
        }, ...
      ],
      dp11_baseline: { baseline_ssim: <float>, baseline_color_dist: <float>, ... },
      dp11_verifications: [
        { evidence_id, upstream_claim, upstream_certainty,
          ssim_value: <float>, color_dist: <float>,
          excess_ssim: <float>, excess_color: <float>,
          crop_verification, tool_measured_src, tool_measured_tgt,
          tool_shift: "<float>pp", tool_verification,
          verification, revised_certainty }, ...
      ],
      dp11_corrections,
      min_score: <int 0-10>,  // 整数
      min_score_band: [<int>, <int>],
      verdict_by_min_target: "pass"|"fail"|"border-pass"|"border-fail",  // 严格枚举
      severity: "clean"|"borderline"|"moderate"|"severe",  // 严格枚举
      notes
    }

- append:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_8_2_smoke5b.jsonl \
      append

执行模式:
- 5 条 (并行或顺序)
- 每条 echo "v4.8.2 smoke5b X/5 done (took N seconds)"
- 汇总:
  - 单条耗时
  - schema validator 拒写次数 (期望 0 一次通过, 若 >0 报告哪条失败原因)
  - DP11.2b/2c 实数产出率 (期望 100%)
  - 5 条 verdict 表
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_8_2_SMOKE5B_PROMPT.md
```
复制 code block 发送.

## 预期

- 时间: 25-40 分钟
- 判据:
  - schema validator 0 次拒写 → 完美防漂移
  - 5/5 与 v4.6/v4.8 verdict 一致 (case 1 border-pass, case 2 pass border, case 3 pass, case 4 fail, case 5 fail)
  - DP11.2b/2c tool 实数 100%
- 结果: 5/5 + 0 拒写 → fork v4.8.2 snapshot + 上 96 train
- 结果: <5/5 或有拒写 → 分析后 v4.8.3 微调
