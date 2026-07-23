# v5 Pipeline 版本快照 (P6.1 – P6.13)

本目录是 v5 pipeline 从对话历史 (Claude Code jsonl) 重建的**代码版本快照**。
v5 此前只 backup 了 pipeline 输出 (`rounds/round3/*.jsonl`)，代码本身没做版本控制；
这些快照 + 上层 `git` repo 补上了代码的版本化。

## 重建方法 (可信度)

每个文件都从 jsonl 里 Write/Edit 工具调用的 `toolUseResult` 重建：
- **Write / create** → `toolUseResult.content` 是写入后的完整文件全文 (权威)。
- **Edit** → `toolUseResult.originalFile` 是编辑前的完整文件全文 (权威 verified state)，
  `structuredPatch` 是精确 diff hunks；用 originalFile 做锚点、链式套用 patch 得到编辑后全文。

**校验**：重建的每个文件"最终态"与当前 disk 逐字节比对。17 个目标文件中 11 个链式重建
零 patch 失败、直接命中 disk；其余 6 个的 disk 状态都能在时间线里找到对应的 verified
PRE-full 快照 (差异仅来自 07-23 未提交、后被回退的 P6.12/P6.13 实验性编辑)。
**regenerated p6_11 与当前 disk 全部 16 个文件逐字节一致** → 当前工作树 == P6.11。

## 版本列表

| 版本 | 日期 | 要点 | 结果 | 状态 |
|---|---|---|---|---|
| [p6_1](p6_1/) | 07-15 | Initial v5 build (mini-SOP + Detector + tools) | — | 已重建 |
| [p6_2](p6_2/) | 07-15 | C1+C2 强制 Chain-of-Thought | smoke5b 5/5; wrong18 13/18 fixed | 已重建 |
| [p6_3](p6_3/) | 07-16 | Aggregator moderate 中间档修复 | wrong18 89% strict | 已重建 |
| [p6_3b](p6_3b/) | 07-16 | +DP4 tone + DP6 certainty | strong-improvement 全面提升 | 已重建 |
| [p6_4](p6_4/) | 07-16 | Loop 2 跨实例 scope gap-check | binary 15/18 | 已重建 |
| [p6_4b](p6_4b/) | 07-17 | attribute-aware Loop 2 | — | 已重建 |
| [p6_5](p6_5/) | 07-17 | **BASELINE** train96 51/92 (55.4%) | DP4 主犯 28/39 false-fail | 已重建 |
| [p6_6](p6_6/) | 07-18 | MPF Classifier + Router | train96 净负 (sub-ROI 扩张) | 已重建 |
| [p6_6b](p6_6b/) | 07-19 | sub-ROI expansion OFF + SOP patches | wrong18 14/18 | 已重建 |
| [p6_7](p6_7/) | 07-20 | Judge crop_context + bbox_1000 | — | 已重建 |
| [p6_8](p6_8/) | 07-20 | Judge CoT 自我合理化实验 | **失败** wrong18 55.6% | 已重建 (废弃) |
| [p6_9](p6_9/) | 07-21 | change_type_classifier + P6.9 overrides | — | 已重建 |
| [p6_9_loose](p6_9_loose/) | 07-21 | Fix A/B 分档规则 | — | 已重建 |
| [p6_10](p6_10/) | 07-21 | Subtask 分解在 Detector SOP | **失败** (Detector 输出漂移) | 已重建 (废弃) |
| [p6_11](p6_11/) | 07-21 | Fix A DP1 quality + Fix B accessory + Fix C-ext | train96 63/92 FP=12 FN=17 | **== 当前 disk** |
| [p6_12](p6_12/) | 07-23 | Detector zoom SOP + cv2 upscale (P1+P2) | — | pending / 未采纳 |
| [p6_13](p6_13/) | 07-23 | Plan B: zoom 移到 mini-SOP + cv2 upscale (P2) | — | pending / 未采纳 |

## 备注

- `p6_3b` / `p6_4b` / `p6_9_loose` 是命名带后缀的中间迭代，不是主版本号，但代码状态可区分故单列。
- **P6.5 是 train96 首个正式 baseline**；P6.1–P6.4b 主要在 smoke5b / wrong18 上迭代。
- p6_12 / p6_13 的 `cv2_crop.py` 和 `roi_detector.md` 采用用户手工 curate 的 pending 目录里的
  settled 状态 (而非机械 timestamp cutoff 抓到的中间振荡态)，已逐文件校验其均为真实时间线状态；
  另补齐了 `aggregator.py` / `change_type_classifier.py` / `roi_success_criteria.py` 三个缺失文件。
- 每个版本目录下的 `README.md` 有该版本逐文件的 provenance (bytes + 来源时间戳 + Write/Edit 类型)。

详见 `../optimization_trail.md` 的逐轮复盘。
