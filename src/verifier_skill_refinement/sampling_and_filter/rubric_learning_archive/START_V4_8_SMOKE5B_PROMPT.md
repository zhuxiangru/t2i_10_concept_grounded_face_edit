# V4.8 smoke5b 全 5 条 — DP11.3 caveat 严格化稳定性测试

**目的**: v4.7 case 5 regression (caveat 逃生舱) 已在 v4.8 case5-only 单点验证修复.
现在跑全 smoke5b 5 条, 确保 DP11.3 caveat 严格化不产生新 regression, 且 v4.7
case 2 DP1.4 stylization 修复得以保留. 期望 5/5 一致.

**输入**: `rounds/round2/blinded_input_v4_smoke5b.jsonl` (5 UID)
**输出**: `rounds/round2/judge_agentloop_v4_8_smoke5b.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.8)。任务: 用 v4.8 SOP 判 5 条 sample.

v4.8 vs v4.7 关键区别 (1 处):
- DP11.3 caveat 字段严格化 (见 RULES_V4/DP11_agent_hallucination.md 底部)
- caveat 不能独立降级 certainty. 所有降级必须引用:
  * DP11.1b/2b/2c 工具测量结果 (数值/verification 分类)
  * SOP 规则号 (DP1.4 / DP6.0b / DP4.3 Tier-N 等)
- 主观解释 (如 "natural occlusion", "probably lighting") 不作数
- DP11 复核发现无引用的 caveat 降级 → 强制恢复原 certainty +
  dp11_corrections 记录 caveat_unsupported_downgrade

沿用 v4.7 全部 (schema 硬要求, DP1.4, out_of_frame_regions,
DP11.2b/2c, DP6.0b, baseline 归一化).

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (含 v4.8 DP11.3 caveat 严格化):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. DP1/DP4/DP6/DP9 必读:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP1_instruction_execution.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP4_preserve_strict.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP9_local_texture.md

4. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

5. Blinded input (5 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5b.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (v3-v4.7 全部, 尤其 v4_6_smoke5b / v4_7_smoke5b / v4_8_case5only)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json
   - snapshots/

图像使用:
   main window 不 Read 图。subagent 允许 Read 图 或 Bash + cv2/skimage.

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 逐条 sample 走 Phase 0-3
- **每个 caveat 都要 audit**: 是否引用了 DP11.1b/2b/2c 工具或 SOP 规则号
- 若发现无引用的降级 caveat, DP11 强制恢复并记录 caveat_unsupported_downgrade

- 输出 schema (v4.8 完整):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: { ..., out_of_frame_regions: [...] },
      dp_scores: [
        { dp_id, score, score_band, triggered_rule, raw_score, raw_deductions_sum,
          evidence_items: [
            { location, src, tgt, certainty, deduction, weighted_deduction, caveat }, ...
          ]
        }, ...
      ],
      dp11_baseline, dp11_verifications, dp11_corrections,
      min_score, min_score_band, verdict_by_min_target, severity, notes
    }

- append 到新 JSONL (5 行):
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_8_smoke5b.jsonl \
      append

执行模式:
- 5 条一次跑完
- 每 sample echo "v4.8 smoke5b X/5 done"
- notes 每条记录:
  - caveat_unsupported_downgrade_count
  - DP11.2c 触发次数 + baseline 数值
  - min_score + 主要扣分驱动
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_8_SMOKE5B_PROMPT.md
```
复制 code block 发送.

## 预期

- 时间: 90-120 分钟
- 关键看:
  - 5 条 verdict 表: case 1 pass border / case 2 pass border / case 3 pass clean / case 4 fail severe / case 5 fail severe/moderate
  - caveat_unsupported_downgrade_count 汇总 (期望 0-2, 主要 case 5 类)
  - agreement 目标: 5/5 (与用户 v4.6 decisions 全对齐)
