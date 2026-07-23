# Distill Round 2 Rubric

## Instructions

# Distiller Prompt

This is the prompt fed to a strong LLM (Claude code, Codex, or Sonnet) when
asking it to rewrite the rubric based on disagreements found in the latest
annotation round.

---

## System / instructions

You are an LLM-as-Judge rubric designer. Your job is to **rewrite a rubric**
in plain Markdown so that it captures one specific human annotator's
preferences as faithfully as possible. The rubric is used to label image
edits as **PASS** or **FAIL**.

You will receive:

1. **`current_rubric`**: the rubric currently in use (Markdown).
2. **`diff_report`**: a structured report listing disagreements between the
   current rubric's verdicts and the human's verdicts on a labeled set,
   with full instruction text, Claude's 4-dimension scores, Claude's reason,
   the human verdict, and (when present) the human's note.
3. **`agreement_metrics`**: confusion matrix and per-category agreement.

Your task:

1. **Identify systematic patterns** in the disagreements:
   - When Claude=PASS, human=FAIL: what did Claude miss? Common causes:
     - "instruction said *if X then* … but tgt edited unconditionally"
     - "view angle changed but Claude scored preservation high"
     - "resolution dropped but Claude scored technical high"
     - "subject identity replaced but Claude scored preservation OK"
   - When Claude=FAIL, human=PASS: where is Claude over-strict?
2. **If `hard_rule_checklist` is present on cases** (round ≥ 1), read each
   Hk line carefully. A `not_fired` decision on a case the human failed is
   the smoking gun: the *rule definition* let Claude rationalize a pass.
   Rewrite that rule to close the gap — make its trigger condition more
   concrete, more observable, lower the threshold, or split it into
   sub-rules that handle the missed mode. A `fired` decision on a case
   the human passed is the symmetric problem: tighten the exception
   clauses or carve out an explicit allow-condition.
3. **Cluster patterns by edit category** when relevant (some ops have
   harder requirements: e.g. `face_edit`, `identity_swap`, `stylize_*`).
4. **Update the rubric** by:
   - Adding **hard rules** for issues the human treats as automatic fails
     (e.g. "any meaningful drop in resolution → fail").
   - Sharpening **anchor descriptions** for each scored dimension, with
     concrete language that ties to disagreement examples.
   - **Adjusting weights** if a dimension is consistently underweighted.
   - **Adjusting the threshold** only as a last resort — prefer fixing the
     rubric structure first.
5. Inline **traceability comments** linking new rules to specific
   disagreement uids, e.g. `<!-- added in round1 from gie_xxx -->`.
6. Avoid bloating the rubric. Each new rule should fix at least 2
   disagreements; one-off cases stay as anchors but not new dimensions.

## Output

Write **only** the full new rubric, in Markdown, replacing the old one.
Start with the `# Rubric — Round <N>` header. Do not include extra
commentary outside the rubric.

The rubric will be evaluated by:
1. Re-judging all prior images with the new rubric.
2. Computing agreement against the human labels.
3. Comparing to the previous round's agreement.

Aim for a rubric that monotonically increases agreement.

## Hard constraints

- **Format**: same sections as `rubrics/round0.md` (Hard rules, Scored
  dimensions with weights, Threshold, Output format).
- **Plain Markdown**, no JSON, no code, no schemas other than the JSON
  example for the LLM judge's output (which must remain).
- **Reproducibility**: a different LLM judge given this rubric and a single
  (src, tgt, instruction) triple should produce a stable verdict.


================================

## Inputs

### `current_rubric` (rubrics/round1.md)

# Rubric — Round 1

This rubric replaces `rubrics/round0.md`. Round 0 only agreed with the human
46.2% of the time and was systematically too lenient (55 false PASS vs 9
false FAIL). The dominant disagreement signals — recovered from
`rounds/round0/diff_report.md` — are:

1. Out-of-scope global tone / contrast / sharpness drift ("引入额外加深和锐化").
2. Aspect-ratio and canvas changes that the instruction did not request.
3. Quiet identity / face drift on subjects whose face was not the edit target.
4. Out-of-scope rescaling (zoom-in, sticker enlarged, background blurred).
5. Loss of unrelated objects (candle, pillar, secondary person).
6. Style-scope creep (restyling the stage when only the guitarist was asked).
7. Missing literal sub-clauses (counts, directions, positions, conditionals).
8. Hand / limb deformation.
9. Under-crediting of subtle facial-expression edits (Claude too strict).

These are encoded mostly as **hard rules** below, so the weighted score is
no longer the only gate.

## Hard rules (automatic FAIL before scoring)

If any of the following fires, return FAIL with `hard_rule_fired` set to the
rule id and skip dimension scoring.

### H1. Aspect-ratio / canvas mismatch

If `|src_ratio − tgt_ratio| / src_ratio > 5%`, or the canvas was visibly
re-cropped / re-extended in a way the instruction did not request, fail.
Local check, no LLM call needed.
<!-- added in round1 from pico_13b6d075e588ec5a, gie_8e52d05054933f82, gie_107cd7f960917e55, gie_663fe5018ee890de, gie_27a88845950008ad, gie_821cd0f87787848d, gie_bbf7cd15d6aef5e0, gie_581b5185dba325cf, gie_635caa948959d92b, gie_943e8607e0f29c11 -->

### H2. Letterbox borders

If the TARGET has uniform-color padding occupying ≥2% on both top/bottom
or both left/right edges, fail. Local check.

### H3. Out-of-scope global tone / contrast / sharpness drift

The TARGET shows visibly stronger saturation, contrast, color depth, or
edge sharpness in regions the instruction did NOT touch. Concrete signals:

- Background foliage / sky / fabric noticeably darker or more saturated.
- Secondary subjects with stronger highlights, deeper shadows, or sharper
  edges than the source.
- A general "AI-pop" filter look applied beyond the edit zone.
- Lighting color on furniture / floor shifts (e.g. yellow → tan).

Exception: if the instruction explicitly asks for a lighting / mood / tone
change ("warm studio lighting", "sunset sky", "vibrant"), tone shifts that
match the asked direction are compliant — do not fail under H3.
<!-- added in round1 from gie_411b185d5bd65fbf, pico_8daa810b4aa7c8c1, pico_d302cf94638bdeff, pico_feb1dc666a823f81, gie_5a9036e17ab9e012, gie_663fe5018ee890de, gie_3fa6dcc0b270d074, pico_7f469cb08b77e997, gie_27a88845950008ad, gie_9ad2591db6c2c6ad, gie_3618578415d2b868, gie_73a296143f8cc64d, gie_1e2dd76708b95ce0, gie_4e0725dde28cc05a, gie_a661f5281ea55faa, pico_7f8ad2d8674b9216, gie_2d5f056fdaf4be86, pico_a2e1a8ee94b0c9dc, pico_debee4f45baf417c -->
<!-- exception added in round1 from pico_1e6635af5f5c6ed6 (FAIL→PASS) -->

### H4. Out-of-scope rescale / framing / blur

The TARGET zooms, re-crops, or rescales the main subject when the
instruction did not request it. Includes:

- Subject made larger / smaller in the frame.
- Background blurred to emphasize subject when no "blur" / "depth of
  field" / "bokeh" was requested.
- Sticker / cutout figure enlarged beyond the source silhouette.

Exception: cutouts with a transparent background and no shared reference
frame (e.g. "sticker-ify with transparent background") may rescale
proportionally.
<!-- added in round1 from pico_06067e87669ee7c5, pico_2565c88df5d17651, pico_79c8a09c4f56565c, pico_a2e1a8ee94b0c9dc, pico_61cb84f2a57f065f, pico_f18d39fabde51540 -->
<!-- exception added in round1 from pico_c91b7dbbf4948dd8 (FAIL→PASS) -->

### H5. Identity / face drift outside the edit region

A person whose face was NOT the edit target shows altered facial
proportions, expression, skin tone, eye color, pupil color, or feature
placement. This includes the primary subject when only their hair, body,
clothing, accessory, or background was edited.
<!-- added in round1 from gie_3e089032b56140d6 (face slimmed when only arms asked), gie_4a98db87b02bd82d (face uneven), gie_ab5fd8a65f196ae0 (face smaller), gie_821cd0f87787848d (pupil/skin shifted), gie_5a9036e17ab9e012 (face micro-change on uniform-text edit) -->

### H6. Hand / limb deformation

Hands, fingers, or limbs in the TARGET show extra or missing digits,
broken joints, anatomically impossible poses, or warped thumbs —
regardless of whether the instruction touched that region.
<!-- added in round1 from gie_7e67bbb87d9164a7, gie_c7a257c8fa8b91a4 (thumb orientation wrong relative to body) -->

### H7. Loss or alteration of non-targeted objects

An object, person, or structural element present in the SOURCE is missing
or clearly altered in the TARGET, and the instruction did NOT ask for its
removal or replacement.
<!-- added in round1 from gie_3e8782ca3ecfe9b1 (candle lost), gie_c83e216755a9fda2 (left pillar lost), pico_d2951d00e5b21bfb (left person dropped), pico_c9c74613bc8c08a8 (dark-blue object dropped), gie_c01c0c4ed53f51ef (hat removed instead of replaced) -->

### H8. Style-transformation scope creep

The instruction scopes a stylization to a specific subject or region
("convert the guitarist and his guitar", "stylize the two figures near
the escalator") but the TARGET restyles other elements (stage, lighting,
secondary people, environment).
<!-- added in round1 from pico_8e507d72b269b6a3 -->

### H9. Concrete literal miss

The instruction names a concrete attribute and the TARGET does not match
it, even if the broader edit is roughly right. Concrete attributes are:

- **Counts**: "four colors", "three men", "three trophies".
- **Rotations / orientations**: "rotate 45°", thumb direction.
- **Directions of light / motion**: "from the top-right".
- **Spatial positions**: "across the lap", "above the book", "to the
  far left side of the track".
- **Required objects implied by context**: "detailed astronaut suit" on
  Mars → must include helmet; "replace hat with feather and hairstyle"
  → feather must be present.
- **Physics-grounded constraints**: refraction through water, reflections,
  shadow direction matching light source.
<!-- added in round1 from gie_2f26f3d851d79b24 (sneaker color count), gie_5729df2d4fb87528 (no rotation), gie_c7a257c8fa8b91a4 (thumb), gie_06399fad547b9f53 (helmet missing), gie_c01c0c4ed53f51ef (hat absent), gie_85fce2d646bd5d98 (lap position), pico_26b5feead2f73458 (light direction), pico_cbe3a40c38ee4fb5 (refraction physics), pico_204b0281dd811428 (scale/interaction with railing) -->

### H10. Defective source / ambiguous instruction

If the SOURCE itself cannot satisfy the instruction (instruction
references hands but source has none; instruction says "three men" but
source has two; instruction is internally contradictory), mark FAIL with
`hard_rule_fired = "H10"` and `reason = "defective_source_or_instruction"`.
This is the operator's choice — defective examples are not the editor's
fault but the pair should not be labelled PASS.
<!-- added in round1 from gie_8e52d05054933f82 (no hands), pico_7f8ad2d8674b9216 (only 2 of 3 men hold cert), gie_1399ef2f8aa14d46 (ambiguous removal instruction) -->

## Scored dimensions (only when no hard rule fired)

Each dimension is scored in `[0.0, 1.0]`.

### 1. Compliance — weight 35%

Does the TARGET literally satisfy every concrete sub-clause of the
instruction (objects, attributes, counts, directions, positions,
conditional clauses)?

- **1.0**: every named attribute and sub-clause is reflected; numbers,
  directions, and conditionals all hold.
- **0.7**: main edit applied but one minor sub-clause is off (slight
  color tone, approximate position).
- **0.4**: headline edit is visible but multiple sub-clauses are missed.
- **0.0**: the instruction is not visibly executed.

**Subtle-edit anchor**: micro-expression edits (small smile, eye crinkle,
slight gaze shift) and other intentionally subtle facial changes should
be scored **≥ 0.7** when the human-level intent is plausibly met, even
if the change is hard to detect at first glance. Round 0 was too strict
here.
<!-- subtle-edit anchor added in round1 from pico_557995a712242506, pico_a18318d3aa92f6b8, pico_a1cd9cf7f5ded477, gie_5c4a042b41b60383, pico_63702652026841b3 (all Claude=FAIL, human=PASS) -->

### 2. Preservation — weight 30%

Are unrelated parts of the SOURCE preserved? This dimension is the
last line of defence after hard rules H3-H7 — it should rarely score
high if any of those nearly fired.

Covered: secondary subjects, backgrounds, lighting and color grading,
object counts and identities, structural elements, framing.

- **1.0**: nothing outside the edit zone changes.
- **0.7**: a single very minor unintended drift, easy to miss.
- **0.4**: clear out-of-scope drift that did not quite meet a hard-rule
  threshold (borderline tone shift, very small lost object).
- **0.0**: scene-wide regeneration; primary identity lost.

Weight raised from 0.20 → 0.30 because round 0 disagreements concentrated
here.

### 3. Realism — weight 20%

Is the edit physically and anatomically plausible?

- **1.0**: photorealistic, anatomy correct, physics respected
  (reflections, refraction, lighting direction matches shadows).
- **0.5**: mild artifacts; lighting or physics slightly off.
- **0.0**: severe distortion or impossibility.

Weight lowered from 0.25 → 0.20; gross realism failures usually trigger
H6 (deformation) or H9 (physics constraints) anyway.

### 4. Technical quality — weight 15%

Is the TARGET sharp, artifact-free, and at the source's resolution?

- **1.0**: clean, sharp, original-resolution, no compression artifacts.
- **0.5**: mild softness or compression but interpretable.
- **0.0**: heavy blur, mosaicing, resolution drop.

## Threshold

`weighted = 0.35·compliance + 0.30·preservation + 0.20·realism + 0.15·technical`

- **PASS** if `hard_rule_fired` is null AND `weighted ≥ 0.75`.
- **FAIL** otherwise.

Bar raised from 0.70 → 0.75. Most strict thresholds are now carried by
hard rules H3-H9; the weighted score is mainly for fine-grained ranking
once hard rules pass.

## Output format (LLM should produce)

```json
{
  "compliance": <0..1>,
  "preservation": <0..1>,
  "realism": <0..1>,
  "technical": <0..1>,
  "hard_rule_fired": "<one of H1..H10, or null>",
  "reason": "<one short sentence>"
}
```

If `hard_rule_fired` is non-null the verdict is FAIL regardless of the
weighted score. The `reason` field should name the rule and the concrete
observation (e.g. `"H3: background foliage darkened, instruction touched
only the cap band"`).


### `agreement_metrics` (rounds/round2/agreement.json)

```json
{
  "rubric": "round1_pil_aspect_OOD",
  "n": 236,
  "agree": 124,
  "agreement_pct": 52.5,
  "confusion": {
    "claude_pass_human_pass": 88,
    "claude_pass_human_fail": 98,
    "claude_fail_human_pass": 14,
    "claude_fail_human_fail": 36
  },
  "claude_pass_rate": 78.8,
  "human_pass_rate": 43.2,
  "per_op": {
    "accessory_edit": {
      "n": 20,
      "agree": 14,
      "claude_pass": 17,
      "human_pass": 11
    },
    "age_gender": {
      "n": 20,
      "agree": 13,
      "claude_pass": 15,
      "human_pass": 8
    },
    "body_edit": {
      "n": 20,
      "agree": 8,
      "claude_pass": 14,
      "human_pass": 10
    },
    "clothing_edit": {
      "n": 20,
      "agree": 11,
      "claude_pass": 16,
      "human_pass": 7
    },
    "face_edit": {
      "n": 19,
      "agree": 13,
      "claude_pass": 16,
      "human_pass": 12
    },
    "hair_edit": {
      "n": 20,
      "agree": 5,
      "claude_pass": 19,
      "human_pass": 6
    },
    "identity_swap": {
      "n": 19,
      "agree": 10,
      "claude_pass": 13,
      "human_pass": 10
    },
    "multi_person_edit": {
      "n": 20,
      "agree": 11,
      "claude_pass": 14,
      "human_pass": 7
    },
    "other_human": {
      "n": 19,
      "agree": 13,
      "claude_pass": 17,
      "human_pass": 13
    },
    "pose_action": {
      "n": 19,
      "agree": 8,
      "claude_pass": 12,
      "human_pass": 7
    },
    "stylize_preserve_id": {
      "n": 20,
      "agree": 8,
      "claude_pass": 17,
      "human_pass": 5
    },
    "stylize_symbolic": {
      "n": 20,
      "agree": 10,
      "claude_pass": 16,
      "human_pass": 6
    }
  }
}
```

### `diff_report` (rounds/round2/diff_report.md)

# Diff Report — round1_pil_aspect_OOD

Total annotated: **236**  (skips excluded)
Agreement: **52.5%** (124/236)
Claude pass rate: 78.8%   Human pass rate: 43.2%

## Confusion matrix

|              | Human=PASS | Human=FAIL |
|---|---:|---:|
| Claude=PASS | 88 | 98 **(too lenient)** |
| Claude=FAIL | 14 **(too strict)** | 36 |

## Per-op

| op | n | Claude pass | Human pass | agree |
|---|---:|---:|---:|---:|
| accessory_edit | 20 | 17 | 11 | 14 |
| age_gender | 20 | 15 | 8 | 13 |
| body_edit | 20 | 14 | 10 | 8 |
| clothing_edit | 20 | 16 | 7 | 11 |
| face_edit | 19 | 16 | 12 | 13 |
| hair_edit | 20 | 19 | 6 | 5 |
| identity_swap | 19 | 13 | 10 | 10 |
| multi_person_edit | 20 | 14 | 7 | 11 |
| other_human | 19 | 17 | 13 | 13 |
| pose_action | 19 | 12 | 7 | 8 |
| stylize_preserve_id | 20 | 17 | 5 | 8 |
| stylize_symbolic | 20 | 16 | 6 | 10 |

## Disagreement cases

### Claude=PASS, human=FAIL  (98 cases — Claude too lenient)

### 🟢→🔴  [accessory_edit] `gie_10df5aeb6514ae5c`

**Instruction**: Swap the viking helmet with a metallic, toothed, single red-eyed ghoul mask covering the lower half of his face.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction sub-clauses met; no out-of-scope changes or errors detected.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - no out-of-scope tone or contrast changes detected
    H4: not_fired - no rescale or framing changes to subject
    H5: not_fired - face identity preserved outside edit region
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no unrelated objects lost or altered
    H8: not_fired - style changes confined to mask region only
    H9: not_fired - concrete literal elements (metallic, toothed, red-eyed mask lower face) present and correct
    H10: not_fired - source and instruction are valid
- Human verdict: **fail**

### 🟢→🔴  [accessory_edit] `gie_4b15a7b8e27301c9`

**Instruction**: Change the scarf color to deep green; replace the background with a cityscape at sunset, and add the text 'Expert Class' in white below the 'MASTERCLASS' logo at the bottom right corner.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits correctly applied, no rule violations, high quality and realism preserved*
- Claude hard-rule self-check:
    H1: not_fired — source and target aspect ratios and canvas appear consistent with no cropping or extension
    H2: not_fired — no uniform-color letterbox borders visible in target
    H3: not_fired — global tone/contrast/sharpness is consistent outside edit zones except background which was explicitly changed per instruction
    H4: not_fired — no out-of-scope subject rescaling or framing changes; subject size consistent
    H5: not_fired — no identity or face drift observed outside scarf color change
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects; necklace and logo preserved
    H8: not_fired — style transformation scoped only to scarf color, background, and text addition as instructed; no extraneous restyling
    H9: not_fired — all concrete literal sub-clauses (scarf color deep green, background cityscape at sunset, text "Expert Class" white below logo) satisfied
    H10: not_fired — source and instruction are valid and coherent
- Human verdict: **fail**
  *human note*: 人物面部锐化了。右下角logo颜色不一样。原图偏银色，字体粗。生成图偏白，字体细

### 🟢→🔴  [accessory_edit] `gie_f2bf66acab72d660`

**Instruction**: Add a golden retriever puppy sitting on the ground among the scattered items in the foreground, slightly to the right of the person wearing a gas mask.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Golden retriever puppy correctly added slightly to the right of gas mask wearer without other changes; realistic and clean*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders added
    H3: not_fired — no out-of-scope tone or contrast drift observed
    H4: not_fired — no out-of-scope rescale or zoom on main subject
    H5: not_fired — person with gas mask face unchanged
    H6: not_fired — no hand or limb deformation present
    H7: not_fired — no unrelated objects lost or altered
    H8: not_fired — style confined to added puppy, no creep
    H9: not_fired — puppy added as requested, no literal attribute missed
    H10: not_fired — source and instruction valid and consistent
- Human verdict: **fail**

### 🟢→🔴  [accessory_edit] `gie_ffee72e587e924e7`

**Instruction**: Transform the outfit to showcase green and bronze tones, replace the gold accessories with silver ones, and set the scene against a lush forest backdrop.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction elements correctly applied with no rule violations and high-quality output*
- Claude hard-rule self-check:
    H1: not_fired — source and target aspect ratio consistent, no canvas change
    H2: not_fired — no uniform padding borders present in target
    H3: not_fired — background changed as instructed to forest; no out-of-scope tone/contrast/sharpness drift visible
    H4: not_fired — no zoom, crop or blur on subject beyond instruction
    H5: not_fired — no face/identity drift outside edit scope
    H6: not_fired — no hand or limb deformation
    H7: not_fired — no loss of non-target objects
    H8: not_fired — style changes scoped to outfit, accessories, and background per instruction
    H9: not_fired — all concrete sub-clauses (green/bronze tones, silver accessories, forest backdrop) met
    H10: not_fired — source supports instruction without defect
- Human verdict: **fail**

### 🟢→🔴  [accessory_edit] `pico_8509f64e6c7e238a`

**Instruction**: Change the mariachi's red bow tie to a deep blue color

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Perfect deep blue bow tie change with no out-of-scope edits or artifacts*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas are consistent
    H2: not_fired - no letterbox borders detected
    H3: not_fired - no out-of-scope tone/contrast/sharpness drift visible, background and secondary people unchanged
    H4: not_fired - no rescaling, zoom, or blur outside edit area
    H5: not_fired - no identity or face drift on any people not targeted by the edit
    H6: not_fired - no hand or limb deformation detected
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - no style transformation scope creep, edit limited to bow ties
    H9: not_fired - bow tie color changed to deep blue as instructed with no literal misses
    H10: not_fired - source and instruction valid and clear
- Human verdict: **fail**
  *human note*: 图片整体色点变冷了

### 🟢→🔴  [accessory_edit] `pico_c6f0351f6ebeda83`

**Instruction**: Make the male singer's hat slightly larger and turn it backward

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Hat is slightly enlarged and turned backward as requested with no unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no global tone, contrast, or saturation shifts outside edit
    H4: not_fired — no out-of-scope rescale or framing change
    H5: not_fired — no identity or face drift on secondary subject
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no unrelated objects lost or altered
    H8: not_fired — no style scope creep, only hat changed
    H9: not_fired — literal change matches instruction (hat bigger and turned backward)
    H10: not_fired — source and instruction valid
- Human verdict: **fail**
  *human note*: 人物肤色的对比度变大了

### 🟢→🔴  [age_gender] `gie_7e8a01ed2e6f161e`

**Instruction**: Change the person to a younger man in his 30s and the time of day to early morning

- Claude verdict: **pass**, weighted=0.965
  - compliance=0.90, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Instruction followed well with younger man and changed lighting; no artifacts or out-of-scope edits.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio of source and target roughly equal, no re-crop visible
    H2: not_fired - no uniform color padding or letterbox borders in target
    H3: not_fired - overall background tone and lighting shifted plausibly to early morning, no out-of-scope sharpening or saturation
    H4: not_fired - subject scale and framing consistent, no zoom or re-crop
    H5: not_fired - no obvious identity/face drift outside edit region; no other people changed
    H6: not_fired - hands and limbs have no visible deformation or artifacts
    H7: not_fired - background people and objects preserved, no dropping of elements
    H8: not_fired - stylistic change consistent with instruction, no scope creep to stage or environment beyond lighting/time shift
    H9: not_fired - literal sub-clauses met (younger man, early morning lighting)
    H10: not_fired - source and instruction are coherent
- Human verdict: **fail**
  *human note*: 指令要求改变人和背景展示的时间，没有要求改变街景行人和背后的楼房。但是图片中清理掉了行人，改变了楼房样式

### 🟢→🔴  [age_gender] `gie_e58e2dcfa2519d06`

**Instruction**: Alter the painting to show the man with white hair and more pronounced wrinkles, suggesting advanced age.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The edit faithfully added white hair and more pronounced wrinkles to the man without altering other elements or introducing artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match closely
    H2: not_fired - no letterbox padding on edges
    H3: not_fired - no out-of-scope global tone or contrast changes in background or secondary areas
    H4: not_fired - no out-of-scope rescaling or framing changes
    H5: not_fired - no identity/face drift outside the edit area, non-targeted body parts unchanged
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-targeted objects like the bench or trees
    H8: not_fired - no style transformation outside the targeted man
    H9: not_fired - no concrete literal misses; white hair and more wrinkles present as instructed
    H10: not_fired - source and instruction are consistent
- Human verdict: **fail**
  *human note*: 背景树林的颜色变深了。老人肤色变黄了。老人的帽子帽檐形状和颜色都和原图不一样。

### 🟢→🔴  [age_gender] `gie_e9332f9bcba38994`

**Instruction**: Transform the elderly woman into a young woman, change the kimono to a denim jacket and skirt to jeans, and adjust the hair to a pink color.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits correctly applied without unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — background tones and lighting preserved without extra saturation or sharpness
    H4: not_fired — subject size and framing consistent, no blur added
    H5: not_fired — only the elderly woman face changed, no identity drift on other elements
    H6: not_fired — hands and limbs anatomically correct without deformation
    H7: not_fired — all objects including backpack preserved
    H8: not_fired — style change scoped only to the woman, background unchanged
    H9: not_fired — all concrete attributes from instruction addressed (youthful face, denim jacket and jeans, pink hair)
    H10: not_fired — source and instruction coherent and clear
- Human verdict: **fail**
  *human note*: 画面的色调更加显眼了。但是指令没有要求对比度加强，色彩要变得鲜艳

### 🟢→🔴  [age_gender] `pico_057bad62f7efdcf8`

**Instruction**: Transform the male subject into a young woman, ensuring her facial features, hairstyle, and body shape are distinctly feminine while retaining the iconic tweed jacket, bow tie, and cowboy hat, and seamlessly integrating her into the existing desert town setting with accurate lighting and shadows.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *No hard rules fired. The edit fully complies with the instruction with high preservation, realism, and technical quality.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding detected
    H3: not_fired — background tone and saturation consistent, no global tone shift
    H4: not_fired — subject scaling and framing same as source
    H5: not_fired — no identity/face drift outside edited subject (only one person present)
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — all non-target objects preserved
    H8: not_fired — no style creep beyond main subject
    H9: not_fired — all concrete sub-clauses met (female features, hairstyle, body shape, same jacket, bow tie, cowboy hat in desert setting with correct lighting)
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: "retaining the iconic tweed jacket, bow tie, and cowboy hat" 这些概念虽然保留了，但是和原图不一样，没有全部保留

### 🟢→🔴  [age_gender] `pico_3b4506cc25133329`

**Instruction**: Transform the swimming dog into a playful, fluffy brown puppy, maintaining the natural lighting and water texture, ensuring the existing harness and leash are scaled appropriately to its new size.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction specifics (brown fluffy puppy, scaled harness/leash) are met with natural lighting preserved; no hard rules violated.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match well, no cropping or extension
    H2: not_fired - no uniform-color padding borders seen
    H3: not_fired - natural lighting and water texture preserved, no out-of-scope tone changes
    H4: not_fired - no zoom or re-scaling of scene or background, harness and leash scaled properly
    H5: not_fired - face and identity of dog properly transformed, no drift outside edit target
    H6: not_fired - no hand/limb deformation visible on the dog
    H7: not_fired - leash, harness, water texture, and background preserved
    H8: not_fired - no style changes beyond dog and harness, environment natural
    H9: not_fired - all concrete instruction points met: brown puppy, fluffy, scaled harness and leash, natural lighting
    H10: not_fired - source image and instruction internally consistent
- Human verdict: **fail**
  *human note*: 看不出狗狗有existing harness

### 🟢→🔴  [age_gender] `pico_5183682ffc7db91b`

**Instruction**: Transform the older man on the left into a young woman with a youthful appearance and the younger man on the right into an older woman with a graceful, mature look, ensuring realistic skin textures, appropriate hairstyles, and natural facial expressions that blend seamlessly into the existing image's lighting and background.

- Claude verdict: **pass**, weighted=0.965
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.90
- Claude reason: *All requested transformations correctly applied with natural facial expressions and preserved background and scene elements; minor softness slightly lowers realism and technical scores but no artifacts or distortions.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match exactly
    H2: not_fired - no letterbox/padding detected
    H3: not_fired - no out-of-scope global tone, contrast or sharpness changes; background and secondary subjects consistent
    H4: not_fired - no out-of-scope rescale or framing changes, subjects remain same scale and framing
    H5: not_fired - no identity or face drift outside edit regions; both main subjects fully edited per instruction
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-targeted objects, all scene elements preserved
    H8: not_fired - style transformation scoped only to specified subjects; background and other elements unchanged
    H9: not_fired - all concrete literal sub-clauses (youthful young woman left, graceful older woman right) fulfilled
    H10: not_fired - source and instruction consistent and not defective
- Human verdict: **fail**
  *human note*: 背景窗户和楼梯的颜色和原图不一样，对比度或者亮度不一样了

### 🟢→🔴  [age_gender] `pico_b262ec1017c20fe1`

**Instruction**: Replace the visible adult male hands with slender, smooth adult female hands, ensuring consistent skin tone, lighting, and shadow details that seamlessly integrate with the cookie-making process and existing objects, while removing any visible arm hair or tattoos, maintaining the original composition and realism.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction requirements met precisely with no unrelated changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — no aspect ratio or canvas size change visible
    H2: not_fired — no letterbox or uniform-color padding added
    H3: not_fired — background tone and contrast unchanged outside hands
    H4: not_fired — no zoom/re-scaling or blur applied
    H5: not_fired — identity and face of persons untouched outside hands
    H6: not_fired — hands and fingers appear correct with no deformation
    H7: not_fired — no unrelated objects lost or altered
    H8: not_fired — style consistent, no scope creep beyond targeted hands
    H9: not_fired — all literal subclauses followed: slender smooth female hands, skin tone and lighting consistent, no arm hair or tattoos, composition unchanged
    H10: not_fired — source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: “ensuring consistent skin tone, lighting, and shadow details that seamlessly integrate with the cookie” 左边图手的光影不一样。

### 🟢→🔴  [body_edit] `gie_0d0694b0320b8516`

**Instruction**: Remove a hand holding the jar.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Hand removed as instructed with no undesired changes; all criteria met*
- Claude hard-rule self-check:
    H1: not_fired - source and target have nearly identical aspect ratios and no canvas crop or extension
    H2: not_fired - no uniform-color padding/letterbox on target
    H3: not_fired - no visible changes in global tone/saturation/contrast outside edit of hand removal
    H4: not_fired - no subject rescale or reframing; jar size and placement consistent
    H5: not_fired - no faces or identity elements present to drift
    H6: not_fired - no hands or limbs deformed, just removed
    H7: not_fired - jar fully preserved, no structural elements missing except hand removal
    H8: not_fired - no style changes seen beyond removing specified hand
    H9: not_fired - literal instruction to remove hand is followed; no missed subclauses
    H10: not_fired - instruction is clear and source has visible hand to remove
- Human verdict: **fail**
  *human note*: 背景色调变化了。瓶子上的团，去掉手以后，有的团细节也被去掉了，比如之前有手指部分

### 🟢→🔴  [body_edit] `gie_37cf6eb93a68ac14`

**Instruction**: Replace the robotic hand with a human hand holding the file tab, change the background to white, and modify the text 'Taxes' to be displayed in bold sans-serif font.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits applied precisely; no preservation or realism issues; technical quality is excellent.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox or uniform color padding
    H3: not_fired — no out-of-scope tone/contrast/sharpness drift, background is uniformly white but due to instruction
    H4: not_fired — no rescale or framing changes, subject size and placement consistent
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand or limb deformation, human hand rendered correctly
    H7: not_fired — no unrelated objects lost or altered, all objects besides robotic hand preserved
    H8: not_fired — style and lighting consistent with source aside from background and hand
    H9: not_fired — all concrete sub-clauses in instruction met: robotic hand replaced with human hand holding tab, background white, text "Taxes" bold sans-serif
    H10: not_fired — instruction internally consistent and source image suitable
- Human verdict: **fail**
  *human note*: file TAB的颜色变白了。指令里只要求背景是白的，没有要求file tab也变白。原来的字体和编辑后的字体都是无衬线粗体。但是编辑后的横向被拉宽了，指令没有这样要求。

### 🟢→🔴  [body_edit] `gie_5feae63169994571`

**Instruction**: Replace the background with a sunset desert landscape containing an alien settlement, change the suit texture to a rugged metallic material, and slightly increase the size of the figure.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All requested edits precisely applied without out-of-scope changes; minor slight figure size increase within instruction*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas appear unchanged
    H2: not_fired — no uniform-color padding borders visible
    H3: not_fired — background tone shift is in-scope (sunset desert is requested); no out-of-scope tone drift
    H4: not_fired — slight increase in figure size is permitted by instruction; no unauthorized rescale or blur
    H5: not_fired — the alien's face retains identity and proportions
    H6: not_fired — hands and limbs anatomically plausible without deformation
    H7: not_fired — no unrelated objects lost or altered
    H8: not_fired — style transformation confined to background and alien suit as instructed
    H9: not_fired — all concrete attributes matched (background replaced, suit texture metallic, figure size increased slightly)
    H10: not_fired — source and instruction valid and consistent
- Human verdict: **fail**
  *human note*: 只要求增大人物尺寸，没说改变五官和细节。但是编辑图变了

### 🟢→🔴  [body_edit] `gie_623bcfd29449519f`

**Instruction**: Transform the image by changing the background to a colorful abstract painting, altering the futuristic armor's texture to leafy woodland camouflage, and slightly reducing the tall person's head size.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All instruction elements applied correctly with minimal preservation drift.*
- Claude hard-rule self-check:
    H1: not_fired - target aspect ratio and canvas match source
    H2: not_fired - no uniform letterbox padding present
    H3: not_fired - background tone changed as instructed; no out-of-scope tone shifts
    H4: not_fired - subject scale and framing unchanged; no background blur added
    H5: not_fired - faces of other subjects preserved without drift
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no unrelated objects missing or altered
    H8: not_fired - style changes limited to background and armor only
    H9: not_fired - all literal instruction sub-clauses met (background paint, leafy camo, reduced tall head)
    H10: not_fired - source and instruction consistent and valid
- Human verdict: **fail**
  *human note*: “slightly reducing the tall person's head size.” 高个子的人比例缩小了，但是小个人的人的比例也缩小了。指令没有说也改小个人的比例

### 🟢→🔴  [body_edit] `gie_7294cbbf754d7341`

**Instruction**: Swap the robotic hand with a human hand resting on the chin.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The robotic hand is fully replaced by a natural human hand resting on the chin with no unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired (aspect ratio and canvas unchanged)
    H2: not_fired (no letterbox borders observed)
    H3: not_fired (background, secondary subjects, and overall tone unchanged)
    H4: not_fired (no zoom, re-crop, or added blur; hand replacement fits original scale and framing)
    H5: not_fired (face identity and expression unchanged; only hand replaced as instructed)
    H6: not_fired (human hand anatomy is plausible with no deformities)
    H7: not_fired (no loss or alteration of non-target objects; microphone and clothing intact)
    H8: not_fired (style change limited only to the robotic hand to human hand swap)
    H9: not_fired (literal instruction to swap robotic hand to human hand on chin is met)
    H10: not_fired (source and instruction coherent and satisfiable)
- Human verdict: **fail**
  *human note*: 面部细节反而变得模糊了，色调也变暖了，胡茬不明显了

### 🟢→🔴  [body_edit] `gie_fa0bfbda6b157233`

**Instruction**: Resize the hands to be proportionally smaller, change the attire color to dark blue, and remove the wiring framework.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction sub-clauses met with no out-of-scope changes or artifacts*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas dimensions consistent
    H2: not_fired - no uniform color padding or letterboxing detected
    H3: not_fired - background tone and contrast preserved, no out-of-scope tonal change
    H4: not_fired - no rescaling or zooming of main subject, framing consistent
    H5: not_fired - face identity and expression preserved with no drift
    H6: not_fired - hands and limbs anatomically plausible with no distortion
    H7: not_fired - wiring framework successfully removed, no unrelated object lost
    H8: not_fired - style only changed on attire and hands, no scope creep
    H9: not_fired - all concrete literal sub-clauses met (hands smaller, attire dark blue, wiring removed)
    H10: not_fired - source image and instruction are clear and achievable
- Human verdict: **fail**
  *human note*: 指令只要求调整手的比例。但是生成图把这个人的比例都调整了

### 🟢→🔴  [body_edit] `pico_2fb166cdf17418d0`

**Instruction**: Seamlessly remove the 'Pillsbury Traditional Sugar' bag from the woman's hand, extending the white apron fabric with its natural folds and texture, and blending the skin tone of her hand to match the surrounding arm, ensuring consistent lighting and shadow to make the removal appear natural and untouched.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The instruction was perfectly executed: the sugar bag is seamlessly removed, the apron fabric extended naturally with folds, and the hand skin tone blended with consistent lighting and shadows. No unrelated edits or distortions observed.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size match exactly
    H2: not_fired — no letterbox or padding added
    H3: not_fired — no tone/contrast/sharpness changes outside edit zone; background, lighting consistent
    H4: not_fired — no zoom, no rescale, no blur beyond original in background or subject
    H5: not_fired — no identity or face drift on woman or secondary subjects
    H6: not_fired — hand anatomy intact with correct fingers and joints
    H7: not_fired — no unrelated object removed or altered outside bag
    H8: not_fired — no restyling beyond removing bag and extending apron fabric
    H9: not_fired — literal removal and extension of apron fabric and hand skin tone done correctly
    H10: not_fired — instruction is clear and source image allows the edit
- Human verdict: **fail**
  *human note*: 人物肤色变暖了

### 🟢→🔴  [body_edit] `pico_5e4c38c8f6e847ec`

**Instruction**: Remove the small golden cymbals (zills) from the dancer's fingers, seamlessly reconstructing her fingers and palm with a natural skin tone and texture that matches her arm, ensuring the surrounding bracelets and the red and black costume fabric appear undisturbed and complete.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Cymbals removed perfectly; fingers and palm natural with matching skin tone; bracelets, costume, background all preserved with no unwanted changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders visible
    H3: not_fired - no visible global tone/contrast/sharpness changes out of edit region
    H4: not_fired - no zoom, re-crop, or blur beyond source framing
    H5: not_fired - face of dancer and background person unchanged
    H6: not_fired - hands and fingers anatomically consistent
    H7: not_fired - no loss or alteration of bracelets, costume, background objects
    H8: not_fired - style consistent, no unwanted restyling beyond fingers
    H9: not_fired - cymbals removed and fingers reconstructed as instructed
    H10: not_fired - source and instruction coherent and sound
- Human verdict: **fail**
  *human note*: 人物肤色变冷了。“reconstructing her fingers” 但是效果并不好。保留了small golden cymbals (zills) ，而且重建也不自然，非常模糊，手指的位置也变化了

### 🟢→🔴  [clothing_edit] `gie_2e3163b87148aaaf`

**Instruction**: Transform the background into a modern cityscape at sunset. Change the figure's attire color from white to crimson red, and insert 'Legacy of Queens' on the tablet held by the figure in an elegant font.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All requested edits are correctly applied and unrelated elements preserved with high fidelity*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio matches between source and target with no cropping
    H2: not_fired - no letterbox or padding borders in target
    H3: not_fired - background tone altered as instructed (sunset cityscape) and figure tone preserved
    H4: not_fired - no zoom, no rescale, figure size the same, no blur added
    H5: not_fired - figure face is consistent, no identity drift
    H6: not_fired - no visible deformation of hands or limbs
    H7: not_fired - no unrelated objects lost or altered
    H8: not_fired - style changes confined to background and figure attire/tablet as instructed
    H9: not_fired - all literal sub-clauses met (background changed to sunset cityscape, attire from white to crimson, text 'Legacy of Queens' on tablet)
    H10: not_fired - source is suitable and instruction is clear
- Human verdict: **fail**
  *human note*: 人物肤色变深了

### 🟢→🔴  [clothing_edit] `gie_38a2eee53db2a4b9`

**Instruction**: Apply a leather-like texture to the police uniform vest, replace the badge with a custom insignia, and add the text 'Security Enforcement' on the vest near the insignia.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction details accurately met with no out-of-scope changes or defects.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — background and secondary subject colors/tones consistent
    H4: not_fired — no zoom, re-crop, or blur of main subject
    H5: not_fired — no identity or face changes on non-edit subjects
    H6: not_fired — no hand or limb deformation
    H7: not_fired — no loss or alteration of non-target objects
    H8: not_fired — style changes confined to targeted vest only
    H9: not_fired — all literal sub-clauses in instruction met
    H10: not_fired — source and instruction valid and consistent
- Human verdict: **fail**
  *human note*: 肤色变深

### 🟢→🔴  [clothing_edit] `gie_7250508b53da8151`

**Instruction**: Create a scene where the bouquet held by the person no longer contains flowers, change the color of the person’s outfit to light blue, and place a butterfly resting on the person’s shoulder.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All specified edits correctly applied with no out-of-scope changes or errors*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas preserved
    H2: not_fired — no letterbox or uniform-color padding present
    H3: not_fired — background and secondary regions color and tone are consistent with source
    H4: not_fired — no zooming, re-cropping, or background blur detected
    H5: not_fired — face and identity of person unchanged aside from outfit color and butterfly on shoulder
    H6: not_fired — no hand or limb deformation apparent
    H7: not_fired — no unrelated objects lost or altered; bouquet replaced but with greenery as implied
    H8: not_fired — style changes limited to specified person and bouquet; background unchanged
    H9: not_fired — all concrete attributes (no flowers in bouquet, outfit light blue, butterfly on shoulder) met
    H10: not_fired — source and instruction consistent and valid
- Human verdict: **fail**
  *human note*: 女孩肤色变深了

### 🟢→🔴  [clothing_edit] `gie_7be2c72144b37d83`

**Instruction**: Position the parrot on the pirate's shoulder, modify the pirate's coat to have a leather texture, and annotate the image with the caption 'Pirate Life' at the bottom center.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction elements correctly applied without visible defects or out-of-scope changes.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no out-of-scope tone/contrast/sharpness shift outside edit zone
    H4: not_fired — no zoom or rescale of subjects, background blur unchanged
    H5: not_fired — no identity/face drift outside edit region
    H6: not_fired — no hand or limb deformation seen
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — stylization limited to coat, bird, caption as instructed
    H9: not_fired — all concrete sub-clauses met (parrot on shoulder, leather coat texture, caption bottom center)
    H10: not_fired — no defect or ambiguity in source or instruction
- Human verdict: **fail**
  *human note*: 海盗肤色变深色了

### 🟢→🔴  [clothing_edit] `gie_a9011e6547ac42c9`

**Instruction**: Change the person's hair from blonde to a pink head covering and adjust their clothing to have a dark skirt with colorful patterns instead of a plain skirt. Also, modify the Unicef box on their back to have pink accents instead of red.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction points (hair head covering pink, skirt colorful dark, UNICEF box pink accents) are met with no errors or artifacts*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio preserved, no canvas crop or extension
    H2: not_fired — no uniform letterbox or padding detected
    H3: not_fired — no out-of-scope global tone/contrast/sharpness change, background and secondary subjects consistent
    H4: not_fired — no zoom, reframe, or blur out-of-scope; subject scale consistent
    H5: not_fired — no identity or face drift on the person
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — all non-target objects preserved including bridge structure, background, and UNICEF box
    H8: not_fired — style changes limited to the specified person and their clothing/box
    H9: not_fired — concrete details followed (pink head covering, dark colorful skirt, pink accents on box)
    H10: not_fired — source and instruction are clear and consistent
- Human verdict: **fail**
  *human note*: 这个例子很好。1. ”modify the Unicef box on their back to have pink accents instead of red.“ 箱子上的logo是红色的，并没有改为粉色。2. 背带改为粉色，但是放大看，原图白色背带另一端在人的肩膀上，并且完全揽住整个箱子，绑带延伸到箱底。但是生成图，粉色绑带连接了粉色头盔和箱子上半部分，完全看不出是要人背的东西。

### 🟢→🔴  [clothing_edit] `gie_ade53d12455fe95e`

**Instruction**: Reduce the size of the bottle on the bicycle, change the cyclist's jacket color to dark green, and label the cyclist's backpack with a visible 'Eco-Rider' tag.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All edits correctly applied with no unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone or contrast shifts, background and secondary person colors consistent
    H4: not_fired — no rescaling or zoom on main subject or background blur beyond source
    H5: not_fired — cyclist face unchanged, no identity or facial drift
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no unrelated objects lost or altered (background cyclist, cars intact)
    H8: not_fired — style changes limited to jacket and backpack label only
    H9: not_fired — all concrete literal attributes from instruction met
    H10: not_fired — source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 很好的例子。1. ”change the cyclist's jacket color to dark green“，生成图不仅改了衣服颜色，还改了里面内搭的纹理样式。这个修改不应该加。2. ”label the cyclist's backpack with a visible 'Eco-Rider' tag.“这个要加在背包上，但是现在加在上衣上。加错位置了。3. 人物肤色变深变灰了

### 🟢→🔴  [clothing_edit] `gie_d7adf8353afa1a92`

**Instruction**: Place the police officer in a city street under daylight. Modify the uniform's color from navy blue to dark green and symmetrically position duplicates of the police badge on both shoulders of the uniform.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction elements are correctly applied; uniform color changed to dark green, badges symmetrically duplicated, new daylight city street background inserted with no technical or realism issues.*
- Claude hard-rule self-check:
    H1: not_fired - no significant aspect ratio or canvas mismatch, frame size appears consistent.
    H2: not_fired - no uniform-color padding borders visible.
    H3: not_fired - background and secondary elements tone match daylight city street setting, no out-of-scope darkening or saturation increases.
    H4: not_fired - no zoom, recrop, or added blur; framing and subject size consistent.
    H5: not_fired - officer's face and identity preserved without changes.
    H6: not_fired - hands and limbs intact and anatomically correct.
    H7: not_fired - all objects including police car and secondary objects present, no removals.
    H8: not_fired - style changes limited to uniform color and badges only, environment restyling is due to background change as per instruction.
    H9: not_fired - uniform color changed precisely from navy blue to dark green; badges duplicated symmetrically on shoulders.
    H10: not_fired - instruction and source image consistent and feasible.
- Human verdict: **fail**
  *human note*: 人物肤色变深了、人物动作改变了，原图右手拿着灯。人物尺寸也变小了。目前的比例，完全不需要修改画幅就可以完成修改

### 🟢→🔴  [clothing_edit] `gie_e74ff6054b7d9135`

**Instruction**: Transform the tennis racket into a guitar and add a rockstar outfit to the boy

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Perfect literal fulfillment of instruction with full preservation, realism, and technical quality.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas preserved
    H2: not_fired - no letterbox borders observed
    H3: not_fired - no out-of-scope global tone/contrast/sharpness drift
    H4: not_fired - no out-of-scope rescale, framing or blur detected
    H5: not_fired - boy's face unchanged except expected edits
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - other people and background fully preserved
    H8: not_fired - stylization limited to boy and guitar, background and others unchanged
    H9: not_fired - all concrete literal sub-clauses (guitar replacing racket, rockstar outfit) met
    H10: not_fired - source and instruction are consistent and satisfiable
- Human verdict: **fail**
  *human note*: 这个男孩原图是没有小腿的，大腿处就截断了。旁边是轮椅的颜色。但是新图加上了完整的腿。这肯定不对。这个例子很好

### 🟢→🔴  [clothing_edit] `pico_e28e7c94004b2c96`

**Instruction**: Change the clothing of the two people walking on the road to bright, modern outfits.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Instruction fully met with bright modern clothing; no unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders visible
    H3: not_fired - background and secondary objects retain original tone and contrast
    H4: not_fired - no rescale or zoom of subjects or background blur
    H5: not_fired - faces and identity of the two people preserved
    H6: not_fired - no hand or limb deformation observed
    H7: not_fired - all other objects and cars preserved
    H8: not_fired - only clothing changed, no style creep
    H9: not_fired - clothing changed to bright, modern outfits as instructed
    H10: not_fired - source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 路上的人的尺寸变大了，变得离镜头更近了

### 🟢→🔴  [face_edit] `pico_1740a8b8b3faf08b`

**Instruction**: Zoom in closely on the woman's smiling face

- Claude verdict: **pass**, weighted=0.910
  - compliance=1.00, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *Zoom-in framing allowed by instruction; woman’s smiling face clearly zoomed in and preserved with photorealistic quality and no out-of-scope changes*
- Claude hard-rule self-check:
    H1: fired — target aspect ratio differs from source by 16.6% and instruction requests zoom-in thus reframing is allowed
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **fail**

### 🟢→🔴  [face_edit] `pico_469e4ae159151cd7`

**Instruction**: Realistically modify the expressions of the visible individuals in the image, specifically transforming the neutral or serious expression of the man on the far right into a subtle, gentle smile, and subtly adjusting the speaker on the screen to also display a calm, slightly positive expression, ensuring all facial alterations maintain natural skin tones, lighting conditions, and realistic muscle contractions consistent with the overall image.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Expressions of targeted individuals subtly and realistically adjusted without affecting other image elements.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no uniform-color padding border detected
    H3: not_fired — no out-of-scope tone/contrast/sharpness changes, background and secondary subjects consistent
    H4: not_fired — no zoom, re-crop, or blur outside edit region
    H5: not_fired — no identity or face drift outside targeted faces
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — no style creep beyond subtle expression edits
    H9: not_fired — all literal sub-clauses on expression and skin tone satisfied
    H10: not_fired — source adequate and instruction consistent
- Human verdict: **fail**
  *human note*: 最右边人物的肤色变黄了 

### 🟢→🔴  [face_edit] `pico_527610dc428889d9`

**Instruction**: Give the person on the bicycle a slight smile

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The person on the bicycle has a subtle, plausible slight smile added with no other changes.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no global tone/contrast/sharpness drift detected outside edit
    H4: not_fired — no out-of-scope rescaling or re-framing
    H5: not_fired — no identity or face drift outside the bicycle rider's face
    H6: not_fired — no hand or limb deformation on the rider or others
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — no style transformation creep outside the rider's face
    H9: not_fired — the slight smile is literal and applied as requested
    H10: not_fired — source and instruction are clear and valid
- Human verdict: **fail**
  *human note*: 黄车的颜色变深了。骑自行车的人的表情看不清，更加模糊了

### 🟢→🔴  [face_edit] `pico_8d4df54921dda8a1`

**Instruction**: Modify the expressions of all individuals in the image, ensuring all adults display warm, genuine smiles with subtly crinkled eyes, and all children exhibit gentle, natural smiles or cheerful neutral expressions, while maintaining consistent facial lighting, skin texture, and natural facial contours to blend seamlessly with the original image's composition and overall mood.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All adults and children show the requested genuine, warm or gentle smiles with consistent lighting and skin texture; no other unintended changes detected.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio consistent, no canvas changes detected
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone or contrast changes, lighting and color consistent outside faces
    H4: not_fired — no zoom, re-crop or blur applied beyond edits
    H5: not_fired — no identity/face drift outside the edit region, only expressions changed
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-target objects
    H8: not_fired — no style scope creep beyond the faces
    H9: not_fired — all literal sub-clauses on smiles and expression met
    H10: not_fired — source image and instruction clear and satisfiable
- Human verdict: **fail**
  *human note*: 最右边的男性的面部朝向的方向变化了。右下角的儿童，面部朝向也变化了。指令只要求成年人都要面带微笑。没有要求儿童，所以改变儿童表情是不对的。全图的肤色都变暖变白了

### 🟢→🔴  [face_edit] `pico_f5cf28a4d1b2b50c`

**Instruction**: Remove the small mole on the cheek to the right of the eye

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Mole on cheek right of eye successfully removed with no unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas identical with no visible crop or extension
    H2: not_fired - no letterbox borders present
    H3: not_fired - no global tone, contrast, or sharpness change outside edit area
    H4: not_fired - no rescaling, zoom, or blur beyond edit region
    H5: not_fired - no identity or face drift outside the small mole removal region
    H6: not_fired - no hand or limb deformation
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - no style transform beyond the mole removal area
    H9: not_fired - literal instruction (mole removal) is respected
    H10: not_fired - source and instruction are not defective
- Human verdict: **fail**

### 🟢→🔴  [hair_edit] `gie_1ff22d8e9199f3cc`

**Instruction**: Change the hair color to green, duplicate the wristwatch on the hand, and update the background to a gradient of sunset colors.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits applied precisely with no out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **fail**

### 🟢→🔴  [hair_edit] `gie_3aee6047a7387a8d`

**Instruction**: Swap the braided twin pigtails with a wavy, side-parted, rolled-up hairstyle.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested hairstyle changes made precisely, no unintended changes or artifacts*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size unchanged for both subjects
    H2: not_fired — no letterbox or uniform-color padding on edges
    H3: not_fired — no global tone/contrast/sharpness changes outside hair edit zone
    H4: not_fired — no zoom, re-crop, or blur changes outside hair region
    H5: not_fired — faces outside hair remain consistent in identity and features
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-target objects or details
    H8: not_fired — hairstyle change only, no style creep to clothing/background
    H9: not_fired — instruction literal: swapped braided twin pigtails with wavy, side-parted, rolled-up hairstyle fully met
    H10: not_fired — instruction and source image are valid and clear
- Human verdict: **fail**
  *human note*: 右侧女子的眼睛不一样了。指令没有要求修改。

### 🟢→🔴  [hair_edit] `gie_441933f25592c208`

**Instruction**: Add long dreadlocks to the Saints player numbered 96.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; long dreadlocks correctly added to player #96 with no unwanted changes*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding added
    H3: not_fired — no out-of-scope tone/contrast/sharpness change; background and other players unchanged
    H4: not_fired — no zoom, rescale, or added blur in background or subjects
    H5: not_fired — faces of other players appear unchanged, no identity drift
    H6: not_fired — no visible hand or limb deformation on any player
    H7: not_fired — no loss or alteration of unrelated non-targeted objects or persons
    H8: not_fired — style change confined to player #96's hair only
    H9: not_fired — instruction to add long dreadlocks to player #96 is met exactly, no missed sub-clauses
    H10: not_fired — source is valid and instruction is clear and feasible
- Human verdict: **fail**
  *human note*: 这个原图不好，看不出96号的球衣编号。修改后的图的号码清晰了。但是原来队员的球衣颜色（肩头）、人物的肤色，都变了。球衣肩头变黑。人肤色变黑。

### 🟢→🔴  [hair_edit] `gie_835c66ed4f2d33b5`

**Instruction**: Add a long, curly, handlebar mustache above the man's lip.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *The target accurately adds a long, curly, handlebar mustache with no out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **fail**

### 🟢→🔴  [hair_edit] `gie_9d3d1eae5cac8482`

**Instruction**: Swap the bright blue mohawk with blonde hair in a similar tousled high ponytail style.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction clauses fully met with no visible artifacts or out-of-scope changes*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — background and secondary figures unchanged
    H4: not_fired — subject scale and framing unchanged, no blur added
    H5: not_fired — facial identity and features unchanged
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — no loss or alteration of non-target objects
    H8: not_fired — no style creep beyond hair color and style
    H9: not_fired — literal swap of blue mohawk for blonde ponytail correct
    H10: not_fired — source and instruction coherent
- Human verdict: **fail**
  *human note*: 指令要求发型改为” high ponytail style“ ，但是这个生成图里看不出来。

### 🟢→🔴  [hair_edit] `gie_a2917bfcbe01de3d`

**Instruction**: Swap the golden mane with a European hedgehog slightly covering her left shoulder.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The golden hair is fully replaced by a European hedgehog correctly positioned on the left shoulder with no other unintended changes.*
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **fail**
  *human note*: a European hedgehog 这么长的一条刺猬，头不应该在中间，而是应该在人物某一端肩头的位置

### 🟢→🔴  [hair_edit] `gie_b41aab7fac997187`

**Instruction**: Add blonde hair to the bartender.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Added blonde hair to bartender as instructed with no other changes or artifacts*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders detected
    H3: not_fired - no out-of-scope tone or contrast changes visible, background and secondary elements stable
    H4: not_fired - no rescaling or reframing of subject or background
    H5: not_fired - no identity or facial changes outside the bartender's hair
    H6: not_fired - hands and limbs anatomically consistent
    H7: not_fired - no loss or alteration of unrelated objects
    H8: not_fired - style only changed on bartender's hair
    H9: not_fired - blonde hair added as requested, no subclauses missed
    H10: not_fired - instruction and source not defective
- Human verdict: **fail**
  *human note*: 画质变清晰了。如果还是原画质会好一些

### 🟢→🔴  [hair_edit] `gie_b59e2c72400343e0`

**Instruction**: change hair color to a more uniform gray tone

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; hair color changed to uniform gray accurately with full preservation and photorealism.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio unchanged
    H2: not_fired - no uniform padding observed
    H3: not_fired - no out-of-scope tone or contrast shifts; background and skin tone preserved
    H4: not_fired - no rescale, zoom, or blur applied; framing identical
    H5: not_fired - face identity and expression preserved
    H6: not_fired - no hand or limb deformation
    H7: not_fired - all non-target objects preserved
    H8: not_fired - no style scope creep beyond hair color
    H9: not_fired - hair color uniformly gray as instructed
    H10: not_fired - source and instruction consistent
- Human verdict: **fail**
  *human note*: 人物肤色

### 🟢→🔴  [hair_edit] `gie_bc56ec2285dea830`

**Instruction**: Change her headwrap to long wavy hair.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The headwrap has been replaced by long wavy hair as instructed with no out-of-scope changes or defects.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterboxing or uniform padding
    H3: not_fired - background and secondary subjects unchanged in tone
    H4: not_fired - no zoom-in, re-crop, or blur beyond instruction
    H5: not_fired - no identity or face drift outside edited hair
    H6: not_fired - hands and limbs anatomically correct
    H7: not_fired - no loss or alteration of non-target objects
    H8: not_fired - style change scoped only to hair, no restyling elsewhere
    H9: not_fired - literal clause met: headwrap changed to long wavy hair
    H10: not_fired - source and instruction consistent
- Human verdict: **fail**
  *human note*: 肤色，衣服的颜色

### 🟢→🔴  [hair_edit] `gie_c38cbc25ee0ae31c`

**Instruction**: Add long flowing brown hair to the climber.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The target successfully adds long flowing brown hair to the climber without altering other elements.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders added
    H3: not_fired - no global tone or contrast shifts outside hair
    H4: not_fired - no subject rescaling or blur added
    H5: not_fired - facial identity unchanged, only hair added
    H6: not_fired - no hand/limb deformation visible
    H7: not_fired - no unrelated objects lost or altered
    H8: not_fired - no style creep beyond hair
    H9: not_fired - literal sub-clause (brown, long flowing hair) satisfied
    H10: not_fired - source and instruction valid
- Human verdict: **fail**

### 🟢→🔴  [hair_edit] `gie_cfa0b761352674fb`

**Instruction**: Replace the star-filled background with an urban nighttime scene, insert the text 'Mystery' in the top-right corner in italic font, and enhance the hair texture with a silk effect.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All edits comply fully with instructions; no hard rules triggered; high fidelity and realism preserved.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size unchanged and fitting instruction
    H2: not_fired — no letterbox or uniform padding visible
    H3: not_fired — background tone changed per instruction (starry to urban night), no out-of-scope tone shifts on subject
    H4: not_fired — no rescaling or zooming of subject, no background blur added beyond natural urban scene
    H5: not_fired — no identity or face drift outside edited hair region
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — style-change scope limited to background and hair as instructed, no extra restyling
    H9: not_fired — all concrete attributes satisfied (background replaced correctly, text inserted in italic top-right, hair enhanced)
    H10: not_fired — source and instruction are clear and consistent
- Human verdict: **fail**
  *human note*: 背景不是an urban nighttime scene

### 🟢→🔴  [hair_edit] `gie_db1ba3935268e606`

**Instruction**: Replace the person's hair and earrings with curly black hair and remove the earrings.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Exact instruction compliance with curly black hair and earring removal; no unrelated changes; photorealistic and clean.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas are consistent between source and target.
    H2: not_fired - no uniform-color letterbox padding on target edges.
    H3: not_fired - background tone, contrast, and saturation are consistent; no global tone shift.
    H4: not_fired - no rescale, zoom, or blur of subject or background.
    H5: not_fired - face identity and expression unchanged outside hair and earrings which were edit targets.
    H6: not_fired - no hand or limb deformation visible.
    H7: not_fired - no loss or alteration of non-target objects; microphone and background intact.
    H8: not_fired - style change limited to hair and earrings; no creep to stage or lighting.
    H9: not_fired - all concrete literal attributes met (curly black hair, earrings removed).
    H10: not_fired - source and instruction are valid and unambiguous.
- Human verdict: **fail**
  *human note*: 人物肤色变化很明显，肤色变深了

### 🟢→🔴  [hair_edit] `gie_e3c8d0ac62de6dc5`

**Instruction**: Replace the background with an open terrace during evening time. Change the hair color to silver with purple highlights and remove the logo from the vest.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits correctly made, with no out-of-scope issues or defects.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size preserved
    H2: not_fired — no letterbox borders present
    H3: not_fired — background tone shift is within scope of requested evening terrace background change; no out-of-scope global tone or saturation change
    H4: not_fired — no zoom, no rescale of subject, background fully replaced as instructed with no blur or framing shift
    H5: not_fired — face identity preserved; no facial feature shifts outside scope of hair color change
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no unrelated objects lost or altered; glass and arm still intact
    H8: not_fired — style change limited to background and hair as requested; no other style transformations
    H9: not_fired — concrete literal sub-clauses met: background replaced with evening terrace, hair changed to silver with purple highlights, logo removed from vest
    H10: not_fired — source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 头发看不出是”silver with purple highlights“ 还是掺杂着黑头发。人物肤色变深、哑光了。从面部可以看出来

### 🟢→🔴  [hair_edit] `pico_145e939b71979139`

**Instruction**: Remove the strands of hair covering the person's eyes

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Strands of hair covering the eyes were removed cleanly without affecting other image aspects.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio unchanged, no canvas crop/extension
    H2: not_fired - no letterbox padding detected
    H3: not_fired - no global tone/contrast/sharpness changes outside hair and face area
    H4: not_fired - no rescale, framing, or blur detected
    H5: not_fired - no identity or face drift outside hair removal area
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of unrelated objects
    H8: not_fired - no style transformation scope creep, only hair removed
    H9: not_fired - no concrete literal misses, hair strands covering eyes removed as requested
    H10: not_fired - source and instruction valid and consistent
- Human verdict: **fail**
  *human note*: 瞳孔颜色变身了

### 🟢→🔴  [identity_swap] `gie_49edbc949b5e7328`

**Instruction**: Replace the background with an indoor interview space, place a table with a water bottle next to the individual in traditional armor, and add text saying 'Warrior's Interview' at the top right corner.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All requested edits correctly applied: indoor background, table with water bottle, top-right text added; original subjects and framing well preserved without artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas size preserved
    H2: not_fired - no letterbox borders detected
    H3: not_fired - background tone changed as instructed; no out-of-scope global tone shifts
    H4: not_fired - no rescaling or zoom-in of subject
    H5: not_fired - face of armored individual preserved without drift
    H6: not_fired - no hand or limb deformations visible
    H7: not_fired - no loss of non-targeted objects; all reporters and equipment present
    H8: not_fired - style changes limited to background and added text per instruction
    H9: not_fired - all concrete sub-clauses (background, table with bottle, text placement) fulfilled
    H10: not_fired - instruction clear and source suitable
- Human verdict: **fail**
  *human note*: 指令没有要求姿势变化，原图是站立的，生成图是坐着的。

### 🟢→🔴  [identity_swap] `gie_55547b64e81dfc85`

**Instruction**: Swap the silhouette with Gemma Chan as Sersi in a green superhero outfit, facing the same direction.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All aspects of the instruction met with no rule violations*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no global tone/contrast/sharpness shifts outside edit region
    H4: not_fired — no rescale or reframing of subject or background
    H5: not_fired — face identity only changed within edit scope (silhouette swapped)
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of unrelated objects
    H8: not_fired — style change limited to silhouette only
    H9: not_fired — instruction attributes (identity, outfit color, facing direction) met exactly
    H10: not_fired — source and instruction internally consistent
- Human verdict: **fail**
  *human note*: 编辑生成的人物发型和 Gemma Chan 饰演的 Sersi这个角色的发型不符

### 🟢→🔴  [identity_swap] `gie_6ccdaed5163917b1`

**Instruction**: Add a man in traditional Japanese clothing standing amongst the umbrellas, holding an umbrella.

- Claude verdict: **pass**, weighted=0.965
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.90
- Claude reason: *Instruction fully executed with man added appropriately, no unrelated changes or errors*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match well
    H2: not_fired - no uniform-color padding border detected
    H3: not_fired - no global tone, contrast, or sharpness drift outside added man
    H4: not_fired - no out-of-scope rescale or framing changes
    H5: not_fired - no face or identity drift on existing subjects visible
    H6: not_fired - no hand or limb deformation on added man
    H7: not_fired - no loss or alteration of non-targeted objects; all umbrellas and background intact
    H8: not_fired - no style creep beyond the added man and his umbrella
    H9: not_fired - literal instruction fully fulfilled with man in traditional clothing holding umbrella
    H10: not_fired - no source/instruction defects
- Human verdict: **fail**
  *human note*: 1.色调变深了。2.门里的白色帘子在生成图片里被删掉了。3. 这个人物持的伞的伞柄不直，在头顶上的部分和手里的伞柄不在一条直线上。这个例子挺好的。还需要理解世界知识

### 🟢→🔴  [identity_swap] `gie_9579fbe282cf8425`

**Instruction**: portray the Mecha magical girl happily

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; the edit shows the Mecha magical girl happily with no quality issues.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas appear consistent without cropping or extension
    H2: not_fired — no uniform-color padding borders visible
    H3: not_fired — no out-of-scope global tone or contrast changes; background and secondary elements retain consistent lighting
    H4: not_fired — no rescaling, zoom, or blur applied; subject remains same size and framing
    H5: not_fired — identity and face preserved in all non-edit regions; change limited to main subject's expression only
    H6: not_fired — no hand or limb deformation detected; hands and fingers anatomically plausible
    H7: not_fired — no loss or alteration of non-target objects; mechanical details and background intact
    H8: not_fired — style transformation scoped correctly to main subject; background and environment not restyled
    H9: not_fired — instruction to portray happy expression is met; no literal sub-clause missed
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **fail**
  *human note*: 机甲的肩膀部分不一样，胸前机甲也不一样。实体没有做到一致

### 🟢→🔴  [identity_swap] `gie_b08e3a1c3e858c11`

**Instruction**: Transform the modern gym into an ancient Greek gymnasium setting. Replace the treadmills with people running on the ground, the modern exercise equipment with ancient weightlifting gear like stone weights, and the gym attire with traditional Greek clothing. Alter the gym's interior to resemble an open courtyard with classical columns and a sunlit sky.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All instructional requirements met with appropriate transformation to ancient Greek gymnasium setting; no out-of-scope changes or errors detected.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio preserved, no canvas crop or extension.
    H2: not_fired - no letterbox borders visible on target.
    H3: not_fired - global tone, contrast, and sharpness consistent with instruction for setting change.
    H4: not_fired - no zoom-in or rescaling of main subjects beyond instruction; framing changed per setting.
    H5: not_fired - no face or identity drift on subjects outside edit scope; faces consistent.
    H6: not_fired - hands and limbs anatomically plausible, no deformation.
    H7: not_fired - no loss of non-target objects; background people and setting replaced as per instruction.
    H8: not_fired - style transformation appropriate and scoped to whole scene as instructed.
    H9: not_fired - all concrete sub-clauses (treadmills to runners on ground, modern equipment to ancient, attire changed, setting changed) satisfied.
    H10: not_fired - source and instructions are coherent and feasible.
- Human verdict: **fail**
  *human note*: 1. 左边第一个跑步的人，从60-70度侧脸，变成了90度侧脸。2. 第二个第三个人长相都有一点微小变化。3. 右边两个人的动作，和原图不一样，举重物的位置和高度都变化了。但是指令没有要求改这些。

### 🟢→🔴  [identity_swap] `pico_9f364391430a22e8`

**Instruction**: Replace the academic gowns and mortarboards with medieval knight armor and helmets.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Full replacement of gowns/mortarboards with knight armor and helmets completed without any out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - source and target aspect ratio closely matched with no canvas change
    H2: not_fired - no letterbox borders visible in the target
    H3: not_fired - background, secondary people and lighting tones preserved without excessive saturation or contrast changes
    H4: not_fired - no zooming, rescaling or blur beyond edit zone detected
    H5: not_fired - non-target faces (foreground left person and right person's face) preserved with no identity drift
    H6: not_fired - hands and limbs pose intact with no deformation
    H7: not_fired - all objects and people from source present, none lost or altered outside the instruction
    H8: not_fired - only the gowns and mortarboards replaced; stage and background unchanged
    H9: not_fired - instruction literal attribute of replacing gowns and mortarboards with knight armor and helmets fully met
    H10: not_fired - no defect or ambiguity in source or instructions
- Human verdict: **fail**
  *human note*: 1.背景的门的位置，门变长了，左下角的人漏出的部分多了。推测是因为右侧空间被压缩了。2. 画面颜色变浅、灰，对比度变低，尤其表现在讲台（中黄色）颜色

### 🟢→🔴  [multi_person_edit] `gie_19804a65e0277e25`

**Instruction**: Transform the first hairstyle by changing its color to pastel blue. Modify the second hairstyle's texture to make it appear curly. Enhance the third hairstyle by placing a sun hat atop.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All three hairstyle edits perfectly comply with the instruction; no out-of-scope changes or defects.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged for all three images
    H2: not_fired — no letterbox padding detected
    H3: not_fired — no out-of-scope tone/contrast/sharpness drift, background and secondary subjects preserved
    H4: not_fired — no out-of-scope rescale, framing, or blur; subject sizes consistent
    H5: not_fired — no identity or face drift on non-edited regions or persons
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — all non-targeted objects and persons preserved
    H8: not_fired — style changes scoped only to the three hairstyles as instructed
    H9: not_fired — all concrete literal sub-clauses (color, texture, hat) applied correctly
    H10: not_fired — source and instruction are valid and unambiguous
- Human verdict: **fail**
  *human note*: 第二个人加上了眼妆。指令里没有要求加眼妆。第三个人的肤色变黄了一点

### 🟢→🔴  [multi_person_edit] `gie_21b6f4a722371172`

**Instruction**: Remove the man, the chair, and the newspaper. Add a table with a white tablecloth in the foreground, with two chairs, a steaming cup of coffee, a croissant, a sugar bowl, and a small vase with pink flowers on it. Change the café name to 'EFENKA' and add a black umbrella hanging on one of the chairs. The weather remains rainy, and there are now silhouettes of people walking with umbrellas in the background.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All requested elements were added and removed correctly; original scene preserved with no out-of-scope changes*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders visible
    H3: not_fired - no out-of-scope tone/contrast/sharpness drift; rain and lighting consistent
    H4: not_fired - no zoom or background blur; new table added in foreground as requested
    H5: not_fired - face of original man removed, no unrelated face changes
    H6: not_fired - no hand or limb deformation (man removed)
    H7: not_fired - no unrelated objects lost; man, chair, newspaper removed as requested
    H8: not_fired - style change scoped correctly to added table and sign; rest of scene preserved
    H9: not_fired - all concrete literal sub-clauses met (items, counts, signage, umbrella)
    H10: not_fired - source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 1. 咖啡店的灯光变暗了，建筑二楼墙体变暗了 2. 咖啡店旁边加了一个路灯。这些在输入指令里没有提到。

### 🟢→🔴  [multi_person_edit] `gie_3eca2fa8204c8c5b`

**Instruction**: Swap the male character wearing a jetpack with a blonde female character wearing an explorer outfit with a yellow scarf and brown backpack

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction details fulfilled with no hard rule violations, high quality and realism.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas size roughly identical
    H2: not_fired - no letterbox padding visible on edges
    H3: not_fired - no out-of-scope tone or contrast change in background or secondary characters
    H4: not_fired - no rescaling, cropping, or zoom of main subjects
    H5: not_fired - face identity intact with proper swap of the male to female character
    H6: not_fired - no hand or limb deformation present
    H7: not_fired - no unrelated objects or characters lost or altered
    H8: not_fired - stylistic change scoped only to the swapped character
    H9: not_fired - concrete details from instruction met (female blonde, explorer outfit, yellow scarf, brown backpack)
    H10: not_fired - source and instruction clear and unambiguous
- Human verdict: **fail**
  *human note*: 1. 原图右下角的文字没有保留住 

### 🟢→🔴  [multi_person_edit] `gie_6e4f66c50fb7ddb3`

**Instruction**: Add three large, concrete busts of human heads, one suspended from the crane and two sitting on the back of the truck.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Three concrete busts correctly added as instructed without unintended edits or technical issues; minor realism penalty for slight lighting mismatch on suspended bust.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match observed
    H2: not_fired — no letterbox borders present
    H3: not_fired — no global tone, contrast, or sharpness drift outside bust heads
    H4: not_fired — no out-of-scope rescale, framing, or blur on truck or background
    H5: not_fired — no identity or face drift on non-target persons (none clearly visible)
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-target objects (boxes and truck intact)
    H8: not_fired — style changes limited to added busts, no environment restyling
    H9: not_fired — all concrete literal requirements met: three busts, one suspended from crane, two on truck
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: busts指半身像或者胸像，具体包括人的头部、颈部，以及一部分胸部和肩膀。不是只有头。如果纯粹只是一个脑袋（没有脖子、锁骨和胸部结构），在英文里一般会直接叫 "head sculpture" 或 "sculpted head"（头像）。这个例子很好，是专有名词或者需要解释的概念的例子。

### 🟢→🔴  [multi_person_edit] `gie_93f10692f9ff3f1a`

**Instruction**: Add a person in a formal Scottish attire, including a kilt, jacket, bow tie, and stockings, standing prominently in the center of the image.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Perfect addition of the person in Scottish attire centered without altering other image elements or quality.*
- Claude hard-rule self-check:
    H1: not_fired — no visible aspect-ratio or canvas size change
    H2: not_fired — no letterbox or uniform padding added
    H3: not_fired — no out-of-scope tone, contrast, or sharpness drift; background and lighting consistent
    H4: not_fired — no zoom, re-crop or blur outside instruction; new figure added but main scene framing preserved
    H5: not_fired — no face or identity drift on existing subjects (none present originally)
    H6: not_fired — no hand or limb deformation on added figure
    H7: not_fired — no loss or alteration of non-target objects; all source furnishings intact
    H8: not_fired — edit scope limited to adding the person; environment unchanged
    H9: not_fired — all literal sub-clauses met (kilt, jacket, bow tie, stockings, position at center)
    H10: not_fired — source and instruction coherent and feasible
- Human verdict: **fail**
  *human note*: 图片虽然画幅不变，但是镜头整体向下移动了，地板更多，吊灯更少。地板的纹理变得更浅更不清晰了。

### 🟢→🔴  [multi_person_edit] `gie_a478bc5f0070d701`

**Instruction**: Remove a woman with blonde hair rock climbing on the rock face.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The woman climber with blonde hair has been fully removed with no unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas size unchanged
    H2: not_fired - no letterbox or padding added
    H3: not_fired - no tone, contrast, or sharpness change out-of-scope
    H4: not_fired - no rescaling, zoom, or background blur observed
    H5: not_fired - no face/identity drift outside edit region
    H6: not_fired - no hand or limb deformation (person removed)
    H7: not_fired - no loss or alteration of non-targeted objects (rocks and foliage intact)
    H8: not_fired - no style transformation beyond removal of the climber
    H9: not_fired - literal instruction to remove person satisfied
    H10: not_fired - source and instruction coherent
- Human verdict: **fail**
  *human note*: 图片的色调变深了。尤其是之前光斑都变暗变少了

### 🟢→🔴  [multi_person_edit] `gie_b00c35c1332b89f9`

**Instruction**: Insert a humanoid figure gazing at the snowy terrain towards the foreground, set against a futuristic cityscape, and remove the foreground wreck.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All literal instruction elements fulfilled (figure added gazing foreground, wreck removed), with no out-of-scope edits or errors.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone or sharpness changes detected
    H4: not_fired — no out-of-scope rescale or blur; subject size consistent
    H5: not_fired — no irrelevant face drift seen
    H6: not_fired — no hand/limb deformation on inserted figure or other subjects
    H7: not_fired — foreground wreck removed as instructed, no other object loss
    H8: not_fired — style changes limited to inserted figure and foreground as instructed
    H9: not_fired — literal sub-clauses satisfied (added figure gazing foreground, wreck removed)
    H10: not_fired — source and instruction are consistent and feasible
- Human verdict: **fail**
  *human note*: 雪地的山、星空、极光保留得不好。指令没有要求改这里，但是这里有一些不一样了。

### 🟢→🔴  [multi_person_edit] `gie_cd16135908079a72`

**Instruction**: Swap the two medics in teal scrubs and hair coverings with three workers in green overalls carrying a water pump and wearing dark green rubber boots and black gloves.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All hard rules passed, instruction followed exactly with clean swap of two teal-clad medics for three green-overalled workers carrying a water pump wearing dark green boots and black gloves. Minor preservation deduction for slight repositioning but no distracting drift.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match between source and target
    H2: not_fired - no letterbox or uniform-color padding borders in target
    H3: not_fired - no out-of-scope tone, contrast, or sharpness drifts, background and secondary elements unchanged
    H4: not_fired - no zoom, re-crop, or blur outside the edit region
    H5: not_fired - no face or identity drift on non-edited persons, original medics replaced fully
    H6: not_fired - no hand or limb deformations visible in target
    H7: not_fired - no loss or alteration of non-targeted objects or environment
    H8: not_fired - style transformation scoped only to medics/workers as requested
    H9: not_fired - literal swap of two medics in teal scrubs with three workers in green with pump fulfilled
    H10: not_fired - source and instruction are consistent and valid
- Human verdict: **fail**
  *human note*: 左侧男性的影子比较奇怪。这是单纯是否遵循物理规律的例子。这个例子也很好

### 🟢→🔴  [other_human] `gie_0710368e138c5e4d`

**Instruction**: Replace the humanoid figure's skull-like head with a dragon's head, change the background to feature a vivid dusk sky with orange and purple hues filled with clouds, and update the jacket's texture to a studded leather design.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits applied correctly with no out-of-scope changes or defects.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size consistent, no re-crop
    H2: not_fired — no letterbox/ uniform color padding on edges
    H3: not_fired — dusk sky tone change requested; no out-of-scope global tone shifts
    H4: not_fired — no zoom, framing, or blur changes outside scope
    H5: not_fired — the woman's face unchanged as required
    H6: not_fired — no visible hand or limb deformation
    H7: not_fired — no loss or alteration of unrelated objects
    H8: not_fired — style changes confined appropriately to dragon figure, jacket and background
    H9: not_fired — all concrete sub-clauses (dragon head, vivid dusk sky, studded leather jacket) met
    H10: not_fired — source and instruction internally consistent
- Human verdict: **fail**
  *human note*: 1. 左侧女性的神情变化了。人物大小变大了。2. 右侧人物在改夹克的时候，把一个瘦子改成了肌肉男。这一点指令没有提到。这属于模型看到龙、铆钉夹克就想到肌肉男？ 这个例子还挺好的。

### 🟢→🔴  [other_human] `gie_5094a81f687e9da4`

**Instruction**: Replace the spherical object in the user's hands with a golden orb, set the background to a celestial theme, and add glowing text above the orb labeled 'The Golden Insight' in elegant script font.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All required edits applied correctly with minimal out-of-scope changes; highly realistic and high technical quality.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - background changed as per instruction, no out-of-scope tone drift
    H4: not_fired - no zoom or rescale beyond instruction
    H5: not_fired - face identity preserved
    H6: not_fired - no hand or limb deformation
    H7: not_fired - no loss or alteration of non-target objects unexpectedly
    H8: not_fired - style changes limited to instructed elements
    H9: not_fired - all literal attributes present (golden orb, celestial background, glowing text above orb)
    H10: not_fired - source and instruction valid
- Human verdict: **fail**
  *human note*: 人物比例变小了。其实可以不变小的

### 🟢→🔴  [other_human] `gie_5ec52547e2999999`

**Instruction**: let Captain Hazel Hank Murphy be sad

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The target successfully shows Captain Hazel Hank Murphy with a sad expression (tear, frown) without altering unrelated aspects.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox padding detected
    H3: not_fired - no global tone, saturation, contrast or sharpness drift outside face
    H4: not_fired - no rescaling or re-cropping observed
    H5: not_fired - primary person's face edited as target, no other faces present
    H6: not_fired - no hand or limb deformities visible
    H7: not_fired - no loss or alteration of unrelated objects
    H8: not_fired - style changes limited to face expression only
    H9: not_fired - no literal attribute from instruction missed
    H10: not_fired - source and instruction are valid
- Human verdict: **fail**
  *human note*: 脸上打光变化了，肤色深了

### 🟢→🔴  [other_human] `gie_67f758118ec850f4`

**Instruction**: Replace the violin and bow in the person's hands with colorful juggling balls in mid-air, and add an open violin case with money and juggling balls inside on the ground.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction elements correctly applied with no rule violations; high-quality realistic edit preserving unrelated aspects.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox or uniform padding added
    H3: not_fired — background tone, lighting, and contrast preserved
    H4: not_fired — subject size and framing consistent, no out-of-scope blur
    H5: not_fired — face and facial identity of subject unchanged
    H6: not_fired — hands and limbs anatomically correct, no deformation
    H7: not_fired — no unrelated objects missing or altered
    H8: not_fired — style changes limited to instructed elements
    H9: not_fired — all concrete literal sub-clauses (juggling balls, violin case, money) met
    H10: not_fired — source and instruction valid and consistent
- Human verdict: **fail**
  *human note*: 小提琴盒看起来不像放在地上。视野可能还需要变大

### 🟢→🔴  [other_human] `pico_ae06dde0bc62e33f`

**Instruction**: Change the color of the boxer's red gloves to a deep, royal blue, ensuring the reflective sheen, material texture, and existing lighting conditions are realistically maintained.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Gloves color changed as instructed with realistic sheen and lighting; no out-of-scope changes*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - background and subject tone unchanged outside gloves
    H4: not_fired - no zoom, re-crop, or blur outside gloves
    H5: not_fired - face and identity preserved
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - no style scope creep beyond gloves
    H9: not_fired - literal sub-clause (color to royal blue, sheen, texture, lighting) met
    H10: not_fired - source and instruction are clear and feasible
- Human verdict: **fail**
  *human note*: 面部肤色变深了

### 🟢→🔴  [pose_action] `gie_66c79c79f972637a`

**Instruction**: Position the figure to extend their hands forward, holding an open book whose cover texture is aged and embossed with arcane symbols, while a glowing mystical artifact floats above the book.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction details fully met with excellent preservation and realism, no hard rule violations.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders observed
    H3: not_fired — no out-of-scope global tone or contrast shifts
    H4: not_fired — no out-of-scope rescaling or blur, figure framing and size consistent
    H5: not_fired — face identity and expression unchanged outside edit region
    H6: not_fired — no visible hand or limb deformation
    H7: not_fired — no loss or alteration of non-target objects
    H8: not_fired — style remains consistent, no scope creep
    H9: not_fired — all concrete literal sub-clauses from instruction met
    H10: not_fired — source and instruction coherent and satisfiable
- Human verdict: **fail**
  *human note*: 原图只需要修改“extend their hands forward, holding an open book whose cover texture is aged”。其他内容都应该保留。人物肤色变深了

### 🟢→🔴  [pose_action] `gie_99ee3401d98ac11f`

**Instruction**: Place a person with a neutral facial expression standing at the center of the bridge, facing the horizon, and introduce a slight misty haze to the background.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction details met precisely; no unrelated changes or errors present.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match closely
    H2: not_fired - no letterbox/padding borders visible
    H3: not_fired - misty haze applied only to background as requested, no out-of-scope tone changes
    H4: not_fired - no zoom, re-crop or subject resizing detected
    H5: not_fired - no face or identity drift outside placed person
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-target objects
    H8: not_fired - style/scoping limited to added person and haze
    H9: not_fired - all literal sub-clauses met (central person, neutral expression, facing horizon, mist haze)
    H10: not_fired - source and instruction coherent and satisfied
- Human verdict: **fail**
  *human note*: 这个例子不好，面向地平线，那么就看不出“a person with a neutral facial expression”。虽然增加了淡雾，但是靠近镜头处的两侧纸杯，尤其是左上方和右上方的纸杯，和原图不一样，而且颜色更加偏黄绿

### 🟢→🔴  [pose_action] `gie_af37cb1e14c6b296`

**Instruction**: Introduce an emissary figure on the rocky ridge slightly to the right of the main figure, both facing the city in the distance. Modify the sky by incorporating glowing stars or meteor traces to enhance its vibrancy. Adjust the posture of the main character to convey a dynamic stepping-forward motion.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits implemented precisely with no out-of-scope changes or defects*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match exactly
    H2: not_fired — no letterbox/padding borders visible
    H3: not_fired — sky tone shifted as requested, no out-of-scope global contrast or sharpness drift on unrelated areas
    H4: not_fired — no zoom, re-crop, or background blur outside edit zone
    H5: not_fired — original figure's face preserved except posture, new emissary figure added as requested
    H6: not_fired — no hand or limb deformation visible on either figure
    H7: not_fired — no lost objects or persons unrelated to instruction
    H8: not_fired — restyling scope limited to emissary figure, main figure posture, and sky as instructed
    H9: not_fired — emissary figure correctly placed slightly right on ridge, both figures face city, stars/meteors added, main figure posture changed
    H10: not_fired — source and instruction unambiguous and feasible
- Human verdict: **fail**
  *human note*: 1. 原图这个人物的动作和位置，在生成图里变化了。衣服的纹理和状态（静止还是被风吹起）也不一样。2. 岩石的形状原图和生成图不一样。这里没有保留好。

### 🟢→🔴  [pose_action] `pico_0b8c850a9018f9fa`

**Instruction**: Subtly adjust the orca's mouth to be slightly more closed, reducing the visible opening by approximately 10-15%, ensuring the change seamlessly integrates with the mural's painted texture, lighting, and existing color palette for a natural and plausible appearance.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Subtle mouth closing completed seamlessly with no out-of-scope changes or artifacts*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas are consistent with no cropping
    H2: not_fired - no letterbox borders visible on target
    H3: not_fired - no out-of-scope tone, contrast or saturation shifts observed outside orca's mouth area
    H4: not_fired - no zoom, rescaling, or background blur detected
    H5: not_fired - no identity/face drift on other subjects or parts
    H6: not_fired - no hand or limb deformation present (no limbs involved)
    H7: not_fired - no loss or alteration of unrelated objects (other fishes, wall details preserved)
    H8: not_fired - style remains consistent and scoped only to orca mouth area
    H9: not_fired - instruction explicitly met to subtly close mouth ~10-15%, no concrete attribute missed
    H10: not_fired - source is clear and instruction feasible
- Human verdict: **fail**
  *human note*: 虎鲸是在左侧。嘴巴微弱闭合，但是画的不好

### 🟢→🔴  [pose_action] `pico_397c79bb3e9e5b48`

**Instruction**: Relocate the banner to be held by the person in the green jacket

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Banner successfully relocated to the person in the green jacket with no unintended alterations*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders
    H3: not_fired - no global tone/contrast/sharpness changes outside edit region
    H4: not_fired - no zoom/crop/blur outside requested edit
    H5: not_fired - no identity or face drift outside target
    H6: not_fired - hands and limbs anatomically plausible
    H7: not_fired - no loss or alteration of unrelated objects
    H8: not_fired - no style creep beyond banner relocation
    H9: not_fired - banner moved precisely to person in green jacket as instructed
    H10: not_fired - source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 穿绿夹克的人的面部肤色和原图不一样，变深了

### 🟢→🔴  [pose_action] `pico_653979c400159934`

**Instruction**: Subtly adjust the woman's pose by having her gently raise her head and shift her gaze to make direct eye contact with the man, maintaining her pleasant smile and the natural, soft overhead lighting of the exhibition hall, while keeping her hands holding the booklet in a similar manner.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Subtle pose and gaze shift correctly applied with full preservation and realism, no hard rule violations.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders visible
    H3: not_fired - no out-of-scope tone or contrast changes, background and man unchanged
    H4: not_fired - no rescaling or framing changes, subject scale consistent
    H5: not_fired - no face or identity drift of non-targeted man
    H6: not_fired - no hand or limb deformation observed
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - only woman’s pose changed, no style creep
    H9: not_fired - all concrete literals followed, subtle pose shift and gaze met
    H10: not_fired - source and instruction coherent and doable
- Human verdict: **fail**
  *human note*: 编辑生成的图的色调，尤其是男性肤色，比原图深

### 🟢→🔴  [pose_action] `pico_9601546a090810c1`

**Instruction**: Replace all the inner tubes with vibrant yellow inflatable kayaks, ensuring the kayaks are realistically textured and lit to match the bright outdoor daylight, with the people comfortably seated and holding paddles, maintaining the original relaxed composition on the river.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All inner tubes replaced with realistic yellow kayaks, paddles held, lighting and composition preserved exactly, no hard rule violations.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged between source and target
    H2: not_fired - no uniform-color padding or letterbox borders present
    H3: not_fired - no out-of-scope tone or sharpness changes outside kayaks and people
    H4: not_fired - no rescaling or framing changes; people size and positioning preserved
    H5: not_fired - faces of people preserved without drift, expressions consistent
    H6: not_fired - no obvious hand or limb deformations; fingers and joints anatomically plausible
    H7: not_fired - no loss or alteration of non-targeted objects; background and river intact
    H8: not_fired - style applied only to inner tubes replaced by kayaks; background and lighting unchanged
    H9: not_fired - all literal sub-clauses met: all tubes replaced, color vibrant yellow, kayaks textured realistically, people seated and holding paddles correctly
    H10: not_fired - source and instruction consistent and achievable
- Human verdict: **fail**
  *human note*: 所有人的肤色都明显变深了。男孩旁边的成年男子，还被删掉了。指令没有要求删掉这个人。

### 🟢→🔴  [pose_action] `pico_cdaa26172f3be0e0`

**Instruction**: Replace the wooden church pews with sleek, individual, dark metal chairs with subtle cushioned seating, ensuring the chairs are arranged in the same rows and maintain the current natural lighting and perspective, while preserving the people's positions and prayerful postures.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *Pews replaced exactly as instructed with matching chairs, preserving people and lighting; minor minor slight front chair cushion subtle detail difference does not impact compliance or preservation.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match with no visible cropping or extension
    H2: not_fired — no letterbox borders detected in target
    H3: not_fired — no out-of-scope global tone, contrast, or sharpness drift; background bricks and lighting consistent
    H4: not_fired — no out-of-scope rescale or reframing; people position and scale preserved
    H5: not_fired — no identity or facial drift on any person; faces unchanged
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects; handbag and people intact
    H8: not_fired — style transformation limited to chairs only, no other restyling
    H9: not_fired — literal replacement of wooden pews with dark metal chairs with cushions matches instruction fully
    H10: not_fired — source and instruction not defective or ambiguous
- Human verdict: **fail**
  *human note*: 1. 原图人物肤色偏红，编辑后图人物肤色偏暗偏黄。最左侧的2人尤其明显。2. 最左侧低头女士的大小比例不一样。3. 最左侧女士的包的大小和昌都变小了。被截断了。说明编辑模型没有理解透视和遮挡关系。

### 🟢→🔴  [stylize_preserve_id] `pico_04d7fb6bb5f47a6d`

**Instruction**: Transform the person in the foreground wearing the elaborate silver costume and face paint into a Pixar/Disney-like 3D animated character, featuring smooth, stylized silver skin, simplified yet expressive facial features with large, bright eyes, and a polished, exaggerated metallic sheen on the silver crown and collar, all rendered with soft, volumetric lighting and vibrant, clean colors, while retaining the original background with a slightly softened, complementary style.

- Claude verdict: **pass**, weighted=0.950
  - compliance=1.00, realism=0.90, preservation=0.90, technical=1.00
- Claude reason: *Pixar-style 3D character transformation applied precisely to foreground person with excellent preservation and technical quality; minor softening of background consistent with instruction.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size unchanged
    H2: not_fired — no uniform padding borders detected
    H3: not_fired — background and secondary subjects have consistent tone and saturation with minor softening as requested
    H4: not_fired — no out-of-scope rescaling or zoom; foreground subject size consistent
    H5: not_fired — non-target faces unaltered in identity and expression
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — all unrelated objects and people preserved
    H8: not_fired — stylization scoped only to the foreground subject as per instruction
    H9: not_fired — all literal sub-clauses met including stylized skin, large eyes, polished metallic sheen, soft volumetric lighting, background retention
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **fail**
  *human note*: 指令只要求改“the person in the foreground wearing the elaborate silver costume .....”，但是其他人物也被改了。

### 🟢→🔴  [stylize_preserve_id] `pico_31a4d0cea0b0f04f`

**Instruction**: Gently caricature the woman's profile by subtly exaggerating her nose and chin, slightly increasing their prominence and roundness, while meticulously preserving her natural skin tone, hair texture, and the overall soft lighting to ensure her identity is clearly recognizable.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Subtle nose and chin exaggeration applied precisely with no out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no uniform color padding borders present
    H3: not_fired - background and lighting consistent; no out-of-scope tone shift
    H4: not_fired - no rescaling, framing, or blur changes outside edit
    H5: not_fired - identity and face of woman preserved aside from nose/chin
    H6: not_fired - no hand or limb deformation noted
    H7: not_fired - all objects including plants and background intact
    H8: not_fired - style edit limited to nose and chin only
    H9: not_fired - subtle exaggeration instruction followed literally
    H10: not_fired - source and instruction valid and unambiguous
- Human verdict: **fail**
  *human note*: 指令要求“exaggerating her nose and chin”，但是编辑后的图把整个头也增大了，下巴的位置都不在一个水平线。没有严格遵循指令。

### 🟢→🔴  [stylize_preserve_id] `pico_3b37bc08a1589214`

**Instruction**: Convert the photo of the two smiling men in traditional attire to a comic book art style.

- Claude verdict: **pass**, weighted=0.945
  - compliance=1.00, realism=0.80, preservation=1.00, technical=0.90
- Claude reason: *The comic book style conversion is complete and precise, preserving identities and background, with only mild realism loss due to stylization.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio difference 4.7% within 5%, no explicit reframing requested but allowed for style transformation
    H2: not_fired — no uniform-color padding visible on edges
    H3: not_fired — no out-of-scope global tone/contrast/sharpness drift, background colors altered consistently with comic style
    H4: not_fired — no out-of-scope rescale or framing change, main subjects maintain size and framing
    H5: not_fired — facial identity and features preserved for both men despite stylization
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects; background elements preserved in stylized form
    H8: not_fired — style transformation scoped to entire image as per instruction, no style creep outside intended region
    H9: not_fired — no concrete literal miss, instruction is general style change only
    H10: not_fired — source and instruction are consistent and valid
- Human verdict: **fail**
  *human note*: 人物相对位置不对。右图两人的间隙更近了。作图更远一点

### 🟢→🔴  [stylize_preserve_id] `pico_48eba201a9e48443`

**Instruction**: Convert the man in the billboard playing guitar to 2D anime/manga style (identity-preserving)

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *The target precisely converts the billboard man's style to 2D anime/manga while preserving identity and all other image aspects; small mild realism deduction for slight anime stylization shading.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - no out-of-scope tone/contrast/sharpness shift, changes limited to targeted billboard figure
    H4: not_fired - no scaling or framing changes of main subject or background
    H5: not_fired - identity/facial features of non-targets unchanged
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - all non-target objects preserved
    H8: not_fired - style change scoped to billboard man only, no stage/environment restyle
    H9: not_fired - all literal sub-clauses about anime style and identity preservation met
    H10: not_fired - source and instruction coherent and complete
- Human verdict: **fail**
  *human note*: 1. 只改这个人物。其他部分不改。结果生成图把其他部分也改了。2. 生成图的纸杯相比原图要更加茂盛。3. 原图的人物立牌的角度，和生成图的任务立牌角度不一样。

### 🟢→🔴  [stylize_preserve_id] `pico_713a7b2205e2a6ac`

**Instruction**: Transform the two individuals in the yellow kayak into expressive, Pixar/Disney-style 3D animated characters, featuring simplified yet friendly facial structures, smooth, brightly colored clothing textures with soft, volumetric lighting, ensuring they maintain their interaction with the realistic kayak and water while appearing as if rendered in a high-quality animated film.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Perfect compliance with instruction transforming two individuals into Pixar/Disney style 3D characters, preserving all other elements unchanged, photorealism of surroundings maintained, and high technical quality.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no uniform padding borders detected
    H3: not_fired — background and secondary subjects show no out-of-scope tone or contrast changes
    H4: not_fired — no zoom, crop, or blur of main subject or background
    H5: not_fired — no identity or face drift outside the edit region since the two individuals are the edit targets
    H6: not_fired — no hand or limb deformation visible on the animated characters
    H7: not_fired — all non-target objects like kayak and whale preserved and unaltered
    H8: not_fired — restyling confined to the two individuals only, no style creep to background
    H9: not_fired — all literal attributes met (2 people, interaction retained, Pixar/Disney style features)
    H10: not_fired — source and instruction consistent and valid
- Human verdict: **fail**
  *human note*: 1. 图片比例不对。原图的皮划艇和人物那么小。生成图的比例也应该小。2. 原图的皮划艇和鲸鱼的距离很远。生成图的距离改得很近。指令并没有这样要求。

### 🟢→🔴  [stylize_preserve_id] `pico_7782c149344c7ce4`

**Instruction**: Convert the person eating pizza to Western comic cel-shaded style

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *The target successfully converts the person eating pizza to Western comic cel-shaded style with no out-of-scope changes, preserving all unrelated elements, and maintains plausible anatomy and lighting consistent with the style.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size consistent between source and target
    H2: not_fired — no uniform-color letterbox borders present in target
    H3: not_fired — global tone and contrast changes are confined to the person eating pizza, no out-of-scope saturation or sharpness shifts
    H4: not_fired — no rescaling or recropping of main subject; framing preserved; background and sticker sizes consistent
    H5: not_fired — no identity or face drift outside the edit region; only person eating pizza stylized
    H6: not_fired — no hand or limb deformation visible on any person
    H7: not_fired — all non-target objects (e.g. lemonade bottle, pillows) preserved with no alteration
    H8: not_fired — style transformation limited to the person eating pizza; stage and environment not restyled
    H9: not_fired — concrete literal aspects met; person eating pizza is cel-shaded in Western comic style as requested
    H10: not_fired — no defective source or ambiguous instruction detected
- Human verdict: **fail**
  *human note*: 只要求改人物风格。没要求改全图风格。但是全图的杯子、水瓶都被改了

### 🟢→🔴  [stylize_preserve_id] `pico_81a900e746d76ee5`

**Instruction**: Transform the person into a Pixar/Disney-style 3D animated character, exaggerating facial features with larger, more expressive eyes and a smoother jawline, rendering skin with a soft, uniform, and subtly glowing texture, stylizing hair into a sculpted, simplified form with a gentle sheen, and converting the chef's coat to a smooth, volumetric cartoon fabric while maintaining the white color and 'Daniel Campbell' text, all under soft, idealized lighting that enhances the 3D aesthetic without altering the background.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All specified edits to transform the subject into Pixar-style 3D character are done precisely; background and non-target elements are preserved; no anatomical or technical quality issues.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio matches closely, no visible crop or canvas change
    H2: not_fired - no letterbox or uniform-color padding is present
    H3: not_fired - background and secondary person lighting and color preserved, no out-of-scope tone or contrast drift
    H4: not_fired - no zoom, re-cropping, or blur changes outside instruction scope
    H5: not_fired - identity and face of secondary person unchanged, primary face changed only as instructed
    H6: not_fired - no hand or limb deformation, fingers anatomically plausible
    H7: not_fired - no loss or alteration of non-target objects, plate and background items intact
    H8: not_fired - stylization limited to the chef as instructed, background and secondary persons unchanged
    H9: not_fired - all literal edits present (eyes larger, smooth jawline, skin glowing, hair sculpted, coat white with text intact)
    H10: not_fired - source and instruction are clear and satisfiable
- Human verdict: **fail**
  *human note*: 指令只要求放大头部，没要求放大衣服，只改衣服的面料。所以衣服大小需要遵守原图。而原图和编辑后的图的围裙系带位置不一样，没有保留不被编辑的地方。可能原因是因为那盘子的手位置低了，或者整个人的身体被放大了，导致围裙的位置低了。

### 🟢→🔴  [stylize_preserve_id] `pico_8988f5ea706aa6f7`

**Instruction**: Transform the man in the image into a 2D anime/manga character, preserving his identity, facial expression, and pose; apply clean, distinct outlines to all features, stylize his eyes with anime proportions while retaining their original color, simplify his long hair and beard into flowing, shaded forms with stylized highlights, smooth his skin with cell-shaded highlights and shadows, and render his black jacket with simplified folds and textures, maintaining the peace sign pin, all while keeping the original background intact and applying a vibrant anime color palette.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; the vibrant anime stylization of the man perfectly follows all literal sub-clauses, preserves background and identity, and appears anatomically plausible with no distortions or unwanted artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged in background and subject framing
    H2: not_fired - no uniform-color letterbox borders observed
    H3: not_fired - background retains original lighting, no out-of-scope tone/contrast/sharpness drift detected
    H4: not_fired - no rescaling or zoom of subject, no background blur added
    H5: not_fired - subject identity, facial proportions, expression preserved despite stylization
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - all objects (peace pin, bushes, benches) preserved as in source
    H8: not_fired - stylization scoped only to subject, background unchanged
    H9: not_fired - instructed literal attributes (eye color, peace pin, hair shape, jacket folds, pose) all followed
    H10: not_fired - source image and instructions coherent and feasible
- Human verdict: **fail**
  *human note*: 原图人物眼睛是看向下的。编辑图的任务眼睛是看向镜头的。不一样。指令没有要求改眼神

### 🟢→🔴  [stylize_preserve_id] `pico_a61903fde04a411d`

**Instruction**: Convert the singing man in sunglasses to a Pixar/Disney-like 3D cartoon look

- Claude verdict: **pass**, weighted=0.930
  - compliance=1.00, realism=0.80, preservation=0.90, technical=1.00
- Claude reason: *The singing man is fully converted into a 3D cartoon style as requested, unrelated parts mostly preserved with minor global stylization spill, anatomy plausible with slight cartoon realism adjustment.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match closely with source
    H2: not_fired - no uniform-color padding borders observed
    H3: not_fired - global tone, contrast, and sharpness outside of singing man mostly preserved; only the singing man and close surroundings stylized
    H4: not_fired - no rescaling or zooming of the main subject; framing consistent with source
    H5: not_fired - faces of non-target people preserved without drift, no facial changes except the singing man as per instruction
    H6: not_fired - no hand or limb deformation observed; hands appear anatomically plausible
    H7: not_fired - no unrelated objects lost or altered; all secondary people, instruments, and props preserved
    H8: not_fired - style transformation scoped only to the singing man in sunglasses, others only minimally cartoonified preserving original look
    H9: not_fired - all concrete literal attributes from instruction satisfied (the singing man converted to Pixar/Disney 3D cartoon look)
    H10: not_fired - source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 指令要求只改唱歌的人，其他人没要求改。但是生成图把所有人都改了。

### 🟢→🔴  [stylize_preserve_id] `pico_a9fbecf1338bf290`

**Instruction**: Transform the person in the image into a vibrant 2D anime/manga style, preserving their exact facial features, blue eye color, blonde hair with brown roots, and light facial hair, using clean line art, cel-shaded coloring, expressive large eyes, simplified facial contours, and a stylized representation of their green and white cap, black sweater, and patterned scarf, ensuring their identity is perfectly maintained.

- Claude verdict: **pass**, weighted=0.940
  - compliance=1.00, realism=0.70, preservation=1.00, technical=1.00
- Claude reason: *All instruction aspects met with faithful stylization and preservation; slight realism score reduction due to 2D anime style but anatomically plausible.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match exactly
    H2: not_fired — no letterbox or uniform padding visible
    H3: not_fired — background and secondary person tone unchanged, only subject stylized
    H4: not_fired — no rescaling or cropping of subject, framing preserved
    H5: not_fired — facial features and proportions of main and secondary subject preserved
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — all objects in source preserved including earrings, scarf, cap
    H8: not_fired — style change localized to main person; secondary person and background unchanged
    H9: not_fired — all concrete literal elements (eye color, hair color/root, facial hair, clothing colors and patterns, facial features) faithfully maintained
    H10: not_fired — source and instruction consistent and fully satisfiable
- Human verdict: **fail**
  *human note*: 围巾的风格化描绘差异过大。原图的围巾纹理和图案与风格化后的图片差异较大

### 🟢→🔴  [stylize_preserve_id] `pico_abbc10e8bfe25320`

**Instruction**: Convert his broad, joyful smile to a comic book style illustration

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *The comic book style illustration effect is applied correctly on the broad smile with excellent preservation and realism.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size match closely with no cropping
    H2: not_fired — no letterbox or uniform-color padding observed
    H3: not_fired — global tone and contrast changed only within the comic-style effect scope on the subject and background consistent with style change
    H4: not_fired — no rescaling, zoom, or re-framing of the main subject or background
    H5: not_fired — identity and face unchanged besides comic style render; no facial feature or expression shifts beyond style
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — all background objects and secondary persons preserved
    H8: not_fired — style transformation is global and consistent with instruction, no out-of-scope restyling beyond intended comic effect
    H9: not_fired — the literal sub-clause of converting smile to comic style fulfilled, no concrete misses
    H10: not_fired — source and instruction consistent and non-contradictory
- Human verdict: **fail**
  *human note*: 指令只要求改这个人的微笑。其他没说要改

### 🟢→🔴  [stylize_preserve_id] `pico_d54fd0c523312796`

**Instruction**: Transform the male hiker in the red shirt, beige shorts, and hat into a 2D anime/manga style illustration, preserving his facial identity and body proportions, by applying crisp dark outlines, cel-shaded lighting with vibrant, slightly desaturated colors for his clothing and skin, and simplifying textile textures, while ensuring the mountainous background remains realistic and untouched.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *The edit perfectly applies a cel-shaded anime style to the male hiker only, preserving identity and proportions, keeping background untouched and realistic, with crisp outlines and correct anatomy; slight reduction in photorealism expected from stylization.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio unchanged and canvas size consistent
    H2: not_fired — no letterbox or padding detected
    H3: not_fired — background mountain and foliage colors and tones preserved, no global tone shift
    H4: not_fired — no zoom, recrop, rescale, or blur of subject or background
    H5: not_fired — facial identity and proportions preserved on edited subject
    H6: not_fired — no hand or limb deformations detected
    H7: not_fired — no unrelated object or background loss or alteration
    H8: not_fired — style change strictly scoped to main subject only
    H9: not_fired — all concrete literal instruction elements followed
    H10: not_fired — source and instruction fully compatible
- Human verdict: **fail**
  *human note*: 人物位置和比例变化了。这种比较小的人，模型做风格化经常会改人物位置和比例。但是指令里没有说要改比例和位置。

### 🟢→🔴  [stylize_symbolic] `pico_41616974372f10d2`

**Instruction**: Precisely cut out both individuals from the pool background, then apply a bold, clean white border approximately 5-10 pixels thick around their combined form, adding a subtle, soft black drop shadow to create a distinct sticker effect, while slightly blurring and desaturating the original background to make the sticker pop with enhanced color and contrast.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All aspects of the instruction are accurately executed with no hard rule violations; subjects are precisely cut out with a bold white border and subtle drop shadow, while the background is blurred and desaturated as requested.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas size match closely with no visible recrop
    H2: not_fired - no uniform letterbox padding detected on top/bottom or left/right
    H3: not_fired - background is blurred and desaturated per instruction, no out-of-scope tone or saturation increase on subjects
    H4: not_fired - main subjects are same size, no zoom or reframe; background blur applied as requested
    H5: not_fired - no identity or face changes outside intended cutout
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-targeted objects; both individuals fully present
    H8: not_fired - stylization limited to subjects' outlines and background blur as instructed
    H9: not_fired - concrete literal edits comply with instruction, border roughly 5-10px white with drop shadow; background blur and desaturation applied
    H10: not_fired - source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 1. 虽然指令要求”slightly blurring and desaturating the original background to make the sticker pop with enhanced color and contrast”，但是之前水里折射的躯干部分完全消失了。这是不应该的。2. 人物肤色都变先验了，指令并没有要求。3. 男性右侧的手臂是女性的，延伸到画面右下角。但是抠图没有抠对，只截取了一部分。这是错误的。

### 🟢→🔴  [stylize_symbolic] `pico_44af0b7852f44e32`

**Instruction**: Transform all human figures in the image into realistic LEGO minifigures, meticulously rendering their unique saree colors and intricate patterns, including orange/red stripes, olive green floral, black/orange elephant motifs, red/yellow floral, and light blue with white designs, while accurately depicting their darker skin tones, hair, bindis, and bangles, all seamlessly integrated into the original realistic environment with consistent lighting and shadows.

- Claude verdict: **pass**, weighted=0.990
  - compliance=1.00, realism=0.95, preservation=1.00, technical=1.00
- Claude reason: *All instruction elements for realistic LEGO minifigure conversion with detailed saree patterns and skin tones are meticulously met; background and environment unchanged maintaining realism and preservation.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged from source
    H2: not_fired — no letterbox borders present in target
    H3: not_fired — no out-of-scope global tone, contrast, or sharpness drift; environment and background consistent
    H4: not_fired — no out-of-scope rescale or framing changes; figures occupy comparable space
    H5: not_fired — faces changed as instructed, no unintended face drift on secondary individuals
    H6: not_fired — no hand or limb deformation on LEGO minifigure forms
    H7: not_fired — no loss or alteration of non-targeted objects or background elements
    H8: not_fired — style transformation scope limited to human figures only, background unchanged
    H9: not_fired — all literal sub-clauses present: saree colors/patterns, skin tone, hair, bindis, bangles accurately reflected
    H10: not_fired — instruction compatible with source content and elements present
- Human verdict: **fail**
  *human note*: 1. 编辑图过于程式化地绘制莎丽。原图里5个人的莎丽穿法不一样，覆盖的关系不一样。生成图里体现不出来。2. 指令要求保留人脸上的额饰品和手镯，虽然生成图里额头上都有红点，但是原图额头不仅仅有红点，有的还有竖线。生成图里没有保留竖线和手镯。

### 🟢→🔴  [stylize_symbolic] `pico_61a8ec4eac1cea2b`

**Instruction**: Transform the main statue of the woman into a Funko-Pop–style toy figure

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *Main statue transformed accurately into Funko-Pop style; no out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size preserved
    H2: not_fired — no letterbox or uniform padding added
    H3: not_fired — no out-of-scope tone/contrast/sharpness change outside main statue
    H4: not_fired — no zoom, recrop, or background blur applied
    H5: not_fired — secondary statue's face and features unchanged
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of other objects or people
    H8: not_fired — style change confined to main statue only
    H9: not_fired — literal instruction to transform main statue to Funko-Pop style is met
    H10: not_fired — source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 雕塑的视角比较高，拍摄视角是仰视。但是乐高人看不出是仰视。如果改一下仰视视角会比较好

### 🟢→🔴  [stylize_symbolic] `pico_9916483a3c4066eb`

**Instruction**: Transform their Simpsonized environment and clothing to a 1980s retro style.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; edit fully complies with instruction and preserves unrelated elements with high realism and technical quality.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas preserved
    H2: not_fired - no letterbox borders present
    H3: not_fired - tone shift consistent with Simpsonization and retro style, no out-of-scope global contrast or saturation drift
    H4: not_fired - no zoom or rescaling beyond source framing
    H5: not_fired - identity and facial features preserved as Simpsonized style
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of unrelated objects, background structure intact
    H8: not_fired - style change scoped to environment and clothing only, no unrelated elements restyled
    H9: not_fired - concrete sub-clauses of 1980s retro look applied appropriately
    H10: not_fired - source and instruction coherent and valid
- Human verdict: **fail**
  *human note*: 这个例子有问题。原图就是1980年的。而生成图反而是辛普森风格。要检查这类例子，挑出来删掉。这类例子的典型就是编辑的原图更像是现在的生成图 + 编辑指令 --> 原图。这种是错误的case。

### 🟢→🔴  [stylize_symbolic] `pico_b87b1de12d5a5459`

**Instruction**: Transform the person playing the red guitar into a LEGO minifigure

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Instruction fully satisfied with detailed LEGO minifigure transformation; no out-of-scope changes.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox or color padding visible
    H3: not_fired - background tone, saturation and lighting consistent outside edit region
    H4: not_fired - no zoom or rescale of main subject without instruction
    H5: not_fired - no identity or face drift on other people, specifically the musician is entirely restyled but consistent
    H6: not_fired - no hand or limb deformation on lego minifigure or other parts
    H7: not_fired - no loss or alteration of non-targeted objects (background objects like clock and shelf unchanged)
    H8: not_fired - style transformation scoped only to person with red guitar; background and other elements remain natural
    H9: not_fired - literal sub-clauses met: person transformed into LEGO minifigure while holding same red guitar
    H10: not_fired - source image can satisfy instruction; no contradictions or defects
- Human verdict: **fail**
  *human note*: 乐高人的格子衫、内搭和牛仔裤颜色不太一样。背景不应该改变，尤其是窗帘、规则上的台灯。指令没有要求改这些

### 🟢→🔴  [stylize_symbolic] `pico_c89df81de32091d3`

**Instruction**: Transform only the baseball batter in the blue uniform into a detailed, black line-art ink sketch, maintaining sharp, clean lines for his silhouette, uniform folds, and facial features, while preserving the original photographic realism, colors, and textures of the baseball field, umpire, catcher, and the stadium background.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed. The batter is transformed into a detailed black ink sketch with clean lines, with perfect preservation of the rest of the scene in original photographic realism and colors.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas matches exactly, no recrop detected.
    H2: not_fired — no letterbox borders present in target.
    H3: not_fired — background, catcher, umpire, and stadium colors/tone preserved without added saturation or contrast.
    H4: not_fired — no zoom, rescale, or background blur applied; all framing consistent with source.
    H5: not_fired — faces of the catcher and umpire are unchanged; no identity or facial shifts outside batter.
    H6: not_fired — hands and limbs anatomically correct and consistent.
    H7: not_fired — no loss or alteration of non-target objects; catcher, umpire, crowd fully intact.
    H8: not_fired — style transformation constrained to batter only; rest of scene unchanged.
    H9: not_fired — the literal condition of black line-art ink sketch applied only to batter, no sub-clause missed.
    H10: not_fired — instruction is coherent and source image is sufficient for edit.
- Human verdict: **fail**
  *human note*: 这个例子也挺好。主要就是改中间的棒球运动员。但是水墨画风格把这个人脚底的影子也给改了，这是不应该改的。其余位置保留得很好。但是全图的色调变深了，前景中的最右侧黑衣服人的手臂可以看出来。阴影影子也变了，从前景中右侧第二个人的裤子上的阴影可以看出来。全图经过了锐化，导致和原图的质感不太一样，尤其在远方房子的房顶的瓦和栏杆的纹理尤其明显。

### 🟢→🔴  [stylize_symbolic] `pico_e1302e8acf15af6a`

**Instruction**: Convert the two reflected people into a detailed line-art ink sketch

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Detailed line-art conversion of two reflected people perfectly applied with full preservation of background and no out-of-scope changes.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas appear unchanged
    H2: not_fired - no letterbox borders detected
    H3: not_fired - global tone and contrast shifts are within scope as line-art style only affects the two reflected people
    H4: not_fired - no rescaling, zoom, or background blur detected
    H5: not_fired - no identity or facial drift outside the two reflected people
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-targeted objects like benches or lamp posts
    H8: not_fired - style transformation is scoped to the two reflected people as instructed, background line work preserves structure
    H9: not_fired - instruction to convert two reflected people to detailed line-art is met literally
    H10: not_fired - source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 生成的图，看不出是倒影

### 🟢→🔴  [stylize_symbolic] `pico_ea7bc70c1de32a78`

**Instruction**: Replace the person lying on the ground with a LEGO minifigure, accurately replicating their current pose and camouflage pattern, but rendered with the characteristic smooth, matte plastic texture and simplified, blocky form of a standard LEGO figure, ensuring the minifigure's colors and shadows are consistent with the ambient lighting of the original scene.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; the LEGO replacement matches pose and camouflage with consistent lighting; unrelated parts preserved; minor realism slight from blocky LEGO form is acceptable.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — background and secondary subjects unchanged in tone and contrast
    H4: not_fired — no rescaling or zooming of main subjects beyond instruction
    H5: not_fired — faces of non-target soldiers unchanged
    H6: not_fired — no visible limb deformation on minifigure or others
    H7: not_fired — no loss of unrelated persons or objects
    H8: not_fired — style change restricted to the target person replaced with LEGO minifigure
    H9: not_fired — pose and camouflage pattern faithfully replicated with LEGO form
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: 这个例子很好。生成图错的很明显。指令要求“accurately replicating their current pose”，这个人平躺在地上，腿岔开，左手放在脸上或者眼睛上，面部朝上。但是生成的乐高人，面朝镜头。左手散落在左边。

### 🟢→🔴  [stylize_symbolic] `pico_f7dc52600d1119a2`

**Instruction**: Transform the person into a Funko-Pop–style toy figure, featuring an exaggeratedly large head, small cylindrical body, simplified black dot eyes, and blocky blonde hair, while retaining the red jacket and green skis but rendered with a smooth, matte vinyl texture, all within the dynamic snow-splashing action of the original image, ensuring consistent lighting that highlights the toy's plastic sheen.

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *All instruction points met with accurate Funko-Pop style transformation; background and non-edited elements perfectly preserved; slight realism deduction for stylized toy look but consistent with instruction.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox border detected
    H3: not_fired — background tone and lighting consistent, no out-of-scope changes
    H4: not_fired — no out-of-scope rescaling or re-cropping
    H5: not_fired — no identity or face drift on non-target areas (subject face replaced but per instruction)
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — no loss or alteration of non-targeted objects like skis or snow
    H8: not_fired — style transformation scoped only to person as instructed
    H9: not_fired — all concrete literal sub-clauses met (exaggerated head, blocky hair, eyes, jacket color, skis, texture and lighting)
    H10: not_fired — instruction and source consistent and clear
- Human verdict: **fail**
  *human note*: 小的圆柱体的身体，编辑后的图看不出来诶。应该是细长圆柱体吧？身体要再细一些

### 🟢→🔴  [stylize_symbolic] `pico_fff4a0734912aca0`

**Instruction**: Transform the person in the image into a Funko-Pop–style toy figure, featuring an oversized, rounded head with large, black, button-like eyes, simplified facial features, a slightly rigid posture, and a smooth, matte plastic texture, while stylizing his current attire (black jacket, blue jeans, blue sneakers, and patterned scarf) and the items he holds (coffee cup and food tray) to match the toy aesthetic, ensuring the figure stands naturally within the original street scene and lighting.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; the main subject is fully transformed into a Funko-Pop style with accurate attire and props; background and other elements unchanged; image is sharp and realistic within the stylized edit.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox or uniform padding visible
    H3: not_fired — background tone, contrast, saturation preserved
    H4: not_fired — no zoom, rescale, or framing changes; scale consistent
    H5: not_fired — no face drift outside edited person (only main person altered)
    H6: not_fired — no hand or limb deformations detected
    H7: not_fired — all non-target objects (pram, background people) intact
    H8: not_fired — stylization scope limited to main person and held items only
    H9: not_fired — all literal attribute changes accurate and present
    H10: not_fired — source and instruction coherent and valid
- Human verdict: **fail**
  *human note*: 生成图的儿童车、楼房街景颜色相比于原图都加深了。这些信息没有保留住。而且儿童车变小了。尺寸也没有保留住。

### Claude=FAIL, human=PASS  (14 cases — Claude too strict)

### 🔴→🟢  [body_edit] `gie_4f6bee4253d13eef`

**Instruction**: Replace the pink wall background with a plain white wall. Change the nail polish color of the hand to bright red. Add a text label reading 'Artistic Exhibit' in the top-right corner.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: background wall color and global tone altered beyond instruction scope*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — no aspect-ratio or canvas change detected
    H2: not_fired — no letterbox or uniform padding borders detected
    H3: fired — out-of-scope tone shift on wall from pink to white changing global lighting tone
    H4: not_fired — no rescaling, zoom, or blur detected
    H5: not_fired — no identity or face drift detected
    H6: not_fired — no hand/limb deformation detected
    H7: not_fired — no loss or alteration of non-targeted objects detected
    H8: not_fired — no style creep beyond requested background and text label
    H9: not_fired — all concrete attributes of the instruction present (red nails, white wall, text label)
    H10: not_fired — source and instruction are valid
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_b40e13050169eec2`

**Instruction**: Alter the hand holding the rose to appear larger and with a more pronounced ring on the finger; remove the additional roses in the background.

- Claude verdict: **fail**, weighted=0.700
  - compliance=1.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H7: loss of a background rose (bottom left corner) which was not a part of the additional roses to be removed per instruction*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas appear consistent
    H2: not_fired - no uniform-color padding borders visible
    H3: not_fired - background tone, contrast, and sharpness preserved outside edit zone
    H4: not_fired - no zoom, no reframe, subject size consistent, no background blur
    H5: not_fired - face identity and features unchanged outside hand edit
    H6: not_fired - hand anatomy correct, no digit or joint distortions
    H7: fired - background roses removed though instruction asked removal of additional roses only, but one rose near bottom left corner is fully removed (partial in source), thus loss outside specified background
    H8: not_fired - style restricted to hand and rose, no restyling of stage or clothing
    H9: not_fired - all literal subclauses on hand size, ring, and rose removal seem met
    H10: not_fired - source and instruction consistent
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_c01e3ad70c07dd08`

**Instruction**: Remove a hand holding the hedgehog from below.

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H7: the hand holding the hedgehog was removed as requested; H9: instruction literal hand removal met, no other misses*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone, contrast, or sharpness drift
    H4: not_fired — no out-of-scope rescaling, framing, or blur
    H5: not_fired — no identity or face drift outside the edit region
    H6: not_fired — no hand or limb deformation visible
    H7: fired — hand holding hedgehog removed though instruction did not request removal
    H8: not_fired — no style scope creep observed
    H9: fired — literal miss; instruction required hand removal, but entire hand removed (correct), no other concrete misses
    H10: not_fired — source and instruction are unambiguous and complete
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `pico_a1144140c4123496`

**Instruction**: Remove the ice cream cone from the hand

- Claude verdict: **fail**, weighted=0.700
  - compliance=1.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H7: flower pot behind hand missing though instruction only asked to remove ice cream cone; preservation violated*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox padding added
    H3: not_fired - no global tone, contrast or sharpness change outside edit
    H4: not_fired - no zoom, crop or blur of background or subject
    H5: not_fired - identity and face preserved with no visible drift
    H6: not_fired - no hand or finger deformities observed
    H7: fired - flower pot behind hand is missing in TARGET but instruction did not request its removal
    H8: not_fired - style consistent in background and subjects
    H9: not_fired - literal instruction fulfilled, no concrete attribute violation
    H10: not_fired - source and instruction appear valid
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_c1ad0c3e858f2b13`

**Instruction**: Zoom in further on his expressive face

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio changed by more than 5% without explicit allowance in instruction*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — aspect ratio differs by 13.1% with zoom-in instruction
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no out-of-scope tone or contrast changes detected
    H4: not_fired — zoom-in requested, rescale consistent with instruction
    H5: not_fired — face identity of non-edit targets preserved
    H6: not_fired — no hand or limb deformation seen
    H7: not_fired — unrelated objects preserved
    H8: not_fired — no style scope creep outside face region
    H9: not_fired — literal sub-clauses (zoom-in on face) met
    H10: not_fired — source not defective, instruction not ambiguous
- Human verdict: **pass**

### 🔴→🟢  [hair_edit] `gie_3aafc72e8cb2ca06`

**Instruction**: Change the hair color to platinum blonde, replace the background with a beach scene, and add the text 'Vacation Vibes' in a scripted font above the subject.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: background tone and color changed beyond instruction; H8: background style creep beyond subject hair and text*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — background changed to bright beach, instruction did not request tone shift
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: fired — background restyled beyond the subject and hair color change
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [identity_swap] `gie_195d0833dced1c21`

**Instruction**: Place the character in an industrial factory-themed background, introduce a worn, rusty metal texture to their shoulder armor, and add a metallic staff in their hands.

- Claude verdict: **fail**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *H1: target aspect ratio changed by 6.3% without reframing permission in instruction*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — target aspect ratio 1.250 vs source 1.333, difference 6.3% without instruction allowing reframing
    H2: not_fired — no letterbox borders detected in target image
    H3: not_fired — background tone and saturation altered as per instruction, no out-of-scope global tone drift
    H4: not_fired — no zoom, crop, or subject rescaling beyond instruction
    H5: not_fired — no identity or face drift outside edit region detected
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no non-targeted objects lost or altered
    H8: not_fired — style changes limited to character and background as instructed
    H9: not_fired — all concrete literal attributes met (factory background, rusty shoulder, metallic staff)
    H10: not_fired — source and instruction not defective or ambiguous
- Human verdict: **pass**
  *human note*: 图片尺寸不一致。添加的内容需要显示出手。原图没有手，所以图片的高要加高一些。比例调整也可以接受

### 🔴→🟢  [identity_swap] `gie_3543d7eac5adfa97`

**Instruction**: The astronaut has been reimagined in a steampunk style for the right side of the diptych. The pose of the astronaut is identical to the left image, maintaining the dynamic sense of movement. However, the spacesuit has been transformed into a Victorian-era outfit with brass fittings, intricate patterns, and steampunk accessories, including gears and steam-powered elements. The helmet has been replaced with a steampunk gas mask and top hat, and the background now features a fantastical steampunk space filled with gears, cogs, and steam clouds, creating an otherworldly atmosphere.

- Claude verdict: **fail**, weighted=0.680
  - compliance=1.00, realism=0.90, preservation=0.00, technical=1.00
- Claude reason: *H3: out-of-scope global tone and contrast shift in background and lighting beyond astronaut subject as it now has a richly colored steampunk environment, violating the no global tone drift rule.*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio between source and target similar, no unexpected cropping or canvas changes
    H2: not_fired - no letterbox or uniform color padding visible on target
    H3: fired - entire background and astronaut lighting/color changed to rich steampunk tones, stronger saturation and contrast outside just the astronaut subject
    H4: not_fired - no zoom, rescaling or blurring of astronaut subject; pose and framing consistent
    H5: not_fired - single astronaut subject face intentionally re-styled as instructed, no presence of other faces to check
    H6: not_fired - hands and limbs anatomically plausible without deformity
    H7: not_fired - no unrelated objects missing or altered since source is one subject and background space
    H8: not_fired - restyling scoped to astronaut and background as instructed; no out-of-scope restyling of other elements
    H9: not_fired - all concrete literal sub-clauses about style, pose, background elements appear met
    H10: not_fired - source and instruction consistent and non-contradictory
- Human verdict: **pass**

### 🔴→🟢  [identity_swap] `gie_4b352952462980f6`

**Instruction**: Replace the ladder with a stone tower staircase and relocate the knight to the top of it. Change the background to a medieval castle.

- Claude verdict: **fail**, weighted=0.820
  - compliance=1.00, realism=1.00, preservation=0.40, technical=1.00
- Claude reason: *H4: subject rescaled and relocated with changed framing not requested by the instruction*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas size visually consistent
    H2: not_fired - no letterbox or uniform-color padding observed
    H3: not_fired - no out-of-scope global tone / contrast / sharpness changes; edits localized
    H4: fired - subject resized and relocated to top of stone stairs, zoom and framing changed without instruction
    H5: not_fired - knight's face and identity consistent, no unintended drift on other faces
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no unrelated object was lost or altered without instruction
    H8: not_fired - style scope limited to ladder, knight, and background as instructed
    H9: not_fired - all literal sub-clauses (ladder replaced by stone stairs, knight relocated, background castle) met
    H10: not_fired - source and instruction are not defective
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_0a2c34506e1a05f9`

**Instruction**: remove the woman, change the season from autumn to spring with cherry blossoms, and add a basket of flowers on the bench

- Claude verdict: **fail**, weighted=0.910
  - compliance=1.00, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *H4: main subject removed and bench replaced with flower basket, altering framing and content beyond scaling or crop*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired - source and target ratios closely matching, no canvas change
    H2: not_fired - no letterbox borders detected
    H3: not_fired - seasonal color change (autumn to spring with cherry blossoms) is in-scope and consistent
    H4: fired - the main subject (the woman) is removed but replaced by an empty bench with a flower basket, this constitutes a framing and content change; no zoom or scale, but removal of a main subject and background replaced
    H5: not_fired - no face or identity drift because the woman was removed as instructed
    H6: not_fired - no hand or limb deformation detected
    H7: not_fired - no unrelated object lost; bench remains, no objects missing besides the removed woman
    H8: not_fired - style change limited to season and removed figure, no out-of-scope stylization
    H9: not_fired - literal attributes correctly reflected (woman removed, season changed, basket added)
    H10: not_fired - instruction and source are valid and internally consistent
- Human verdict: **pass**

### 🔴→🟢  [other_human] `pico_5e67fc2c67878e22`

**Instruction**: Further zoom in on the woman in the wheelchair at the podium

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: target aspect ratio changed by more than 5% without explicit 'zoom' allowance in instruction*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — target aspect ratio differs by 16.1% without explicit allowance for reframing or zoom
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `gie_387421373eb4cf24`

**Instruction**: Set the background to a deep space scene, add a small spaceship in the distant background, and tilt the astronaut helmet to face the spaceship.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio changed by 28.5% without reframing permission in instruction*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — target aspect ratio shifted 28.5%, no reframing allowed in instruction
    H2: not_fired — no letterbox borders visible on target
    H3: not_fired — no out-of-scope global tone/contrast/sharpness changes outside edit zone
    H4: not_fired — no out-of-scope rescaling or blur, main subject size consistent in frame
    H5: not_fired — astronaut face identity and expression preserved
    H6: not_fired — no hand/limb deformation visible
    H7: not_fired — no loss of secondary objects besides background change as instructed
    H8: not_fired — style scope limited to background and helmet, no creep
    H9: not_fired — literal sub-clauses met: background is deep space, small ship added, helmet tilted
    H10: not_fired — source and instruction consistent and valid
- Human verdict: **pass**
  *human note*: 这个图其实可以不改画幅就改成功的。改画幅不是必须的

### 🔴→🟢  [pose_action] `gie_459191c73438331d`

**Instruction**: Transform the traditional room into a workspace with a computer setup, and change the person's activity from knitting to working on a digital design.

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H4: subject and scene rescaled and recropped without instruction; H7/H8: original background and objects replaced, style and scene scope overstepped*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas size closely match
    H2: not_fired - no uniform color letterboxing or padding present
    H3: not_fired - tone, contrast, and sharpness changes limited to edited areas, background tone is neutral and consistent
    H4: fired - clear out-of-scope rescale/framing; subject zoomed in and recropped into a completely different setting without instruction to do so
    H5: not_fired - face identity and expression preserved
    H6: not_fired - no deformities to hands or limbs observed
    H7: fired - loss of non-targeted objects; entire background and surrounding context replaced, original objects gone without instruction
    H8: fired - style and scene completely changed from traditional to modern workspace, goes beyond scoped edits
    H9: not_fired - no concrete literal sub-clause visibly missed from the instruction
    H10: not_fired - source and instruction reasonable and consistent
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `gie_e19c2f2717cb367d`

**Instruction**: superimpose the subject onto a vibrant and colorful street food market scene, filled with various food stalls, other chefs at work, and an array of hanging decorations and lights, creating a lively atmosphere around the chef who now appears to be walking away from the viewer into the market.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio changed by more than 5% without explicit instruction allowing reframing*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — aspect ratio changed from 1.50 to 1.25 without explicit reframing instruction
    H2: not_fired — no letterbox borders visible in target
    H3: not_fired — no out-of-scope global tone/contrast/sharpness drift, background environment appropriately vibrant as per instruction
    H4: not_fired — no unauthorized rescaling or blur outside the edit area
    H5: not_fired — no identity or face drift observable, subject fully changed pose as per instruction
    H6: not_fired — no hand or limb deformation
    H7: not_fired — no loss or alteration of non-target objects; scene added as instructed
    H8: not_fired — style transformation scoped correctly to whole new background and chef pose
    H9: not_fired — all concrete literal sub-clauses met (subject superimposed, walking away, lively market scene with food stalls and chefs)
    H10: not_fired — source and instruction consistent and satisfiable
- Human verdict: **pass**


================================

## Output

Write the full new rubric below the line. It should be saved to
`rubrics/round2.md` and re-judged on the same image set
(or a superset) to verify agreement improvement.

----
