# V4.8.1 test probe 8 条 — DP11.4 tool 引用硬要求验证

**目的**: v4.8 test probe 8 条揭示 6/8 subagent 在 DP11.2b/2c 只描述"应该走 tool"
没跑实数. v4.8.1 加 DP11.4: tool 引用必须含 cv2 实数, 否则视为 tool_unavailable.

**输入**: `rounds/round2/blinded_input_v4_8_testprobe8.jsonl` (复用同 8 UID)
**输出**: `rounds/round2/judge_agentloop_v4_8_1_testprobe8.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.8.1)。任务: 用 v4.8.1 SOP 判 8 条 sample.

v4.8.1 vs v4.8 关键区别 (1 处):
- DP11.4 tool 引用必须含实数 (见 RULES_V4/DP11_agent_hallucination.md)
- DP11.2b/2c 触发时必须真跑 cv2 输出数值, 不能只文字描述
- 每个 verification 必须含:
  * DP11.2b: tool_measured_src / tool_measured_tgt (dict of numbers) + tool_shift + tool_verification
  * DP11.2c: ssim_value / color_dist / baseline_ssim / baseline_color_dist / excess_ssim / excess_color (全是 float)
- Bash 输出模板 (subagent 强制打印):
    DP11.2c crop [label]:
      bbox_src=[x,y,w,h], bbox_tgt=[x,y,w,h]
      crop_ssim=X.XXX, crop_color_dist=X.XXX
      excess_ssim=X.XXX, excess_color=X.XXX
      crop_verification=<category>
- 未跑 tool → 明确写 tool_unavailable + reason
- DP11 复核发现文字描述代替实数 → 恢复上游 certainty + 记 tool_output_not_numeric

沿用 v4.8 全部 (schema 硬要求, DP1.4, out_of_frame, DP6.0b, DP11.1b/2b/2c/3).

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (含 v4.8.1 DP11.4):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. 所有其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

4. Blinded input (8 UID, 复用 v4.8 那份):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_8_testprobe8.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json (全部 annotation)
   - rounds/round2/judge_agentloop_v*.jsonl (含 v4.8 testprobe8 自己)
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
- 8 条走 Phase 0-3
- **关键**: DP11.2b/2c 每次触发都必须真跑 cv2, 在 Bash 输出实数, 结果写到 verification 字段
- 每条完成 date 打时间戳, 便于计耗时

- 输出 schema (v4.8.1 完整):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: { ..., out_of_frame_regions: [...] },
      dp_scores: [...],
      dp11_baseline: {
        control_bbox_src, control_bbox_tgt, control_description,
        baseline_ssim,       // float, 必须实数
        baseline_color_dist  // float, 必须实数
      },
      dp11_verifications: [
        {
          evidence_id, upstream_claim, upstream_certainty,
          // v4.8.1 硬要求: 若走 DP11.2c, 以下必须全是 float
          ssim_bbox_src, ssim_bbox_tgt,
          ssim_value: <float>, color_dist: <float>,
          excess_ssim: <float>, excess_color: <float>,
          crop_verification: "hallucination|color_only_change|structural_change|mid_change|crop_unavailable",
          // 若走 DP11.2b, 以下必须实数
          tool_measured_src: {<field>: <float>}, tool_measured_tgt: {<field>: <float>},
          tool_shift: "<float>pp",
          tool_verification: "tool_confirmed|tool_partial|tool_disagrees|tool_unavailable",
          verification, revised_certainty
        }, ...
      ],
      dp11_corrections, min_score, min_score_band,
      verdict_by_min_target, severity, notes
    }

- append 到新 JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_8_1_testprobe8.jsonl \
      append

执行模式:
- 8 条并行 (subagent 起 8 个) 或顺序都行
- 每条完成 echo "v4.8.1 testprobe X/8 done (took N seconds)"
- 汇总:
  - 每条单条耗时
  - DP11.2b/2c 触发次数 + **实数产出次数** (期望 100%)
  - tool_output_not_numeric 修正次数 (期望 0)
  - caveat_unsupported_downgrade 修正次数 (期望 0)
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_8_1_TESTPROBE8_PROMPT.md
```
复制 code block 发送.

## 预期

- 时间: 25-40 分钟 (预期比 v4.8 稍慢, 因为多跑 cv2)
- 关键看:
  - DP11.2b/2c 每次触发都有 cv2 实数? (期望 100%)
  - min_score 是否与 v4.8 test probe 8 条一致 (期望 8/8 一致, 说明工具化后判决没变)
  - Sample 3 (body_edit) 之前已经跑了 cv2, 应该保持
  - Sample 2 (age_gender wrong-subject) 是否仍走 4 分钟扫描
  - 有无新 failure mode
