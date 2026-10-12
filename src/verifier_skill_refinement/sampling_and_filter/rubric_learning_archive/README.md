# Rubric Learning Module (v4 ARCHIVE, 2026-07-15 冻结)

> ⚠️ **此目录已归档冻结**. v4.10 = v4 系列终点 (2026-07-15).
>
> **v4 收尾结论** (完整分析见 `JOURNEY_45_TO_100.md`):
> - test 264 表面 agreement **51.4%** ≈ LLM 直接打分 baseline (45-55%)
> - train96 更新 annotations 后 agreement 74.4%
> - strong_pass tier 修正 precision 80.6% (未达 90% 大规模过滤门槛)
> - 5 条真 regression 散 4 个 DP, SOP 打补丁投入产出比低
>
> **架构瓶颈**: 100 页 SOP + 多层 subagent 递归 → 认知过载, 视觉复看被 cv2 数字懒替换.
>
> **v5 转向**: 分层重构 (Agent 决策 + MLLM fresh ROI/Judge + cv2 工具).
> 新目录: `../rubric_learning_v5/`
> 冷备: `../rubric_learning_snapshot_20260715_194707.tar.gz` (39 MB)

---

## v4 时代档案 (下面内容仅供历史回顾)

A self-iterating loop that distills a human's labeling preferences into a
machine-readable rubric. Inspired by Active Learning + LLM-as-Judge calibration.

## Why this exists

The PICO-Banana-400K rubric (4 weighted dimensions, threshold 0.7) is a
generic baseline. In practice every annotator has private standards that the
default rubric misses:

- "If src has no discernible face, the model should refuse, not hallucinate"
- "Lossy resolution counts as a fail even if the edit is correct"
- "View angle / framing must match the source — preservation > compliance"

Round 0 of human annotation on a 120-image smoke set showed Claude
Sonnet 4.6 agreed with the human only **46.2%** of the time at the default
threshold. Tuning the threshold alone can't fix this; the rubric itself
needs to be re-aligned to the human's eye.

## High-level loop

```
loop t = 1, 2, 3, ...:
  1. SAMPLE     pick K new images (focus on disagreements)
  2. ANNOTATE   human labels pass/fail/skip on those K
  3. ANALYZE    diff against current rubric's predictions; surface
                  "Claude=PASS, human=FAIL" and "Claude=FAIL, human=PASS"
                  examples with full reason text
  4. DISTILL    LLM (Claude code / Codex / Sonnet) ingests these diffs and
                  rewrites the rubric: add/remove dimensions, sharpen
                  language, encode hard rules
  5. RE-JUDGE   apply the new rubric to all previously-annotated images;
                  recompute agreement
  6. STOP       when agreement >= TARGET (e.g. 95%) or budget exhausted
```

Each round produces a versioned artifact:
- `rounds/round<N>/annotations.json`       — human labels from this round
- `rounds/round<N>/rubric.md`              — the rubric used **this** round
- `rounds/round<N>/judge_results.jsonl`    — model's verdicts under rubric.md
- `rounds/round<N>/diff_report.md`         — model vs human disagreement, structured
- `rounds/round<N>/rubric_next.md`         — proposed rubric for round (N+1)
- `rounds/round<N>/agreement.json`         — confusion matrix + metrics

The rubric file is plain Markdown so any human reviewer can read, fork,
and edit it.

## Directory layout

```
rubric_learning/
├── README.md                 # this file
├── PROMPT_DISTILL.md         # the prompt fed to the distiller LLM
├── PROMPT_JUDGE.md           # the prompt template used by the judge (param: rubric)
├── scripts/
│   ├── 01_sample_for_round.py    # pick K images, prefer disagreement
│   ├── 02_serve_for_annotation.py # start local annotation server (re-uses
│   │                              # ../review/annotate.html style)
│   ├── 03_analyze_round.py        # diff vs current rubric, build diff_report.md
│   ├── 04_distill_rubric.py       # feed diffs into distiller LLM
│   ├── 05_rejudge_with_new_rubric.py
│   └── 06_summarize_progress.py   # cross-round agreement curve
├── rubrics/
│   ├── round0.md             # baseline (PICO 4-dim, threshold 0.7)
│   ├── round1.md             # learned after round 1
│   └── ...
└── rounds/
    ├── round0/
    │   ├── annotations.json
    │   ├── judge_results.jsonl
    │   ├── agreement.json
    │   ├── diff_report.md
    │   └── rubric_next.md
    ├── round1/
    │   └── ...
    └── ...
```

## Starting a new round (manual workflow)

```bash
# 0. Decide which N images to label this round
python scripts/01_sample_for_round.py --round 1 --k 100

# 1. Start the annotation server (you label in your browser)
python scripts/02_serve_for_annotation.py --round 1
# ... label in browser, download annotations.json into rounds/round1/

# 2. Analyze your labels vs the current rubric's predictions
python scripts/03_analyze_round.py --round 1
# produces rounds/round1/diff_report.md

# 3. Have the distiller LLM propose a new rubric
python scripts/04_distill_rubric.py --round 1
# produces rounds/round1/rubric_next.md
# (manually inspect + edit if needed, then copy to rubrics/round1.md)

# 4. Re-judge all prior images with the new rubric and compute agreement
python scripts/05_rejudge_with_new_rubric.py --rubric rubrics/round1.md

# 5. Plot progress
python scripts/06_summarize_progress.py
```

## Starting a new round (agent workflow)

When you open a fresh agent window and want to run the next round, point it
at this module:

> "Run round 2 of rubric learning. Read rubric_learning/README.md for the
> protocol. The latest annotations are in rounds/round1/annotations.json and
> the latest rubric is rubrics/round1.md."

The agent should:
1. Inspect `rounds/round<latest>/agreement.json` to know current quality.
2. Run `03_analyze_round.py` if `diff_report.md` is stale.
3. Run `04_distill_rubric.py` to propose the next rubric.
4. Save outputs to the right paths.
5. Print a short summary including:
   - agreement before / after
   - what changed in the rubric
   - which categories improved / regressed

## Design rules for the rubric file (`rubric.md`)

- **Plain English**, no JSON or code.
- Sections:
  1. **Hard rules** — automatic fail conditions (e.g. "tgt aspect ratio
     differs from src by >5% → fail without scoring").
  2. **Scored dimensions** — what to score, with weights and explicit
     anchors (e.g. "score 1.0 = ... ; score 0.5 = ... ; score 0.0 = ...").
  3. **Threshold** — the pass cutoff.
- Each rule should be **traceable** to a disagreement example from a prior
  round, recorded inline as a comment.
- Version every change with the round number it was added in.

## What this is NOT

- Not a generic image quality model. The rubric is specific to *one*
  annotator's standards. If another reviewer joins, you start a new branch.
- Not a replacement for human review. Round 0 should always include human
  labels; the loop converges, it doesn't eliminate the human.

## Open questions / TODO

- How to weight harder ops (face_edit, identity_swap) more in the
  sampling step? Currently planning to oversample disagreements.
- Should the distiller see *all* prior rounds' disagreements, or only the
  most recent? Default: most recent + cumulative agreement table.
- Multi-rater extension: when two reviewers disagree, the rubric should
  surface the conflict rather than averaging.
