# V4.6 smoke5b 全 5 条 — v4.6 稳定性测试

**目的**: v4.6 baseline 归一化在 case 1 (pico_ea85) 上首次抓到 9 处幻觉, 但 case 1 是**唯一**测过的 sample. 现在用同一套 v4.6 SOP 跑 smoke5b 全 5 条 (都是人工判 pass 的 sample), 看架构在其他 case 上稳不稳:
- baseline 控制区能不能自动找 (有些 case 可能没有明显天花板/框架)
- hallucination 抓到率能否维持 (v4.6 case1 = 9/12)
- 是否有新的失败模式 (bg 全是主体, 或整图 style transfer 无控制区)

**输入**: `rounds/round2/blinded_input_v4_smoke5b.jsonl` (5 UID)
**输出**: `rounds/round2/judge_agentloop_v4_6_smoke5b.jsonl` (5 行 append)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.6)。任务: 用 v4.6 SOP 判 5 条 sample。

v4.6 关键点 (与 v4 首轮相比):
- Evidence 结构化 + certainty 分层 (certain/plausible/speculative)
- DP4/5/9/10 每个扣分点必须有 location + src/tgt 描述 + certainty
- Certainty 加权: certain 全额, plausible 半计, speculative 不计
- DP11.1b: 上游含具体数字/百分比 → DP11 独立测量比对
- DP11.2b: DP6/DP13/DP12 spatial claim → DP11 用 OpenCV ORB+RANSAC / Haar 像素测量
- DP11.2c: DP4/DP9 非空间 claim → DP11 用 SSIM + color_dist 双轴 + **baseline 归一化**:
  * 选未修改控制区 (车顶/天花板/背景框架) 算 baseline_ssim + baseline_color_dist
  * 每个 evidence 算 excess = crop - baseline
  * 判定: excess_ssim>=-0.05 & excess_color<0.10 → hallucination (speculative);
           excess_color>0.25 → color_only_change (certain);
           excess_ssim<-0.15 → structural_change (certain);
           中间 → mid_change (plausible)
- DP6.0b: spatial shift 保守阈值 (<5% speculative, 5-10% plausible only)

**Bash 环境预装**:
- OpenCV 4.13 (含 SIFT/ORB/Haar/calcHist/compareHist)
- Pillow 12.1, NumPy 2.4, scikit-image 0.26 (含 SSIM)

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (v4.6 完整规则 + baseline 归一化代码):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. DP6 必读 (DP6.0b):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md

4. DP4/DP9 必读:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP4_preserve_strict.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP9_local_texture.md

5. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

6. Blinded input (5 条):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5b.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3-v4.6 所有旧版本, 尤其是 v4.1/v4.6 的 smoke5b 或 case1 结果)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json

图像使用:
   main window 不 Read 图。subagent 允许 Read 图 或 Bash + cv2/skimage.

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg  (subset 见 source_subset 字段)
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 逐条 sample 走 Phase 0-3
- 每条 sample DP11 必须:
  1. 一次性算 baseline (选控制区, 常用天花板/画框边缘/未提及背景)
  2. 每个 DP4/DP9 preserve evidence 算 excess = crop - baseline, 按 v4.6 判定表分类
  3. 每个 DP6 spatial claim 用 ORB+RANSAC / Haar 复测

- 输出 schema (v4.6 完整):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan, dp_scores,
      dp11_baseline: {
        control_bbox_src, control_bbox_tgt,
        control_description, baseline_ssim, baseline_color_dist
      },
      dp11_verifications: [
        {
          evidence_id, upstream_claim, upstream_certainty,
          dp11_src_actual, dp11_tgt_actual,
          dp11_measured_src, dp11_measured_tgt, dp11_magnitude, numeric_verification,
          tool_measured_src, tool_measured_tgt, tool_shift, tool_verification,
          ssim_bbox_src, ssim_bbox_tgt, ssim_value, color_dist,
          excess_ssim, excess_color, crop_verification,
          verification, revised_certainty
        }, ...
      ],
      dp11_corrections, min_score, min_score_band,
      verdict_by_min_target, severity, notes
    }

- append 到新 JSONL (5 行):
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_6_smoke5b.jsonl \
      append

执行模式:
- 5 条一次跑完
- 每 sample echo "v4.6 smoke5b X/5 done"
- notes 每条记录:
  - baseline 数值 + 控制区选哪里
  - DP11.2c 触发次数 + 抓到 hallucination 数
  - DP11.2b 触发次数 (spatial claim)
  - 遇到任何"没法找控制区"或"图像分辨率异常"等新失败模式
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_6_SMOKE5B_PROMPT.md
```
复制 code block 发送.

## 预期

- 时间: 90-120 分钟 (5 条, 每条 DP11 要跑多次 Bash)
- 关键看点:
  - 5 条 sample 是否都能找到 baseline 控制区
  - 每条 hallucination 抓到率 (v4.6 case1 = 9/12; 其他 case 是否维持?)
  - 5 条 verdict 是否有 pass (人工都是 pass, agreement 目标 3-5/5)
  - 是否有新的失败模式需要 v4.7 处理
