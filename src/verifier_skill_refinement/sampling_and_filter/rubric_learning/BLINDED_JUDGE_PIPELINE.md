# Blinded-Judge Pipeline (v3 SOP scale-up methodology)

This is the operational protocol for scaling the v3 SOP judge from
the round1 pilot (120 samples, 100% match with human) to larger rounds
(round2 = 240 samples, and beyond). The protocol addresses information-
leakage risk, human-in-the-loop calibration cost, and reproducibility.

Anyone joining this project later should be able to read this document
and understand *why* we split the pipeline into 3 phases and *what*
each script does.

---

## Problem statement

Naive scale-up (giving the judge agent access to `annotations.json`)
leaks human ground truth into the judge's context. Even if we tell the
agent "don't look at manual_verdict", it can:

- Grep the file during exploration
- Read the file as part of routine setup
- Have prior context (from another agent-session or main window) that
  contains the labels

Any leakage inflates agreement rate and destroys the credibility of
the method's claimed generalization.

## Solution: 3-phase pipeline, pure-code boundaries

The three phases have a hard rule: **only Phase 2 involves an agent
window; Phases 1 and 3 are pure Python scripts.**

```
                      ┌──────────────────────────────────────┐
                      │  annotations.json                    │
                      │  (contains human labels + judgments) │
                      └───────────┬──────────────────────────┘
                                  │
                                  ▼
             ┌───────────────────────────────────────────────┐
Phase 1      │  09_generate_blinded_input.py                 │
(pure code)  │  Strip all label-leaking fields; keep only    │
             │  uid, op, instruction, source_subset.         │
             └───────────┬───────────────────────────────────┘
                         ▼
             ┌───────────────────────────────────────────────┐
             │  blinded_input_v3.jsonl                       │
             │  (4 fields per sample, no verdicts, no notes) │
             └───────────┬───────────────────────────────────┘
                         │
                         ▼
Phase 2      ┌───────────────────────────────────────────────┐
(agent       │  NEW Claude Code window (blinded)             │
window)      │  Reads: blinded_input_v3.jsonl, SOP,          │
             │         source + target images.               │
             │  Forbidden: annotations.json, prior           │
             │             annotation files, this doc's      │
             │             mention of specific verdicts.     │
             │  Emits: judge_agentloop_v3.jsonl              │
             │         (no human_verdict field in schema).   │
             └───────────┬───────────────────────────────────┘
                         │
                         ▼
             ┌───────────────────────────────────────────────┐
             │  judge_agentloop_v3.jsonl                     │
             │  (per-target scores, min-of-targets verdict)  │
             └───────────┬───────────────────────────────────┘
                         │
                         ▼
Phase 3      ┌───────────────────────────────────────────────┐
(pure code)  │  10_compute_agreement.py                      │
             │  Joins judge output + annotations.json by     │
             │  uid, computes agreement + confusion matrix + │
             │  per-op rate + divergence list.               │
             │  Optional: apply human_label_corrections_v3   │
             │  overrides where prior review said the human  │
             │  label itself was wrong.                      │
             └───────────┬───────────────────────────────────┘
                         │
                         ▼ (only for divergent samples)
             ┌───────────────────────────────────────────────┐
             │  11_generate_divergence_review_html.py        │
             │  Render an HTML review page for human         │
             │  arbitration of the divergences.              │
             └───────────┬───────────────────────────────────┘
                         │
                         ▼
             ┌───────────────────────────────────────────────┐
             │  Human arbitration + score / label refinement │
             │  Feed corrections back into                   │
             │  human_label_corrections_v3.json OR update    │
             │  judge_agentloop_v3.jsonl scores.             │
             └───────────────────────────────────────────────┘
```

## Why each boundary matters

### Phase 1 boundary (annotations → blinded input)

- **Pure code, whitelist-based**: only 4 named fields survive; anything
  else is dropped. Adding new leakage fields to annotations.json in the
  future won't accidentally leak, because they'd fail the whitelist.
- **No agent involvement**: this way the main window's context never
  had to load annotations.json to strip it — it's done offline.

### Phase 2 boundary (blinded window judgment)

- **New CC window**, not the main one. The main window has annotations.json
  cached in its context (someone had to run Phase 1 there or discuss
  the results). The blinded window starts empty.
- **Prompt explicitly forbids reading annotations.json**.
- **Output schema drops `human_verdict`**: even if the judge somehow
  peeked, it has nowhere to write it into the JSONL — surprisingly
  effective enforcement.

### Phase 3 boundary (code-only agreement)

- **Pure Python join**: joins by uid, no LLM. Mechanically correct.
- **Divergence list is exhaustive**: every uid where judge != human ends
  up in the output, with all context needed for downstream review.
- **Corrections file is optional**: prior human_label_corrections_v3.json
  (from earlier rounds where user confirmed the human annotator was
  wrong) can be applied here without letting the annotator's later
  reflection leak into the current judge.

## Active-learning insight

The v3 SOP produces a natural uncertainty signal: `min_modify_score`
and `min_preserve_score` at 5–6 sit exactly on the pass/fail threshold.
These are the "border cases" — the ones where either verdict is
defensible.

At larger scale, this admits **active-learning style triage**:

- Judge outputs where both min scores ≥ 7 → **auto-accept** (confident
  pass; human only rubber-stamps on request)
- Judge outputs where both min scores ≤ 4 → **auto-accept** (confident
  fail)
- Judge outputs with min in [5, 6] → **human arbitration** (border case;
  human is more reliable here than either judge or SOP)
- Judge–human disagreement (any mode) → **human arbitration** regardless
  of confidence

`10_compute_agreement.py` reports the border-case matched/diverged rate
so you can decide when this triage is safe.

## HTML mode tradeoffs

`11_generate_divergence_review_html.py` supports three image-src modes:

| Mode | File size | Setup | Portability | Zoom to original |
|---|---:|---|---|---|
| `http` | small (<200 KB) | needs `python3 -m http.server` at mirror root | good | yes |
| `inline` (base64) | large (~4 MB/6-case) | none | perfect (self-contained) | no |
| `file` | small | may be blocked by browser security | poor | yes |

**Default: `http`.** For small divergence sets (<10 cases) `inline` is
also fine.

## Reproducibility guarantees

Judge output (`judge_agentloop_v3.jsonl`) is the artifact of record.
Because judge agents are stochastic, re-running Phase 2 will not
reproduce the same JSONL byte-for-byte. To keep results reproducible:

- **Store the JSONL forever**; treat it as immutable data, not a
  regenerable derivative.
- **Version SOP**: `PROMPT_JUDGE_V3.md` git commit hash is the SOP
  version. Store the SOP hash alongside the judge output.
- **Version annotations**: annotations.json is versioned by round
  (round0, round1, round2 …); never edit a prior round's annotations
  file in place.

## When to update the SOP

The workflow is deliberately conservative about SOP updates:

- **Do not update SOP mid-round**. If Phase 2 finishes and Phase 3
  reveals divergences, first arbitrate the divergences (human review),
  then decide if any divergence points at a genuine SOP gap. If yes,
  add a new Rule (or refine an existing one) and note the sample-level
  evidence. Do this after the round, not during.
- **SOP additions must be minimal**: prefer refining an existing rule's
  scope caveat over inventing a new rule. In practice we only add rules
  when a common failure mode is not covered by existing anchors.

## Prior history (as of 2026-07-03)

- Round1 pilot (120 samples): 100% agreement after Rule 1–8 SOP.
- Round2 (240 samples, all new): scheduled for Phase 2 in a new
  blinded window.
- Rounds 3+ (larger, unseen): pipeline is ready; primary risk is cost
  and time, not methodology.

## File map

- Scripts:
  - `scripts/09_generate_blinded_input.py` — Phase 1
  - `scripts/10_compute_agreement.py` — Phase 3
  - `scripts/11_generate_divergence_review_html.py` — Phase 3 HTML
- SOP:
  - `PROMPT_JUDGE_V3.md` (8 rules)
- Kickoff prompts:
  - `START_ROUND2_PROMPT.md` (Phase 2 recipe for round2)
- Ground truth (never given to judge):
  - `rounds/<round>/annotations.json`
- Blinded inputs (given to judge):
  - `rounds/<round>/blinded_input_v3.jsonl`
- Judge outputs:
  - `rounds/<round>/judge_agentloop_v3.jsonl`
- Analysis outputs:
  - `rounds/<round>/divergences_v3.jsonl`
  - `rounds/<round>/divergence_review_v3.html`
- Journey/history:
  - `JOURNEY_45_TO_100.md`
- Corrections:
  - `rounds/round1/human_label_corrections_v3.json`
