# 新窗口开始 prompt

复制下面这段到新的 Claude Code 窗口，开始跑 119 全量 v3 判分。

---

## 复制到新窗口

```
背景：我是继续之前一个 image-edit quality judge 项目，用 v3 SOP 判 119 个
sample。之前 20 个 smoke 已经判完，方法验证到 100% 匹配。现在要扩到 119
全量（其中 20 个已判，剩 99 个）。

先做以下 3 步 setup：

1. 读 SOP:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/PROMPT_JUDGE_V3.md
   （200 行，包括 3-pillar 方法论 + 4-phase workflow + 5 条 calibration rules）

2. 读 20-sample smoke 的完整 pilot v3 轨迹作参考:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round1/judge_agentloop_pilot_v3.jsonl
   （20 条 JSON，每条含 modify_targets/preserve_targets + 分数 + why + verdict）

3. 读 round1 的 120 个 sample UID 列表（20 个已判在 pilot_v3.jsonl 里；剩 100 个新的）:
   /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round1/annotations.json

具体任务：

- 对剩 100 个 sample 每个走完 v3 SOP 的 Phase 1-4 workflow
- 每个 sample 追加一行到:
  /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter/rubric_learning/rounds/round1/judge_agentloop_pilot_v3.jsonl
  （schema 跟已有 20 条完全一致: uid / human_verdict / modify_targets /
    preserve_targets / min_modify_score / min_preserve_score /
    verdict_by_min_target / notes）
- 每 10 个 sample 落地一次 checkpoint，然后 continue
- 严格按 5 条 calibration rules 打分（"reconstruct X" 严判 / drift 叠加 /
  摄影语言属性 / 修旧如旧 / subagent 具体查询）

工具 / 权限：
- Read tool 看源图和目标图
- Bash + sips -g pixelWidth -g pixelHeight 验证 aspect
- Agent (general-purpose subagent) 做具体验证（数东西、验证特征）
- 图像路径 (Mac 本地): 全部在
  /Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/
  以下 3 类子目录：
  * pico 源图: pico_image_download/outputs/oi_all/images/<uid>.jpg
  * gie 源图: nonpico_image_download/outputs/oi_nonpico/<subset>/<uid>.jpg
    5 个 subset (需扫: hqedit_generate / omniedit_complex / omniedit_original /
                omniedit_rewrite / ultraedit)
  * 目标图: sampling_and_filter/outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png
    (op 从 annotations.json 里对应 uid 的 'op' 字段拿)
  服务器路径把 Mac 前缀去掉即可 (/home/featurize/work/t2i_10_concept_grounded_face_edit/...)

优先级：
- 准确 > 快
- 每 sample 目标 3-5 min（不要为省时间跳过 subagent 验证）
- 每 10 个 sample 报告一次进度

服务器同步稍后一起做，先在 Mac 本地完成 100 个的判分。开始吗?
```

---

## 补充说明（不用复制，只是给自己看）

- **20 已判 sample UID** 在 `judge_agentloop_pilot_v3.jsonl` 里 grep 就有
- **总共 120 个 sample**（不是 119；round1 annotations.json 有 120 条含一个 `manual_verdict != pass/fail` 的边缘 case）
- **服务器 sync**：本地跑完后再一次性 tar → scp 到服务器
- **成本控制**：120 × 5 min = 10 hours；如果新窗口 auto mode 可以就交给它跑，你去干别的事
- **checkpoint 意义**：每 10 个 sample 落一次盘，防止会话崩溃丢失进度
- **失败/中断处理**：pilot_v3.jsonl 是行追加式，扫一遍 uid list 就能知道哪些没判完，随时可续
