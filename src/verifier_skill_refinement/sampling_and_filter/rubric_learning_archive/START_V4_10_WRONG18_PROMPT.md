# V4.10 wrong18 — 跑 v4.8.2 判错的 18 条

**目的**: v4.8.2 train96 里 agent 真错 18 条 (verdict=human). v4.10 加了 3 处:
- P1 (v4.9): DP3.1b 隐式单指 anchor ("the person / 唱歌的人 / X 的人")
- P2 (v4.9): DP11.2c subject-adjacent 阈值收紧 (dist <1/3 图宽用严阈值)
- P3 (v4.10 新): DP11.2b Haar 在 stylize/illustration 图上跳过, 用 ORB/SIFT
  或视觉 fallback (case 2 pico_7dff 暴露)

**期望**: v4.8.2 18/96 真错 → v4.10 降到 ≤5 (改善 70%+ 就算 v4.10 大成功).

**输入**: `rounds/round2/blinded_input_v4_9_wrong18.jsonl` (18 UID)
**输出**: `rounds/round2/judge_agentloop_v4_10_wrong18.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.10). 任务: 用 v4.10 SOP 判 18 条 sample.

v4.10 vs v4.8.2 关键区别 (3 处 SOP 改动):

1. **DP3.1b 隐式单指 anchor** (RULES_V4/DP3_scope_boundary.md):
   即使指令无显式 "single/one" 量词, 只要有以下定冠词/描述性 anchor 就必须
   触发单 instance 隔离检查:
   - "the person / the woman / the singer / the child"
   - "行为定语 + 的人" (唱歌的人 / 骑车的人 / X-ing 的人)
   - "his/her/their + 名词" (his hat)
   - 中文: 这个人 / 那个人 / X 的人 / 穿 Y 的人
   src 里 > 1 个同类 instance → subagent 必须列出全部 → 逐一检查其他保持原样.

2. **DP11.2c subject-adjacent 阈值收紧** (RULES_V4/DP11_agent_hallucination.md):
   距 modify target 中心 < 1/3 图像宽度的 crop 用严阈值:
   - excess_color < 0.05 → speculative (原 <0.10)
   - excess_color 0.05-0.15 → plausible (原 0.10-0.25)
   - excess_color > 0.15 → certain-color-only (原 >0.25)
   - excess_ssim < -0.10 → certain structural (原 -0.15)
   远离 modify target 的背景 crop 沿用 v4.8.2 阈值.
   Subagent 必须显式记录 proximity: "adjacent" | "far".

3. **DP11.2b Haar 在 stylize/illustration 图跳过** (v4.10 新, RULES_V4/DP11):
   触发跳过 Haar 条件 (任一满足):
   - op 前缀 stylize_* (stylize_preserve_id / stylize_symbolic)
   - 指令含 "cartoon / anime / illustration / painting / stylize" 类风格词
   - src 主体面积 < 5%
   - src HSV 饱和度平均 > 0.6
   - src Laplacian variance < 100

   触发后 fallback: 优先 ORB/SIFT feature-match, 失败则视觉判断.
   记录 `"tool_verification": "tool_unreliable_for_stylized"`.
   Certainty 强制降 plausible (不允许基于不可靠 tool 数字判 certain).

沿用 v4.8.2 全部 (schema 硬约束, 映射表, validator, DP1.4, out_of_frame,
DP6.0b, baseline 归一化, caveat 严格化, tool 实数硬要求).

**Bash 环境**: OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 / scikit-image 0.26

setup:

1. 主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. DP3 必读 (v4.9 DP3.1b 隐式单指):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP3_scope_boundary.md

3. DP11 必读 (v4.9 subject-adjacent + v4.10 Haar 逃生舱):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

4. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

5. Blinded input (18 UID):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_9_wrong18.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations*.json (含 manual_verdict 泄漏!)
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3-v4.9 全部)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - rounds/round2/user_decisions/ (人工裁决, 会告诉你哪些是 human=agent 错)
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
- 18 条走 Phase 0-3
- **每条判定 stylize 前**: 先 Bash 探测 src 是否 stylize (sat_mean/lap_var/op),
  若是则跳 Haar, 记录 tool_unreliable_for_stylized
- 每 preserve crop 必须记 proximity ("adjacent"/"far")
- 指令含定冠词/描述性 anchor 时, DP3.1b 触发

- 输出 schema (v4.10 完整, 加 proximity + stylize 探测标记):
    {
      uid, op, instruction, modify_clauses, position_anchors,
      detection_plan: {
        ..., out_of_frame_regions: [...],
        stylize_check: {is_stylized: bool, sat_mean, lap_var, reason}  // v4.10 新
      },
      dp_scores: [...],
      dp11_baseline, dp11_verifications: [
        { ..., proximity: "adjacent"|"far",
          tool_verification: "..."|"tool_unreliable_for_stylized" }, ...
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
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_10_wrong18.jsonl \
      append

执行模式:
- 18 条并行 (推荐 6 wide, 每批 3-8 min, 总 wall clock 20-30 min)
- 每条 echo "v4.10 wrong18 X/18 done (took N seconds)"
- 汇总:
  - schema validator 拒写次数 (期望 0)
  - DP3.1b 触发次数 (期望多次, 因为 wrong18 里 6+ 条是 DP3 相关)
  - DP11.2c subject-adjacent 阈值触发次数
  - DP11.2b Haar 跳过次数 (stylize_check triggered)
  - 18 条 verdict 表
```

---

## 用法

**必须开新 CC 窗口**:
```
cd ~/Documents/workspace/t2i_10_concept_grounded_face_edit
cat sampling_and_filter/rubric_learning/START_V4_10_WRONG18_PROMPT.md
```
复制 code block 发送. 预计 30-60 min.

## 判据

**跑完主窗口跑 agreement**:
```python
# 与 annotations.json manual_verdict 对比 18 条
```

- **v4.10 wrong18 agreement ≥ 13/18 (72%)** → P1+P2+P3 有效, 进 96 train 全跑
- **v4.10 wrong18 agreement 8-12/18** → 部分修好, 再看具体哪条没修 + 加规则
- **v4.10 wrong18 agreement ≤ 7/18** → P1/P2/P3 效果差, 分析每条失败原因

期望治好的具体 case (基于 40 audit 归因):
- **P1 DP3.1b 治**: 3 条 stylize_preserve_id (pico_3b37 / pico_abbc / pico_a619)
- **P2 subject-adjacent 治**: ~8 条 clothing/body/face 主体附近变化
- **P3 Haar stylize 治**: ~1-2 条含 stylized-face 检测 (可能重叠 P1)

跑完通知我做 agreement 分析.
