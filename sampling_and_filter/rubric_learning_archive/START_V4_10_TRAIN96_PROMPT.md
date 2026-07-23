# v4.10 train 96 条全量跑 — 生产级 agreement 评估

**目的**: v4.10 (P1 DP3.1b + P2 subject-adjacent + P3 Haar 逃生舱) 上 96 条 train 全量,
对比 v4.8.2 baseline (58.3% 表面 / 81.2% 有效), 期望表面 agreement 升到 65-70%.

**输入**: `rounds/round2/blinded_input_v4_10_train96.jsonl` (96 UID)
**输出**: `rounds/round2/judge_agentloop_v4_10_train96.jsonl` (96 行, append 模式)

**改动 vs v4.8.2**:
- P1 DP3.1b: 隐式单指 anchor ("the woman", "唱歌的人", "这个人") 视为 single-instance
- P2 DP11.2c: subject-adjacent crop (dist < 1/3 图宽) 阈值收紧 (excess_ssim -0.10, excess_color 0.15)
- P3 DP11.2b: Haar 在 stylize op / illustration src 上跳过, 走 ORB/SIFT 或视觉判断
- validator: severity ↔ min_score mapping enforced

**预期时间**: 并行 8-wide, ~2-3 小时 wall clock (v4.8.2 是 3h 43m)

---

## v4.10 changes vs v4.8.2 (patch provenance)

- P1 (v4.9): DP3.1b 隐式单指 anchor
- P2 (v4.9): DP11.2c subject-adjacent 阈值收紧
- P3 (v4.10): DP11.2b Haar-on-stylize 逃生舱

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.10)。任务: 用 v4.10 SOP 判 96 条 sample.

v4.10 完整规则栈 (12 阶段积累):
- Phase 3 Schema 枚举硬约束: verdict/severity/certainty 严格枚举 + 整数 0-10 分制
- Phase 3 常见诱惑映射表: 写 JSON 前先查, 想写 "reject" → "fail" + notes 等
- Schema 硬要求: DP1/4/5/6/7/8/9/10 强制 evidence_items 数组 + caveat 字段
- DP1.4 stylization 放宽 (指令未指定具体风格词时)
- detection_plan.out_of_frame_regions (zoom/crop/face_edit 标 tgt 越框)
- DP6.0b 保守阈值 (shift <5% speculative)
- DP11.1b 数字复测
- DP11.2b spatial 像素工具 (ORB+RANSAC/Haar/template matching)
- DP11.2c SSIM+color+baseline 归一化 (excess_ssim/excess_color)
- DP11.3 caveat 严格化 (caveat 必须引用 tool/规则)
- DP11.4 tool 实数硬要求 (dp11_verifications 必须含 float, 非文字描述)
- 12_append_verdict.py schema validator (违规 exit 3 拒写)

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP (Phase 3 顶部有枚举硬约束 + 映射表, 关键必读):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (含 DP11.1b/2b/2c/3/4):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. 所有其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

4. Blinded input (96 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_10_train96.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json (含 manual_verdict 泄漏, 96 条 train ground truth 就在里面!)
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3-v4.10 全部旧结果)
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
- 96 条走 Phase 0-3
- DP11.2b/2c 每次触发都真跑 cv2 出实数
- 写 JSON 前先检查: verdict/severity/certainty 是否在枚举内, min_score 是否整数
- 若 append 报 SCHEMA VALIDATION FAILED, 查错误+映射表, 修正后重试

- 输出 schema (v4.10 完整, 严格枚举):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: { ..., out_of_frame_regions: [...] },
      dp_scores: [
        { dp_id: "DP<N>_<name>",
          score: <int 0-10>, score_band: [<int>, <int>],
          triggered_rule, raw_score, raw_deductions_sum,
          evidence_items: [
            { location, src, tgt,
              certainty: "certain"|"plausible"|"speculative",
              deduction, weighted_deduction, caveat }, ...
          ]
        }, ...
      ],
      dp11_baseline, dp11_verifications, dp11_corrections,
      min_score: <int 0-10>, min_score_band: [<int>, <int>],
      verdict_by_min_target: "pass"|"fail"|"border-pass"|"border-fail",
      severity: "clean"|"borderline"|"moderate"|"severe",
      notes
    }

- append:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_10_train96.jsonl \
      append

执行模式:
- **建议并行 8 wide** (每批 8 条 subagent 同时跑, 96/8 = 12 批, 每批~5-8 min, 总 ~1-1.5 小时)
- 或者顺序 96 条, 每条 4-5 min, 总 6-8 小时
- 每 10 条 echo "v4.10 train X/96 done"
- 每 20 条汇总:
  * verdict 分布 (pass / fail / border 各多少)
  * min_score 分布
  * schema validator 拒写次数
  * DP11.2b/2c 触发+实数产出率
- 最后汇总: 96 条总 wall clock 时间, 平均单条耗时, 最慢/最快 case
```

---

## 用法

**必须开新 CC 窗口**, 建议 tmux 后台 (虽然并行只 1.5 小时也不算长):
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_10_TRAIN96_PROMPT.md
```
复制 code block 发送.

## 预期结果

- 总耗时: 并行 1-2 小时, 顺序 6-8 小时
- Schema validator 拒写: 0 (v4.10 三防已证有效)
- DP11.2b/2c 实数产出率: 100%
- Verdict 分布: 96 条里 pass/fail 分布反映 test set 真实质量
- Agreement (跟 annotations.json 对比): 主窗口跑完后单独脚本算

跑完 append 完成, 通知我做 agreement 分析.
