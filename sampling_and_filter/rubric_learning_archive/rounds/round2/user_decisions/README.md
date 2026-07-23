# User Decision Archive (人工裁决存档)

从浏览器 review / train rationale HTML 页面导出的 JSON. 每份对应一次审图 session.

**权威数据源**: 这些 JSON 是用户人工判断的 ground truth. review HTML 里的
localStorage 只是浏览器缓存, 可能被下一次审图覆盖. **JSON 才是永久数据**.

## smoke test 裁决 (v4 v4.1 v4.6 smoke5b / smoke5c)

| 文件名 (timestamp) | 日期 | Review 对应 | 裁决内容 |
|---|---|---|---|
| `v4_smoke_decisions_1783627666159.json` | 2026-07-11 | v4 smoke5b (人工判 fail 5 条) | 5 条 v4 首轮 verdict 检查 |
| `v4_smoke_decisions_1783744790770.json` | 2026-07-12 | v4 smoke5c (人工判 pass 5 条) | 5 条 v4 三轮 verdict 检查 |
| `v4_smoke_decisions_1783761475068.json` | 2026-07-12 | v4.1 rerun smoke5b | 5 条 v4.1 vs 用户裁决对比 (3 条 v4.1 对 / 1 human / 1 neither) |
| `v4_smoke_decisions_1783886146634.json` | 2026-07-13 | v4.6 smoke5b | 5 条 v4.6 vs 用户裁决 (**5/5 一致 milestone**) |
| `v4_smoke_decisions_1783919789561.json` | 2026-07-13 | v4.8.2 train96 subset12 audit | 12 条不一致归因 (8-option), 揭示 DP3 scope 漏 / 反转对 / DP1 幻觉 / DP2 面向信号缺 4 个 v4.9 优先级 |
| `v4_smoke_decisions_1783935312340.json` | 2026-07-13 | v4.8.2 train96 subset28 rest | 28 条 disagreement 完成审. 合并 12+28=40 归因: human 18 (agent 真错 45%) / annotations_should_update 14 (35%) / delete 5 (12%) / borderline 3 (8%). **有效 agreement 81.2%** (56 表面 + 22 非真错) |
| `v4_smoke_decisions_1783983807305.json` | 2026-07-14 | v4.10 wrong18 stringent3 audit | 3 条"过严" case (pico_8b68/gie_6afb/gie_a38c) 全 verdict=human 但 rationale 都说"看不出差别". 归 **unverifiable** 类 (见 UNVERIFIABLE_SAMPLES.md), 从 wrong18 分母排除 → wrong15, v4.10 fix rate 8/15 = **53.3%** |
| `v4_smoke_decisions_1784088930609.json` | 2026-07-15 | v4.10 broke16 regression triage | 16 条 v4.10 表面 broke 拆解: 6 v4 (annotations 老了) / 5 human (真 regression) / 3 both / 2 delete. 触发 annotations_updated.json 更新 (20 flip). 真 regression 5 条散 4 DP, 不推荐 SOP 大改 |
| `v4_smoke_decisions_1784112359348.json` | 2026-07-15 | v4.10 test264 strong tier viability | strong_pass 36 + severe_fail 14 = 50 条 audit. strong_pass 修正 precision 55.6%→80.6% (29 v4/7 human), severe_fail 78.6%→57.1% (8 v4/5 human/1 neither). **关键洞察**: strong_pass miss 是 semantic 盲点 (瞳孔/肤色/加物件), severe_fail miss 是 evidence 幻觉. Pixel-level cv2 可靠, semantic 层不可靠 |

## 重要洞见

**用户明确指出** (2026-07-13): "agent 对" 和 "annotations_stale" 语义相同 — 两者都是**推翻用户之前的人工标注**, 只是 rationale 不同 (v4 = "agent 直接对", stale = "看了 agent 的新证据后我改主意了"). 分析时应合并成 "annotations_should_update" 单一类别.

**Delete 样本待集中改造** — 用户强调 delete 不是永久扔掉, 最后集中改造后可再用 (换 src / 修 instruction / 反转 pair 交换). 详见 `DELETED_SAMPLES.md`.

## 训练集 rationale 收集 (train_rationales)

阶段 8 用户口述 96 条 train sample 判决理由, 用来学出 v4 SOP.

| 文件名 (timestamp) | 日期 | 内容 |
|---|---|---|
| `train_rationales_1783484061011.json` | 2026-07-08 | 早期版本 (部分收集) |
| `train_rationales_1783594029100.json` | 2026-07-09 | **完整版本** (18KB, 后续 v4 SOP 学习依据) |

对应 review 页面: `../train_review.html` (JOURNEY 阶段 8 提及)

## verdict 字段含义 (9 类, v4.11 起)

- `v4`: agent 判决 + 主要 evidence 都对 → annotations 该更新
- `human`: agent 错方向, 用户判决正确
- `v4_verdict_bad_evidence`: verdict 对但 evidence 是幻觉 / 不相关
- `annotations_stale`: annotations 老了, 用户改主意认可 agent
- `sop_gap`: agent 按 SOP 走但 SOP 本身该改
- `both`: 边界 (5-7 分), 两侧都能接受
- `neither`: 都不合理, 真值在别处
- `delete`: 数据集本身有问题 (反转对 / 图质量差 / 指令歧义) → 归档到 `DELETED_SAMPLES.md`
- **`unverifiable`** (v4.11 新): agent 报的问题涉及**非 target 非人区域 texture**,
  肉眼无法确认是真变化还是生成噪声 → 归档到 `UNVERIFIABLE_SAMPLES.md`, 从
  agreement 分母排除. **不是偷懒选项** — 只在真的仔细看了看不出时用.

**重要**: `v4` 和 `annotations_stale` 都意味着"推翻我之前的人工标注",
只是前者对 evidence 100% 认可, 后者可能对细节略有保留.

## rationale 字段

用户手写的自然语言解释, 描述**为什么**agent 错/对, 常常揭示 SOP 待改进方向.
例: v4_smoke_decisions_1783886146634.json 里 case 4 rationale 直接说 evidence
字段空 (触发 v4.7 schema 硬要求改动).

## Timestamp 来源

JSON 文件名里的 timestamp 是 review HTML JS 导出时的 `Date.now()`, 用来避免
同一天多次导出覆盖. 换算法:

```python
import datetime
ts_ms = 1783886146634
datetime.datetime.fromtimestamp(ts_ms / 1000)
# → 2026-07-12 19:15:46.634 UTC (根据你的本地时区可能显示不同)
```

## 与 review HTML 的对应关系

- Review HTML 位置: `../v4_smoke5b_review.html` / `../v4_smoke5c_review.html` /
  `../v4_1_smoke5b_review.html` / `../v4_6_smoke5b_review.html`
- Storage key (v4.1 起 per-HTML):
  `v4_smoke_decisions_<html_filename>` (v4.4 之前统一用 `v4_smoke_decisions_v1`)
- 导出方式: review HTML 页面点 "Export JSON" 按钮 → 下载到 Downloads → 手动
  复制到本目录
