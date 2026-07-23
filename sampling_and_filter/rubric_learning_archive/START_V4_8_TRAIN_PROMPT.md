# V4.8 96 条 train 全量 — 生产就绪测

**目的**: v4.8 在 smoke5b 5 条上达到 5/5 agreement, 11 阶段迭代 (v4 → v4.8) 收敛.
现在上 96 条 train 全量测. 对比:
- v3 baseline: 100% agreement (但被泄漏数据训过, 不公平)
- v4 首轮: 5/5 fail-shortcut 但 pass 类 0/5 (无泄漏后暴露)
- v4.8 期望: 显著超过 v4, 逼近 v3 (无泄漏 fair)

**输入**: `rounds/round2/blinded_input_v4_8_train96.jsonl` (96 UID, 从 data_split_v1.json 的 train split 构建)
**输出**: `rounds/round2/judge_agentloop_v4_8_train96.jsonl` (96 行 append)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.8)。任务: 用 v4.8 SOP 判 96 条 sample.

v4.8 完整规则栈 (11 阶段积累):
- Phase 3 Schema 硬要求: DP1/4/5/6/7/8/9/10 必须 evidence_items 数组 + caveat 字段
- DP1.4 stylization 放宽: 指令未指定具体风格词时 Lap var 单门限不可用
- detection_plan.out_of_frame_regions: zoom/crop/face_edit 显式标 tgt 越框区域
- DP6.0b 保守阈值: spatial shift <5% speculative, 5-10% plausible only
- DP11.1b 数字复测: 上游数字 vs DP11 独立测量
- DP11.2b spatial 像素工具: ORB+RANSAC / Haar / template matching
- DP11.2c SSIM+color+baseline 归一化: excess_ssim + excess_color 判 hallucination/color_only/structural
- DP11.3 caveat 严格化: caveat 不能独立降级, 必须引用 tool 或 SOP 规则

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. 所有 DP 规则:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/*.md
   (14 个 DP, DP11 最重要, 含 DP11.1b/2b/2c/3 完整流程)

3. Blinded input (96 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_8_train96.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json (主 annotation, 含 manual_verdict 泄漏!)
   - rounds/round2/annotations_round2*.json
   - rounds/round2/annotations_diag_1_100.json
   - rounds/round2/annotations_valid_101_240.json
   - rounds/round2/judge_agentloop_v*.jsonl (v3-v4.8 全部)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/ (人工裁决)
   - rounds/round2/agreement*.json
   - rounds/round2/divergences_v3.jsonl
   - rounds/round2/diff_report.md
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json
   - snapshots/ (旧版本快照)
   - data_split_v1.json (含 uid split 信息, 可能间接泄漏)

图像使用:
   main window 不 Read 图。subagent 允许 Read 图 或 Bash + cv2/skimage.

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
       (subset 从 blinded input 的 source_subset 字段读取)
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 96 条逐条走 Phase 0-3
- 每条走完 append 到输出 JSONL, 不要 96 条一起写
- **不允许**读 annotations.json 类文件, 只从 blinded_input 拿 3 个字段:
  uid / op / instruction / source_subset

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

- append 到新 JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_8_train96.jsonl \
      append

执行模式:
- **96 条一次跑完 (但每条独立 append)**
- 每 10 条 echo "v4.8 train X/96 done"
- 每 20 条汇总 min_score 分布 (期望 pass ≥7 大多数)
- notes 记录 caveat_unsupported_downgrade_count / DP11.2c 触发数 / 特殊 out_of_frame 情况

时间估计:
- 每条 15-25 min (含 DP11 各种 Bash 工具)
- 96 条 = 24-40 小时 (太长!)
- 建议分批: 每次 20 条, 分 5 批 (每批 8-10 小时, 一天 1-2 批)
- 或者 subagent 提速跳过部分工具 (DP11.2b/2c 只在 preserve/spatial 触发时才跑)
```

---

## 用法

**必须开新 CC 窗口**, 建议 tmux 后台跑:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_8_TRAIN_PROMPT.md
```
复制 code block 发送.

## 时间与分批建议

- 96 条一次跑完可能 24-40 小时, 建议分批:
  - 批 1: 前 20 条 (~5-8 小时)
  - 批 2: 21-40 条
  - ...
- 每批之间可以停下来看看有没有明显问题, 及时调整
- 或者不分批, 直接 96 条, 但 subagent 有 context 限制风险

## 预期

- Agreement 目标: 与 annotations.json (人工 ground truth) 对比, 期望 >85%
- 若 agreement 差, 分析失败模式 (v4.9 待办)
- 若 agreement 好, 可以推 test 264 条 (类似逻辑但注意 test 未见过)
