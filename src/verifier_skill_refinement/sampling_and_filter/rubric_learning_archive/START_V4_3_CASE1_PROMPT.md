# V4.3 case1 只跑 pico_ea851cc14578371b — 验证 DP6.0b 阈值 + DP11.2b 像素工具复测

**目的**: v4.2 case1 判 fail severe (min=0), DP6 subagent 报"右侧主体位移 24-29%"
且 DP11 视觉复测"confirmed"。独立第三方视觉测量报"位移 4-6% (plausible)"。
这是**同源共识幻觉** — 两个 vision subagent 用相似 model 一起高估。

v4.3 修复:
- **DP6.0b 保守阈值**: shift <5% speculative-only, 5-10% plausible-only 禁 certain
- **DP11.2b spatial 像素工具验证**: DP6/DP13/DP12 的 certain claim 必须用 Bash + OpenCV 测像素

**输入**: `rounds/round2/blinded_input_v4_2_case1only.jsonl`
**输出**: `rounds/round2/judge_agentloop_v4_3_case1only.jsonl`

---

## 复制到新窗口的 prompt

```
你是 image-edit quality judge (v4.3)。任务: 用 v4.3 SOP 判 1 条 sample。

v4.3 vs v4.2 关键区别:
- DP6.0b 保守阈值 (位置/尺寸 shift <5% speculative, 5-10% plausible)
- DP11.2b: DP6/DP13/DP12 的 certain claim 必须用 Bash + OpenCV/PIL 做像素级测量

**Bash 环境预装工具** (直接 import 用, 无需 pip install):
- OpenCV 4.13 (含 Haar / SIFT / ORB / template matching)
- Pillow 12.1
- NumPy 2.4
- scikit-image 0.26
- matplotlib

setup:

1. 读主 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V4.md

2. **DP11 必读** (含 DP11.2b + 代码模板):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP11_agent_hallucination.md

3. **DP6 必读** (含 DP6.0b 保守阈值):
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP6_spatial_ratio.md

4. 其他 DP 按需:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/RULES_V4/DP*.md

5. Blinded input:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v4_2_case1only.jsonl

⚠️ 绝对不能读:
   - rounds/round2/annotations.json
   - rounds/round2/judge_agentloop_v*.jsonl (含 v3/v4/v4.1/v4.2)
   - rounds/round2/v*_review.html
   - rounds/round2/train_review.html
   - rounds/round2/train_divergences_detailed.jsonl
   - JOURNEY_45_TO_100.md
   - /Users/zhuxiangru/Downloads/v4_smoke_decisions*.json

图像使用:
   main window 全程不 Read 图。
   subagent 视觉判断: 可以 Read 图。
   subagent 像素测量: 用 Bash + OpenCV/PIL, 不算 inline Read。

图片路径:
   源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_ea851cc14578371b.jpg
   目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/accessory_edit/attempts/generator/gpt-image-2/round0/png/pico_ea851cc14578371b.png

任务:
- 走完 Phase 0-3
- 关键: DP6 subagent 若报位置/尺寸 shift claim 且 certainty=certain,
  DP11 subagent **必须** Bash 执行 OpenCV (ORB+RANSAC 或 Haar face detect),
  拿真实像素坐标, 对比上游数字:
    - 差<5pp: 保留 certain
    - 差 5-15pp: 降 plausible
    - 差>15pp: 降 speculative
    - 工具失败: 强制降 plausible

- 输出 schema (v4.3, dp11_verifications 每项加 tool_measured/tool_verification):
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
          tool_measured_src, tool_measured_tgt, tool_shift,
          tool_verification: "tool_confirmed|tool_partial|tool_disagrees|tool_unavailable",
          verification, revised_certainty
        }, ...
      ],
      dp11_corrections, min_score, min_score_band,
      verdict_by_min_target, severity, notes
    }

- append 到新 JSONL:
    python3 /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/scripts/12_append_verdict.py \
      '<one-line JSON>' \
      /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v4_3_case1only.jsonl \
      append

执行模式:
- 1 条一次跑完, 不问 "开始吗"
- 完成后 echo "v4.3 case1 done"
- notes 记录: DP11.2b 触发次数 / 工具方案 / 得到数字 / 降级前后 min_score 变化
```

---

## 用法

新 CC 窗口 → `cat sampling_and_filter/rubric_learning/START_V4_3_CASE1_PROMPT.md` → 复制 code block 发送

## 预期

- 时间: 20-30 分钟
- 关键看:
  - DP11 subagent 有没有真的用 Bash 执行 OpenCV
  - tool_measured 数字与上游数字差多少
  - DP6 分数变化 vs v4.2 (期望从 0 涨到 5-7)
