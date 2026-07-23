# V4.6 case1 pico_ea851cc14578371b — baseline 归一化 SSIM + color

**目的**: v4.5 SSIM+color 双轴仍失效. 全图 tone shift 让所有 crop
color_dist > 0.35, 一处 hallucination 都识别不出. v4.6 加 baseline 归一化:
控制区先算 baseline, 每个 evidence 用 excess=crop-baseline 判定.

**输入**: `rounds/round2/blinded_input_v4_2_case1only.jsonl`
**输出**: `rounds/round2/judge_agentloop_v4_6_case1only.jsonl` (新)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.6)。任务: 判 1 条 sample。

v4.6 vs v4.5 关键区别 (DP11.2c 加 baseline 归一化):
- 选未修改控制区 (车顶/天花板/画框边缘) 算 baseline_ssim + baseline_color_dist
- 每个 evidence 算 excess_ssim = crop_ssim - baseline_ssim
                excess_color = crop_color_dist - baseline_color_dist
- 用 excess 判 (原始阈值扣掉 baseline 后):
  * excess_ssim>=-0.05 & excess_color<0.10 → hallucination (speculative)
  * excess_ssim>=-0.05 & excess_color>0.25 → color_only_change (保留 certain)
  * excess_ssim<-0.15 → structural_change (保留 certain)
  * 中间 → mid_change (plausible)
- 沿用 v4.3 DP11.2b (spatial 像素工具) + DP6.0b (保守阈值)

**Bash 环境预装**:
- OpenCV 4.13, Pillow 12.1, NumPy 2.4, scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (含 v4.6 baseline 归一化完整代码):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. DP6/DP4/DP9 必读:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP4_preserve_strict.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP9_local_texture.md

4. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

5. Blinded input:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_2_case1only.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3-v4.5 所有旧版本)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json

图像使用:
   main window 不 Read 图。subagent 允许 Read 图 或 Bash + cv2/skimage.

图片路径:
   源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_ea851cc14578371b.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/accessory_edit/attempts/generator/gpt-image-2/round0/png/pico_ea851cc14578371b.png

任务:
- 走完 Phase 0-3
- **关键 v4.6 步骤**:
  1. DP11 subagent 一开始就用 Bash 选控制区 (推荐 pico_ea85: 图像顶部
     0-15% 的车顶/天花板区域, 或 subagent 自选) 算 baseline_ssim,
     baseline_color_dist
  2. 每个 DP4/DP9 preserve evidence, 定位 crop, 算 crop_ssim +
     crop_color_dist + excess_ssim + excess_color
  3. 按 excess 值判 crop_verification, 降级 certainty

- 输出 schema (v4.6, dp11_verifications 加 baseline + excess 字段):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan, dp_scores,
      dp11_baseline: {  // v4.6 新: 整个 sample 共 1 组
        control_bbox_src, control_bbox_tgt,
        baseline_ssim, baseline_color_dist
      },
      dp11_verifications: [
        {
          evidence_id, upstream_claim, upstream_certainty,
          dp11_src_actual, dp11_tgt_actual,
          dp11_measured_src, dp11_measured_tgt, dp11_magnitude, numeric_verification,
          tool_measured_src, tool_measured_tgt, tool_shift, tool_verification,  // spatial
          ssim_bbox_src, ssim_bbox_tgt, ssim_value, color_dist,
          excess_ssim, excess_color,  // v4.6 新
          crop_verification: "hallucination|color_only_change|structural_change|mid_change|crop_unavailable",
          verification, revised_certainty
        }, ...
      ],
      dp11_corrections, min_score, min_score_band,
      verdict_by_min_target, severity, notes
    }

- append 到新 JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_6_case1only.jsonl \
      append

执行模式:
- 1 条一次跑完, 不问"开始吗"
- 完成 echo "v4.6 case1 done"
- notes 记录: baseline 数值 / 每个 evidence 的 (ssim, color_dist, excess_ssim, excess_color, crop_verification) / min_score 变化
```

---

## 用法

**必须开新 CC 窗口** (避免 v4.5 记忆污染):
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_6_CASE1_PROMPT.md
```
文件名 V4_6 (数字 6). 复制 code block 发送.

## 预期

- 时间: 30-40 分钟
- 关键看:
  - baseline_ssim / baseline_color_dist 数值
  - 幻觉 case (mouth/earring/PUMA/URDY) excess_color 应 <0.15
  - 真变化 case (window/lights) excess_color 应 >0.3
  - min_score 从 v4.5 的 3 涨到 6-7
  - verdict 从 fail moderate → border-pass
