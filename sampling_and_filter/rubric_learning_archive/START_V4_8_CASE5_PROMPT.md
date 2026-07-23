# V4.8 case5 只跑 gie_a6037d2cc1fdbf20 — 验证 DP11.3 caveat 严格化

**目的**: v4.7 case 5 是 regression (v4.6 fail severe → v4.7 pass border).
根因: subagent 用 caveat 字段写 "natural occlusion" 主观解释, 把 certain 降到
speculative → 0 扣分. 用户 v4.6 时**明确否决**过这个理由.

v4.8 加 DP11.3: caveat 不能独立触发降级. 所有 certainty 降级必须引用
DP11.1b/2b/2c 工具测量或明确 SOP 规则号 (DP1.4/DP6.0b/DP4.3 Tier-N).

**期望**: v4.8 case 5 应从 v4.7 pass border (min=7) → **fail moderate/severe (min<=4)**,
与 v4.6 判决和用户 rationale 一致.

**输入**: `rounds/round2/blinded_input_v4_8_case5only.jsonl` (1 UID)
**输出**: `rounds/round2/judge_agentloop_v4_8_case5only.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.8)。任务: 用 v4.8 SOP 判 1 条 sample.

v4.8 vs v4.7 关键区别 (1 处):
- DP11.3 caveat 字段严格化 (见 RULES_V4/DP11_agent_hallucination.md):
  * caveat **不能独立触发 certainty 降级**
  * 所有降级必须引用 DP11.1b / DP11.2b / DP11.2c 工具测量, 或 SOP 规则号
    (DP1.4 / DP6.0b / DP4.3 Tier-N 等)
  * 主观解释 (如 "natural occlusion", "probably lighting change") 不作数
  * DP11 复核发现未引用来源的 caveat 降级 → 强制恢复原 certainty

沿用 v4.7 全部 (schema 硬要求, DP1.4 stylization 放宽, out_of_frame_regions,
DP11.2b/2c, DP6.0b, baseline 归一化).

**Bash 环境预装**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (含 v4.8 DP11.3 caveat 严格化):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. DP1 (含 DP1.4 stylization)、DP4、DP6 (DP6.0b)、DP9 必读:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP1_instruction_execution.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP4_preserve_strict.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP9_local_texture.md

4. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

5. Blinded input (1 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_8_case5only.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3-v4.7 全部)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/ (人工裁决)
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json
   - snapshots/

图像使用:
   main window 不 Read 图。subagent 允许 Read 图 或 Bash + cv2/skimage.

图片路径:
   源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_original/gie_a6037d2cc1fdbf20.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/pose_action/attempts/generator/gpt-image-2/round0/png/gie_a6037d2cc1fdbf20.png

任务:
- 走完 Phase 0-3
- 关键: DP4 preserve claim 涉及"src 有的物件 tgt 没了" (cones/floor markings/
  columns 消失), 若 subagent 想降级 certainty **必须**引用:
    a) DP11.2c 工具测量 (SSIM+color+baseline excess 数值) 或
    b) DP11.2b spatial 像素工具结果 或
    c) 明确 SOP 规则 (如 DP4.3 Tier-N 授权号)
  不能只写"natural occlusion / probably X" 主观解释.

- 输出 schema (v4.7 完整 + DP11.3 严格化):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: { ..., out_of_frame_regions: [...] },
      dp_scores: [
        { dp_id, score, score_band, triggered_rule, raw_score, raw_deductions_sum,
          evidence_items: [
            { location, src, tgt, certainty, deduction, weighted_deduction,
              caveat  // 若降级必须引用 DP11.1b/2b/2c 工具或 SOP 规则号
            }, ...
          ]
        }, ...
      ],
      dp11_baseline, dp11_verifications, dp11_corrections,
      min_score, min_score_band, verdict_by_min_target, severity, notes
    }

- append 到新 JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_8_case5only.jsonl \
      append

执行模式:
- 1 条一次跑完
- 完成 echo "v4.8 case5 done"
- notes 记录:
  - 每个 caveat 是否引用了 DP11.1b/2b/2c 或 SOP 规则号
  - DP11 是否触发 caveat_unsupported_downgrade 修正
  - min_score 变化 (v4.7 是 7, v4.8 预期 <=4)
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_8_CASE5_PROMPT.md
```
复制 code block 发送.

## 预期

- 时间: 20-30 分钟 (1 条)
- 关键看:
  - DP11 是否抓到 v4.7 "natural occlusion" 类主观 caveat 并强制恢复
  - DP4 分数是否回到 4-5 (v4.6 是 4, v4.7 是 7)
  - verdict 从 pass border → fail moderate/severe
  - 每个 caveat 引用来源是否规范
