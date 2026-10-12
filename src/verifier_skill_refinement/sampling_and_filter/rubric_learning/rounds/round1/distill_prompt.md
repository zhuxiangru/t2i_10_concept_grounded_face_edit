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


### `agreement_metrics` (rounds/round1/agreement.json)

```json
{
  "rubric": "round1_pil_aspect",
  "n": 119,
  "agree": 65,
  "agreement_pct": 54.6,
  "confusion": {
    "claude_pass_human_pass": 50,
    "claude_pass_human_fail": 43,
    "claude_fail_human_pass": 11,
    "claude_fail_human_fail": 15
  },
  "claude_pass_rate": 78.2,
  "human_pass_rate": 51.3,
  "per_op": {
    "accessory_edit": {
      "n": 9,
      "agree": 7,
      "claude_pass": 6,
      "human_pass": 6
    },
    "age_gender": {
      "n": 10,
      "agree": 7,
      "claude_pass": 10,
      "human_pass": 7
    },
    "body_edit": {
      "n": 10,
      "agree": 8,
      "claude_pass": 9,
      "human_pass": 7
    },
    "clothing_edit": {
      "n": 10,
      "agree": 6,
      "claude_pass": 8,
      "human_pass": 4
    },
    "face_edit": {
      "n": 10,
      "agree": 3,
      "claude_pass": 8,
      "human_pass": 5
    },
    "hair_edit": {
      "n": 10,
      "agree": 4,
      "claude_pass": 7,
      "human_pass": 3
    },
    "identity_swap": {
      "n": 10,
      "agree": 5,
      "claude_pass": 7,
      "human_pass": 2
    },
    "multi_person_edit": {
      "n": 10,
      "agree": 8,
      "claude_pass": 9,
      "human_pass": 7
    },
    "other_human": {
      "n": 10,
      "agree": 1,
      "claude_pass": 9,
      "human_pass": 2
    },
    "pose_action": {
      "n": 10,
      "agree": 5,
      "claude_pass": 5,
      "human_pass": 8
    },
    "stylize_preserve_id": {
      "n": 10,
      "agree": 4,
      "claude_pass": 7,
      "human_pass": 3
    },
    "stylize_symbolic": {
      "n": 10,
      "agree": 7,
      "claude_pass": 8,
      "human_pass": 7
    }
  }
}
```

### `diff_report` (rounds/round1/diff_report.md)

# Diff Report — round1_pil_aspect

Total annotated: **119**  (skips excluded)
Agreement: **54.6%** (65/119)
Claude pass rate: 78.2%   Human pass rate: 51.3%

## Confusion matrix

|              | Human=PASS | Human=FAIL |
|---|---:|---:|
| Claude=PASS | 50 | 43 **(too lenient)** |
| Claude=FAIL | 11 **(too strict)** | 15 |

## Per-op

| op | n | Claude pass | Human pass | agree |
|---|---:|---:|---:|---:|
| accessory_edit | 9 | 6 | 6 | 7 |
| age_gender | 10 | 10 | 7 | 7 |
| body_edit | 10 | 9 | 7 | 8 |
| clothing_edit | 10 | 8 | 4 | 6 |
| face_edit | 10 | 8 | 5 | 3 |
| hair_edit | 10 | 7 | 3 | 4 |
| identity_swap | 10 | 7 | 2 | 5 |
| multi_person_edit | 10 | 9 | 7 | 8 |
| other_human | 10 | 9 | 2 | 1 |
| pose_action | 10 | 5 | 8 | 5 |
| stylize_preserve_id | 10 | 7 | 3 | 4 |
| stylize_symbolic | 10 | 8 | 7 | 7 |

## Disagreement cases

### Claude=PASS, human=FAIL  (43 cases — Claude too lenient)

### 🟢→🔴  [accessory_edit] `gie_68c4d9962008ffeb`

**Instruction**: Replace the graffiti background with a vibrant abstract art mural, replace the sunglasses with mirrored aviator-style ones, and change the clothing colors to a purple and black palette.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All instruction elements are applied correctly with no preservation or realism issues.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas appear consistent with no re-cropping
    H2: not_fired — no letterbox or uniform-color padding on edges
    H3: not_fired — background tone changed as per instruction (allowed); no out-of-scope tone changes on other areas
    H4: not_fired — no zoom-in or rescaling of subject or background outside instruction
    H5: not_fired — face identity and features consistent, no drift
    H6: not_fired — hands and limbs anatomically correct, no distortion
    H7: not_fired — no loss or alteration of non-target objects beyond background and sunglasses/clothing changed as instructed
    H8: not_fired — style-transformation confined to background, sunglasses, and clothing as instructed; no unrelated style creep
    H9: not_fired — all literal sub-clauses met (background replaced with vibrant abstract mural, sunglasses changed to mirrored aviators, clothing changed to purple/black palette)
    H10: not_fired — source and instruction are clear and consistent
- Human verdict: **fail**
  *human note*: 太阳镜的位置不对

### 🟢→🔴  [age_gender] `pico_8daa810b4aa7c8c1`

**Instruction**: Transform the young boy and girl into adults in their late 20s to early 30s, updating the man's attire to a sharp, modern dark suit with a contemporary tie and the woman's attire to an elegant, flowing midi-length dress in a jewel tone, ensuring their facial features, hairstyles, and postures naturally reflect their new age while seamlessly integrating with the original lighting and environment.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *Instruction fully executed with natural aging and clothing updates; preservation minor slight color shift in lighting but does not alter scene; anatomically and technically sound.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas consistent between source and target
    H2: not_fired - no letterbox borders present on target
    H3: not_fired - background foliage, sky, and lighting consistent without out-of-scope tone/contrast changes
    H4: not_fired - no zoom, crop, blur or rescale outside instruction scope
    H5: not_fired - face and identity of both subjects changed only as instructed with no unrelated face drift
    H6: not_fired - hands and limbs anatomically correct, no deformation observed
    H7: not_fired - all original objects preserved, no unexpected loss
    H8: not_fired - style changes scoped only to the boy and girl, background and environment unchanged
    H9: not_fired - all concrete literal clauses met (age transformation, clothing and posture updates)
    H10: not_fired - no defects or ambiguous instructions or source issues
- Human verdict: **fail**
  *human note*: 后面植被的纹理、远处灌木的稀疏程度都变化了。引入额外加深和锐化了。

### 🟢→🔴  [age_gender] `pico_d302cf94638bdeff`

**Instruction**: Transform the person in the image into an adult male, replacing the reddish-brown hair bun with a short, neat dark brown haircut, adjusting the visible neck and arm contours to appear more masculine, and subtly altering the texture of the visible skin to reflect a male, while preserving the original lighting, the intimate pose with the dog, and the overall background details.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; edit fully complies with instruction, preserves scene, realistic, and artifact-free.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders detected
    H3: not_fired - background, lighting, secondary subjects preserved with no out-of-scope tonal changes
    H4: not_fired - no zoom, no rescale, framing consistent
    H5: not_fired - no face drift outside edit region; dog and background unchanged
    H6: not_fired - no visible hand or limb deformation
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - style changes confined to target person only
    H9: not_fired - all concrete attributes of edit instruction met, including haircut, skin texture, and neck/arm contours
    H10: not_fired - source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 小狗的面部颜色有点色差。引入额外色彩加深了

### 🟢→🔴  [age_gender] `pico_feb1dc666a823f81`

**Instruction**: Transform the standing woman into a young man with short, dark hair and casual attire, the older seated woman into a middle-aged man with a neatly trimmed beard and a relaxed posture, and the younger seated woman into a teenage girl with long, wavy hair and modern casual clothing, ensuring all new subjects have realistic skin textures, appropriate lighting, and natural expressions that maintain the original interaction and scene composition.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested transformations correctly applied with no violations or quality issues.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match exactly
    H2: not_fired — no letterbox borders or padding visible
    H3: not_fired — no out-of-scope global tone, contrast, or sharpness changes; background and secondary subjects consistent
    H4: not_fired — no rescaling or zooming of subjects; framing preserved
    H5: not_fired — no identity or face drift outside the targeted edits; unrelated elements maintained
    H6: not_fired — no hand or limb deformations visible; anatomy plausible
    H7: not_fired — all original non-target objects and structural elements preserved
    H8: not_fired — style transformation scoped only to targeted people, no environment restyling
    H9: not_fired — all concrete literal sub-clauses (gender, hair style, age, attire, skin texture, lighting, expressions, interaction composition) correctly applied
    H10: not_fired — source is well-defined and instruction is clear
- Human verdict: **fail**
  *human note*: 桌面的光线从黄色变为浅土黄色，这是有点不对劲的。引入额外加深了

### 🟢→🔴  [body_edit] `gie_3e089032b56140d6`

**Instruction**: Reduce the muscular definition on the subject's arms to make them appear less prominent.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Muscular definition on arms visibly reduced as instructed with no other changes or defects*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio similar, no recrop
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no global tone, contrast, or saturation drift outside arms
    H4: not_fired — no zoom, scale, or framing change
    H5: not_fired — no identity or face drift observed
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss of non-target objects
    H8: not_fired — no style scope creep beyond arms
    H9: not_fired — instruction literal attribute (muscle definition reduced) met
    H10: not_fired — source and instruction coherent
- Human verdict: **fail**
  *human note*: 人面部变瘦了。脸上的高光变弱了。指令只要求改手臂肌肉

### 🟢→🔴  [body_edit] `gie_3e8782ca3ecfe9b1`

**Instruction**: Create a vivid fiery scene as the background, transform the subject's skin texture to appear molten and glowing, and add chains drooped over the subject's shoulders.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All requested edits applied precisely without errors or out-of-scope changes.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio consistent, no canvas crop/extension visible
    H2: not_fired - no letterbox or uniform-color padding on edges
    H3: not_fired - global tone changes are in-scope as instruction asked vivid fiery background and molten skin
    H4: not_fired - no out-of-scope rescaling or framing change; subject size consistent
    H5: not_fired - identity and face preserved outside the edits
    H6: not_fired - no visible hand or limb deformation
    H7: not_fired - no non-target objects lost or altered unexpectedly
    H8: not_fired - style transformation limited to background and subject as instructed
    H9: not_fired - all literal sub-clauses met: fiery background, molten glowing skin texture, chains over shoulders
    H10: not_fired - source and instruction coherent and feasible
- Human verdict: **fail**
  *human note*: 蜡烛不见了，弄丢了蜡烛。其他改的很好。

### 🟢→🔴  [clothing_edit] `gie_2f26f3d851d79b24`

**Instruction**: Change the drummer's attire to a black t-shirt with a gold chain, a patterned baseball cap worn backwards, dark pants, white socks, and a pair of black and blue as well as red and white high-top sneakers.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction elements met with perfect preservation and realism; no hard rule violations.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone, contrast, or saturation shifts; background and secondary people unchanged
    H4: not_fired — no out-of-scope rescaling or framing changes; subject size consistent
    H5: not_fired — secondary subjects' faces and skin tones preserved
    H6: not_fired — hands and limbs anatomically correct, no deformation
    H7: not_fired — no loss or alteration of non-target objects or people
    H8: not_fired — style change limited to drummer as instructed
    H9: not_fired — all concrete attributes (clothing, accessories, shoe colors) match instruction
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: 鞋子不对。不是black and blue as well as red and white high-top sneakers. 这是一双上面有四种颜色，不是两只分别有两个颜色。

### 🟢→🔴  [clothing_edit] `gie_5a9036e17ab9e012`

**Instruction**: Change the uniform to read New York instead

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The uniform text was accurately changed to 'NEW YORK' with no undesired changes elsewhere.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox or uniform padding
    H3: not_fired — no out-of-scope global tone or contrast drift
    H4: not_fired — no zoom-in, rescale, or blur outside edit region
    H5: not_fired — no identity or face drift outside the uniform text
    H6: not_fired — hands and limbs are anatomically correct
    H7: not_fired — no unrelated objects lost or altered
    H8: not_fired — only uniform text changed, no other style changes
    H9: not_fired — literal text change to "NEW YORK" correctly applied
    H10: not_fired — source and instruction both valid
- Human verdict: **fail**
  *human note*: 人物的脸有一些细微变化，引入额外加深和锐化了

### 🟢→🔴  [clothing_edit] `gie_c7a257c8fa8b91a4`

**Instruction**: Replace the background with an Egyptian wall mural, change the color of the dress of the woman on the left to deep crimson, and place a golden scepter into the hand of the woman on the right.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instructed edits correctly applied with no violations*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas appear consistent between source and target
    H2: not_fired — no uniform-color padding borders detected on target
    H3: not_fired — background changed as instructed; no out-of-scope tone/contrast/sharpness drift on subjects
    H4: not_fired — no zoom, reframing, or blur applied outside instruction scope
    H5: not_fired — no identity or face drift on either woman; faces unchanged except expected edits
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no unrelated objects lost or altered outside instruction
    H8: not_fired — style changes limited to background and specified subjects only
    H9: not_fired — deep crimson dress on left woman, golden scepter in right woman's hand, Egyptian wall mural background all present
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: 原图的左侧右侧女孩的手存在遮挡关系。露在外面的是右边女孩的手。target image里，这个手给了左边女孩，但是大拇指的方向没有扭转过来，模型不理解大拇指的方向和人的位置关系。并且把左边女孩和右边女孩的手的相对位置改变了

### 🟢→🔴  [clothing_edit] `pico_cbe3a40c38ee4fb5`

**Instruction**: Change the black wetsuits of both divers to a vibrant royal blue color, ensuring the texture and sheen of the wetsuits remain realistic and consistent with the underwater lighting and reflective bubbles in the aquarium environment.

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *Wetsuits changed to vibrant royal blue with realistic texture; no unrelated changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox or uniform-color borders added
    H3: not_fired — no global tone, contrast, or sharpness changes outside wetsuit area
    H4: not_fired — no out-of-scope rescaling, framing, or blur; subjects same size
    H5: not_fired — no face or identity drift on subjects (faces unchanged)
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — no loss or alteration of non-target objects
    H8: not_fired — stylization limited to wetsuits only
    H9: not_fired — vibrant royal blue wetsuits applied as instructed
    H10: not_fired — source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: “a vibrant royal blue color”这个颜色，经过水的折射，要发生一定的颜色变化。但是target image没有体现这种变化。哪怕原图的纯黑，经过折射，其实也不是纯黑的。模型不懂得这个物理规律。

### 🟢→🔴  [face_edit] `gie_3fa6dcc0b270d074`

**Instruction**: Change the red scarf to a deep green color, reduce the size of the left ear slightly, and replace the background with a sunset sky.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All edits per instruction executed accurately with no out-of-scope changes or quality issues.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratios of source and target appear consistent; no canvas recrop visible
    H2: not_fired - no uniform-color padding or letterboxing seen on edges
    H3: not_fired - background tone shifted per instruction (to sunset sky), allowed; no out-of-scope global tone drift observed
    H4: not_fired - subject scale and framing unchanged; no background blur added
    H5: not_fired - face identity looks consistent; only left ear reduced slightly as requested
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-targeted objects; all original elements preserved except background
    H8: not_fired - style change limited to background and scarf; no scope creep
    H9: not_fired - all concrete literal edits met: red scarf changed to deep green, left ear reduced in size, background replaced with sunset sky
    H10: not_fired - source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [face_edit] `pico_6557842557b7f434`

**Instruction**: Modify the baby's current neutral expression to a soft, natural smile, ensuring the cheeks lift slightly and the corners of the mouth turn up gently, while seamlessly blending the new facial features with the existing lighting, skin texture, and overall composition of the image.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Successful subtle smile edit on baby with lifted cheeks and upturned mouth, no out-of-scope changes, high realism and technical quality*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas appear identical with no cropping or extension
    H2: not_fired - no uniform-color padding or letterbox borders
    H3: not_fired - no visible out-of-scope tone, contrast, or sharpness changes outside baby's face
    H4: not_fired - no zoom, rescale, reframing or background blur beyond the source
    H5: not_fired - no facial changes or identity drift in non-target subjects (identity blur only on baby)
    H6: not_fired - hands and limbs look anatomically correct with no deformation
    H7: not_fired - all objects, pumpkins, grass, and shoe intact and unaltered outside face edit
    H8: not_fired - style and lighting remain consistent throughout outside small face expression change
    H9: not_fired - concrete literal sub-clause (soft natural smile, lifted cheeks, mouth corners up) met
    H10: not_fired - source and instruction are clear and achievable
- Human verdict: **fail**
  *human note*: 引入额外颜色加深了。南瓜颜色不一样

### 🟢→🔴  [face_edit] `pico_7f469cb08b77e997`

**Instruction**: Modify the boy's current expression from neutral to a natural, joyful smile, ensuring his mouth is still slightly obscured by the green object he is eating, while maintaining the original outdoor lighting, textures of his clothing, and the overall composition of the scene.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; the boy's expression has been changed to a natural joyful smile as instructed with mouth still partly obscured; original lighting, clothing textures and scene preserved without artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged relative to instruction
    H2: not_fired - no letterbox uniform-color borders added
    H3: not_fired - no visible global tone, contrast, sharpness shifts outside edit area
    H4: not_fired - no zoom, rescale, or background blur observed
    H5: not_fired - identity/face drift limited to smile edit as requested; unaffected face area consistent
    H6: not_fired - no hand or limb deformation detected
    H7: not_fired - no loss/alteration of other objects or persons
    H8: not_fired - style consistent, no restyling outside smile edit
    H9: not_fired - literal smile edit applied with mouth still partly obscured as instructed
    H10: not_fired - source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [face_edit] `pico_c9120eb39239efcf`

**Instruction**: Change the expression of the woman on the left from neutral to a subtle smile

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Subtle smile added to the left woman as instructed, with no unintended changes elsewhere.*
- Claude hard-rule self-check:
    H1: not_fired — no aspect ratio or canvas changes observed
    H2: not_fired — no letterbox borders on TARGET
    H3: not_fired — no out-of-scope tone/contrast/sharpness drift; background and right woman unchanged
    H4: not_fired — no rescaling or reframing; subjects sizes consistent
    H5: not_fired — no identity or face drift seen outside the left woman whose expression changed as requested
    H6: not_fired — no hand or limb deformation detected
    H7: not_fired — no loss or alteration of non-targeted objects; background and right woman intact
    H8: not_fired — style alteration scoped only to left woman expression, no style creep
    H9: not_fired — literal sub-clause (subtle smile) met; no misses detected
    H10: not_fired — source and instruction valid and consistent
- Human verdict: **fail**
  *human note*: 左边编辑得对。但是又变面部锐化了

### 🟢→🔴  [face_edit] `pico_e3a10003e98fcc29`

**Instruction**: Subtly adjust the surfer's facial expression to convey a composed, neutral demeanor, ensuring that any modifications to the mouth and eye area are minimal, blend seamlessly with the existing low-resolution features, and maintain the current lighting and natural water textures without introducing artificial detail or sharpness.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; subtle facial expression edit applied with no out-of-scope changes, no artifacts, and full preservation of lighting and textures.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match closely
    H2: not_fired — no uniform-color padding detected on edges
    H3: not_fired — background lighting, sky, water color and textures preserved without extra contrast or saturation
    H4: not_fired — no zoom, re-crop, subject rescale, or background blur beyond source frame
    H5: not_fired — surfer's face proportions and skin tone consistent outside subtle expression change
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — no loss or alteration of candle, pillar, person, or other unrelated objects
    H8: not_fired — no restyling beyond subtle facial expression change on surfer only
    H9: not_fired — literal sub-clause to subtly adjust mouth and eye expression met, no misses
    H10: not_fired — source and instruction consistent and valid
- Human verdict: **fail**
  *human note*: 看不出沉着中立

### 🟢→🔴  [hair_edit] `gie_4a98db87b02bd82d`

**Instruction**: Change the background to a royal court scene, replace the hand armor with black leather gloves, and adjust the curly hair color to bright red.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits correctly applied with no technical or out-of-scope errors.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas dimensions match with no crop or extension
    H2: not_fired - no letterbox or uniform padding borders in target
    H3: not_fired - background changed as instructed with no out-of-scope tone/contrast shifts in unrelated areas
    H4: not_fired - subject scale and framing preserved, no zoom or blur added
    H5: not_fired - only target's hair, gloves, and background changed; face identity intact
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no unrelated object or person removed or altered inappropriately
    H8: not_fired - style changes limited to background, gloves, hair only as scoped
    H9: not_fired - all concrete attributes including background, gloves, hair color changed as instructed
    H10: not_fired - source and instruction are clear and satisfiable
- Human verdict: **fail**
  *human note*: 面部发生了变化。变得色彩不均匀。

### 🟢→🔴  [hair_edit] `gie_5729df2d4fb87528`

**Instruction**: Duplicate one strand of hair from the image, change its color to vibrant red, and rotate the red strand by 45 degrees, positioning it adjacent to the original strands.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction requirements met without unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox or uniform padding added
    H3: not_fired - no global tone or contrast shifts outside edit area
    H4: not_fired - no out-of-scope rescaling or zooming of original strands
    H5: not_fired - no identity or face drift, faces not applicable
    H6: not_fired - no hand or limb deformation present
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - style transformation limited to duplicated strand only
    H9: not_fired - all literal sub-clauses (copy, color, rotation, position) met
    H10: not_fired - instruction clear and source valid
- Human verdict: **fail**
  *human note*: 无“rotate the red strand by 45 degrees“

### 🟢→🔴  [hair_edit] `gie_821cd0f87787848d`

**Instruction**: Change the hair color to black, replace the peacock feathers with plain black clips, and substitute the background with a beach scenery at sunset.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instructed edits correctly applied, no out-of-scope changes or quality issues*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders in target
    H3: not_fired - background tone changed as per instruction; no out-of-scope tone drift in hair or clips
    H4: not_fired - no out-of-scope rescaling or framing change
    H5: not_fired - identity and face proportions preserved outside edit region
    H6: not_fired - no obvious hand or limb deformation
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - style change scoped only to hair, clips, and background as instructed
    H9: not_fired - all concrete attributes met (hair color black, peacock feathers replaced with black clips, background replaced with sunset beach)
    H10: not_fired - source and instruction consistent
- Human verdict: **fail**
  *human note*: 图片尺寸不对。原图除了最外面的白边，还有里面黑边。瞳孔颜色也变深了。人物肤色也变深了。

### 🟢→🔴  [hair_edit] `gie_9ad2591db6c2c6ad`

**Instruction**: Replace the blue wig with a red one, recolor the shirt to purple, and substitute the background with a forest scene.

- Claude verdict: **pass**, weighted=0.985
  - compliance=1.00, realism=1.00, preservation=0.95, technical=1.00
- Claude reason: *All instructions followed correctly; only very minor preservation drift*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio roughly maintained
    H2: not_fired - no letterbox borders detected
    H3: not_fired - background changed as instructed, no out-of-scope tone/contrast shift beyond background
    H4: not_fired - no rescaling or zoom on main subject
    H5: not_fired - no face or identity shifts outside edit zone
    H6: not_fired - no hand or limb deformations
    H7: not_fired - no unrelated objects lost or altered
    H8: not_fired - style changes scoped only to wig, shirt, and background
    H9: not_fired - all literal sub-clauses followed (red wig, purple shirt, forest background)
    H10: not_fired - source and instruction valid
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [hair_edit] `gie_ab5fd8a65f196ae0`

**Instruction**: edit the hair to be long, wavy, and with a gradient of purple to red tones

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Hair is correctly lengthened, wavy, with a clear purple to red gradient; no unrelated image changes.*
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
  *human note*: 头发编辑得很好。但是人物面部变化了，变小了。

### 🟢→🔴  [identity_swap] `gie_06399fad547b9f53`

**Instruction**: Replace the Maasai warriors' attire with detailed astronaut suits while maintaining the original jewelry and accessories. Alter the environment to simulate a Martian landscape with an orange-hued sky, and add more cats and birds to the scene.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All instruction sub-clauses satisfied with preserved non-target details, realistic edit, and no hard rule violations. Slight realism deduction for minor compositing artifacts in environmental blending.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas consistent
    H2: not_fired - no letterbox padding detected
    H3: not_fired - environmental tone shift to Martian lighting explicitly requested
    H4: not_fired - no out-of-scope rescaling or zooming; subjects size consistent
    H5: not_fired - faces of subjects remain consistent, no identity drift
    H6: not_fired - no hand or limb deformations detected
    H7: not_fired - non-targeted objects (jewelry, staffs) preserved; added cats and birds per instruction
    H8: not_fired - style transformation scoped to warriors and environment as requested
    H9: not_fired - all literal sub-clauses (astronaut suits detailed, keep jewelry, add cats and birds, Martian orange sky) satisfied
    H10: not_fired - source is valid and instruction consistent
- Human verdict: **fail**
  *human note*: “simulate a Martian landscape” 这种情况下，“detailed astronaut“应该包含宇航服的头盔。图中没有🌹头盔

### 🟢→🔴  [identity_swap] `gie_3618578415d2b868`

**Instruction**: turn the overalls into a tuxedo and add a top hat

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits applied correctly, no unintended changes seen*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox or padding detected
    H3: not_fired — background tone and saturation unchanged outside edit zone
    H4: not_fired — no out-of-scope rescale, framing or blur
    H5: not_fired — face identity and features preserved
    H6: not_fired — no hand or limb deformation
    H7: not_fired — no unrelated object loss or alteration
    H8: not_fired — style update scoped only to overalls and hat
    H9: not_fired — literal attributes matched (tuxedo color, top hat present)
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: 背景植被颜色加深了。玩具熊的颜色也加深了

### 🟢→🔴  [identity_swap] `gie_73a296143f8cc64d`

**Instruction**: Swap the viking raider with a Roman warrior wearing silver armor with a snake design.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The Roman warrior with silver armor and snake design replaces the Viking as instructed with no out-of-scope changes.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match
    H2: not_fired - no letterbox borders present
    H3: not_fired - background and secondary elements tone preserved
    H4: not_fired - no scaling or recropping of main subject
    H5: not_fired - no identity or face drift outside edit region
    H6: not_fired - hands and limbs anatomically correct
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - style change scoped to the swapped warrior only
    H9: not_fired - snake design on silver armor present as instructed
    H10: not_fired - source and instruction are valid
- Human verdict: **fail**
  *human note*: 背景天空的纹理不一样。引入额外颜色加深了

### 🟢→🔴  [identity_swap] `gie_bba8a5d9bb8cdce6`

**Instruction**: Replace the rabbit with a female magician holding a wand over the hat, from which sparkles are emanating, and remove the surrounding flowers and fairytale landscape to feature a spotlight effect behind the magician.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; edit fully complies with instruction and is realistic, preserving only required elements with excellent technical quality.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas preserved
    H2: not_fired - no letterbox borders visible
    H3: not_fired - background tone changed as per instruction (spotlight effect)
    H4: not_fired - no zoom, re-crop, or blur beyond instruction scope
    H5: not_fired - no unrelated identity/face drift; only one person in source
    H6: not_fired - no hand or limb deformation
    H7: not_fired - non-target objects (flowers, landscape) intentionally removed per instruction
    H8: not_fired - style transformation scoped properly to magician
    H9: not_fired - all literal sub-clauses met (rabbit replaced with female magician holding wand over hat with sparkles, flowers and landscape removed, spotlight added)
    H10: not_fired - source and instruction consistent and satisfiable
- Human verdict: **fail**
  *human note*: “Replace the rabbit with a female magician ” 女魔术师没有能够在帽子里，同时“holding a wand over the hat”。动作变化太大了。

### 🟢→🔴  [identity_swap] `gie_c01c0c4ed53f51ef`

**Instruction**: Change the man's traditional Bavarian outfit to a navy blue modern business suit with a white shirt, a red tie, and a red pocket square. Replace the green hat with a feather with a neat hairstyle. Change the white and green striped socks to navy blue dress pants and the brown shoes to polished black dress shoes.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The target fully complies with the instruction, preserving unrelated details with realistic and clean quality.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas preserved
    H2: not_fired - no letterbox borders added
    H3: not_fired - no out-of-scope global tone/contrast/sharpness changes
    H4: not_fired - no out-of-scope rescale, framing or blur
    H5: not_fired - no identity or face drift outside edit region
    H6: not_fired - no hand or limb deformation
    H7: not_fired - no loss or alteration of non-targeted objects
    H8: not_fired - no style-transformation scope creep beyond the man
    H9: not_fired - all concrete literal sub-clauses met
    H10: not_fired - source and instruction are sound
- Human verdict: **fail**
  *human note*: “Replace the green hat with a feather with a neat hairstyle. ” 帽子没有了

### 🟢→🔴  [multi_person_edit] `pico_26b5feead2f73458`

**Instruction**: Add a construction worker wearing a yellow hard hat, an orange high-visibility vest, and blue work pants, positioned at the base of the main rusty I-beam structure on the right side of the image, holding a tablet or clipboard, with natural sunlight illuminating them from the top-right, casting soft shadows consistent with the scene, and ensuring their attire has a slightly worn texture to blend with the industrial environment.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; the worker is correctly added with accurate attire, position, lighting, and texture; no unrelated changes; photorealistic and sharp.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders detected
    H3: not_fired - no out-of-scope tone/contrast/sharpness drift visible
    H4: not_fired - no zoom, crop, rescale, or blur beyond instruction
    H5: not_fired - no identity or face drift, no other persons present
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss of objects or structural elements
    H8: not_fired - style change scoped to added worker only
    H9: not_fired - all concrete literal sub-clauses fulfilled
    H10: not_fired - source and instruction coherent and feasible
- Human verdict: **fail**
  *human note*: “with natural sunlight illuminating them from the top-right”光线方向来源不对，应该是右上角，图中是左上角

### 🟢→🔴  [multi_person_edit] `pico_d2951d00e5b21bfb`

**Instruction**: Replace all the football players in the foreground with a group of early 20th-century baseball players, ensuring their uniforms, poses, and expressions match the sepia-toned, vintage aesthetic and soft, diffused lighting of the original photograph, while maintaining the current background and overall composition.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All concrete instruction elements satisfied with preserved background and consistent style.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas dimensions consistent with source
    H2: not_fired - no uniform-color padding borders visible in target
    H3: not_fired - global tone, contrast, and sharpness consistent, no out-of-scope drift; lighting and tone match original photo's vintage sepia softness
    H4: not_fired - no out-of-scope zoom, cropping, or background blur; framing preserved
    H5: not_fired - faces in background unchanged as only foreground players replaced
    H6: not_fired - no hand or limb deformation noted in new baseball players
    H7: not_fired - all non-targeted background elements and secondary subjects preserved
    H8: not_fired - style transformation confines to foreground players only, background unchanged
    H9: not_fired - all concrete literal sub-clauses met (uniform type, poses, expressions, composition, background)
    H10: not_fired - source is clear and instruction is internally consistent
- Human verdict: **fail**
  *human note*: 左侧缺少一个人，原图的左二的位置，再编辑后的图片消失了

### 🟢→🔴  [other_human] `gie_1e2dd76708b95ce0`

**Instruction**: Replace the bookshelf background with a garden scene, apply a glossy finish to the notepad held by the subject, and insert the text 'Knowledge through Exploration' above the book held by the subject.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits applied correctly with no out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas appear preserved
    H2: not_fired — no uniform-color padding detected on edges
    H3: not_fired — background tone shifts consistent with garden replacement; no out-of-scope darkening or sharpening
    H4: not_fired — subject scale and framing unchanged; no added blur
    H5: not_fired — face and identity preserved as unchanged region
    H6: not_fired — no hand or limb deformation on subject's hands
    H7: not_fired — no loss or alteration of unrelated objects (pen, book intact)
    H8: not_fired — style change scoped to background and notepad; no excess restyling
    H9: not_fired — all literal sub-clauses appear satisfied (background replaced, glossy notepad, text added above book)
    H10: not_fired — source and instruction coherent and satisfiable
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [other_human] `gie_4e0725dde28cc05a`

**Instruction**: Add a blue toy airplane with flame details on the tail, held by the man.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Added blue toy airplane with flame details on the tail, held by the man, with no unrelated changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - no out-of-scope tone or sharpness drift visible
    H4: not_fired - no rescale or reframing of main subject
    H5: not_fired - man's face unchanged
    H6: not_fired - no hand or limb deformation
    H7: not_fired - no loss or alteration of unrelated objects
    H8: not_fired - style transformation scoped to toy airplane only
    H9: not_fired - blue airplane with flame details and held by man present
    H10: not_fired - source and instruction consistent
- Human verdict: **fail**
  *human note*: 引入额外颜色加深了

### 🟢→🔴  [other_human] `gie_69715480ccdc3540`

**Instruction**: Move the bowl to a tatami-floored room with a wooden serving tray containing a matching teapot and cups, and include a person in traditional Japanese attire sitting on the floor with a cup in hand.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The target complies fully with instruction and preserves source attributes with no detectable errors or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size preserved appropriately
    H2: not_fired — no letterboxing or border padding seen
    H3: not_fired — overall tone, contrast, sharpness appropriate; no out-of-scope drift
    H4: not_fired — no out-of-scope rescaling; bowl and objects maintain consistent scale
    H5: not_fired — faces and identity preserved with no unintended alteration
    H6: not_fired — no hand or limb deformation on the person
    H7: not_fired — no unrelated objects lost or altered without instruction
    H8: not_fired — style transformation limited to requested regions
    H9: not_fired — all concrete instruction clauses (tatami floor, tray, teapot, cups, person in traditional attire with cup) are met
    H10: not_fired — source and instruction are consistent and satisfiable
- Human verdict: **fail**
  *human note*: “ containing a matching teapot and cups” 这个应该是原图里后面虚化的壶和茶杯吧？

### 🟢→🔴  [other_human] `gie_7e67bbb87d9164a7`

**Instruction**: Add a black and pink Entity Boardshop sticker held by the hand.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Sticker added as instructed; no unrelated edits; fully realistic and clean*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match
    H2: not_fired — no letterbox borders added
    H3: not_fired — no global tone, contrast, or sharpness drift outside sticker and hand
    H4: not_fired — no zoom, crop, or blur changes beyond sticker addition
    H5: not_fired — no identity or face drift in the hand or other regions
    H6: not_fired — no hand or finger deformation visible
    H7: not_fired — no unrelated object lost or altered
    H8: not_fired — style scope limited to sticker addition only
    H9: not_fired — sticker is black and pink Entity Boardshop held by the hand as instructed
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **fail**
  *human note*: 手畸形

### 🟢→🔴  [other_human] `gie_85fce2d646bd5d98`

**Instruction**: Swap the large candy cane with a lever-action rifle held across the man's lap.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Perfectly swapped candy cane with lever-action rifle as instructed; no other changes*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio matches, no canvas crop/extend
    H2: not_fired - no letterbox borders present
    H3: not_fired - no out-of-scope tone or contrast changes visible
    H4: not_fired - no rescale or zoom of subject, background unchanged
    H5: not_fired - face and identity of the man outside edit zone unchanged
    H6: not_fired - hands and limbs anatomically normal, no deformation
    H7: not_fired - no unrelated objects lost, all parts preserved
    H8: not_fired - style only changed on candy cane -> rifle swap
    H9: not_fired - literal instruction fully followed: swapped candy cane for lever rifle held across lap
    H10: not_fired - source image and instruction consistent and capable
- Human verdict: **fail**
  *human note*: “a lever-action rifle held across the man's lap.”没有表现出来

### 🟢→🔴  [other_human] `gie_a661f5281ea55faa`

**Instruction**: Replace the exploding phone in mid-air with a smaller bouquet of roses positioned closer to the hand holding the other phone.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The exploding phone was replaced with a smaller bouquet of roses placed closer to the hand, all unrelated elements preserved perfectly, no realism or quality issues.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - no out-of-scope tone or contrast changes visible
    H4: not_fired - no zoom, recrop or blur outside edit area
    H5: not_fired - no identity or face drift outside edit zone
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no unrelated object lost or altered
    H8: not_fired - stylization limited to targeted object
    H9: not_fired - instruction literal attributes (replacement bouquet smaller and closer) met
    H10: not_fired - source and instruction consistent
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了，人物面部的高光对比度更强的

### 🟢→🔴  [other_human] `gie_c83e216755a9fda2`

**Instruction**: Add a large sand sculpture resembling a sphinx in the scene, replacing the mound of sand and extending over portions of the floor. Also, add a human figure climbing a rope attached to the ceiling near the sculpture. Maintain the architectural elements of the columns and ceiling as they are.

- Claude verdict: **pass**, weighted=0.965
  - compliance=1.00, realism=0.90, preservation=0.95, technical=1.00
- Claude reason: *Target correctly adds large sphinx sculpture replacing sand mound and a climber on rope near ceiling, preserving columns and ceiling with no out-of-scope changes or deformations.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size unchanged
    H2: not_fired — no letterbox padding present
    H3: not_fired — no out-of-scope global tone or contrast changes detected
    H4: not_fired — no zoom, crop, or blur outside edit region; figure and sculpture scale consistent with scene
    H5: not_fired — no identity or face drift outside edit region, unrelated columns and ceiling preserved
    H6: not_fired — no hand or limb deformation on added climber figure
    H7: not_fired — all architectural elements and floor features outside edit kept intact
    H8: not_fired — style change confined to sphinx sculpture and climber only
    H9: not_fired — literal sub-clauses met: sphinx replaces sand mound, sculpture extends on floor, climber added near ceiling rope
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: 左侧柱子没有保持住

### 🟢→🔴  [other_human] `pico_7f8ad2d8674b9216`

**Instruction**: Replace the 'Certificado de Reconocimiento' documents held by the three men with sleek, polished golden statuette trophies, ensuring the trophies are realistically rendered with reflections of the surrounding environment and emit a warm, celebratory glow that integrates seamlessly with the existing lighting and shadows of the scene, while maintaining the men's current poses and expressions.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; trophies correctly replaced documents with realistic reflections and warm glow; poses and other details preserved.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas consistent with source
    H2: not_fired - no letterbox borders present in target
    H3: not_fired - no out-of-scope tone or contrast changes; only the documents replaced by trophies
    H4: not_fired - no zoom/re-scale or blur; subjects have same scale and framing
    H5: not_fired - faces and expressions of the men unchanged outside document-to-trophy edit
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - unrelated objects (flag, background figures) preserved
    H8: not_fired - style change confined to trophies only, no environment restyle
    H9: not_fired - all concrete instructions met including 3 trophies replacing 3 certificates, trophies realistic and reflective, warm glow present
    H10: not_fired - source and instruction valid and consistent
- Human verdict: **fail**
  *human note*: 这个例子不好，指令说held by the three men ，但是拿'Certificado de Reconocimiento' 的只有两个人。引入额外颜色加深了

### 🟢→🔴  [pose_action] `gie_2d5f056fdaf4be86`

**Instruction**: Transform the image to depict the individual standing on a concert stage, holding an upright microphone instead of a brush.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; microphone replaces brush correctly; scene and subject preserved with high realism and quality.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas appear consistent without recropping
    H2: not_fired - no uniform-color padding or letterbox borders detected
    H3: not_fired - no out-of-scope global tone or sharpness changes; background lighting consistent with concert stage
    H4: not_fired - no zoom, no background blur or rescaling beyond instruction
    H5: not_fired - no identity or face drift on subject; facial features consistent
    H6: not_fired - no limb or hand deformation; hands anatomically plausible
    H7: not_fired - no loss or change of unrelated objects; stage elements preserved
    H8: not_fired - style remains consistent and scoped to person holding mic; background unchanged
    H9: not_fired - microphone upright replaces brush as instructed, no literal misses
    H10: not_fired - source image and instruction are valid and unambiguous
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [stylize_preserve_id] `pico_06067e87669ee7c5`

**Instruction**: Transform the motocross image into a vibrant comic book art style, featuring bold, cel-shaded colors with strong black outlines for all elements, exaggerated highlights and deep shadows to enhance depth and dynamic motion, simplified textures for the rider's gear and muddy bike, and a stylized, slightly blurred background to emphasize the airborne action while clearly retaining the rider's focus and the bike's number '77'.

- Claude verdict: **pass**, weighted=0.950
  - compliance=1.00, realism=0.90, preservation=0.90, technical=1.00
- Claude reason: *All hard rules passed; target fully satisfies the comic-style, bold colors, outlines, highlights, and preserving key details like rider focus and bike number.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas size preserved
    H2: not_fired - no letterbox borders visible
    H3: not_fired - global tone/contrast/sharpness changes are in scope due to style change instruction
    H4: not_fired - no zoom or rescale; subject size consistent
    H5: not_fired - rider face identity and features preserved (blur consistent)
    H6: not_fired - no limb or hand deformities observed
    H7: not_fired - no loss or alteration of non-target objects; background elements preserved
    H8: not_fired - style transformation scoped to whole image as instructed
    H9: not_fired - bike number '77' clearly retained; all literal sub-clauses met
    H10: not_fired - source and instruction are consistent and feasible
- Human verdict: **fail**
  *human note*: the rider's focus的尺寸变大了。指令里没有说要变大，也无法通过推理得到图片内容要放大。

### 🟢→🔴  [stylize_preserve_id] `pico_79c8a09c4f56565c`

**Instruction**: Transform her portrait into a classical Renaissance painting style.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *Target image faithfully transforms the portrait into a classical Renaissance painting style with preserved identity and no out-of-scope edits.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas similar with no visible cropping or extension
    H2: not_fired - no letterbox borders visible on target image
    H3: not_fired - tone and contrast change is within scope of instruction artistic style transformation
    H4: not_fired - no rescaling, zoom, or blurring outside of the portrait style change
    H5: not_fired - face identity preserved with no drift outside edit region
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of unrelated objects; background landscape added but consistent with style
    H8: not_fired - style transformation confined to portrait and frame, no unrelated elements restyled
    H9: not_fired - no literal attribute misses; transformation matches instruction well
    H10: not_fired - source image and instruction consistent and non-defective
- Human verdict: **fail**
  *human note*: 图中portrait的比例和大小不对

### 🟢→🔴  [stylize_preserve_id] `pico_8e507d72b269b6a3`

**Instruction**: Convert the guitarist and his guitar to a graphic novel comic book style with bold outlines

- Claude verdict: **pass**, weighted=0.935
  - compliance=1.00, realism=0.90, preservation=0.90, technical=0.90
- Claude reason: *Guitarist and guitar converted to graphic novel style with bold outlines; unrelated areas preserved with minor slight darkening in shadows.*
- Claude hard-rule self-check:
    H1: not_fired — source and target aspect ratio and canvas match
    H2: not_fired — no letterbox or uniform-color borders present
    H3: not_fired — tone, contrast, saturation shifts limited to guitarist and guitar edit zone only
    H4: not_fired — no zoom, re-crop, rescale or blur outside instruction scope
    H5: not_fired — no identity or face drift outside guitarist and guitar
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of unrelated objects (secondary person and stage intact)
    H8: not_fired — style change confined to guitarist and guitar only, background and other people not restyled
    H9: not_fired — literal edit details (graphic novel style with bold outlines on guitarist/guitar) satisfied
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **fail**
  *human note*: 指令里只说“Convert the guitarist and his guitar”，但是图中也convert了舞台、灯光和歌手

### 🟢→🔴  [stylize_preserve_id] `pico_c9c74613bc8c08a8`

**Instruction**: Transform the image into a vibrant, high-contrast comic book illustration, applying bold, clean black outlines to all elements, rendering the elaborate sparkling gold jacket, colorful fur, and braided details with stylized, simplified textures and rich, saturated cell-shaded colors, while maintaining the dramatic spotlighting and dynamically posed figure with visible background audience and their cameras.

- Claude verdict: **pass**, weighted=0.965
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.90
- Claude reason: *The target fully complies with the comic-style transformation and retains all original scene elements without physics or anatomy errors.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas match closely with no re-cropping
    H2: not_fired - no uniform-color letterboxing or padding borders
    H3: not_fired - global tone and saturation shifts are within instruction scope (comic style, vibrant colors expected)
    H4: not_fired - no out-of-scope rescaling, framing, or blur; figure size consistent
    H5: not_fired - no identity or face drift on secondary subjects or model face
    H6: not_fired - no hand or limb deformities present
    H7: not_fired - no loss or alteration of unrelated background audience or objects
    H8: not_fired - style transformation limited to comic style as instructed; background elements preserved
    H9: not_fired - all concrete literal attributes (jacket details, fur colors, spotlighting, audience presence) respected
    H10: not_fired - source and instruction are valid and consistent
- Human verdict: **fail**
  *human note*: 指令只是要求改变风格。图片右腿右侧的深蓝色东西，没有被保留下来。

### 🟢→🔴  [stylize_preserve_id] `pico_debee4f45baf417c`

**Instruction**: Transform the realistic cutout figure sitting on the painting frame into a 2D anime/manga style, applying distinct black outlines, flat or cel-shaded coloring with sharp highlights and shadows, stylized yet identity-preserving facial features (such as slightly larger eyes and simplified nose/mouth), and simplified clothing folds and textures, ensuring the figure's original pose, skin tone, and overall character remain recognizable and integrated within the existing scene.

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *Figure fully transformed to anime style with correct pose, identity preserved; no other changes or errors*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding present
    H3: not_fired — global tone, contrast, saturation unchanged outside edit region
    H4: not_fired — no out-of-scope zoom, rescale, or blur; figure size and framing stable
    H5: not_fired — facial identity outside edit region unchanged
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — all non-target objects intact (painting, background, other people)
    H8: not_fired — style transformation scoped only to cutout figure as instructed
    H9: not_fired — all concrete details from instruction respected (pose, skin tone, stylization)
    H10: not_fired — source and instruction fully consistent
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [stylize_symbolic] `pico_204b0281dd811428`

**Instruction**: Transform the two individuals standing near the escalator into classic LEGO minifigures, meticulously replacing their human forms with blocky, yellow-skinned figures wearing simple, solid-colored clothing that casts realistic shadows on the ground, while maintaining their approximate scale and interaction with the surrounding mall environment's lighting.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; LEGO transformation applied precisely with good preservation and realism; slight realism deduction for subtle lighting/shadow approximation on LEGO figures.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - no out-of-scope tone or contrast shift; background and secondary subjects unchanged
    H4: not_fired - no rescaling or zooming of main subjects; scale maintained
    H5: not_fired - no identity or face drift on secondary subjects not targeted
    H6: not_fired - no hand or limb deformation on LEGO figures or others
    H7: not_fired - no loss of non-target objects; all elements present
    H8: not_fired - stylization scoped only to the two individuals near escalator
    H9: not_fired - all concrete numerical, positional, and attribute details met
    H10: not_fired - source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: “maintaining their approximate scale and interaction with the surrounding mall environment's lighting.”没有做到保持大致比例以及和周围环境的互动，尤其是和围栏的关系，就没有保持住。

### 🟢→🔴  [stylize_symbolic] `pico_61cb84f2a57f065f`

**Instruction**: Transform the bat in the image into a highly detailed LEGO animal figure, meticulously rendering its body with a simplified, blocky plastic texture in dark brown and black hues, while preserving its upside-down hanging pose, the natural lighting, and the realistic green foliage background.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *The LEGO bat edit meets all instruction criteria with natural background preservation and no out-of-scope changes; slight realism deduction for stylized plastic texture.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no uniform color padding on edges
    H3: not_fired - background foliage and lighting natural, no extra saturation or contrast
    H4: not_fired - no zoom, no subject resizing or background blur
    H5: not_fired - other bats' faces unaltered
    H6: not_fired - no anatomical distortions, limbs look plausible
    H7: not_fired - no missing objects or alterations outside bat
    H8: not_fired - style change scoped only to target bat, background and others unchanged
    H9: not_fired - instruction on texture, colors, pose all met
    H10: not_fired - instruction valid and source has needed elements
- Human verdict: **fail**
  *human note*: 指令只说要求Transform为乐高风格，没说要放大蝙蝠

### Claude=FAIL, human=PASS  (11 cases — Claude too strict)

### 🔴→🟢  [accessory_edit] `pico_88027f8cf7b39b9c`

**Instruction**: Integrate a small, intricately carved wooden or bone charm, similar in earthy tones and style to the existing beaded necklace, gently peeking out from the long blonde beard or resting subtly on the chest, ensuring its lighting and texture seamlessly blend with the natural ambiance of the image.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H5: face of primary subject blurred, indicating identity/face drift outside edit region*
- Claude fired hard rule: **H5**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders added
    H3: not_fired - background and secondary subjects show no tone/contrast shifts
    H4: not_fired - no rescale, zoom, or blur outside edit region
    H5: fired - primary subject's face is heavily blurred contrary to instruction to add a charm on beard/chest
    H6: not_fired - no limb or hand deformation visible
    H7: not_fired - no unrelated object lost or altered
    H8: not_fired - no style creep beyond charm integration
    H9: not_fired - charm is added but face obscured, no literal detail missed
    H10: not_fired - source sufficient and instruction unambiguous
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_271c223cd1ecd9ac`

**Instruction**: Modify the expression of the woman in the light sweater (center left) to a gentle, pleasant smile, ensuring the new facial contours, mouth shape, and eye crinkles are natural, seamlessly blended with her existing skin tone and texture, and consistent with the soft, ambient lighting of the room, while maintaining the current angle and composition of her head.

- Claude verdict: **fail**, weighted=0.820
  - compliance=1.00, realism=1.00, preservation=0.40, technical=1.00
- Claude reason: *H3: out-of-scope global tone and contrast drift beyond the woman's face*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size unchanged
    H2: not_fired — no letterbox borders visible
    H3: fired — overall target image appears brighter and with increased contrast, not limited to the woman's face
    H4: not_fired — no zoom, rescale, or blur of main subject beyond instruction
    H5: not_fired — no identity or face drift on non-targeted people observed
    H6: not_fired — no hand or limb deformities present
    H7: not_fired — all non-targeted objects preserved
    H8: not_fired — no style change beyond targeted woman’s facial expression
    H9: not_fired — literal instruction met, smile added naturally
    H10: not_fired — instruction and source non-defective
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_3ab81a1210d77b5b`

**Instruction**: Zoom in further on her eyes

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio changed dramatically without explicit instruction for reframing*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — target aspect ratio 1.700 differs >5% from source 0.669 with no explicit reframing allowed
    H2: not_fired — no letterbox borders visible in target
    H3: not_fired — no out-of-scope tone/contrast/sharpness changes beyond eyes
    H4: not_fired — zoom in requested, so rescale is allowed
    H5: not_fired — face identity preserved, only zoomed on eyes
    H6: not_fired — no hand or limb deformation
    H7: not_fired — no loss or alteration of object or secondary subject
    H8: not_fired — no style scope creep, only zoom on eyes
    H9: not_fired — literal compliance with zoom on eyes
    H10: not_fired — source and instruction clear and consistent
- Human verdict: **pass**
  *human note*: 因为是Zoom in ，所以允许图片尺寸不一样

### 🔴→🟢  [hair_edit] `gie_2be72597ba61d837`

**Instruction**: Transform the hairstyle to make the individual bald and change the background pattern from textured red with intricate swirls to a smoother red background with subtle patterns. Adjust the jacket to appear slightly more detailed with sharper folds and edges.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio mismatch 21.9% without explicit reframing instruction*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — target aspect ratio 1.25 differs from source 1.60 by 21.9%, no explicit reframing allowed in instruction
    H2: not_fired — no uniform-color letterbox borders detected
    H3: not_fired — no out-of-scope global tone or contrast changes beyond background and jacket which are in instruction scope
    H4: not_fired — no zoom/re-crop or background blur outside instruction scope
    H5: not_fired — no face or identity drift outside edit region; only main subject edited
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no unrelated object loss; quill and chair preserved
    H8: not_fired — style changes limited to subject hair, jacket, background per instruction
    H9: not_fired — all literal sub-clauses met (bald, background pattern smoother, jacket more detailed)
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **pass**

### 🔴→🟢  [other_human] `pico_fbbbe96d824dc54a`

**Instruction**: Zoom in on the man and the emerald green fabric

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio changed by 14.5% due to zoom-in crop without explicit allowance in instruction*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — target aspect ratio changed by 14.5% due to zoom-in crop without explicit allowance
    H2: not_fired — no letterbox padding visible on target
    H3: not_fired — no out-of-scope global tone/contrast/sharpness shifts observed
    H4: not_fired — zoom-in requested by instruction, so rescale is allowed
    H5: not_fired — no face or identity drift outside edit region
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — no style transformation beyond the scoped region
    H9: not_fired — no missed concrete literal sub-clauses, zoom-in delivered
    H10: not_fired — source and instruction are valid and clear
- Human verdict: **pass**
  *human note*: 图片尺寸有点不对。不顾zoom in情况下，也可以接受

### 🔴→🟢  [pose_action] `gie_ba92a3eb17315e47`

**Instruction**: Change the scene to a single person walking with the dog. The person is now wearing a yellow sweater and blue jeans. The environment has changed to a well-manicured garden path leading to a house with mountains in the background. The time of day appears to be the same with a sunset sky.

- Claude verdict: **fail**, weighted=0.700
  - compliance=1.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H7 fired due to removal of one person without explicit instruction; all other edits correct*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired — source and target aspect ratios closely match with no canvas changes
    H2: not_fired — no uniform color border padding evident on target
    H3: not_fired — overall tone and color consistent with sunset sky as instructed, no out-of-scope darkening or sharpening
    H4: not_fired — no zoom or crop; subject scale maintained, no added blur
    H5: not_fired — identity and face preserved where applicable; unrelated faces unchanged
    H6: not_fired — hands and limbs anatomically plausible, no distortions
    H7: fired — loss of second person present in source but missing in target without removal instruction
    H8: not_fired — style transformation scoped appropriately to people and background replacement
    H9: not_fired — concrete literals matched (one person, yellow sweater, blue jeans, garden path, house, mountains, sunset sky)
    H10: not_fired — source image and instruction consistent and non-contradictory
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_3f1e218c8e350cfc`

**Instruction**: Relocate the man kneeling on the orange track section to the far left side of the track.

- Claude verdict: **fail**, weighted=0.700
  - compliance=0.40, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *H4: subject moved from original position without appropriate rescaling; H9: man not relocated to far left side as instructed*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size unchanged
    H2: not_fired — no letterbox borders added
    H3: not_fired — no global tone, contrast, or sharpness drift outside edit
    H4: fired — subject (man kneeling) moved, rescaling/reframing due to relocation
    H5: not_fired — no unwanted identity or face drift
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — style transformation only applied to target man
    H9: fired — concrete literal miss: man not relocated to far left side as instructed
    H10: not_fired — instruction and source are valid and consistent
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_4f71ab119effb855`

**Instruction**: Zoom in on the LEGO skateboarder and his jump

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H4: out-of-scope rescaling/zoom of main subject without instruction*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio roughly matches, no unwanted cropping beyond zoom-in
    H2: not_fired — no uniform borders or padding added
    H3: not_fired — no out-of-scope tone or contrast shifts, background and secondary people removed by crop
    H4: fired — zoom in and re-crop applied to main subject without instruction requesting rescale
    H5: not_fired — no secondary face changes visible
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no unrelated objects lost within visible frame after cropping
    H8: not_fired — no style transformation beyond cropping/zoom
    H9: not_fired — no concrete literal miss, instruction only says zoom
    H10: not_fired — source and instruction valid
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_63702652026841b3`

**Instruction**: Make the child looking at the gift smile broadly

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H5: Identity / face drift outside the edit region - child's face altered impossibly to add broad smile*
- Claude fired hard rule: **H5**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: fired — child's face altered to add smile (target of edit, no other faces changed)
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [stylize_preserve_id] `pico_49af083ee7e4f88a`

**Instruction**: Zoom in on the converted drummer and his drum kit

- Claude verdict: **fail**, weighted=0.470
  - compliance=0.00, realism=1.00, preservation=0.40, technical=1.00
- Claude reason: *H4: out-of-scope zooming/rescaling of the drummer and drum kit without instruction*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size preserved with zoom but no cropping or extension
    H2: not_fired — no uniform-color letterbox padding observed
    H3: not_fired — no out-of-scope global tone or contrast shifts; background and secondary areas consistent
    H4: fired — subject and drum kit are zoomed in, enlarged relative to source without instruction
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no object or person lost or altered beyond instruction scope
    H8: not_fired — no style-scope creep beyond drummer and drum kit
    H9: not_fired — no literal attributes missed or contradicted
    H10: not_fired — source and instruction are valid and coherent
- Human verdict: **pass**

### 🔴→🟢  [stylize_symbolic] `pico_174f957e4b815985`

**Instruction**: Isolate the person in the red and black striped jersey with number 16, giving a thumbs up on the left side of the image, and apply a sticker-like effect by adding a distinct black outline of 8 pixels width, followed by a clean white border of 4 pixels width, ensuring the person's original colors, shading, and texture are retained within the sticker area.

- Claude verdict: **fail**, weighted=0.700
  - compliance=1.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H7: loss of unrelated people and background not requested*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired - source and target maintain same aspect ratio with no re-cropping or canvas extension
    H2: not_fired - no uniform-color padding borders present in target
    H3: not_fired - no tone, saturation, contrast, sharpness changes outside the isolated sticker subject
    H4: not_fired - no zoom-in or background blur; subject isolated but original size preserved
    H5: not_fired - only isolated the intended person; no changes to others' faces
    H6: not_fired - no anatomical or limb deformities visible in the isolated person
    H7: fired - background and other people disappeared without instruction to remove them
    H8: not_fired - no style change beyond isolated person and border
    H9: not_fired - black outline 8px and white border 4px present; colors and texture retained
    H10: not_fired - instruction and source valid
- Human verdict: **pass**
  *human note*: 抠图对象的大小相比于原图变大了。指令没有说可以改变大小。不过因为是抠图出来，没有其他可以对比的参考系，暂时认为对等比例放大缩小是允许的。


================================

## Output

Write the full new rubric below the line. It should be saved to
`rubrics/round2.md` and re-judged on the same image set
(or a superset) to verify agreement improvement.

----
