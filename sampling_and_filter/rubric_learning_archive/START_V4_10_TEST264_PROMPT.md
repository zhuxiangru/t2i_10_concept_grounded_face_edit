# v4.10 test 264 条全量 — 期末考

**目的**: v4.10 (P1 DP3.1b + P2 subject-adjacent + P3 Haar 逃生舱 + severity mapping validator)
已在 train96 证明净 +2 (74.4% vs v4.8.2 72.1%, 用 annotations_updated.json 新基线).
现上 test 264 条大数据看 v4.10 是否稳定/泛化.

**输入**: `rounds/round2/blinded_input_v4_10_test264.jsonl` (264 UID, 12 op × 22)
**输出**: `rounds/round2/judge_agentloop_v4_10_test264.jsonl` (264 行, append 模式)

**预期时间**:
- 并行 8-wide: ~5-8 小时 wall clock (train96 是 3h 43m)
- 顺序: 18-24 小时
- 建议 tmux 后台

**改动栈** (对齐 v4.10 snapshot):
- Schema 硬约束: verdict/severity/certainty 严格枚举 + 整数 0-10 分制
- 常见诱惑映射表 + validator (违规 exit 3)
- **Severity ↔ min_score 强制映射** (v4.10 新): >=8 clean / 5-7 borderline / 3-4 moderate / <=2 severe
- DP1.4 stylization 放宽 / out_of_frame / DP6.0b baseline
- DP3.1b 隐式单指 anchor (v4.9)
- DP11.1b/2b/2c/3/4 完整栈
- DP11.2c subject-adjacent 阈值收紧 (v4.9)
- DP11.2b Haar-on-stylize 逃生舱 (v4.10)

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.10)。任务: 用 v4.10 SOP 判 264 条 test sample.

v4.10 完整规则栈 (14 阶段积累):
- Phase 3 Schema 枚举硬约束: verdict/severity/certainty 严格枚举 + 整数 0-10 分制
- Phase 3 常见诱惑映射表: 写 JSON 前先查, 想写 "reject" → "fail" + notes 等
- **Severity ↔ min_score 强制映射** (validator 会拒写不一致): >=8 clean / 5-7 borderline / 3-4 moderate / <=2 severe
- Schema 硬要求: DP1/4/5/6/7/8/9/10 强制 evidence_items 数组 + caveat 字段
- DP1.4 stylization 放宽 (指令未指定具体风格词时)
- detection_plan.out_of_frame_regions (zoom/crop/face_edit 标 tgt 越框)
- DP3.1b 隐式单指 anchor (the person / 唱歌的人 / X 的人 / 这个人 等)
- DP6.0b 保守阈值 (shift <5% speculative)
- DP11.1b 数字复测
- DP11.2b spatial 像素工具 (ORB+RANSAC/Haar/template matching)
- **DP11.2b Haar-on-stylize 逃生舱** (op stylize_* / illustration src / sat>0.6 → 跳 Haar 走 ORB/SIFT)
- **DP11.2c subject-adjacent 阈值收紧** (dist <1/3 图宽 → excess_ssim -0.05/-0.10, excess_color 0.05/0.15)
- DP11.3 caveat 严格化 (caveat 必须引用 tool/规则)
- DP11.4 tool 实数硬要求 (dp11_verifications 必须含 float, 非文字描述)
- 12_append_verdict.py schema validator (违规 exit 3 拒写)

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP (Phase 3 顶部有枚举硬约束 + 映射表, 关键必读):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP11 必读 (含 DP11.1b/2b/2c/3/4, 尤其 v4.9 subject-adjacent + v4.10 Haar 逃生舱):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. DP3 必读 (v4.9 DP3.1b 隐式单指):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP3_scope_boundary.md

4. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

5. Blinded input (264 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_10_test264.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json (含 manual_verdict 泄漏, 264 条 test ground truth 就在里面!)
   - rounds/round2/annotations_updated.json (v4.10 audit 后更新过的 gt)
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3-v4.10 全部旧结果)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/ (含所有 audit)
   - rounds/round0/annotations.json  rounds/round1/annotations.json
   - rounds/round2/agreement*.json  divergences_v3.jsonl  diff_report.md
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json
   - snapshots/
   - data_split_v1.json

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 264 条走 Phase 0-3
- DP11.2b/2c 每次触发都真跑 cv2 出实数
- Haar 遇到 stylize op 或 stylized src 时跳过, 走 ORB/SIFT
- subject-adjacent crop 用严阈值, far crop 用默认阈值 (记 proximity)
- 写 JSON 前先检查: verdict/severity/certainty 是否在枚举内, min_score 是否整数, severity 是否 match min_score 映射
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
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_10_test264.jsonl \
      append

执行模式:
- **并行 8 wide** (每批 8 条 subagent 同时跑, 264/8 = 33 批, 每批~8-15 min, 总 ~5-8 小时)
- 或顺序 264 条, 每条 4-5 min, 总 18-24 小时
- 每 20 条 echo "v4.10 test X/264 done"
- 每 50 条汇总:
  * verdict 分布 (pass / fail / border 各多少)
  * min_score 分布
  * schema validator 拒写次数
  * DP11.2b/2c 触发+实数产出率
  * DP11.2b Haar 逃生舱触发次数
- 最后汇总: 264 条总 wall clock 时间, 平均单条耗时, 最慢/最快 case
```

---

## 用法

**必须开新 CC 窗口**, 建议 tmux 后台 (5-8 小时并行):
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_10_TEST264_PROMPT.md
```
复制 code block 发送.

## 预期结果

- 总耗时: 并行 5-8 小时, 顺序 18-24 小时
- Schema validator 拒写: 0 (v4.10 三防已证有效)
- DP11.2b/2c 实数产出率: 接近 100%
- Verdict 分布: 264 条里 pass/fail 分布反映 test set 真实质量 (train 是 45% fail, test 应类似)
- Agreement (跟 annotations_updated.json 对比): 主窗口跑完后单独脚本算, 期望 70%+ (train 是 74.4%)

跑完 append 完成, 通知我做 agreement 分析 + audit 一批不一致 case.
