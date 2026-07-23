# V4.9 smoke5b 5 条 — 验证 P1+P2 不 regress

**目的**: v4.9 加了 2 处 SOP 改动:
- **P1**: DP3.1b 隐式单指 anchor 触发 ("the person / X 的人 / 唱歌的人" 等定冠词
  + 描述性 anchor 必须走单 instance 隔离检查)
- **P2**: DP11.2c subject-adjacent 阈值收紧 (距 modify target < 1/3 图宽的 crop
  用更严阈值 excess_color 0.15 而非 0.25)

先跑 smoke5b 5 条, 确保 P1/P2 改动**不 regress** 已知 5/5 case (v4.6/v4.8/v4.8.2 三次一致).

**输入**: `rounds/round2/blinded_input_v4_smoke5b.jsonl` (复用)
**输出**: `rounds/round2/judge_agentloop_v4_9_smoke5b.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.9)。任务: 用 v4.9 SOP 判 5 条 sample.

v4.9 vs v4.8.2 关键区别 (2 处 SOP 改动):

1. **DP3.1b 隐式单指 anchor 触发** (RULES_V4/DP3_scope_boundary.md):
   即使指令无显式 "single/one" 量词, 只要有以下**定冠词/描述性 anchor** 就必须
   触发单 instance 隔离检查:
   - "the person / the woman / the man / the child"
   - "the singer / the guitarist / the dancer" (行为定语)
   - "the X-ing person / X-ing 的人 / 唱歌的人 / 骑车的人"
   - "his / her / their + 名词" (his hat)
   - "the [color] [noun]" (the red shirt guy)
   - 中文: "这个人 / 那个人 / X 的人 / 穿 Y 的人"
   触发后: subagent **必须**列出 src 里所有同类 instance (如 > 1 个人),
   逐一检查其他 instance 在 tgt 保持原样. 每额外 1 个 instance 被改扣 2 分.

2. **DP11.2c subject-adjacent 阈值收紧** (RULES_V4/DP11_agent_hallucination.md):
   crop 位置**距 modify target 中心 < 1/3 图像宽度** (或 crop 内含主体) 时用
   更严阈值:
   - excess_color < 0.05 → speculative (v4.8.2 是 <0.10)
   - excess_color 0.05-0.15 → plausible (v4.8.2 是 0.10-0.25)
   - excess_color > 0.15 → certain-color-only (v4.8.2 是 >0.25)
   - excess_ssim < -0.10 → certain structural (v4.8.2 是 -0.15)
   远离 modify target 的背景 crop (dist > 1/3 图宽) 沿用 v4.8.2 阈值.
   Subagent 必须显式记录 crop 的 proximity: "adjacent" | "far".

沿用 v4.8.2 全部 (schema 硬约束, 映射表, validator, DP1.4, out_of_frame,
DP6.0b, baseline 归一化, caveat 严格化, tool 实数硬要求).

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP3 必读 (v4.9 DP3.1b 隐式单指):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP3_scope_boundary.md

3. DP11 必读 (v4.9 subject-adjacent 阈值收紧):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

4. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

5. Blinded input (5 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_smoke5b.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json
   - rounds/round2/judge_agentloop_v*.jsonl (v3-v4.8.2 全部)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/
   - rounds/round0/annotations.json  rounds/round1/annotations.json
   - rounds/round2/agreement*.json  divergences_v3.jsonl  diff_report.md
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json
   - snapshots/  data_split_v1.json

图片路径 (Mac):
   pico 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
   gie 源: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

任务:
- 5 条走 Phase 0-3
- 关键: 每个 preserve crop 必须记 proximity ("adjacent"/"far"), 主体附近用严阈值
- 关键: 若指令含定冠词/描述性 anchor 单指, DP3.1b 触发

- 输出 schema (v4.9 完整, dp11_verifications 加 proximity 字段):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: { ..., out_of_frame_regions: [...] },
      dp_scores: [...],
      dp11_baseline: { baseline_ssim: <float>, baseline_color_dist: <float>, ... },
      dp11_verifications: [
        { evidence_id, upstream_claim, upstream_certainty,
          ssim_value: <float>, color_dist: <float>,
          excess_ssim: <float>, excess_color: <float>,
          proximity: "adjacent"|"far",   // v4.9 新
          crop_verification, tool_measured_src, tool_measured_tgt,
          tool_shift, tool_verification,
          verification, revised_certainty }, ...
      ],
      dp11_corrections,
      min_score: <int 0-10>, min_score_band: [<int>, <int>],
      verdict_by_min_target: "pass"|"fail"|"border-pass"|"border-fail",
      severity: "clean"|"borderline"|"moderate"|"severe",
      notes
    }

- append:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_9_smoke5b.jsonl \
      append

执行模式:
- 5 条并行或顺序
- 每条 echo "v4.9 smoke5b X/5 done (took N seconds)"
- 汇总:
  - schema validator 拒写次数 (期望 0)
  - DP3.1b 触发次数 + DP11.2c subject-adjacent 阈值触发次数
  - 5 条 verdict 表, 与已知 ground truth 对比 (case 1 pass border / case 2 pass /
    case 3 pass / case 4 fail / case 5 fail)
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_9_SMOKE5B_PROMPT.md
```
复制 code block 发送.

## 判据

- **通过**: 5/5 与 v4.6/v4.8/v4.8.2 已知 ground truth 一致 + 0 拒写
- **微 regress** (4/5): 分析哪条漂移, 若合理接受, 若 P1/P2 引入 noise 则调阈值
- **重 regress** (≤3/5): 撤 P1/P2 部分, v4.9 变最小改动

跑完通知我, 判据满足就跑 wrong18.
