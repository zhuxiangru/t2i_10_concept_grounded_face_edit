# V4.8 test probe 8 条 — 单条耗时 + 质量抽样

**目的**: 上 96 条 train 前, 先跑 test split 里 8 条 diverse op sample (每种 op
各 1 条, 覆盖 accessory_edit / age_gender / body_edit / clothing_edit / face_edit
/ hair_edit / identity_swap / multi_person_edit), 测:
1. 单条真实耗时 (决定 96 条分批策略)
2. DP11.2c baseline 稳定性 (不同 op 是否都能找到控制区)
3. Caveat 引用规范性 (v4.8 DP11.3 效果)
4. 是否有新失败模式

**输入**: `rounds/round2/blinded_input_v4_8_testprobe8.jsonl` (8 UID)
**输出**: `rounds/round2/judge_agentloop_v4_8_testprobe8.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.8)。任务: 用 v4.8 SOP 判 8 条 sample.

v4.8 完整规则栈 (11 阶段积累):
- Phase 3 Schema 硬要求: DP1/4/5/6/7/8/9/10 必须 evidence_items 数组 + caveat 字段
- DP1.4 stylization 放宽: 指令未指定具体风格词时 Lap var 单门限不可用
- detection_plan.out_of_frame_regions: zoom/crop/face_edit 显式标 tgt 越框区域
- DP6.0b 保守阈值: spatial shift <5% speculative, 5-10% plausible only
- DP11.1b 数字复测 / DP11.2b spatial 像素工具 / DP11.2c SSIM+color+baseline 归一化
- DP11.3 caveat 严格化: caveat 必须引用工具或 SOP 规则号

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. 所有 DP 规则:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/*.md
   (DP11 最重要)

3. Blinded input (8 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_8_testprobe8.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json (所有 annotation, 含 manual_verdict 泄漏)
   - rounds/round2/judge_agentloop_v*.jsonl (v3-v4.8 全部)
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

图像使用:
   main window 不 Read 图。subagent 允许 Read 图 或 Bash + cv2/skimage.

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 8 条逐条走 Phase 0-3
- **每条开始前 date 打时间戳**, 完成后 date 再打, 便于计单条耗时
- 每条 append 独立到输出 JSONL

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
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_8_testprobe8.jsonl \
      append

执行模式:
- 8 条一次跑完
- 每条完成 echo "v4.8 testprobe X/8 done (took N minutes)"
- 最后汇总:
  - 每条单条耗时 (分钟)
  - 平均耗时 + 最慢/最快
  - DP11.2c 触发/成功/失败率
  - caveat_unsupported_downgrade 汇总
  - 有没有新的失败模式 (baseline 找不到 / 图像加载失败 / 特殊 op 类型)
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_8_TESTPROBE8_PROMPT.md
```
复制 code block 发送.

## 预期

- 时间: 2-3 小时 (8 条, 每条 15-25 分钟)
- 关键数据:
  - **单条中位耗时** (决定 96 条策略: 若中位 15 分钟 → 24 小时可行; 若 25 分钟 → 必须分批)
  - **baseline 稳定率** (期望 6-8 条能找到控制区, 少数 op 失败降 fallback 也 OK)
  - **DP11.3 拦截数** (期望 0-1 条误触发, 大多数 subagent 已经不会滥用 caveat)

跑完通知我看数据. 根据实际耗时决定 B 阶段分批策略:
- 中位 15 分钟: 96 条不分, 24 小时跑完
- 中位 20 分钟: 分 2 批 (48 vs 48)
- 中位 25+ 分钟: 分 4 批 (每批 24 条, 每批 10 小时)
