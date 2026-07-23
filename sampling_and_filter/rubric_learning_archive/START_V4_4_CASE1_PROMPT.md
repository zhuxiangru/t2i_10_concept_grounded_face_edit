# V4.4 case1 只跑 pico_ea851cc14578371b — 验证 DP11.2c SSIM crop

**目的**: v4.3 case1 判 fail moderate (min=4, DP4). 用户人工审 6 条 DP4 evidence
发现 3 条是 co-hallucination (笑容/耳环/海报字实际没变). v4.3 DP11.2b 只治了
spatial claim, 非空间 claim (物件形状/文字/身份) 仍靠视觉复核, 两个 vision
subagent 一起看错.

v4.4 加了 **DP11.2c SSIM crop 复测**: DP4/DP9 evidence 描述特定物件形状/文字/
纹理时, DP11 subagent 必须裁 crop 算 SSIM. SSIM>0.9 强制降 speculative,
0.75-0.9 降 plausible.

**期望**: v4.4 case1 应从 v4.3 fail moderate → **border pass**
(3 处幻觉降 speculative, 只剩夹克变暗 + 整体调色 = plausible 级, min ~ 6)

**输入**: `rounds/round2/blinded_input_v4_2_case1only.jsonl` (复用)
**输出**: `rounds/round2/judge_agentloop_v4_4_case1only.jsonl` (新)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.4)。任务: 用 v4.4 SOP 判 1 条 sample。

v4.4 vs v4.3 关键区别:
- 新增 DP11.2c: DP4/DP9 描述**特定物件形状/身份/文字/纹理**的 evidence
  (非整体色调) 必须用 Bash + OpenCV/skimage 做 SSIM crop 对比
  - SSIM > 0.9 → 强制降 speculative (幻觉)
  - SSIM 0.75-0.9 → 强制降 plausible
  - SSIM < 0.75 → 保留 certain
- 沿用 v4.3 DP6.0b (spatial 保守阈值) 和 DP11.2b (spatial 像素工具验证)

**Bash 环境预装工具** (直接 import):
- OpenCV 4.13
- Pillow 12.1
- NumPy 2.4
- scikit-image 0.26 (含 skimage.metrics.structural_similarity)

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. **DP11 必读** (含 DP11.1b + DP11.2b + DP11.2c 完整规则):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. **DP6 必读** (DP6.0b 保守阈值):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md

4. **DP4/DP9 必读** (preserve 类, evidence_items 结构):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP4_preserve_strict.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP9_local_texture.md

5. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

6. Blinded input:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_2_case1only.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3/v4/v4.1/v4.2/v4.3)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json

图像使用:
   main window 全程不 Read 图。
   subagent 允许 Read 图 (视觉判断) 或 Bash + cv2/skimage (像素工具测量)。

图片路径:
   源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_ea851cc14578371b.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/accessory_edit/attempts/generator/gpt-image-2/round0/png/pico_ea851cc14578371b.png

任务:
- 走完 Phase 0-3
- **关键**: DP11 subagent 收到 DP4/DP9 的 preserve 类 evidence 时,
  对**特定物件/文字/形状**的 claim (非整体色调) **必须**跑 SSIM:
    from skimage.metrics import structural_similarity as ssim
    import cv2
    src = cv2.imread(src_path, cv2.IMREAD_GRAYSCALE)
    tgt = cv2.imread(tgt_path, cv2.IMREAD_GRAYSCALE)
    # crop 定位 (手动指定 evidence.location 的 bbox, 或用 Haar/template match)
    src_crop = src[sy:sy+sh, sx:sx+sw]
    tgt_crop = tgt[ty:ty+th, tx:tx+tw]
    # resize 对齐
    h, w = min(src_crop.shape[0], tgt_crop.shape[0]), min(src_crop.shape[1], tgt_crop.shape[1])
    src_r = cv2.resize(src_crop, (w, h))
    tgt_r = cv2.resize(tgt_crop, (w, h))
    s = ssim(src_r, tgt_r, data_range=255)

  然后根据 SSIM 值降级 certainty (>0.9 speculative, 0.75-0.9 plausible)。

- 沿用 v4.3 DP11.2b: spatial claim 用 ORB+RANSAC / Haar 复测

- 输出 schema (v4.4 增强, dp11_verifications 每项加 ssim 字段):
    {
      uid, op, instruction,
      modify_clauses, position_anchors,
      detection_plan, dp_scores,
      dp11_verifications: [
        {
          evidence_id, upstream_claim, upstream_certainty,
          dp11_src_actual, dp11_tgt_actual,
          dp11_measured_src, dp11_measured_tgt, dp11_magnitude,
          numeric_verification,
          tool_measured_src, tool_measured_tgt, tool_shift, tool_verification,  // spatial
          ssim_bbox_src, ssim_bbox_tgt, ssim_value, ssim_verification,  // 新 v4.4
          verification, revised_certainty
        }, ...
      ],
      dp11_corrections, min_score, min_score_band,
      verdict_by_min_target, severity, notes
    }

- append 到新 JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_4_case1only.jsonl \
      append

执行模式:
- 1 条一次跑完, 不问 "开始吗"
- 完成后 echo "v4.4 case1 done"
- notes 记录:
  - DP11.2c 触发次数 (哪些 evidence 走了 SSIM)
  - 每次 SSIM 值 + 定位的 bbox
  - certainty 修正数
  - min_score 变化 (v4.3 是 4, v4.4 预期 6)
```

---

## 用法

新 CC 窗口 → `cat sampling_and_filter/rubric_learning/START_V4_4_CASE1_PROMPT.md` → 复制 code block 发送

## 预期

- 时间: 25-35 分钟 (SSIM crop 定位比 spatial 稍复杂)
- 关键看:
  - DP11 subagent 有没有真的裁 crop 算 SSIM
  - 3 处已知幻觉 (笑容/耳环/海报字) SSIM 是否 > 0.9
  - 夹克变暗 SSIM 是否 < 0.9 (真变化, 应保留)
  - DP4 分数变化 vs v4.3 (期望 4 → 8, min → 6, verdict border-pass)
