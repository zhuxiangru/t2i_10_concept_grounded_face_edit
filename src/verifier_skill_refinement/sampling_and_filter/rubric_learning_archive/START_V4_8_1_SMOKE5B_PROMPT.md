# V4.8.1 smoke5b 5 条 — 对照 v4.8 5/5 ground truth

**目的**: v4.8.1 加了 DP11.4 tool 实数硬要求. testprobe8 显示 51/51 实数达标,
但 8 条 verdict 里 5 条变化. 需要**在已知 ground truth 的 smoke5b 5 条**上
复跑, 定性 v4.8.1 是 improvement 还是 verdict 漂移 noise.

**参照**:
- v4.6 smoke5b: 5/5 (user_decisions_1783886146634.json)
- v4.8 smoke5b: 5/5 (JOURNEY 已归档)
- v4.8.1 目标: 保持 5/5

**输入**: `rounds/round2/blinded_input_v4_smoke5b.jsonl` (复用)
**输出**: `rounds/round2/judge_agentloop_v4_8_1_smoke5b.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.8.1)。任务: 用 v4.8.1 SOP 判 5 条 sample.

v4.8.1 vs v4.8 关键区别 (1 处):
- DP11.4 tool 引用必须含 cv2 实数 (见 RULES_V4/DP11_agent_hallucination.md)
- DP11.2b: tool_measured_src/tgt 必须 dict of float + tool_shift 必须 float pp
- DP11.2c: ssim_value / color_dist / baseline_ssim / baseline_color_dist /
  excess_ssim / excess_color 全 float
- 未跑 tool → 明确 tool_unavailable + reason
- Bash 输出模板 (强制):
    DP11.2c crop [label]:
      bbox_src=[x,y,w,h], bbox_tgt=[x,y,w,h]
      crop_ssim=X.XXX, crop_color_dist=X.XXX
      excess_ssim=X.XXX, excess_color=X.XXX
      crop_verification=<category>
- 文字描述代替实数 → DP11 强制恢复 certainty + tool_output_not_numeric 修正

沿用 v4.8 全部 (schema 硬要求, DP1.4, out_of_frame, DP6.0b, DP11.1b/2b/2c/3).

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (含 v4.8.1 DP11.4):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

4. Blinded input (5 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5b.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json (全部)
   - rounds/round2/judge_agentloop_v*.jsonl (含 v4.6/v4.7/v4.8 smoke5b 全部旧结果)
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
- 5 条走 Phase 0-3
- 关键: DP11.2b/2c 每次触发都必须真跑 cv2 出实数, Bash 输出按模板
- 每条完成 date 打时间戳

- 输出 schema (v4.8.1 完整, 同 testprobe8):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: { ..., out_of_frame_regions: [...] },
      dp_scores: [...],
      dp11_baseline: { baseline_ssim: <float>, baseline_color_dist: <float>, ... },
      dp11_verifications: [
        {
          evidence_id, upstream_claim, upstream_certainty,
          ssim_value: <float>, color_dist: <float>,
          excess_ssim: <float>, excess_color: <float>,
          crop_verification, tool_measured_src, tool_measured_tgt,
          tool_shift: "<float>pp", tool_verification,
          verification, revised_certainty
        }, ...
      ],
      dp11_corrections, min_score, min_score_band,
      verdict_by_min_target, severity, notes
    }

- append 到新 JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_8_1_smoke5b.jsonl \
      append

执行模式:
- 5 条并行或顺序都行
- 每条 echo "v4.8.1 smoke5b X/5 done (took N seconds)"
- 汇总:
  - 每条耗时
  - DP11.2b/2c 实数产出率 (期望 100%)
  - min_score + verdict 与 v4.8/v4.6 对比 (但不能读 v4.6/v4.8 结果, 直接输出即可)
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_8_1_SMOKE5B_PROMPT.md
```
复制 code block 发送.

## 预期 verdict (根据 v4.6/v4.8 5/5 结果)

| # | UID | 期望 verdict |
|---|---|---|
| 1 | pico_ea85 | pass border (6-7) |
| 2 | pico_7dff | pass border (7) — DP1.4 |
| 3 | gie_552c | pass clean (8-9) |
| 4 | gie_3874 | fail moderate/severe (2-3) — aspect drift |
| 5 | gie_a603 | fail moderate/severe (2-4) — DP11.3 拦截逃生舱 |

## 判据

- 5/5 保持 → v4.8.1 tool 硬要求是 improvement, 直接切 snapshot + 上 96 train
- 4/5 保持 → 一处漂移, 分析原因, 可能加 v4.8.2 微调
- ≤3/5 保持 → v4.8.1 verdict 漂移是 noise, 回退 tool 硬要求或缓改
