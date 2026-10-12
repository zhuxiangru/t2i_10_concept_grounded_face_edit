# Round2 240-sample kickoff prompt

复制下面三个反引号之间的 prompt 到新的 Claude Code 窗口，跑 round2 全量判分。

---

```
背景：我是继续 image-edit quality judge 项目。round1 120-sample 已完成 (100%
matching with human)。现在扩到 round2 的 240 全新 sample，验证 SOP 是否
继续泛化。这是 v3 SOP 的 real scale-up test —— 不重新校准，直接用 8 条 rule
判 240 个。

先做以下 3 步 setup：

1. 读 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V3.md
   (270 行，含 4-phase workflow + 3 pillars + 8 条 calibration rules —
   Rule 1-3 是主要 anchor 校准, Rule 4-8 是从人工反馈补出来的边界处理)

2. (可选) 参考 round1 pilot 的 2-3 条已判 sample 作格式示范：
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round1/judge_agentloop_pilot_v3.jsonl
   (只看前 3 条 JSON 的结构 — 不要读完整 120 条，浪费上下文;
    schema 里的 human_verdict 字段是 round1 的答案，跟 round2 UID 零重叠,
    但仍建议不要把它作为打分参考，只看格式)

3. 读 round2 **blinded input** 拿 240 UID + op + instruction + source_subset:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/blinded_input_v3.jsonl
   ⚠️ **重要**: 这是**盲测输入**。已剥离 human_verdict / manual_causes / manual_note /
    claude_judge 等所有可能泄漏答案的字段。**不要读 rounds/round2/annotations.json**
    (那份含 human_verdict 会污染你的判分)。判分过程中不能查看人工答案。

具体任务：

- 对全部 240 个 sample 每个走完 v3 SOP 的 Phase 1-4 workflow
- 每个 sample 追加一行到:
  /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round2/judge_agentloop_v3.jsonl
  schema (跟 round1 一致，**但去掉 human_verdict 字段** — 盲测里看不到):
    { uid, modify_targets, preserve_targets,
      min_modify_score, min_preserve_score, verdict_by_min_target, notes }
  agreement 分析在主窗口做，用另一份 script 合并你的输出 + annotations.json 里的 verdict
- 每 20 个 sample 落地一次 checkpoint，然后 continue
- 严格按 8 条 rule 打分，遇到边界情况明确记录用了哪条 rule
- 如果发现 rule 无法覆盖某种新场景，记录到 notes 里作为 rule 迭代输入

工具 / 权限：
- Read tool 看源图和目标图
- Bash + sips -g pixelWidth -g pixelHeight 验证 aspect (每 sample 强制跑)
- Agent (general-purpose subagent) 做具体验证:
  count 类 (数柱子/球员/objects) + binary presence 类 ("是否有 X" 用具体特征查询)
  不要用宏观描述 ("is the person preserved") — 用 Rule 5 具体特征查询法
- 图像路径 (Mac 本地):
  * pico 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/<uid>.jpg
  * gie 源图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
    subset 从 annotations.json 的 source_subset 字段拿 (可能是: 'omniedit/complex' 'omniedit/original' 'omniedit/rewrite' 'hqedit/generate' 'ultraedit'; 注意目录里 / 是 _)
  * 目标图: /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png

优先级：
- 准确 > 快
- 每 sample 目标 3-5 min (不要为省时间跳过 subagent 验证或 sips)
- 每 20 个 sample 报告进度: matched/total + 3 个最有代表性的 divergence

输入数据关键差异 (vs round1):
- round2 每 op 20 个 (round1 每 op ~10 个)，样本量翻倍
- source_subset 字段包含 'pico/sft', 'pico/preference', 'pico/multi-turn'
  三种 pico 子集 (round1 只有 'pico/sft' 一种) — pico 源图路径逻辑一样,
  都在 pico_image_download/outputs/oi_all/images/ 下
- **盲测原则**: 你只有 blinded_input_v3.jsonl 里的 4 个字段。判分过程中
  绝对不要读 annotations.json 或任何含 human_verdict / manual_causes /
  manual_note 的文件 — 那会锚定你的判分，导致 agreement 虚高，方法泛化性
  丧失可信度

服务器同步稍后我在主窗口做。先在 Mac 本地完成 240 个的判分。

预期时间：3-5 min/sample × 240 = 12-20 hours (交互模式挂着跑)
可以分批: 每天 4 hours 判 60 个左右

开始吗?
```

---

## 关键提醒 (不用复制)

- **交互模式 + Shift+Tab 切到 auto-accept edits**（不然每次 sips/Read 要批准）
- **每 20 sample 保存 checkpoint**：JSONL 是 append 式，可以中断+续跑
- **续跑逻辑**：新窗口开始时先 grep `judge_agentloop_v3.jsonl` 里已有 UID，跳过重复
- **不要一次读全部 240 sample**：Phase 1 只读当前 sample 的源图，防止上下文爆炸
- **失败重跑**：如果哪个 sample 判到一半失败，从 JSONL 里删除该行重跑
- **成本控制**：预计每 sample ~$0.5-1 API cost；240 sample ≈ $100-250 总额
