# V4.7 smoke5b 5 条 — schema 硬要求 + DP1 stylization + zoom out-of-frame

**目的**: v4.6 5/5 一致但 evidence 输出 schema 不严格 (case 4 DP4/DP6 evidence 空,
case 2 stylization 用 Lap var 单门限硬扣). v4.7 修 3 处优先级 1 改动:

1. Schema 硬要求: DP1/4/5/6/7/8/9/10 强制 `evidence_items` 数组 + caveat 字段
2. DP1.4 stylization: 指令未指定具体风格时判据放宽 (不能只用 Lap var 门限)
3. `detection_plan.out_of_frame_regions`: zoom/crop 类操作显式标 tgt 越框区域

**输入**: `rounds/round2/blinded_input_v4_smoke5b.jsonl` (5 UID)
**输出**: `rounds/round2/judge_agentloop_v4_7_smoke5b.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.7)。任务: 用 v4.7 SOP 判 5 条 sample.

v4.7 vs v4.6 关键区别 (3 处):
1. Phase 3 Schema 硬要求 (见 PROMPT_JUDGE_V4.md):
   - DP1/4/5/6/7/8/9/10 必须用 evidence_items 数组 (不允许单句 evidence 偷懒)
   - 每个 evidence_item 完整字段 (location/src/tgt/certainty/deduction/weighted_deduction + 可选 caveat)
   - 特殊状况必须写到 caveat 字段, 不能只在推理链嘴上说
2. DP1.4 stylization 判据 (见 RULES_V4/DP1_instruction_execution.md):
   - 指令未含具体风格词 (cartoon/oil/anime/watercolor 等) 只含模糊 "stylized" 时
   - **不能用 Laplacian variance 单门限**硬扣 certain
   - 放宽到 plausible, 加 caveat 注明"指令未指定具体形式"
3. detection_plan.out_of_frame_regions (新字段):
   - zoom / crop / face_edit 类操作, tgt 有 src 无的区域必须显式标出
   - 归属明确: 该区域内的内容归 DP1 target-absence 判, 不再走 DP4 preserve 扣分

**沿用 v4.6**: DP11.1b 数字复测 / DP11.2b spatial 像素工具 / DP11.2c SSIM+color
baseline 归一化 / DP6.0b 保守阈值.

**Bash 环境预装**:
- OpenCV 4.13 (含 SIFT/ORB/Haar/calcHist/compareHist)
- Pillow 12.1, NumPy 2.4, scikit-image 0.26 (含 SSIM)

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md
   (v4.7 Phase 3 硬要求)

2. DP11 必读 (v4.6 baseline 归一化 + 全部代码):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. DP1 必读 (v4.7 DP1.4 stylization 放宽):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP1_instruction_execution.md

4. DP6 必读 (DP6.0b):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md

5. DP4/DP9 必读:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP4_preserve_strict.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP9_local_texture.md

6. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

7. Blinded input (5 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5b.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3-v4.6 所有旧版本)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/ (人工裁决)
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json
   - snapshots/ (旧版本 SOP 快照)

图像使用:
   main window 不 Read 图。subagent 允许 Read 图 或 Bash + cv2/skimage.

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 逐条 sample 走 Phase 0-3
- Phase 0 特别注意: 若 op 是 face_edit / zoom / crop, 在 detection_plan 里
  显式列 out_of_frame_regions (tgt_bbox + reason)
- 若指令含 "stylized" 但未含具体风格词, DP1.4 判据自动放宽
- DP4/DP9 preserve 类扣分, 每个 evidence 必须完整 items 数组 + caveat
- DP11 走 v4.6 完整流程 (baseline + spatial 像素 + SSIM+color 双轴)

- 输出 schema (v4.7 每 DP items 数组, 加 caveat 和 out_of_frame_regions):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: {
        DP1_instruction_execution: true, DP2..., DP14...,
        out_of_frame_regions: [{tgt_bbox, reason}, ...]  // 新 v4.7
      },
      dp_scores: [
        {
          dp_id, score, score_band, triggered_rule,
          raw_score, raw_deductions_sum,
          evidence_items: [
            {
              location, src, tgt, certainty, deduction, weighted_deduction,
              caveat  // 特殊状况说明
            }, ...
          ]
        }, ...
      ],
      dp11_baseline, dp11_verifications, dp11_corrections,
      min_score, min_score_band, verdict_by_min_target, severity, notes
    }

- append 到新 JSONL (5 行):
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_7_smoke5b.jsonl \
      append

执行模式:
- 5 条一次跑完
- 每 sample echo "v4.7 smoke5b X/5 done"
- notes 每条记录:
  - schema 硬要求验证: 每 DP items 数目 (预期都非空)
  - DP1.4 stylization 是否触发 (case 2 pico_7dff)
  - out_of_frame_regions 是否有内容 (case 2 zoom, case 4 aspect drift)
  - baseline 数值 + DP11.2c 抓到幻觉数
```

---

## 用法

**必须开新 CC 窗口** (避免 v4.6 记忆污染):
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_7_SMOKE5B_PROMPT.md
```
文件名 V4_7. 复制 code block 发送.

## 预期

- 时间: 90-120 分钟 (5 条)
- 关键看:
  - 所有 DP 都有 evidence_items 数组 (case 4 DP6/DP4 不再空)
  - Case 2 stylization 从 certain 5 → plausible 1-2 (min score 应涨)
  - Case 2 zoom out_of_frame_regions 有值, 那些区域不再被 DP4 扣分
  - Case 1 保持 pass (baseline 归一化继续工作)
  - Case 3/4/5 保持一致
  - Agreement 目标: 5/5 (v4.6 已 5/5, 期望 v4.7 保持并提升 evidence 质量)
