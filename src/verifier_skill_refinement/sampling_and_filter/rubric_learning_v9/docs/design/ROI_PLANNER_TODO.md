# ROI Planner redesign TODO

Status: design decisions recorded; ROI/Judge runtime redesign is pending. The
repository-wide removal of per-call MLLM retry overrides has already been
applied; active callers now use the defaults defined by `llm_client.py`.

This document incorporates the accepted parts of
`ROI_PLANNER_TODO_AUDIT.md`. Where that audit made a causal claim that is not
supported by the live data flow, this document records the corrected finding.

## 1. Problem statement and verified failure chain

The current ROI Detector mixes three responsibilities:

1. locating a physical region;
2. predicting what changed in that region;
3. assigning one `dp_category` per ROI.

This produces many overlapping ROIs for the same physical region. More
seriously, its conclusion-bearing `hypothesis` is copied into the scoring Judge
prompt. In the motivating case the verified chain was:

```text
one Detector sample hallucinated "larger and displaced toward the right"
        |
        v
ROI union retained the single-sample entry
        |
        v
manager.py copied its hypothesis into the Judge prompt
        |
        v
Judge repeated the claim in the preservation result
```

The auxiliary visualizations for this case were manually verified and did not
contain the claimed geometric displacement.

### Coordinate-space audit correction

The independent audit correctly observed that the YuNet/CV face boxes in
`tool_results.rois` are pixel coordinates and normalize to almost identical
positions. That is useful counter-evidence to the displacement claim, but it is
not the cause of the hallucination.

Two different ROI collections were conflated:

- top-level `rois` are MLLM Detector output in normalized `[0, 1000]`
  coordinates; these are serialized into the Judge prompt;
- `tool_results.rois` are CV-tool output in per-image pixel coordinates; their
  boxes are not serialized into the Judge prompt.

The Detector also runs before the CV ROI tools and cannot consume their pixel
boxes. The redesign must still define coordinate spaces explicitly as schema
hygiene, but a coordinate-space conversion bug is not the root cause of this
case.

## 2. Target architecture and agreed decisions

```text
instruction + source image
        |
        v
determine atomic checks
        |
        v
instruction + checks + source/target images
        |
        v
ROI Planner: decide where each check must be inspected
        |
        v
one request per physical ROI bundle, all questions for that ROI together
        |
        v
N ROI bundles judged concurrently
        |
        v
merge results by check_id, then aggregate Q/H/E/P
```

### Old architecture versus the redesign

The redesign changes the ownership of each decision; it is not a small change
to the existing Detector prompt.

| Concern | Current live path | Redesign |
|---|---|---|
| Check definition | Phase 0 generates checks from the instruction and source, but broad preservation checks can combine unrelated regions. | Phase 0 remains source-aware and produces independently locatable checks that cover instruction-relevant subjects, parts, and context. |
| ROI generation | Phase A runs the MLLM Detector, may sample and union many ROIs, and emits `bbox`, `dp_category`, and conclusion-bearing `hypothesis` text. | A single Planner receives the complete checks plus source and target and emits a validated final bundle plan containing neutral regions, subject IDs, and check assignments. |
| ROI semantics | Phase B classifies each whole ROI as M/K/F, even though one physical ROI can contain checks with different requirement modes. | Requirement mode belongs to each atomic check; there is no ROI-level M/K/F decision. |
| Refinement and auxiliary processing | Phase C runs alignment/CV/refinement work; the current refinement expects fields the Detector does not provide, and its output is not consumed by the Judge. | Existing auxiliary views remain evidence. Pairwise refinement is removed from the new live path until a consumer contract exists. |
| Judge requests | Phase D makes one batch Judge request for all checks and Detector ROIs, and can pass `hypothesis` and unrelated ROI data into the prompt. | Each final bundle gets one logical Judge request containing only its assigned checks and evidence. Bundles may run concurrently; this is parallelism, not repeated sampling. |
| Evidence | The batch request mixes full images, Detector ROIs, hypotheses, and legacy tool-result contracts. | Each bundle uses complete source/target images with only its active ROI outlined, normalized coordinates, and relevant auxiliary views; v1 sends no crops. |
| Result assembly | Positional result handling and legacy ROI lookup can lose the relationship between a check and its evidence. | Results are keyed and validated by `check_id`; incomplete, duplicate, or unknown coverage is an error, and only complete valid results reach Q/H/E/P aggregation. |
| Failure meaning | Infrastructure or malformed-response paths can be confused with a quality score of `0`. | A valid Judge score of `0` is a real quality failure; an unsuccessful evaluation is externally `error` with `score: null`, logs carrying the detailed cause, and fail-fast case handling. |

The old path is retained only as context for migration and regression testing. New
runtime code must follow the redesign contracts below rather than preserve the
old Detector/Phase-B/Phase-C/Phase-D data flow for compatibility.

### Verified migration baseline

The repository's current live flow is still the old flow:

```text
Phase 0:
  instruction + source image
  -> determine_atomic_checks()

Phase A:
  source + target
  -> MLLM Detector emits multiple ROIs, hypotheses, and dp_categories
  -> multiple samples are unioned

Phase B:
  ROI-level M/K/F classification
  -> results are not passed to the Judge and are unused overhead

Phase C:
  alignment / visualization / signals / CV ROI / refinement

Phase D:
  one Judge request
  -> all atomic checks
  -> all Detector ROIs
  -> hypotheses
  -> all images and auxiliary views

Phase E:
  Q/H/E/P aggregation
```

Phase 0 already passes the source image in the current implementation:

```python
determine_atomic_checks(...):
    image_paths = [str(src_path)]
```

Therefore, the claim that atomic-check generation currently does not receive the
source is not a code fact. The redesign requirement is to make source-aware
generation explicit in the prompt and its validation contract.

The two planning stages have different jobs:

- **Atomic-check generation sees instruction and source, but not target.** It
  answers: *Which requirements should this task check?* The source establishes
  the visible subjects, parts, and scene context; the instruction selects which
  of them are relevant. The generator must create independently locatable
  checks for instruction-targeted attributes and important non-target regions,
  without expanding to every unrelated source detail. It must not inspect target
  defects and invent checks around them, because that leaks target errors into
  the evaluation contract.
- **The ROI Planner sees instruction, the complete atomic-check list, source,
  and target.** It answers: *Where should each check be observed?* Target is
  needed for moved, added, removed, or substantially changed content and for
  source/target correspondence. The Planner assigns checks to evidence bundles;
  it does not create new checks or describe suspected changes.

Seeing the source does not by itself guarantee adequate coverage. The check
generation prompt must explicitly require the generator to identify relevant
visible subjects and parts, cover instruction clauses, split independently
inspectable preservation requirements, and avoid combining body, clothing,
accessories, background, and composition into one broad question. Conversely,
it must not create checks for source content unrelated to the instruction.

The governing rule is:

```text
source      -> which visible subjects and candidate checkable regions exist
instruction -> which regions and attributes are relevant
target      -> where Planner and Judge locate and compare the evidence
```

Agreed decisions:

- Generate atomic checks before ROI planning.
- Atomic-check generation sees the instruction and source image only. It must
  define normative requirements without adapting them to defects visible in the
  target.
- The source image is mandatory evidence for atomic-check generation, not an
  optional hint. The check author must inspect the visible subjects, parts, and
  scene context before instantiating independently locatable checks. It need
  not emit a separate scene inventory; the resulting check questions are the
  contract passed to the Planner.
- The ROI Planner sees the instruction, complete check list, source image, and
  target image. It decides only where evidence should be inspected.
- Plan a small set of final physical regions directly. Do not generate a large
  `dp_category` ROI union and merge it afterward.
- A physical ROI may carry multiple atomic questions. Judge all questions for
  one ROI in one MLLM request.
- Judge independent ROI bundles concurrently with a bounded worker pool.
- Use one Planner sample, strict deterministic validation, and at most one
  repair call. Never union ROIs from multiple samples.
- Use a dedicated full-frame bundle for checks that require global context.
- Do not pass Detector/Planner hypotheses, suspected changes, or verdicts to a
  Judge.
- Keep ROI labels open-ended and grounded in the actual image. Keep them for
  planning, annotation, logs, and reports; do not put free-form Planner labels
  in the Judge prompt.
- Do not crop source or target images in v1. Each Judge receives the complete
  images with the active ROI outlined, the normalized coordinates, and only the
  relevant auxiliary views.
- Do not use a hard pixel threshold such as 160 px to decide whether an ROI may
  be split. Granularity follows the semantic questions, shared evidence needs,
  and whether the detail is actually inspectable.
- Keep the existing auxiliary tools unchanged for this redesign. Their output
  remains evidence, and was not the source of the motivating false judgment.
- Remove the ROI-level M/K/F classifier and pairwise ROI refinement from the new
  live path. Their current outputs do not affect the Judge; details are in
  Section 9.

## 3. Minimal ROI representation

### Subject identity without an entity graph

V1 does not need a separate entity table or a parent/child entity graph. No
runtime consumer needs that hierarchy. Each bundle instead carries stable,
opaque `subject_ids` for disambiguation:

```json
{
  "coordinate_space": {
    "units": "normalized_1000",
    "relative_to": "image"
  },
  "roi_bundles": [
    {
      "roi_id": "roi_face_1",
      "label": "man's face",
      "subject_ids": ["person_1"],
      "bbox": [410, 110, 625, 355],
      "check_ids": [
        "ac_appreciative_smile",
        "ac_eye_corner_crinkle",
        "ac_mouth_corner_lift",
        "ac_facial_texture_color_preserve",
        "ac_edit_blending_quality"
      ]
    }
  ]
}
```

`subject_ids` distinguish repeated entities and may contain more than one ID for
a relationship region such as hand-object contact. They are Planner metadata,
not a programmatically trusted ontology and not Judge input. Add a structured
entity graph only when a concrete runtime consumer requires one.

`label` remains natural and image-specific. It may describe regions such as
`left hand and cup contact area`, `reflection in the mirror`, or `text printed
on the shirt`. It is useful to people and to the Planner, but must not become a
conclusion-bearing hint to the Judge.

### Coordinate contract

Every box field must declare or inherit one coordinate space. V1 uses integer
coordinates normalized independently against the corresponding image width and
height into `[0, 1000]`. Pixel-coordinate outputs from CV tools must remain in a
separate typed structure or explicitly declare their pixel dimensions.

One schema decision remains open: whether a bundle has one common normalized
`bbox` or optional `src_bbox` and `tgt_bbox` fields. The choice must be evaluated
against these cases before implementation:

- ordinary local attribute edits;
- moved content;
- added content with no source box;
- removed content with no target box;
- large shape changes;
- relationship regions requiring more than one box;
- global/full-frame checks.

Do not choose source-only boxes solely because template matching exists. It may
not reliably resolve additions, removals, large movements, or large shape
changes. Also do not revive the current refinement implementation merely to
match its existing `src_bbox`/`tgt_bbox` interface; the consumer contract comes
first.

## 4. How to use `taxonomy.py`

Reference:

`src/dataset_collection/C_image_processing/06_match_src_image_instruction/src/taxonomy.py`

Useful ideas to reuse:

- Its category/subcategory vocabulary stabilizes common portrait-edit concepts:
  facial features, micro-expression, skin tone, skin texture, head pose, hair,
  body parts, gesture, global pose, and body proportions.
- Its `input_requirements` encode the useful visibility principle: inspect the
  actual target part's size and clarity, rather than relying on a coarse shot
  label.
- Its comments document why unrestricted terminology is unstable across model
  calls. Canonical semantic hints can reduce synonyms without constraining the
  final ROI label.

What must not be copied as the ROI schema:

- The taxonomy classifies edit operations, not scene entities.
- It deliberately excludes clothing, accessories, objects, backgrounds,
  composition, lighting, and many global edits that the verifier must inspect.
- A taxonomy subcategory such as `micro_expression` describes a question
  dimension. It does not determine whether the best evidence window is the
  whole face, the eyes, or the mouth.

Proposed use:

1. Add an optional canonical `check_domain` or `taxonomy_refs` field to atomic
   checks.
2. Give the Planner a compact mapping from those semantic hints to typical
   evidence targets, for example:

   ```text
   micro_expression -> face by default; split eyes/mouth only when useful
   facial_features  -> named feature or face
   skin_texture     -> representative visible skin region
   gesture          -> hand plus any interacting entity
   global_pose      -> whole person
   height_proportion -> whole person with surrounding frame context
   ```

3. Let the image and the concrete checks decide the final label and granularity.
4. Version a small Planner-specific hint table inside `rubric_learning_v9`.
   Avoid a runtime dependency on the dataset-collection pipeline.

## 5. Planner algorithm

### Inputs

- instruction;
- source and target images;
- the complete atomic-check list;
- optional canonical semantic hints derived from the taxonomy;
- image dimensions.

### Planning objective

Find the smallest practical set of physical observation regions such that every
atomic check has enough visual evidence and is assigned exactly once.

This is a coverage problem with an inspectability constraint, not a change-
detection problem. The Planner must not describe what it believes changed.

### Steps

1. **Identify referenced subjects and parts.** Assign stable opaque IDs where
   repeated entities need disambiguation.
2. **Infer the minimum evidence region for each check.** Examples include face,
   eyes, mouth, full person, background, a relationship area, or full frame.
3. **Group checks by shared evidence.** Put multiple questions in one bundle
   when the same physical region and display context can answer all of them.
4. **Choose adaptive granularity.** Keep a small face as one face ROI when
   separate eye and mouth regions would not make the questions more reliably
   inspectable. Split a large close-up when different checks need materially
   different regions.
5. **Create relationship regions when needed.** Contact, occlusion, or spatial
   relationship checks may carry multiple `subject_ids` and use an enclosing or
   multi-box representation selected by the final bbox contract.
6. **Assign global checks.** Composition, whole-scene scope, and global style go
   to a full-frame bundle.
7. **Return neutral output.** Output IDs, labels, boxes, and `check_ids`; never
   output a suspected change, comparison, score, or verdict.

There is no fixed `face -> eyes/mouth/skin` decomposition and no hard pixel
threshold. Source pixel size, visual clarity, occlusion, and irrelevant context
are qualitative planning evidence. They do not authorize the Planner to judge
whether the edit succeeded.

There is deliberately no mechanical rule that requires child regions to be
contained in a parent region, forbids overlap between bundles, or limits bundle
count by check count. The design has no spatial parent/child relationship, and
overlap is often valid: a face window may overlap an eye-detail window, and a
hand-object relationship may overlap both subject windows. These are Planner
quality questions, not coordinate-format questions.

### Granularity examples

Small face:

```text
man's face
  - appreciative smile
  - eye-corner crinkle
  - mouth-corner lift
  - facial texture/color preservation
  - local blending
```

Large face close-up:

```text
eyes and outer eye corners
  - eye-corner crinkle

mouth and cheeks
  - appreciative smile
  - mouth-corner lift
  - local blending

representative facial skin
  - facial texture/color preservation
```

## 6. Deterministic validation and repair

Validate the complete plan before any ROI Judge call:

- every input `check_id` appears exactly once;
- every ROI has at least one `check_id`;
- every `check_id` exists in the input list;
- every bbox is valid in its declared coordinate space;
- ROI IDs are unique;
- subject IDs are syntactically valid and stable within the plan;
- global checks use a full-frame or explicitly allowed global region;
- no field contains an observed-change hypothesis, comparison, score, or
  verdict;
- the plan stays within the configured ROI and request-image budgets.

The validator intentionally does not decide whether a box is semantically too
large, whether two valid evidence windows overlap, or whether a split was worth
the extra bundle. It must not silently turn those judgments into geometric
rules. The Planner prompt supplies qualitative guidance about shared evidence,
inspectability, and adaptive granularity; P6 evaluates the resulting plans
against annotated examples and measured ROI count/coverage rather than using a
hard pixel or overlap threshold.

Use one Planner call. If deterministic validation fails, send the validation
errors back for at most one repair call and validate the complete repaired plan.
If repair fails, fail the Planner stage explicitly. Do not silently invent a
plan, union partial plans, or continue with unvalidated regions.

## 7. Per-ROI Judge contract

Each ROI request receives:

- instruction;
- the atomic-check questions assigned to that ROI, including each check's
  `requirement_mode`;
- normalized ROI coordinate metadata;
- complete source and target images with only the active ROI clearly outlined;
- only the auxiliary views relevant to those questions, with the active ROI
  identifiable where practical;
- an ordered image manifest.

V1 does not generate or send source/target ROI crops. The outlined full images
provide global context and make the numeric coordinates visually unambiguous.
This also avoids duplicate crop generation, crop padding rules, and another
source/target correspondence contract.

The Judge must not receive:

- `hypothesis`, `_alt_hypotheses`, or `_build_hypothesis()` output;
- the Planner's free-form ROI label;
- a Planner statement that something changed;
- questions assigned to unrelated ROIs;
- another ROI's observations or verdicts;
- unused tool-result blobs or raw CV pixel-coordinate boxes.

The Judge returns exactly one result per assigned `check_id`. Independent ROI
requests run concurrently. The collector validates exact coverage, rejects
duplicates and unknown IDs, and restores the original atomic-check order before
Q/H/E/P aggregation.

Failure of one ROI request must be explicit and local to its assigned checks. A
retry must resend only that bundle, not every successful bundle.

Each `check_id` belongs to exactly one bundle. If a check needs more than one
observation area (for example, a hand-object relationship), those areas are
represented inside that one bundle by the chosen single-box or multi-box schema;
the check is not copied into multiple bundles.

### Result status and score semantics

The result of a successful visual judgment and the health of the evaluation
request are different facts:

```text
successful Judge judgment + score 0  -> valid image-quality failure
request/transport/parse failure     -> error, score null
```

For every check result, use one externally visible failure status with this
invariant:

- `pass` or `fail` means the Judge returned a valid judgment and `score` is a
  numeric value in the configured range, including `0`;
- `error` means no valid judgment was obtained after the configured client
  retries and `score` is `null`;
- never use `0` as a fallback for a missing, malformed, timed-out, or failed
  request.

The case-level result must use the same externally visible `error` state for a
failed evaluation process. If every assigned check has a valid score, aggregate
Q/H/E/P and derive the normal image verdict. If any bundle remains failed after
the client retries, short-circuit the case with `status: error`, keep all failed
check scores null, and do not run image-quality aggregation. A valid Judge score
of `0` remains part of normal aggregation and may make Q/H fail. The detailed
cause (timeout, transport error, parse/validation failure, incomplete check
coverage, cancellation, and so on) belongs in logs and an internal diagnostic
field such as `error_code`, not in a separate public case status.

The collector must reject a result list whose check coverage is incomplete or
duplicated. It may retry the failed bundle through the configured client. When
those retries are exhausted, it must fail fast rather than continue to later
stages or aggregate partial results. It must not use a positional `zip` that
silently drops checks.

### Request count and concurrency semantics

The new architecture does not run the same case through three independent
Judges. Its logical request count is:

```text
one Planner sample
+ one logical Judge request per final ROI bundle
+ client-internal retries for a failed request or invalid response
```

Planner schema repair, if retained, is a repair of the single plan rather than a
second candidate sample. Parallelism is only a scheduler mechanism for distinct
bundle requests. It is not an additional sampling dimension and must not be
named or configured as a case-level repeat count. Keep these concepts separate:

- one Planner sample (and at most its validation repair);
- one logical Judge request per bundle;
- transport/parse retries using the `llm_client` defaults;
- bundle concurrency within a case;
- any outer process-level case concurrency.

For a plan with `N` final bundles, `N` is the number of logical Judge requests,
not a required worker count. Each worker handles one bundle, with all questions
assigned to that bundle answered in that one request; a worker is not created
per check. The scheduler should use an externally configurable bundle
concurrency limit, with active workers equal to `min(N, limit)`. The limit must
not be interpreted as repeated Judge samples. The old `JUDGE_WORKERS=3` value
must not be reused as either a hidden three-way repetition count or an assumed
new default; in the live path the old Phase D is one batch call, and that
constant is associated with older/deprecated orchestration. Any outer case
concurrency remains the default of the caller or deployment and is not
redefined here.

## 8. Annotation, visualization, and cost

Produce one reusable artifact set per ROI bundle:

- annotated full-frame source and target showing the active ROI;
- relevant existing auxiliary views;
- normalized ROI metadata and the complete assigned question list;
- returned result beside each `check_id`.

The same annotated images serve both Judge input and the human-readable report.
Reports should expose the mapping directly:

```text
ROI -> input images -> assigned questions -> answers
```

Do not resend all seven auxiliary views to every ROI by default. Select views by
the assigned questions, and record the selection in the image manifest.

The initial implementation uses the request semantics in Section 7 and the
`llm_client` retry defaults rather than per-call overrides. It does not
invent a fixed ROI cap,
worker count, image count, or retry count before the Planner has produced real
case distributions. Measure bundle counts, endpoint load, latency, and visual
token cost first; add deployment-level limits only when those measurements
justify them.

## 9. Existing stages removed from the new live path

### Pairwise ROI refinement

The live Detector emits `bbox`, while `refine_roi_pairwise()` requires
`src_bbox` and `tgt_bbox`. In the motivating result all 20 entries therefore
returned `status: error` with reason `'src_bbox'`.

Its result is also not consumed by the live atomic-check Judge. The result is
stored under `tool_results.roi_refined`, but the Judge receives the original
Detector `rois`; only the tool-result key name reaches the prompt.

V1 does not crop, so this refinement stage has no remaining runtime role.
Remove its invocation from the new orchestration path. Keep the algorithm file
temporarily until external callers are checked. If target-region correspondence
is later required, define the bbox schema, consumer, confidence semantics, and
failure behavior first, then adapt or replace the implementation.

### ROI-level M/K/F classifier

The current M/K/F classifier labels a whole ROI as must-change, must-keep, or
free. `classify_results` is calculated and saved in the result JSON, but is not
passed to `judge_atomic_checks_batch()` and does not affect scoring.

It is also the wrong semantic level for the redesign. One face ROI may contain
must-change checks for a smile and eye crinkle alongside must-keep checks for
identity, skin, and head pose. Authorization belongs to each atomic check's
`requirement_mode`, not to the physical ROI.

Remove Phase B from the new live path. This also removes one MLLM call per case.
The existing fallback has a separate missing-import bug (`classify_roi` is
called but not imported), but fixing it would not give the output a consumer.

## 10. Other verified integration defects

These defects are not the cause of the motivating hallucination, but the
redesign must not preserve them:

- `ac_non_target_preservation` combines pose, body, clothing, accessories,
  landscape, and composition in one question. Split broad checks into
  independently locatable checks before planning.
- `_find_relevant_rois()` uses a keyword predicate whose description branch is
  effectively true for extracted keywords. Replace it with the Planner's
  explicit `roi_id -> check_ids` mapping.
- `generate_annotation_report.py` expects
  `tool_results['roi_detection']['src_rois']`, while the live result writes a
  different shape. It also compares ROI IDs against dictionaries without
  `roi_id`. Replace both contracts with bundle-level report data.
- `src/orchestrator/roi_judge_worker.py` cannot currently import its
  `src.tools.judge_crop` dependency, and `src/orchestrator/phases/*` is not the
  live path. Do not base the implementation on these modules without first
  making the chosen path executable and covered.
- `_build_hypothesis()` is unused by the live atomic Judge and contains explicit
  conclusion bias. Do not reuse it.
- Existing atomic-check SOP markdown files are not loaded by the live manager.
  A new `roi_planner.md` must be explicitly loaded and covered by a test; merely
  creating the file is insufficient.

## 11. Implementation TODO

### P0: finalize the remaining contracts

- [ ] Decide common `bbox` versus optional `src_bbox`/`tgt_bbox`, using all
      movement/addition/removal/relationship scenarios in Section 3.
- [ ] Implement the fixed request semantics: one Planner sample, one logical
      Judge request per bundle, the `llm_client` default retry policy, and configurable
      bundle concurrency `min(N, limit)`.
- [ ] Implement the case-level `error` result schema and diagnostic logging;
      infrastructure failure must never become score `0` or image verdict
      `fail`.
- [ ] Implement fail-fast behavior after a bundle's client retries are
      exhausted: cancel pending work, discard partial results, and skip
      aggregation.
- [ ] Define which auxiliary-view types are relevant to each check domain.
- [ ] Wire the Section 7 per-bundle and Planner `error` schemas into runtime
      results and diagnostic logs; do not create a second public failure-status
      vocabulary.

### P1: make atomic checks plannable

- [ ] Update `src/atomic_checks/manager.py` so broad checks such as combined
      body/clothing/background/composition preservation are decomposed into
      independently locatable checks.
- [ ] Keep atomic-check generation source-only.
- [ ] Update the check-generation prompt to explicitly inspect the source
      before writing checks: identify which visible subjects/parts are relevant,
      cover the instruction clauses, and split preservation requirements by
      independently inspectable region. Do not use target defects to invent
      checks.
- [ ] Add optional semantic hints (`check_domain` or `taxonomy_refs`) without
      turning them into ROI type constraints.
- [ ] Extend atomic-check validation for the new fields and exact unique IDs.

### P2: implement ROI Planner

- [ ] Add `src/sop/roi_planner.md` with the neutral planning contract and load it
      from the live Planner implementation.
- [ ] Add a Planner module under `src/tools/`.
- [ ] Implement the minimal `subject_ids` bundle schema and explicit coordinate
      contract.
- [ ] Add a strict complete-plan validator and at most one repair call.
- [ ] Add the local Planner hint table derived from `taxonomy.py`.
- [ ] Remove multi-sample ROI union from the final-plan path.

### P3: implement per-ROI evidence without crops

- [ ] Generate source/target full-frame images with only the active ROI outlined.
- [ ] Associate only relevant existing auxiliary views with each bundle.
- [ ] Generate an ordered image manifest for every request.
- [ ] Reuse the same bundle artifact set for all questions in that bundle and in
      the report.
- [ ] Handle global/full-frame bundles explicitly.

### P4: implement concurrent ROI judging

- [ ] Replace `judge_atomic_checks_batch()` with a per-bundle worker and a result
      collector on the live path.
- [ ] Remove `hypothesis`, `_alt_hypotheses`, free-form Planner labels, and
      `_build_hypothesis()` output from all Judge inputs.
- [ ] Run ROI bundle workers with a bounded `ThreadPoolExecutor`.
- [ ] Validate exact result coverage and restore atomic-check order.
- [ ] Retry only a failed bundle and expose a final failure for its assigned
      checks.

### P5: simplify orchestration and repair reporting

- [ ] Reorder `src/orchestrator/judge_one.py` to determine checks before planning.
- [ ] Remove the ROI-level M/K/F Phase B invocation from the new path.
- [ ] Remove the pairwise-refinement invocation from the new path.
- [ ] Replace current Detector output in runtime results with the validated final
      plan.
- [ ] Replace keyword-based relevant-ROI lookup with explicit `check_ids`.
- [ ] Update annotation/report generation to consume bundle-level evidence and
      render question/result mappings.
- [ ] Keep legacy result fields temporarily only where a verified consumer
      requires them; mark them deprecated.

### P6: regression and design validation

- [ ] Add the motivating regression case where one Detector sample hallucinated
      subject enlargement/rightward displacement.
- [ ] Assert that no conclusion-bearing Planner text or free-form label reaches
      the Judge prompt.
- [ ] Test a small-face case that should use one face bundle.
- [ ] Test a large-face close-up that should split detail bundles.
- [ ] Test source-aware coverage cases with multiple people, visible clothing or
      accessories, and background/relationship context; verify that the checks
      mention the relevant requirements without becoming one broad global
      question.
- [ ] Test multiple similar entities and stable subject IDs.
- [ ] Test a relational ROI such as hand-object contact.
- [ ] Test moved, added, and removed content against the chosen bbox contract.
- [ ] Test global composition/background checks.
- [ ] Compare planned bundle boundaries, overlap, and granularity against a
      small human-reviewed reference set; treat this as an evaluation metric,
      not a hard validator rule.
- [ ] Run an A/B evaluation of `full images + active ROI outline` versus the same
      evidence plus ROI crops. Keep crops out of v1 unless measured accuracy
      justifies their token and implementation cost.
- [ ] Test that a valid Judge score of `0` is aggregated as a real quality
      failure, while a timeout/malformed/incomplete response produces one
      externally visible `error` status with `score: null`, fail-fast behavior,
      and no quality aggregation.
- [ ] Compare accuracy, token cost, latency, ROI count, and cross-run stability
      against the current batch Judge.

## 12. Current non-goals

- Redesigning or correcting the existing auxiliary visualization tools.
- Sending low-level alignment measurements to the visual Judge.
- Generating or sending ROI crops in v1.
- Using an unvalidated hard pixel threshold to drive ROI splitting.
- Defining a universal closed taxonomy or a full entity graph.
- Allowing the Planner to decide pass/fail or describe suspected changes.
