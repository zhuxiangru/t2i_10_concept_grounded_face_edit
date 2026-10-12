# Rubric Learning v7

v7 is based on v6 and currently contains one scoped change: the
`DP15_minimal_edit` full-image check. It evaluates whether an edit changed
areas outside the instruction unnecessarily, using the source/target pair plus
Canny overlays and a difference heatmap.

## Current Scope

- `mllm_crop_judge.py`: registers DP15 and sends five full-image inputs to the
  visual judge.
- `judge_one.py`: runs DP15 once in Phase C.8 for each source/target pair and
  sends failures to the existing error gate.
- `aggregator.py`: includes DP15 in the min-of-DP score and preserves the
  judge's exact `minimal_edit_score` when present.
- `crop_judge_validator.py`: validates the DP15 analysis fields.
- `sop/dp15_minimal_edit_mini.md`: DP15's mini-SOP.

## Candidate Selection

Selection is two-stage, and the stages are different in kind:

1. **Gate (absolute).** Every non-DP15 dimension answers "is this edit
   correct?" A candidate that did not execute the instruction, broke identity,
   or violated scope is unusable, not a cheaper version of a good edit.
2. **Rank (relative).** Among candidates that are all correct, `DP15` is the
   sole ranking key: it asks how little the edit disturbed the source. The
   winner is the most restrained, natural edit rather than the most visually
   striking one — an exaggerated edit that survives the gate still loses to a
   subtle one.

Gating before ranking is what stops "change nothing" from winning: an
untouched copy of the source scores DP15=10 precisely because it changed
nothing, and only the DP1 gate rejects it.

- `orchestrator/candidate_selector.py`: `rank_candidates` / `select_best_candidate`.
  Returns `selected_candidate_id = None` when nothing passes the gate; silently
  promoting an incorrect edit would make the group metric useless.
- `validators/candidate_group_validator.py`: group schema plus train/test
  `source_uid` leakage rejection.
- `scripts/build_candidate_manifest.py`: builds groups from the 07 step's
  `hc_labeled.jsonl`. Writes **no** preference labels by design.
- `scripts/probe_dp15_consistency.py`: label-free DP15-only probe (~1 call per
  candidate) measuring whether DP15 spreads a group enough to rank it.
- `scripts/run_candidate_groups.py`: full DP1–15 sweep per candidate, then
  selection. Resume is keyed on `(group_id, candidate_id)` and treats a row as
  complete only if its aggregate actually contains DP15.
- `scripts/eval_candidate_selection.py`: top-1 and pairwise accuracy against a
  separate `--labels-manifest`, so the scored run stays blind to labels.

## Human Pairwise Annotation

The current upstream candidate pool is small but usable for a first selection
sanity check: 29 groups, 10 candidates per group, and 290 existing images. Build
the local annotation page with:

```bash
python -m rubric_learning_v7.scripts.build_pairwise_annotation \
    --manifest rubric_learning_v7/data/candidate_groups_all.jsonl \
    --output rubric_learning_v7/annotation/pairwise_annotate_generated.html
```

Open the generated HTML directly, or proxy the absolute image paths through the
local server:

```bash
python -m rubric_learning_v7.scripts.pairwise_annotation_server \
    --html rubric_learning_v7/annotation/pairwise_annotate_generated.html \
    --allow /home/featurize/work/t2i_10_concept_grounded_face_edit
```

The page stores progress in the browser and exports the raw pairwise decisions.
Keep using the same browser origin (including the same port) to retain existing
progress. Each pair has four choices: left better, tie/unclear, right better,
and **both bad**. The review mode shows every answered pair and allows changing
old decisions. An edit immediately recalculates the ranking and clears the old
confirmed winner, which must then be confirmed again. After all pairs in a
group, explicitly confirm a winner or mark the whole group as `all_bad`; such
groups are excluded from preference labels.

The server-backed page also provides 50% source/target blending, pixel
difference heatmaps, signed lightness changes (red is lighter, blue is darker),
Lab chroma changes, Canny edge comparisons, `color_dist`, SSIM, delta-L, and
delta-E for both candidates. `color_dist=0` means identical pixels and larger
values mean more average RGB change. These diagnostics include both requested
edits and unwanted changes, so they are annotation aids rather than automatic
quality scores.
Convert the raw export to the evaluator's separate labels file:

```bash
python -m rubric_learning_v7.scripts.analyze_pairwise_labels \
    --manifest rubric_learning_v7/data/candidate_groups_all.jsonl \
    --annotations candidate_pairwise_annotations.json \
    --output rubric_learning_v7/data/candidate_labels.jsonl
python -m rubric_learning_v7.scripts.validate_candidate_groups \
    rubric_learning_v7/data/candidate_labels.jsonl --require-labels
```

The resulting labels are for candidate-selection evaluation/calibration, not
weight training. Keep the raw export as the auditable human record.

## Dataset Status

[`data/candidate_groups_all.jsonl`](data/candidate_groups_all.jsonl) holds the
candidate groups currently available upstream: **29 groups, 290 candidate
images, 16 unique source images** (only 29 of 79,124 records have been through
candidate generation).

All 29 groups are labelled `split="test"`. With just 16 unique source images, a
source-disjoint train/test split would leave ~8 groups per side, so v7 uses a
single evaluation set for now; `data/config.py` points `TEST_MANIFEST` at it and
leaves `TRAIN_MANIFEST` unset.

There are **no human preference labels yet**. Accuracy metrics require them via
`--labels-manifest`; without labels the evaluator reports selection coverage
only. At 29 groups, top-1 accuracy carries a ~±18pp 95% CI — a sanity gate, not
a benchmark.

## Independent Image Evidence Tools

[Image evidence tool interfaces](tools/IMAGE_EVIDENCE_TOOLS.md) documents the
independent Python/CLI evidence tools: SIFT zoom and similarity registration,
an optional YuNet face-landmark registration path, a registered 50% overlay,
six original visual evidence views, and the separate `composition_scale`
measurement tool.
Registration returns geometry and matching evidence; visualization tools return
images; `composition_scale` returns independently detected subject boxes and
normalized size ratios. None of these tools produces a quality score. The
registered overlay consumes a supplied registration result. The annotation
server delegates its existing six image routes to the image tools.

## Checks

Run the offline DP15 and selection tests from this directory:

```bash
python -m pytest -q rubric_learning_v7/tests
```

The selection tests are fully offline (no MLLM calls). The DP15 probe and the
full sweep do spend MLLM budget.

The existing `judge_one` function remains the programmatic entry point for a
single source/target pair. A dataset runner will be designed together with the
future train/test manifest format.
