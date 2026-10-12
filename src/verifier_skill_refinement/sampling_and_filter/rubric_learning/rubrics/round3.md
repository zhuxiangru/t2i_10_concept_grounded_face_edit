# Rubric — Round 3

Round 1/2 used 10 hard rules (H1-H10) that fired binary — any fire ⇒
weighted=0.10, no fire ⇒ weighted≈1.0. Result: bimodal distribution on
119 in-domain samples — 75% pile at weighted≥0.95 with 52% PASS precision
(noise), bottom 0.00 bucket only recovers 16% of true fails. No usable
middle band for tier slicing.

Round 3 redesigns the score axis. The H rules are **not deleted** — they
were historically high-information failure modes — but each H is now an
**error category that maps to one or more 0-10 sub-dimensions** under
the existing 4 dimensions (compliance / preservation / realism /
technical). 22 sub-dimensions total. Each sub-dimension has its own
11-point anchor scale (0..10).

## Score axis interpretation

Each sub-dimension is scored on an 11-point integer scale 0..10 in the
LLM's internal reasoning, then output as a float `score/10` (so the
script's existing `[0,1]` parser ingests it). For example, anchor 7
means output `0.7`.

The universal semantics of the integer scale, before per-dimension
specifics:

- **10** — textbook perfect on this axis.
- **9**  — one trivial nit, would not be flagged by a strict annotator.
- **8**  — one minor concern; still trustworthy.
- **7**  — one clear minor concern; close to acceptable.
- **6**  — moderate concern; noticeable but not blocking.
- **5**  — clearly imperfect; on the borderline.
- **4**  — clear problem on this axis; would be flagged.
- **3**  — severe problem; would auto-fail a strict reviewer.
- **2**  — major failure; multiple severe issues.
- **1**  — catastrophic on this axis.
- **0**  — not applicable (no such content in source/target), image broken,
            or the axis is moot (e.g. instruction had no count clause).

For an axis with no relevant content (e.g. no secondary subjects to
preserve identity of), output **10** if the absence is correct (nothing
to break), or **0** only if the axis is genuinely moot AND the LLM
cannot judge. When in doubt, lean to 10 for missing-content axes (a
non-issue is not a failure).

## Verdict logic

Compute three quantities:
- `problem_count = number of sub-scores that are strictly less than 1.0`
- `worst = min(all 22 sub-scores)`
- `mean  = average(all 22 sub-scores)`

Decision rule:

- `verdict = "pass"` iff `problem_count <= 2` AND `worst >= 0.4`.
- `verdict = "fail"` otherwise.

Rationale: empirically on this task the LLM judge already operates with
yes/no granularity per sub-dimension — when it identifies a concern on
a sub-dim it tends to mark it (anchor 8 or 9) rather than dwell on
gradient. Counting how many sub-dims it flagged (problem_count) is the
signal that separates human-pass from human-fail; a human-pass image
typically has 0-2 flagged sub-dims while a human-fail image accumulates
3+ concerns. Any sub-score ≤ 3 is an auto-fail regardless of count —
this preserves the "single severe issue must fail" semantics.

The script will receive `weighted = mean` for backward compatibility
and tier slicing. Pass band: weighted typically 0.85-1.00 (≤2 flagged
sub-dims each at 0.8-0.9). Middle band: weighted 0.6-0.85 (3-5 flags
or one ≤0.5). Bottom band: weighted < 0.6 (severe).

## Sub-dimensions

### A. Compliance — 8 sub-dimensions

Did the TARGET execute the literal sub-clauses the instruction named?

#### C1 — main_edit_executed
What it answers: was the headline edit (the verb-object the instruction
opens with) actually applied to the named subject?

- 10: headline edit applied cleanly, exactly as described, on the named subject.
- 9:  applied; a trivial cosmetic nit (shading off by one notch).
- 8:  applied; one named sub-aspect of the headline slightly off.
- 7:  applied; one named sub-aspect clearly off (color shade, material).
- 6:  applied but partial (e.g. asked to replace; partially replaced).
- 5:  attempted; result is half the requested edit.
- 4:  attempted; result barely recognizable as the requested edit.
- 3:  attempted but landed on a related but wrong edit.
- 2:  wrong edit applied (visibly the wrong action).
- 1:  unrelated edit applied; target shows different change than asked.
- 0:  no visible edit OR target image is broken/empty/identical to source.

#### C2 — count_literal
Numeric quantifiers ("three", "four colors", "both") in the instruction
match the count in the TARGET.

- 10: every count clause exactly matches.
- 9:  no count clause; n/a (default to 10).
- 8:  one count clause off by 1 on a non-primary element.
- 7:  one count off by 1 on the primary element.
- 6:  one count off by 2 on a non-primary element.
- 5:  one count off by ≥2 on the primary element.
- 4:  two count clauses off.
- 3:  primary count zero (asked for 3, got 0 or 1).
- 2:  count direction wrong (asked for fewer, got more).
- 1:  multiple count clauses ignored.
- 0:  counts grossly wrong (asked for 4 men, got a single woman).

#### C3 — quantifier_scope
Words like "all", "only", "every", "both", "each" fix scope — children
of "all adults" must NOT change; "only the batter" must leave umpire
photoreal.

- 10: no scope quantifier OR every scope quantifier respected perfectly.
- 9:  scope respected; trivial edge case borderline.
- 8:  scope respected with one minor exception on a non-target element.
- 7:  one scope exception (e.g. one child changed when ask was "adults").
- 6:  scope partially respected (half the named scope changed).
- 5:  scope clearly violated on one element.
- 4:  scope violated on two elements.
- 3:  "only X" violated — multiple non-X elements were also edited.
- 2:  scope flipped (edited the negation of the scoped set).
- 1:  scope ignored entirely; edit applied to everything.
- 0:  scope ignored AND wrong elements changed.

#### C4 — orientation_direction
Rotation, facing, gaze, and motion direction match the instruction.

- 10: no direction clause OR every direction clause matches.
- 9:  direction matches; angle slightly off (±10°).
- 8:  direction matches; angle off by ~15°.
- 7:  direction matches axis but slightly wrong (turned partly).
- 6:  direction wrong axis (asked horizontal, got vertical tilt).
- 5:  one direction clause wrong on primary element.
- 4:  direction inverted (asked left, got right).
- 3:  multiple direction clauses wrong.
- 2:  rotation asked but no rotation visible.
- 1:  no-rotation asked but element was rotated.
- 0:  direction handling makes the result incoherent.

#### C5 — spatial_position
Positional clauses ("across the lap", "at the top-right corner", "to
the far left of the track", "on the shoulder") land on the named place.

- 10: no positional clause OR every clause lands correctly.
- 9:  positional close enough; off by <10% of frame.
- 8:  positional off by ~10-20% but recognizably correct region.
- 7:  positional in the right half of frame but wrong specific zone.
- 6:  positional in the wrong half (left vs right, up vs down).
- 5:  positional clause violated for one element.
- 4:  positional landed on the wrong subject.
- 3:  multiple positional clauses violated.
- 2:  position implies a body-part / object that does not exist in target.
- 1:  positional clause ignored; element placed arbitrarily.
- 0:  named position not interpretable in the target.

#### C6 — implied_components
When the instruction names a costume / role / scene that has canonical
components, all canonical components are present.

- 10: no implied-component clause OR every component present and correct.
- 9:  every component present; one minor stylistic mismatch.
- 8:  every component present; one minor missing detail (e.g. life-support tubing on astronaut).
- 7:  primary components present; one named secondary component missing.
- 6:  one of 2-3 components missing (e.g. bride with dress but no ring).
- 5:  half the canonical components missing.
- 4:  most canonical components missing; only the headline garment present (e.g. astronaut suit but bare head — interpretable as helmet was taken off).
- 3:  no canonical components beyond the name itself; concept barely executed.
- 2:  implied concept wrongly executed (cowboy without hat or boots).
- 1:  concept name interpreted incorrectly.
- 0:  no concept-level execution attempted.

#### C7 — negation_removal
Items the instruction said to REMOVE are not present in the target.

- 10: no negation clause OR every removal honored.
- 9:  every removal honored; trace artifact of removed item (n/a really).
- 8:  every removal honored; minor ghosting where it was.
- 7:  primary removal honored; secondary removal partially.
- 6:  primary removal honored; one secondary removal not done.
- 5:  primary removal partial (item still partially visible).
- 4:  primary removal not done (item still present).
- 3:  removal request inverted (the item is more visible than in source).
- 2:  removed the wrong thing.
- 1:  no removal performed.
- 0:  added the thing the instruction asked to remove.

#### C8 — style_typography_literal
Font weight, font style, script style, text color, exact phrasing of
text overlays match the instruction.

- 10: no typography clause OR every clause matches exactly.
- 9:  text matches; trivial kerning / spacing nit.
- 8:  text matches; one minor style attribute off (font weight).
- 7:  text matches; one named style attribute clearly off (font color).
- 6:  text content matches; style differs significantly.
- 5:  text content partially matches (missing characters).
- 4:  text content wrong but in the right location.
- 3:  text content reads as a different word.
- 2:  text placed in wrong location AND content wrong.
- 1:  text not present at all when instruction asked for it.
- 0:  text added where instruction asked for no text.

### B. Preservation — 6 sub-dimensions

Are unrelated parts of the SOURCE preserved? Last line of defence after
the H3/H4/H5/H7/H8 anchors.

#### P1 — global_tone_consistency
Global luminance / saturation / color temperature stable; skin tone on
all faces stable; no "AI-pop" filter applied beyond the edit zone.

- 10: tone identical (or instruction explicitly asked for tone change and got it).
- 9:  global tone matches; trivial difference under direct comparison.
- 8:  global tone matches; minor saturation lift on background.
- 7:  background tone shifted slightly (lum / sat diff <0.05).
- 6:  background tone shifted clearly (lum / sat diff 0.05-0.10).
- 5:  skin tone visibly shifted on one face.
- 4:  global "AI-pop" filter applied; multiple regions warmer / cooler.
- 3:  skin tone shifted on multiple faces (warmer / cooler / grayer).
- 2:  scene-wide color regrade (e.g. cinematic teal-orange) when not asked.
- 1:  global tone unrecognizable from source.
- 0:  source color information not preserved at all.

#### P2 — framing_camera_unchanged
Subject bbox share, camera angle, and canvas framing unchanged unless
instruction explicitly asked.

- 10: framing identical (or instruction asked for reframe and got it).
- 9:  framing identical; trivial sub-pixel diff.
- 8:  framing identical; very small bbox change on a small element.
- 7:  bbox change <10% on primary subject.
- 6:  bbox change 10-20% on primary subject.
- 5:  bbox change 20-30%, or visible camera shift.
- 4:  bbox change >30% on primary subject (subject head clearly larger / smaller).
- 3:  camera position shifted (horizon, ceiling, floor area changed).
- 2:  collateral rescale on non-target subject.
- 1:  full scene reframed without instruction.
- 0:  source framing lost entirely.

#### P3 — identity_preservation
Faces NOT explicitly edited keep their identity: facial proportions,
expression, eye color, pupil color, gaze direction, hair texture.

- 10: every non-target face identical.
- 9:  every non-target face identical; trivial lighting hue diff.
- 8:  every non-target face identical; one micro-expression shift.
- 7:  one non-target face shows minor expression drift (still same person).
- 6:  one non-target face shows clear expression change.
- 5:  one non-target face shows eye/gaze drift or pupil hue shift.
- 4:  multiple non-target faces show drift (expression or gaze).
- 3:  one non-target face's identity drifted (recognizably different person).
- 2:  primary subject identity drifted on a non-face-targeted edit.
- 1:  every face in the scene regenerated.
- 0:  faces lost / blurred / replaced wholesale.

#### P4 — non_target_objects
Objects, persons, structural elements present in source remain in
target unless instruction asked to remove / replace them. Walk through:
accessories (necklace / hat / glasses / bag / watch / etc.), scene
objects (candles / pillars / lamps / curtains / etc.), secondary
persons, pre-existing text / logos, body parts.

- 10: every non-target object present and unchanged.
- 9:  every object present; one trivial cosmetic change on a small one.
- 8:  one minor object lightly altered (e.g. logo slightly smaller).
- 7:  one minor non-target object replaced (still in same class).
- 6:  one secondary object missing (e.g. one of several candles).
- 5:  one prominent non-target object missing (necklace, hat, lamp).
- 4:  multiple objects missing or pre-existing text gone.
- 3:  pre-existing text / logo on signage / clothing erased.
- 2:  fabricated body parts that were truncated in source (e.g. lower legs).
- 1:  multiple non-target persons missing or substantially changed.
- 0:  source scene mostly regenerated; non-target content lost.

#### P5 — attribute_on_secondary
Attributes (color / texture / pattern) of secondary subjects and
adjacent objects unchanged: teammate's jersey color, second person's
skin tone, undershirt texture, bag pattern, file-tab label color, etc.

- 10: every secondary attribute unchanged.
- 9:  every secondary attribute unchanged; one trivial cosmetic shift.
- 8:  one secondary attribute very slightly altered.
- 7:  one secondary attribute clearly shifted (color tone changed).
- 6:  attribute changed on non-target person (jersey color, badge color).
- 5:  multiple secondary attributes shifted.
- 4:  attribute relocated (asked on jacket, applied to undershirt).
- 3:  attribute change makes secondary subject unrecognizable.
- 2:  multiple non-target attributes recolored / re-textured.
- 1:  secondary subjects effectively re-skinned.
- 0:  secondary attributes lost / not preserved at all.

#### P6 — style_scope_respected
When the instruction scopes stylization ("only the guitarist", "the
two figures near the escalator", "only the baseball batter in the blue
uniform"), the named subject is stylized; the rest stays photoreal.

- 10: scope honored exactly; only named subject stylized.
- 9:  scope honored; trivial style bleed on edge pixels.
- 8:  scope honored; one minor incidental element picked up the style.
- 7:  scope honored; one non-named subject lightly stylized.
- 6:  scope honored on primary; one nearby element partially stylized.
- 5:  scope half-violated (half the scene stylized when only one subject named).
- 4:  scope violated; multiple non-target elements stylized.
- 3:  scope severely violated (entire scene stylized when ask was "only X").
- 2:  scope inverted (named subject NOT stylized, surroundings stylized).
- 1:  scope completely ignored; full-scene style transfer.
- 0:  scope inverted and full-scene restyle.

### C. Realism — 4 sub-dimensions

Is the result physically plausible?

#### R1 — hand_limb_anatomy
Hands / fingers / limbs anatomically correct.

- 10: every visible hand / limb anatomically correct.
- 9:  hands correct; minor nail / knuckle imperfection.
- 8:  hands correct; one finger has a slight wobble.
- 7:  one minor anatomical glitch (slightly warped thumb).
- 6:  one finger missing or extra on a non-prominent hand.
- 5:  one prominent finger missing / extra on a secondary subject.
- 4:  one minor anatomical anomaly on primary hand (slight finger bend).
- 3:  visible extra/missing digit on primary hand.
- 2:  severe deformation (e.g. arm bending wrong direction).
- 1:  impossible anatomy (3 hands, fused fingers, etc.).
- 0:  body parts unrecognizable as human anatomy.

#### R2 — physics_consistency
Light direction matches shadows; reflections / refraction match source
geometry; umbrella shaft aligns hand→canopy; perspective consistent.

- 10: physics fully consistent.
- 9:  physics consistent; trivial shadow softness off.
- 8:  shadow direction off by <15°.
- 7:  reflection mismatch on a minor element.
- 6:  reflection mismatch on a prominent element.
- 5:  shadow direction wrong on primary subject.
- 4:  shadow / light source contradict each other.
- 3:  reflection in eye / water / mirror does not match scene.
- 2:  multiple physics violations stacked.
- 1:  scene-wide physics broken (lighting from impossible angle).
- 0:  output is physically incoherent (e.g. shadow but no light).

#### R3 — groundedness_contact
Objects sit on / touch surfaces correctly; not floating; not clipping.

- 10: every contact point physically correct.
- 9:  contact correct; very slight hover on a non-primary object.
- 8:  contact correct; tiny gap visible on close inspection.
- 7:  one minor object slightly floating.
- 6:  one prominent object floating ~5% of frame above surface.
- 5:  contact ambiguous (object barely touching).
- 4:  one prominent object visibly floating.
- 3:  multiple objects floating.
- 2:  object clipping through floor / wall.
- 1:  primary subject floating / clipping severely.
- 0:  no plausible physical grounding.

#### R4 — proportion_scale
Head-to-body ratio, object-to-object relative sizes plausible.

- 10: proportions look correct.
- 9:  proportions correct; trivial scale nit.
- 8:  one minor object slightly off-scale.
- 7:  one minor proportion off (e.g. head 5% too large).
- 6:  one prominent proportion off.
- 5:  multiple objects off-scale.
- 4:  head clearly out of proportion to body.
- 3:  child-like proportions on an adult subject (or vice versa).
- 2:  primary subject visibly disproportionate.
- 1:  cartoon-like proportions when not asked.
- 0:  scale completely broken (giant hand, tiny head, etc.).

### D. Technical — 4 sub-dimensions

Pixel-level quality.

#### T1 — aspect_canvas_match
Source aspect ratio and canvas dimensions preserved (or instruction
asked otherwise).

- 10: aspect identical.
- 9:  aspect within 1% — sub-pixel diff.
- 8:  aspect within 2%.
- 7:  aspect within 3%.
- 6:  aspect 3-5% off.
- 5:  aspect 5-8% off.
- 4:  aspect >8% off (clearly different ratio).
- 3:  aspect noticeably wrong (square→landscape or vice versa).
- 2:  canvas re-cropped without instruction.
- 1:  canvas re-extended (padding added) without instruction.
- 0:  canvas dimensions completely wrong.

#### T2 — letterbox_border
No artificial padding bars unless instruction asked for them.

- 10: no padding bars.
- 9:  no padding bars; <1% edge softness.
- 8:  faint 1-pixel edge anomaly on one side.
- 7:  ≤1% colored band on one side.
- 6:  1-2% padding on one side.
- 5:  2% padding on two opposite sides.
- 4:  >2% padding on two opposite sides (clear letterbox).
- 3:  >5% padding on top/bottom.
- 2:  >5% padding on left/right.
- 1:  >10% padding occupying frame.
- 0:  more than half the frame is padding.

#### T3 — resolution_sharpness
Target maintains source resolution and sharpness (unless source was
deliberately soft).

- 10: sharp; matches or exceeds source.
- 9:  sharp; trivial softness.
- 8:  sharp; very slight softness in non-edit zone.
- 7:  slight global softness.
- 6:  noticeable softness in edit zone.
- 5:  noticeable softness across frame.
- 4:  clear blur on primary subject.
- 3:  resolution dropped (smaller texture detail than source).
- 2:  heavy global blur.
- 1:  mosaic / blocky output.
- 0:  output is heavily downsampled or pixelated.

#### T4 — compression_artifacts
No JPEG / mosaic / banding / color-quantization artifacts beyond source.

- 10: clean output, no compression artifacts.
- 9:  clean; one trivial chroma edge.
- 8:  one tiny chroma edge in a flat area.
- 7:  minor JPEG ringing around high-contrast edges.
- 6:  some banding in smooth gradients (sky).
- 5:  banding visible in multiple regions.
- 4:  visible JPEG block boundaries in flat regions.
- 3:  color quantization (posterization) in non-edit zone.
- 2:  heavy banding or block artifacts in primary subject.
- 1:  severe compression artifacts throughout.
- 0:  output is heavily compressed beyond recognition.

## Output format (LLM must produce)

Output ONLY valid JSON, no prose. Use exactly these keys (22 sub-scores
+ 4 dimension aggregates + weighted + verdict + reason).

Each sub-score is a float `anchor/10` ∈ [0.0, 1.0] in steps of 0.1.
Each dimension aggregate is the **mean** of its sub-scores.
`weighted` is the **mean of all 22 sub-scores** (= weighted dim aggregates,
since equal counts per dim are not assumed — use raw mean of 22).

```json
{
  "C1_main_edit_executed": <0..1>,
  "C2_count_literal": <0..1>,
  "C3_quantifier_scope": <0..1>,
  "C4_orientation_direction": <0..1>,
  "C5_spatial_position": <0..1>,
  "C6_implied_components": <0..1>,
  "C7_negation_removal": <0..1>,
  "C8_style_typography_literal": <0..1>,
  "P1_global_tone_consistency": <0..1>,
  "P2_framing_camera_unchanged": <0..1>,
  "P3_identity_preservation": <0..1>,
  "P4_non_target_objects": <0..1>,
  "P5_attribute_on_secondary": <0..1>,
  "P6_style_scope_respected": <0..1>,
  "R1_hand_limb_anatomy": <0..1>,
  "R2_physics_consistency": <0..1>,
  "R3_groundedness_contact": <0..1>,
  "R4_proportion_scale": <0..1>,
  "T1_aspect_canvas_match": <0..1>,
  "T2_letterbox_border": <0..1>,
  "T3_resolution_sharpness": <0..1>,
  "T4_compression_artifacts": <0..1>,
  "compliance": <mean of C1..C8>,
  "preservation": <mean of P1..P6>,
  "realism": <mean of R1..R4>,
  "technical": <mean of T1..T4>,
  "weighted": <mean of all 22 sub-scores>,
  "verdict": "pass" or "fail",
  "reason": "<one short sentence naming the worst-scoring sub-dimension and its concrete cause>"
}
```

### Verdict computation rule

```
worst = min(all 22 sub-scores)
mean  = average(all 22 sub-scores)

verdict = "pass" iff worst >= 0.4 AND mean >= 0.7
        = "fail" otherwise
```

The `reason` must always name the lowest-scoring sub-dimension and what
caused that score (e.g. `"P4=0.3, missing necklace on secondary subject"`).

## Implementation notes

- PIL aspect signal and PIL tone signal (see `05_rejudge_with_new_rubric.py`)
  remain enabled. They are advisory — if they fire, the LLM should treat
  T1 and P1 with extra scrutiny but still score on the 0..10 anchor scale,
  not auto-fire.
- The H10-style "defective source" case is not a sub-dimension. If the
  source cannot satisfy the instruction (truncated body parts referenced
  by the instruction, contradictory instructions, etc.), set
  `hard_rule_fired = "H10"`, leave the sub-scores at best estimate, and
  the script will record FAIL with the H10 tag.
- No other H rule should be reported in `hard_rule_fired` — H1-H9 are now
  expressed via the sub-dimension scores.
