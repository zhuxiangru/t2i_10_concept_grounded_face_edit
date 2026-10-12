# Deprecated scripts (2026-07-18)

Scripts here are historical experiments that produced net-zero or net-negative
results on wrong18. Kept for audit trail; not part of production pipeline.
Do NOT import from here.

| File | Experiment | Outcome on wrong18 | Why kept |
|---|---|---|---|
| `apply_loop1_rejudge.py` | Loop 1 real rejudge via `rejudge_reflection` (Judge sees prior verdict + tension note, re-decides) | tier 50% → 44.4%; **net negative** (Judge sycophancy on reflection prompt) | 反向教训: reflection prompt 有偏 |
| `rescore_loop1.py` | Loop 1 offline rule-based rescore (Python string-match downgrade of certainty) | tier 50% → 38.9%; **net negative** (string rules too coarse) | 反向教训: 字符串规则救 LLM 决定不通 |
| `apply_judgevote_n3.py` | Judge vote-N3 on uncertain (plausible/speculative) ROIs | binary 72.2% → 72.2%; **zero delta** (only 5% flip rate, 3/57 flipped) | Judge 单次判决在 uncertain 上已和多数决一致, 投票无信号 |
| `compare_judgevote.py` | Comparison tool for the above | (helper) | 依赖上面的 |

## 对应的 `rejudge_reflection` 函数

在 `tools/mllm_crop_judge.py` 里定义, 只被 `apply_loop1_rejudge.py` 引用. 一并从主
`mllm_crop_judge.py` 中移到本目录的 `_rejudge_reflection_deprecated.md` 作代码留存.

## 若将来复活

- Loop 1 若要重启, 需先解决 reflection prompt 的 sycophancy 偏见
- Judge vote 若要重启, 只在 Detector 采样 vote 已到天花板后, 且成本预算允许时考虑

Memory 引用: `project_p66_mpf_handoff.md` 里 "已否决" 一节.
