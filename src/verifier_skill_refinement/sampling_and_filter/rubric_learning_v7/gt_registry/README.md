# GT Registry — 历史单目标 GT（非 v7 候选组输入）

当前 v7 的 DP15 集成没有数据集评测入口，也不会读取本目录的历史单目标
GT。本目录只保留用于审计旧版本结果，不应作为新 train/test split 的来源。

## 为什么有这个目录

历史教训(2026-07-29 发现):GT 散落在 9 个 annotations 快照 + decisions 日志里,
每次修改没有统一落地。结果 07-23 的 `annotations_updated.json` 从旧版重生成时,
**丢失了 07-15 的一批人工修正**(如 pico_61a8ec4 被从 pass 退回 fail)。
32 个 id 在两版间冲突,其中 20 个落在 train96,影响约 19 个 case 的对错判定 ——
即之前所有准确率数字都可能是拿错 GT 算的。

## 文件

- `gt_authoritative.json` — **唯一权威 GT**。`{_meta, gt: {uid: verdict}}`。
  所有评测以此为准。360 个 uid(pass/fail/skip/delete)。
- `gt_loader.py` — 统一加载器。评测脚本用 `load_authoritative_gt()`,不要再直接读 annotations_*.json。
- `history/` — 每次 GT 变更的 log(改了哪些 uid、何时、为何)。
- `metrics_snapshots/` — 每次变更后全版本指标重算的存档。

## 改 GT 的强制流程(用户要求,一个都不能省)

**每次修改 GT,哪怕只改 1 个 uid:**

1. **更新** `gt_authoritative.json` 里对应 uid 的 verdict。
2. **追加** `history/<日期>_<描述>.json`:记录 changed_uids、旧值→新值、时间、原因。
3. **重算全版本指标**:`python3 -m rubric_learning_v5.scripts.recompute_all_versions`
   —— 输出 v1 至今所有版本的 acc/recall/prec/TP/TN/FP/FN,存档到 metrics_snapshots/。
   (因为 GT 一变,所有历史版本的指标都变,必须全部重算才能公平对比。)

## 取用规则

- 用**最近一次确认**的 GT(gt_authoritative.json 就是,已按 uid 最后确认合并)。
- binary 评测剔除 skip/delete(用 `load_authoritative_gt()` 默认行为)。

## 权威 GT 的来源(2026-07-29 INIT)

- 314 个无冲突(9 个快照里历史一致)→ 直接采纳
- 46 个冲突(标注变化过)→ 用户在 `gt_conflict_review.html` 看图逐个裁定
  (裁定结果 gt_conflict_decisions.json:21 pass / 21 fail / 4 delete)
