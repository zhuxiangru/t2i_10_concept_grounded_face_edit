# V4.5 case1 只跑 pico_ea851cc14578371b — SSIM + Color histogram 双轴

**目的**: v4.4 SSIM 单轴不可分辨 (笑容幻觉 SSIM 0.836 vs 夹克真色差 SSIM 0.843,
两者差 0.01). v4.5 加 HSV color histogram (Bhattacharyya distance) 做第二轴,
组合判定:
- SSIM>0.80 & color_dist<0.35 → hallucination speculative
- SSIM>0.80 & color_dist>0.50 → color_only_change 保留 certain
- SSIM<0.65 → structural_change 保留 certain
- 中间态 → plausible

**期望**: v4.5 case1 应从 v4.4 border-fail (min=5) → **border-pass** (min~7)
(3 处幻觉 SSIM+color 双轴归 speculative, 2 处真变化保留)

**输入**: `rounds/round2/blinded_input_v4_2_case1only.jsonl`
**输出**: `rounds/round2/judge_agentloop_v4_5_case1only.jsonl` (新)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.5)。任务: 判 1 条 sample。

v4.5 vs v4.4 关键区别:
- DP11.2c 从 SSIM 单轴 → SSIM + Color histogram 双轴
- 判定表:
  * SSIM>0.80 & color_dist<0.35 → hallucination → speculative
  * SSIM>0.80 & color_dist>0.50 → color_only_change → 保留 certain (真色差)
  * SSIM<0.65 → structural_change → 保留 certain
  * 中间态 → plausible
- 沿用 v4.3 DP11.2b (spatial 像素工具) + DP6.0b (保守阈值)

**Bash 环境预装**:
- OpenCV 4.13 (含 calcHist / compareHist / Bhattacharyya)
- Pillow 12.1
- NumPy 2.4
- scikit-image 0.26 (含 SSIM)

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. **DP11 必读** (含 DP11.2c v4.5 完整双轴代码):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. **DP6 必读** (DP6.0b):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md

4. **DP4/DP9 必读**:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP4_preserve_strict.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP9_local_texture.md

5. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

6. Blinded input:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_2_case1only.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3/v4/v4.1/v4.2/v4.3/v4.4)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json

图像使用:
   main window 不 Read 图。
   subagent 允许 Read 图 (视觉) 或 Bash + cv2/skimage (像素工具).

图片路径:
   源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_ea851cc14578371b.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/accessory_edit/attempts/generator/gpt-image-2/round0/png/pico_ea851cc14578371b.png

任务:
- 走完 Phase 0-3
- **关键**: DP11 收到 DP4/DP9 preserve claim (特定物件/文字/形状) 时,
  **必须**跑 SSIM + Color histogram 双轴测量.

  代码模板 (DP11.2c v4.5):
    import cv2, numpy as np
    from skimage.metrics import structural_similarity as ssim
    src_gray = cv2.imread(src_path, cv2.IMREAD_GRAYSCALE)
    tgt_gray = cv2.imread(tgt_path, cv2.IMREAD_GRAYSCALE)
    src_color = cv2.imread(src_path)
    tgt_color = cv2.imread(tgt_path)
    # 定位 crop bbox (手动指定 evidence.location, 或用 Haar/template match)
    src_g = src_gray[sy:sy+sh, sx:sx+sw]
    tgt_g = tgt_gray[ty:ty+th, tx:tx+tw]
    src_c = src_color[sy:sy+sh, sx:sx+sw]
    tgt_c = tgt_color[ty:ty+th, tx:tx+tw]
    h, w = min(src_g.shape[0], tgt_g.shape[0]), min(src_g.shape[1], tgt_g.shape[1])
    src_g_r = cv2.resize(src_g, (w, h))
    tgt_g_r = cv2.resize(tgt_g, (w, h))
    src_c_r = cv2.resize(src_c, (w, h))
    tgt_c_r = cv2.resize(tgt_c, (w, h))
    ssim_val = ssim(src_g_r, tgt_g_r, data_range=255)
    src_hsv = cv2.cvtColor(src_c_r, cv2.COLOR_BGR2HSV)
    tgt_hsv = cv2.cvtColor(tgt_c_r, cv2.COLOR_BGR2HSV)
    hs = cv2.calcHist([src_hsv], [0,1], None, [50,60], [0,180,0,256])
    ht = cv2.calcHist([tgt_hsv], [0,1], None, [50,60], [0,180,0,256])
    cv2.normalize(hs, hs); cv2.normalize(ht, ht)
    color_dist = cv2.compareHist(hs, ht, cv2.HISTCMP_BHATTACHARYYA)

  然后按判定表降级 certainty.

- 沿用 v4.3 DP11.2b: spatial claim 用 ORB+RANSAC / Haar 复测

- 输出 schema (v4.5, dp11_verifications 每项加 color_dist 字段):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan, dp_scores,
      dp11_verifications: [
        {
          evidence_id, upstream_claim, upstream_certainty,
          dp11_src_actual, dp11_tgt_actual,
          dp11_measured_src, dp11_measured_tgt, dp11_magnitude, numeric_verification,
          tool_measured_src, tool_measured_tgt, tool_shift, tool_verification,  // spatial
          ssim_bbox_src, ssim_bbox_tgt, ssim_value, color_dist,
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
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_5_case1only.jsonl \
      append

执行模式:
- 1 条一次跑完, 不问"开始吗"
- 完成 echo "v4.5 case1 done"
- notes 记录: DP11.2c 触发次数 / 每次 (ssim, color_dist) / 判定分类 / min_score 变化
```

---

## 用法

**必须开新 CC 窗口**（避免 v4.4 记忆污染）:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_5_CASE1_PROMPT.md
```
复制 code block 发送。

## 预期

- 时间: 25-35 分钟
- 关键看:
  - color_dist 值 (幻觉 <0.35, 真色差 >0.5)
  - crop_verification 分类是否合理
  - min_score 从 v4.4 的 5 涨到 7 (border-pass)
  - 3 处已知幻觉 (笑容/耳环/PUMA logo) 是否成功归 speculative
  - 夹克变暗是否保留为 color_only_change certain
