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
