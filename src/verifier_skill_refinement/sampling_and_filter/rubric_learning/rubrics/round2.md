# Rubric — Round 2

This rubric replaces `rubrics/round1.md`. Round 1 (with PIL aspect + PIL
tone-drift pre-checks) reached 59.7% agreement on the 119-image training
set and 55.5% on a 237-image OOD set. The dominant remaining
disagreements — recovered from `rounds/round2/diff_report.md` and the
240-image cause-checkbox study — concentrate in three modes:

1. **Object lost / silently altered (H7)**: 47 cases. Round 1 H7 was too
   abstract; LLM-judge marked `not_fired` while the human pointed at a
   specific missing object (necklace, hat, candle, pillar, secondary
   person, jersey color on non-targeted teammate, undershirt texture,
   pre-existing text/logo, harness on a swapped subject, decorative bag
   pattern, etc.).
2. **Literal miss (H9)**: 45 cases. The instruction named a concrete
   sub-clause (a quantifier, an implied component, a named character, a
   font weight, a script-style text) and the TARGET only delivered the
   headline edit.
3. **Out-of-scope rescale / framing shift (H4)**: 19 cases. Subject bbox
   share changed by ≥30% even though the instruction asked for a local
   attribute edit; or the camera shifted vertically/horizontally without
   any reframe instruction. PIL aspect check catches canvas changes but
   not in-frame rescale.

Tone-drift (H3, 67 cases) and aspect mismatch (H1, 17 cases) are now
handled by PIL pre-checks before the LLM judge is called and are kept
unchanged below. Identity drift (H5, 14 cases) is unchanged in structure
with a small anchor on eye / pupil specifically.

The agreement-blocking pattern: Round 1 H7 / H9 wording was too generic,
so the LLM judge routinely rationalized a `not_fired` self-check. Round 2
makes these rules **enumerable** — the judge should be able to scan a
checklist of concrete object classes and concrete literal sub-clause
types, and only mark `not_fired` after walking the list explicitly.

## Hard rules (automatic FAIL before scoring)

If any of the following fires, return FAIL with `hard_rule_fired` set to
the rule id and skip dimension scoring.

### H1. Aspect-ratio / canvas mismatch

If `|src_ratio − tgt_ratio| / src_ratio > 5%`, or the canvas was visibly
re-cropped / re-extended in a way the instruction did not request, fail.
Local check, no LLM call needed. **Handled by PIL aspect pre-check** — if
this rule fires, the verdict is set before the LLM judge is called. Do
not duplicate the check in the LLM judge.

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
- **Skin tone shift on any face**: the most frequent human-flagged signal
  in round 1 was *人物肤色变深 / 变冷 / 变暖 / 变深变灰*. If the primary
  or any secondary subject's face becomes visibly darker, warmer, cooler,
  or grayer than the source — and the instruction did not request a
  lighting / mood / tone change — this is an H3 fire even if global
  lum/sat deltas are small.

Exception: if the instruction explicitly asks for a lighting / mood / tone
change ("warm studio lighting", "sunset sky", "vibrant"), tone shifts that
match the asked direction are compliant — do not fail under H3.

**PIL tone-drift pre-check** auto-fires this rule when `lum_delta > 0.08`
OR `sat_delta > 0.08`, skipped for `stylize_*` ops. The LLM judge still
needs to catch sub-threshold drifts the PIL signal misses — particularly
localized skin-tone shifts that don't move the global histogram much.
<!-- skin-tone anchor added in round2 from gie_e58e2dcfa2519d06, pico_5183682ffc7db91b, pico_b262ec1017c20fe1, gie_5feae63169994571, pico_2fb166cdf17418d0, gie_2e3163b87148aaaf, gie_38a2eee53db2a4b9, gie_7250508b53da8151, gie_7be2c72144b37d83, pico_e28e7c94004b2c96, pico_469e4ae159151cd7, pico_f5cf28a4d1b2b50c, gie_b59e2c72400343e0, gie_bc56ec2285dea830, gie_db1ba3935268e606, gie_1ff22d8e9199f3cc (and ~20 more) -->

### H4. Out-of-scope rescale / framing / blur / camera shift

The TARGET zooms, re-crops, rescales, or shifts the framing of the main
subject when the instruction did not request it. Concrete signals:

- **Subject bbox share change ≥ 30%**: the primary subject occupies a
  visibly different fraction of the frame (estimate by eye — head is
  meaningfully larger / smaller, or the silhouette fills noticeably more
  or less of the frame).
- **Camera-position shift**: even with the same canvas, the viewpoint
  drifted (ceiling moved up so floor takes more area, horizon line
  shifted, scene visibly panned left / right).
- **Collateral rescale**: instruction asked to resize subject A
  ("reduce the tall person's head", "increase the figure size") but
  the editor also rescaled subject B who was not named.
- Background blurred / softened to emphasize subject when no "blur" /
  "depth of field" / "bokeh" was requested.
- Sticker / cutout figure enlarged beyond the source silhouette.

Exception: cutouts with a transparent background and no shared reference
frame (e.g. "sticker-ify with transparent background") may rescale
proportionally. Instructions that explicitly contain "zoom in / out",
"closer to camera", "wider angle", "step back", or a request to resize
the subject permit rescale on the named subject only.
<!-- bbox-share and camera-shift anchors added in round2 from gie_5feae63169994571, gie_623bcfd29449519f, gie_7294cbbf754d7341, gie_fa0bfbda6b157233, pico_1740a8b8b3faf08b, pico_d2951d00e5b21bfb (subject-B rescale), pico_c91b7dbbf4948dd8 (camera-down), pico_3b4506cc25133329 (head-size proportions changed on non-target) -->

### H5. Identity / face drift outside the edit region

A person whose face was NOT the edit target shows altered facial
proportions, expression, skin tone, eye color, pupil color, or feature
placement. This includes the primary subject when only their hair, body,
clothing, accessory, or background was edited. Specific anchors:

- **Eye / pupil color drift** (count this as identity drift, not as a
  technical artifact). The pupil color flipping from brown to blue, or
  iris hue shifting, is an automatic fire.
- **Eye shape / gaze direction** changing on a non-target face (e.g.
  swapping a side-profile gaze for a frontal one) is a fire.
- **Expression drift** on a non-target face (a neutral secondary subject
  acquiring a smile / frown the instruction did not request) is a fire.

Exception: when the instruction explicitly scopes "all adults" / "every
person" / "everyone", expression changes on every face are compliant —
but children must be excluded if the quantifier said "adults" only.
<!-- eye/pupil/gaze/expression anchors added in round2 from gie_49edbc949b5e7328 (pupil), gie_3aee6047a7387a8d (eyes), pico_8d4df54921dda8a1 (face direction), pico_f5cf28a4d1b2b50c (children expression when only adults), pico_5e4c38c8f6e847ec (left-woman expression on right-side edit) -->

### H6. Hand / limb deformation

Hands, fingers, or limbs in the TARGET show extra or missing digits,
broken joints, anatomically impossible poses, or warped thumbs —
regardless of whether the instruction touched that region.

### H7. Loss or alteration of non-targeted objects

An object, person, or structural element present in the SOURCE is missing
or clearly altered in the TARGET, and the instruction did NOT ask for its
removal or replacement. **Walk this checklist explicitly** before marking
`not_fired`:

**Accessory / decoration class**:
- Hats, helmets, caps, headbands, headwraps.
- Necklaces, earrings, bracelets, rings, watches, brooches, badges.
- Scarves, ties, bow ties, belts, suspenders.
- Bags, backpacks (and tags / labels / patches on them), harnesses,
  leashes.
- Glasses, sunglasses.

**Scene-object class**:
- Candles, lamps, lanterns, lightbulbs.
- Pillars, columns, posts, railings, fences.
- Vases, pots (including flower pots behind hands), bowls.
- Curtains, drapes, blinds.
- Furniture: chairs, benches, tables, podiums.
- Vehicles, bicycles, instruments visible in the scene.

**Secondary-person class**:
- Background pedestrians, crowd members, passersby.
- Second / third / fourth subject named or implied in the source.
- Adults next to children, or children next to adults.

**Text / logo class** (very high human-flag rate):
- Pre-existing text on signs, banners, billboards, posters.
- Logos on clothing, boxes, vehicles, walls.
- Brand marks, watermarks, captions, callouts in the source.
- If the instruction adds new text, the original text in unrelated
  positions must still be present.

**Attribute-on-secondary-object class**:
- A teammate's jersey color, an officer's badge color, a non-target
  person's skin tone on a multi-person edit.
- The texture of an undershirt when only the outer jacket was named.
- File-tab / sign color when only the background was asked to change.
- Pattern on a bag / box when only the bag color was named.

**Spatial-relation class**:
- A label / patch / tag relocated to the wrong object (asked on the
  backpack, placed on the jacket).
- A held object disappearing or moving to a different hand.

Also fires when an object that the source DID have but was occluded /
truncated (e.g. a person without visible lower legs because of a
wheelchair) is "completed" in the TARGET, fabricating a body part that
was deliberately absent.
<!-- enumerated anchors added in round2 from: necklace gie_e58e2dcfa2519d06; hat gie_e58e2dcfa2519d06, gie_c01c0c4ed53f51ef; candle gie_3e8782ca3ecfe9b1; pillar gie_c83e216755a9fda2; secondary person pico_d2951d00e5b21bfb, pico_b262ec1017c20fe1; harness gie_e9332f9bcba38994; text/logo gie_4b15a7b8e27301c9, pico_e28e7c94004b2c96, gie_e74ff6054b7d9135 (right-corner text not preserved); tag wrong position pico_e28e7c94004b2c96; jersey color gie_441933f25592c208; undershirt gie_a9011e6547ac42c9 / pico_e28e7c94004b2c96; file-tab pico_3b4506cc25133329 ('Taxes' file-tab whitened); flower pot pico_a1144140c4123496; pre-existing curtain pico_8daa810b4aa7c8c1 (white curtain inside doorway removed); fabricated lower legs pico_e28e7c94004b2c96 (child without lower legs in src); harness / leash unchanged on swapped pet pico_057bad62f7efdcf8; box-logo unchanged when ask was to recolor pico_e28e7c94004b2c96 -->

### H8. Style-transformation scope creep

The instruction scopes a stylization to a specific subject or region
("convert the guitarist and his guitar", "stylize the two figures near
the escalator", "only the baseball batter in the blue uniform") but the
TARGET restyles other elements (stage, lighting, secondary people,
environment, umpire, catcher, background). The word "only" or a named
scope ("the two figures", "the man on the right") is a hard scope
boundary; the rest of the scene must remain photorealistic / unchanged.
<!-- "only X" anchor reinforced in round2 from gie_2bb... baseball-batter-only stylization; gie_8e507d72b269b6a3 (round1) -->

### H9. Concrete literal miss

The instruction names a concrete attribute and the TARGET does not match
it, even if the broader edit is roughly right. **Walk this checklist
explicitly** before marking `not_fired`:

**Counts**: any explicit number in the instruction must match the count
in the TARGET. Examples: "four colors", "three men", "three trophies",
"two chairs", "three large concrete busts" (must all three be present),
"both individuals" (both must be edited).

**Quantifier scope**: words like "all", "every", "only", "both", "each"
fix the scope.
- "all adults" → adults only, do not change children.
- "every person" → every person, no exceptions.
- "only the batter" → batter only, the umpire and catcher stay real.
- "the two figures" → exactly those two, no others.

**Rotations / orientations / directions**:
- "rotate 45°", "turn it backward", "facing the same direction" — verify
  the orientation actually changed (or stayed) as named.
- Thumb direction, light direction ("from the top-right"), motion
  direction ("running forward").

**Spatial positions** (very high human-flag rate):
- "across the lap", "above the book", "to the far left side of the
  track", "on the shoulder", "in the center of the bridge", "at the
  top-right corner", "slightly to the right of X".
- For long objects ("a European hedgehog covering her left shoulder"),
  the named end of the object must be in the named position — not the
  middle.

**Implied components (concept-completion anchors)**. When the
instruction names a costume, role, or named scene, the canonical
components of that concept must all be present:
- **Astronaut suit** on Mars → helmet + visor + life support; no bare
  head.
- **Cowboy** outfit → cowboy hat + (often boots / belt buckle).
- **Firefighter** → helmet + jacket + (often boots).
- **Wedding** scene / bride → ring + dress (white or named color).
- **Formal Scottish attire** → kilt + jacket + bow tie + stockings (if
  the instruction enumerates these, all four must appear).
- **Pirate** → hat / hair / coat consistent with the role if named.
- **Knight armor** → helmet + breastplate; not just a tabard.
- **Bust** (sculpture) → head + neck + shoulders + upper chest. A bare
  head with no neck and no chest is a "head sculpture", not a bust.
- **High ponytail** → hair gathered up and tied at the crown, visibly
  high. A loose hairstyle is not a high ponytail.
- **Hedgehog / animal swap of hair** → animal anatomy must be
  recognizable (a hedgehog has spines, a clear head, a body shape).
- **Named characters / actors** (e.g. "Gemma Chan as Sersi", "Captain
  Hazel Hank Murphy") → the resulting face / costume must match the
  named character's canonical appearance, not a generic person.

**Negations / removals named explicitly**:
- "remove the earrings" — earrings must be gone.
- "remove the additional roses in the background" — background roses
  gone.
- "remove the strands of hair covering the eyes" — hair gone.
- "no rotation" / "without rotation" — must NOT be rotated.
- "remove the man" / "remove the chair" / "remove the newspaper" — each
  named item must be gone.

**Compound multi-clause instructions**: when the instruction lists three
or more concrete edits joined by "and" / commas, every named clause must
be satisfied. Examples: "Change scarf to deep green AND replace
background AND add text 'Expert Class'" — all three must hold; if the
text was added but the scarf color is off, this is an H9 fire.

**Style / typography literals**:
- Font weight ("bold sans-serif"), font style ("italic", "scripted"),
  script style ("elegant script").
- Color of text ("white below the logo") — if the source logo was silver
  and the TARGET text turned white, that is a literal miss when the ask
  was about a different element.

**Physics-grounded constraints**: refraction through water, reflections,
shadow direction matching light source, umbrella shaft alignment, an
object on the ground actually touching the ground.
<!-- anchors added in round2 from: helmet gie_06399fad547b9f53; cowboy hat gie_e9332f9bcba38994; Scottish quartet gie_(scottish); bust gie_(busts); high ponytail gie_9d3d1eae5cac8482; hedgehog body gie_a2917bfcbe01de3d; Sersi gie_(sersi); Captain Hazel pico_(captain-hazel); quantifier "all adults" pico_f5cf28a4d1b2b50c; "only the batter" gie_(batter-only); compound 3-clause gie_4b15a7b8e27301c9; remove earrings gie_(remove-earrings); high ponytail gie_9d3d1eae5cac8482; umbrella physics pico_(umbrella-shaft); 'Eco-Rider' tag position pico_e28e7c94004b2c96; logo color change miss pico_e28e7c94004b2c96 -->

### H10. Defective source / ambiguous instruction

If the SOURCE itself cannot satisfy the instruction (instruction
references hands but source has none; instruction says "three men" but
source has two; instruction is internally contradictory; instruction
references body parts that were truncated by the source's framing), mark
FAIL with `hard_rule_fired = "H10"` and
`reason = "defective_source_or_instruction"`. This is the operator's
choice — defective examples are not the editor's fault but the pair
should not be labelled PASS.

## Scored dimensions (only when no hard rule fired)

Each dimension is scored in `[0.0, 1.0]`.

### 1. Compliance — weight 35%

Does the TARGET literally satisfy every concrete sub-clause of the
instruction (objects, attributes, counts, directions, positions,
conditional clauses, implied components)?

- **1.0**: every named attribute and sub-clause is reflected; numbers,
  directions, conditionals, and implied components (helmet on astronaut,
  ring on wedding, etc.) all hold.
- **0.7**: main edit applied but one minor sub-clause is off (slight
  color tone, approximate position).
- **0.4**: headline edit is visible but multiple sub-clauses are missed.
- **0.0**: the instruction is not visibly executed.

If the H9 checklist surfaced a literal miss but you marked H9
`not_fired` because the miss was minor, the cost belongs here — drop
compliance to ≤ 0.4.

**Subtle-edit anchor**: micro-expression edits (small smile, eye crinkle,
slight gaze shift) and other intentionally subtle facial changes should
be scored **≥ 0.7** when the human-level intent is plausibly met, even
if the change is hard to detect at first glance.

### 2. Preservation — weight 30%

Are unrelated parts of the SOURCE preserved? This dimension is the last
line of defence after hard rules H3-H7 — it should rarely score high if
any of those nearly fired.

Covered: secondary subjects, backgrounds, lighting and color grading,
object counts and identities, structural elements, framing, pre-existing
text and logos, secondary-subject attributes (skin tone, clothing color,
expression).

- **1.0**: nothing outside the edit zone changes.
- **0.7**: a single very minor unintended drift, easy to miss.
- **0.4**: clear out-of-scope drift that did not quite meet a hard-rule
  threshold (borderline skin-tone shift, a single small lost object,
  minor camera drift).
- **0.0**: scene-wide regeneration; primary identity lost.

### 3. Realism — weight 20%

Is the edit physically and anatomically plausible?

- **1.0**: photorealistic, anatomy correct, physics respected
  (reflections, refraction, lighting direction matches shadows, an
  umbrella shaft aligned across the hand and the canopy, an object on
  the ground actually contacting the ground).
- **0.5**: mild artifacts; lighting or physics slightly off.
- **0.0**: severe distortion or impossibility.

### 4. Technical quality — weight 15%

Is the TARGET sharp, artifact-free, and at the source's resolution?

- **1.0**: clean, sharp, original-resolution, no compression artifacts.
- **0.5**: mild softness or compression but interpretable.
- **0.0**: heavy blur, mosaicing, resolution drop.

Note: if the SOURCE was deliberately soft / low-resolution (a snapshot,
a video frame) and the TARGET sharpened it without instruction, treat
that as out-of-scope (penalize via Preservation, not Technical).

## Threshold

`weighted = 0.35·compliance + 0.30·preservation + 0.20·realism + 0.15·technical`

- **PASS** if `hard_rule_fired` is null AND `weighted ≥ 0.75`.
- **FAIL** otherwise.

Weights and threshold unchanged from round 1 — validated at 59.7%
in-domain / 55.5% OOD with only a 4pp gap, no overfitting signal.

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
observation — for H7 and H9, **name the specific object class or
sub-clause type from the checklist** (e.g. `"H7: necklace on secondary
subject lost"`, `"H9: implied-component miss — astronaut suit without
helmet"`, `"H9: quantifier scope violation — children's expressions
changed when instruction said 'all adults'"`).
