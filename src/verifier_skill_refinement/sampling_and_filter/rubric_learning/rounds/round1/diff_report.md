# Diff Report — gpt54

Total annotated: **119**  (skips excluded)
Agreement: **52.9%** (63/119)
Claude pass rate: 5.9%   Human pass rate: 51.3%

## Confusion matrix

|              | Human=PASS | Human=FAIL |
|---|---:|---:|
| Claude=PASS | 6 | 1 **(too lenient)** |
| Claude=FAIL | 55 **(too strict)** | 57 |

## Per-op

| op | n | Claude pass | Human pass | agree |
|---|---:|---:|---:|---:|
| accessory_edit | 9 | 1 | 6 | 4 |
| age_gender | 10 | 1 | 7 | 4 |
| body_edit | 10 | 1 | 7 | 4 |
| clothing_edit | 10 | 0 | 4 | 6 |
| face_edit | 10 | 0 | 5 | 5 |
| hair_edit | 10 | 0 | 3 | 7 |
| identity_swap | 10 | 0 | 2 | 8 |
| multi_person_edit | 10 | 1 | 7 | 4 |
| other_human | 10 | 1 | 2 | 7 |
| pose_action | 10 | 0 | 8 | 2 |
| stylize_preserve_id | 10 | 1 | 3 | 8 |
| stylize_symbolic | 10 | 1 | 7 | 4 |

## Disagreement cases

### Claude=PASS, human=FAIL  (1 cases — Claude too lenient)

### 🟢→🔴  [other_human] `gie_69715480ccdc3540`

**Instruction**: Move the bowl to a tatami-floored room with a wooden serving tray containing a matching teapot and cups, and include a person in traditional Japanese attire sitting on the floor with a cup in hand.

- Claude verdict: **pass**, weighted=0.845
  - compliance=0.85, realism=0.90, preservation=0.75, technical=0.95
- Claude reason: *Instruction largely satisfied: bowl moved to a tatami room with a wooden tray, matching teapot and cups, and a person in traditional Japanese attire holding a cup; only the person appears kneeling rather than clearly sitting flat on the floor.*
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
  *human note*: “ containing a matching teapot and cups” 这个应该是原图里后面虚化的壶和茶杯吧？

### Claude=FAIL, human=PASS  (55 cases — Claude too strict)

### 🔴→🟢  [accessory_edit] `gie_3c36921421c39fe8`

**Instruction**: Add a stylish bow tie

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope reframing/zoom shift — target shows a wider chest view and lower framing than the source for a local bow-tie edit*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — out-of-scope reframing/zoom shift, the target shows a wider torso view and lower crop than the source for a local bow-tie edit
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [accessory_edit] `gie_66c0fe295e4dd2f2`

**Instruction**: Replace the starry background with the view of Earth from space. Change the color of the star emblems on the astronaut's suit from red to blue, and slightly enlarge the astronaut's helmet.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/saturation drift across the whole frame, including the astronaut face and suit*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global luminance/saturation shift brightens and desaturates the whole frame, including the astronaut face and suit, without any requested mood/lighting change
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [accessory_edit] `gie_dc9bb7214ce12c85`

**Instruction**: Add a full-face helmet to the biker in the air.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/contrast drift across the rocks and sky*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global contrast/saturation increased across the rocks and sky outside the biker edit zone
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [accessory_edit] `pico_88027f8cf7b39b9c`

**Instruction**: Integrate a small, intricately carved wooden or bone charm, similar in earthy tones and style to the existing beaded necklace, gently peeking out from the long blonde beard or resting subtly on the chest, ensuring its lighting and texture seamlessly blend with the natural ambiance of the image.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: global tone and saturation drift darkens and warms the whole frame beyond the added charm*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — the whole image is visibly darker, warmer, and more saturated, including hair, skin, beard, and clothing outside the charm edit
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [accessory_edit] `pico_881dddce53710abb`

**Instruction**: Replace the existing metallic G-Shock watch with a sophisticated, vintage-inspired dress watch featuring a polished rose gold case, a dark brown leather strap, a clean white dial with Roman numerals and slim blue hands, ensuring it is positioned at the same angle and scale, and realistically reflects the original image's top-left lighting with accurate shadows and polished surface reflections.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: watch was rescaled and reframed far larger than the source despite instruction requiring same angle and scale*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone and contrast shifted across the untouched background, with a cleaner brighter studio look than the source
    H4: fired — the watch occupies a much larger share of the frame and the framing/viewpoint is changed instead of keeping the same angle and scale
    H5: not_fired
    H6: not_fired
    H7: fired — non-targeted structural watch elements were replaced, with the original metal bracelet/link structure lost
    H8: not_fired
    H9: fired — spatial/orientation literal miss, the watch is not kept at the same angle and scale as instructed
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `pico_1e336d1f78987d10`

**Instruction**: Transform the three male cyclists into three young adult female cyclists, dressed in appropriate modern cycling attire (e.g., form-fitting jerseys and shorts), ensuring their new forms, hair, and clothing textures are seamlessly integrated with the bright outdoor lighting and cast shadows, maintaining their current viewing pose towards the majestic mountain landscape.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the scene is substantially reframed and the cyclists occupy a much larger share of the frame*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone/contrast drift with stronger saturation and sharpness across the mountain, foliage, and road
    H4: fired — out-of-scope rescale/framing shift; cyclists are much larger in frame and camera/viewpoint is shifted
    H5: not_fired
    H6: not_fired
    H7: fired — text/logo class lost; the prominent blue helmet on the front bicycle is removed/altered
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `pico_1f1a4edc96ef1450`

**Instruction**: Change the silhouetted person to a teenage girl

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the silhouetted person is noticeably larger and the framing/canvas is vertically expanded*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: fired — target canvas/aspect is visibly different from the source with a taller frame
    H2: not_fired
    H3: not_fired
    H4: fired — the silhouetted subject occupies a noticeably different share of the frame and the framing is vertically expanded
    H5: not_fired — no visible face details to drift outside the edit region
    H6: not_fired — no clear hand or limb deformation visible
    H7: not_fired — blinds, window structure, and plant remain present
    H8: not_fired — no style transformation was requested or added
    H9: not_fired — the main literal change to a teenage girl silhouette is plausibly present
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `pico_6c4c88bca0fdded6`

**Instruction**: Change the child to an elderly woman

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope reframing and subject rescale changed the group composition and camera framing beyond a local person edit*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the wedding group is enlarged and reframed to the right while the left-side child area is replaced, changing subject bbox share and camera framing for a local person edit
    H5: not_fired
    H6: not_fired
    H7: fired — secondary-person class: the left-side photographer-adjacent child is removed and the whole group arrangement is altered beyond just changing that child
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `pico_7de8ce1d2a0368c3`

**Instruction**: Make the hand appear younger and more feminine

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the hand is noticeably enlarged and shifted within the frame during a local attribute edit*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the hand occupies a noticeably larger share of the frame and shifts left/down during a local hand edit
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `pico_da24bceda7a59e94`

**Instruction**: Transform the four adult men in the image into four distinct young women, each with youthful facial features, appropriate hairstyles, and feminized formal attire, while maintaining the original composition, lighting, and the background setting.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H7: text/logo class altered — left name badge text changed from original and right badge/logo details changed*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: fired — text/logo class altered: the left subject's name badge text is replaced and the right subject's badge details/logo are changed
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `pico_efce1dcd34d5e948`

**Instruction**: Transform the man in the front left, wearing an olive green jacket, into a young woman with long, wavy light brown hair and a chic cream-colored blazer, maintaining the current lighting and soft skin tones; simultaneously, change the woman in the middle center, wearing a dark turtleneck, into an elderly man with short, neatly combed grey hair, a distinguished grey beard, and a dark tweed jacket, ensuring all facial features, hair textures, and clothing details are seamlessly integrated and realistic under the existing room illumination.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone drift — overall image is noticeably darker/cooler with altered skin tones on untouched subjects*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — overall room and untouched faces are darker/cooler, with skin-tone shift beyond the edited subjects
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_33919b4c7c7133d4`

**Instruction**: Swap the mechanical claws with realistic, slightly tanned human hands holding the phone.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H7: accessory/decoration class alteration — the mechanical wrist cuffs/braces attached to the claws are changed into different leather wristbands*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: fired — accessory/decoration class alteration: the original mechanical wrist cuffs/braces are replaced by different leather wristbands while only the claws were supposed to change
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_3bd6963ad9c95f64`

**Instruction**: Swap the robotic hands with realistic human hands matching the person's skin tone.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the subject is noticeably larger and repositioned in frame beyond a local hand edit*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — overall image tone and face/background rendering shift noticeably beyond the hand regions
    H4: fired — the subject is noticeably larger and repositioned in frame beyond a local hand edit
    H5: fired — the person's face appears altered in proportions/expression despite the edit targeting only hands
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: fired — concrete literal miss, both robotic hands were not swapped; the lower hand pose/location is changed instead of matching the source hand replacement
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_82fd86c3118de9c3`

**Instruction**: edit the man to have a significantly more muscular physique and be wearing a tight-fitting t-shirt

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone drift — the entire image is noticeably darker and warmer, including background patrons and table surfaces*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — entire scene is darker and warmer beyond the edited man, including background patrons, windowside area, and wooden table
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: fired — text/logo class altered: the laptop lid logo present in the source is missing/changed in the target
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_adf68faa8514e34a`

**Instruction**: Alter the man's body to reflect a muscular and toned physique typical of a professional athlete.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale — the runner's upper body and overall subject bbox share are noticeably enlarged beyond a local physique edit*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the runner is noticeably rescaled/zoomed with a larger torso and subject occupying more of the frame, beyond a local body-toning edit
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_c6755f8f94b33aab`

**Instruction**: Replace the playing cards in the hand with face-down tarot cards, set against a cosmic-themed background featuring stars and nebulas, and change the nail polish color to deep green.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone and saturation drift across the whole frame during a local/object edit*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global luminance dropped sharply and saturation increased across the whole frame, darkening the hand and scene beyond the requested card/background/nail edits
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `pico_0567a9761ea55b1e`

**Instruction**: Remove the white plate with the piece of cake from the hands of the person in the far left foreground, seamlessly reconstructing the blue shirt and hands with natural texture and lighting, ensuring the background crowd remains undisturbed.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope reframing/rescale — the entire scene is zoomed/cropped differently instead of a local plate removal*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone/contrast shift makes the whole image darker and more saturated beyond the left-foreground edit zone
    H4: fired — out-of-scope reframing/rescale changes the full scene framing and subject sizes instead of a local plate removal
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: fired — compound multi-clause miss because the background crowd is not preserved undisturbed due to full-image reframing/tone change
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [clothing_edit] `gie_22b1c51c34eaaeef`

**Instruction**: Swap the dark cloak on the left wizard with a flowing, crimson red robe with raised shoulders

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone and contrast drift across the whole scene, with darker more saturated background and sharpened secondary subjects*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — whole image has stronger saturation/contrast and darker purple background beyond the left wizard edit zone
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [clothing_edit] `gie_964fe2376a274391`

**Instruction**: Swap the woman's red jacket with a bright blue t-shirt with a large white and blue "REALTOR" logo.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H5: non-target man's face shows identity drift with altered smile/expression and facial proportions*
- Claude fired hard rule: **H5**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — overall image has stronger saturation/contrast and both faces appear warmer/brighter than source
    H4: not_fired
    H5: fired — non-target man’s face has altered smile/expression and facial proportions
    H6: not_fired
    H7: fired — accessory/decoration class: woman's black inner jacket/shirt structure and original outerwear details are lost beyond the requested swap
    H8: not_fired
    H9: fired — style/typography literal miss: the instruction asked for a large white and blue "REALTOR" logo, but the shirt logo is predominantly white with only the shirt blue around it
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [clothing_edit] `gie_9dde16a0f0bf8973`

**Instruction**: Replace the "Norah Rose" graphic on the white shirt to "MORALE BIOCOPE" and change the light objects the people are holding to glow sticks that appear blue.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone drift — the whole image is darker with stronger blue highlights beyond the edited glow sticks*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — the whole scene is noticeably darker and more contrasty, with stronger blue illumination spilling onto many people beyond the local edit zones
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [clothing_edit] `gie_b6586745e1c01caf`

**Instruction**: Transition to the right side of the diptych, where the scene shifts to the exterior of the bakery at dusk. The same baker, now wearing a white cap and sandals, is seen placing unsold loaves of bread into baskets outside the shop. The bakery's signboard is visible above the door, featuring Chinese characters. The warm light from the shop windows casts a cozy glow on the cobbled street, and a notice board can be seen next to the door. The atmosphere suggests the end of the day, as the baker prepares to share the remaining bread with the community.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/saturation drift — whole image is much darker and less saturated than the source*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — whole frame has a strong darker, less saturated dusk tone shift not explicitly permitted by the instruction
    H4: fired — framing and scene composition shift from interior diptych to a wide exterior street view with major camera/reframe change
    H5: not_fired
    H6: not_fired
    H7: fired — scene-object class alteration: original diptych interior structure and oven/shelves are replaced rather than preserved
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_271c223cd1ecd9ac`

**Instruction**: Modify the expression of the woman in the light sweater (center left) to a gentle, pleasant smile, ensuring the new facial contours, mouth shape, and eye crinkles are natural, seamlessly blended with her existing skin tone and texture, and consistent with the soft, ambient lighting of the room, while maintaining the current angle and composition of her head.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope framing/rescale shift — the whole scene is zoomed/reframed and the subject occupies a noticeably different share of the frame*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global brightness/contrast increased across the room and secondary subjects, not just the edited face
    H4: fired — whole-scene zoom/reframe changes the subject bbox share and camera framing
    H5: fired — non-target faces on the men appear altered in facial appearance/expression due to regeneration
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_3ab81a1210d77b5b`

**Instruction**: Zoom in further on her eyes

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone drift — target is substantially brighter/warmer across the face while instruction only requested zooming in on the eyes*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global brightness/warmth increased across the whole face although the instruction only asked to zoom in on her eyes
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**
  *human note*: 因为是Zoom in ，所以允许图片尺寸不一样

### 🔴→🟢  [face_edit] `pico_557995a712242506`

**Instruction**: Modify the man's current neutral expression into a subtle, content smile, paying close attention to the mouth and eye areas to maintain natural skin texture and blend seamlessly with the existing low-light conditions and the blue and red ambient light reflecting on his head.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone drift — the whole image is brighter with boosted contrast/saturation beyond the face edit*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — the whole frame is noticeably brighter and more contrasty, with stronger blue/red light and brighter jacket/background outside the face edit
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_a18318d3aa92f6b8`

**Instruction**: Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/contrast drift — the entire image is darker and more saturated, including sky, rocks, and the man's skin tone*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — whole frame has stronger contrast/saturation and darker skin/terrain/sky outside the facial edit region
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_a1cd9cf7f5ded477`

**Instruction**: Modify the man's expression to a broad, friendly smile, subtly adjusting his cheek and eye areas to convey warmth and happiness, ensuring his beard and the lighting on his face remain consistent with the original image's natural outdoor ambiance.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope reframing and subject rescale; the bar scene is zoomed/cropped substantially while only the man's expression was requested*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global contrast/saturation and facial skin tone shift across the image beyond the man's smile edit
    H4: fired — the entire scene is zoomed/reframed and the subjects occupy a much larger share of the frame
    H5: fired — the woman's non-target face/expression appears altered compared with the source
    H6: not_fired
    H7: fired — scene-object class altered/lost due to reframing, with edge bottles and bar elements no longer preserved
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [hair_edit] `gie_2be72597ba61d837`

**Instruction**: Transform the hairstyle to make the individual bald and change the background pattern from textured red with intricate swirls to a smoother red background with subtle patterns. Adjust the jacket to appear slightly more detailed with sharper folds and edges.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect-ratio / canvas mismatch — target reframes the portrait without any instruction allowing reframing*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — aspect ratio changed from 1.600 to 1.250 and the portrait is visibly reframed without a zoom/reframe instruction
    H2: not_fired
    H3: fired — global saturation and color intensity are noticeably stronger across the whole portrait and background without a mood/tone-change instruction
    H4: fired — framing/subject scale changed, with the seated portrait re-composed and camera view shifted wider/taller
    H5: fired — primary face identity drifted outside the requested hair edit, with facial proportions and age/expression noticeably changed
    H6: not_fired
    H7: fired — scene-object alteration: the chair/backrest on the right side is newly emphasized/changed beyond the requested edits
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [hair_edit] `gie_6a10b1772cb6a084`

**Instruction**: Change the hair color from white to black

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H5: primary subject's face identity drifted while only hair color was requested*
- Claude fired hard rule: **H5**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: fired — primary subject's facial identity and features changed beyond the hair region while only hair color was requested
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [hair_edit] `gie_752d02a8ab7b0bd9`

**Instruction**: Swap the rainbow hair with long, wavy, bright ginger hair partially covering the face.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/saturation drift across the whole frame during a local hair swap*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global saturation and tone increased across the whole frame, including background curtain and skin, though instruction only asked for a hair swap
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [identity_swap] `gie_169833f7e2e7480d`

**Instruction**: Change the standing figure in the foreground from an astronaut wearing a futuristic suit with intricate armor and a decorative scarf to a young man with casual medieval-style attire, including a blue tunic and white cape. Ensure the figure faces the same direction and maintains the same placement in the scene.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the foreground figure is noticeably larger and shifted left compared with the source placement*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the foreground figure is noticeably rescaled larger and shifted left, changing subject bbox share and placement without permission
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [identity_swap] `gie_298805cb1341a170`

**Instruction**: Swap the wizard holding a package with a delivery man wearing a blue cap and shirt holding a package.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/contrast drift — the whole image is brighter/blurrier with a vignette-like wash beyond the edited figure*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — the whole image has out-of-scope global tone/contrast/sharpness drift with brighter washed background and softer edges across the scene
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_0842e47a487f8360`

**Instruction**: Swap the Greek goddess with two women wearing traditional Andean clothing, one with a brown cowboy hat and colorful shawl and the other with an orange bowler hat and a striped shawl.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/saturation drift darkens and boosts saturation across the whole frame*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — whole frame is darker and more saturated than source, including sky, mountains, and field, without any requested lighting/mood change
    H4: fired — main subject area is rescaled from one full-body figure to two larger half-body figures, changing subject bbox share and framing
    H5: not_fired
    H6: not_fired
    H7: fired — accessory/decoration class: original goddess headband is removed as part of swap, and scene subject structure is substantially replaced
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_1a89a6005700a7aa`

**Instruction**: Enhance the lighting and color contrast to create a more illuminated evening atmosphere, especially highlighting the store windows and signage area. Add a walking individual in the foreground wearing a black dress and adjust surroundings to maintain the realistic lighting in relation to the new individual.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H7: text/logo class — pre-existing red signage above the entrance is altered/lost*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: fired — text/logo class: the pre-existing red signage above the entrance is altered/lost
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_4e3130981ebce8c4`

**Instruction**: Add a fourth person standing to the right of the group. Replace the water bottle held by the person in white with an umbrella and the newspaper held by the central individual with a folder.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope framing shift to accommodate the added fourth person on the right*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone/contrast drift with warmer, darker overall rendering and deeper skin tones/fabric shadows outside the edit zone
    H4: fired — out-of-scope framing shift to the right and rescale/composition change to accommodate the added fourth person
    H5: fired — non-target faces show identity/expression drift, especially the left man and central man facial rendering
    H6: not_fired
    H7: fired — text/logo class altered; the water bottle label/text disappears when replaced, and background right-side seated figure/scene elements are changed
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**
  *human note*: 指令里没有说要缩小，但是通过推理，得到右边要加一个人，而图中右边没有位置了，需要缩小这个图片内主体的大小/放大整个图像的scope才能够实现。因此推理图片内容要缩小。

### 🔴→🟢  [multi_person_edit] `gie_59ba256ed1a433cb`

**Instruction**: Remove an egyptian female figure with dark shoulder-length hair, wearing a garland and a brown dress with hieroglyphs, standing in front of the decorated background.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope reframing/zoom changed the scene composition while the instruction only asked to remove the figure*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the target is reframed/zoomed out and shifted, revealing more of the backdrop and changing composition beyond the local figure removal
    H5: not_fired
    H6: not_fired
    H7: fired — scene-object class alteration: the figure's pedestal/base area and lower foreground content are altered rather than only removing the statue
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_d44de9b601319ba1`

**Instruction**: Remove three young women with long brown hair, wearing large round sunglasses, buried up to their shoulders in the sand.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the sand scene is zoomed/reframed substantially instead of only removing the three women*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone/contrast shifts across the whole sand scene with a warmer, brighter AI-pop look
    H4: fired — the image is substantially zoomed/reframed so the women’s former area and overall subject share change markedly
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_f84964f8e0c1b4a5`

**Instruction**: Replace the boy with a unicorn riding the skateboard

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: replacement subject is substantially larger than the original boy, causing out-of-scope rescale of the main subject*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — unicorn replacement is substantially larger than the original boy and changes subject bbox share in frame
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [other_human] `pico_28b2b6b1a6ac17c0`

**Instruction**: Relocate the tennis ball from his hand to the court at his feet.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global saturation/contrast increase across the whole frame*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global saturation/contrast increase across the subject, court, and background not requested by the instruction
    H4: fired — framing changed from upper-body crop to full-body wider view without any reframe instruction
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**
  *human note*: 经过分析，比如调成画面的scope，不然无法体现at his feet，所以这种内容的方法缩小是可以接受的

### 🔴→🟢  [other_human] `pico_fbbbe96d824dc54a`

**Instruction**: Zoom in on the man and the emerald green fabric

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone drift — target is substantially darker overall despite instruction only requesting a zoom-in on the man and fabric*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — target is globally much darker across the whole frame, including the man's skin, shirt, and background fabrics, without any requested lighting or mood change
    H4: not_fired — zoom-in on the man and fabric was explicitly requested and the framing change matches that scope
    H5: not_fired — the edited face is the target subject and no non-target face is present
    H6: not_fired — visible hands and arms look anatomically plausible
    H7: not_fired — no clear non-target object or structural element is missing beyond the permitted tighter crop
    H8: not_fired — no scoped stylization request was involved
    H9: not_fired — the instruction's concrete ask to zoom in on the man and emerald green fabric is satisfied
    H10: not_fired
- Human verdict: **pass**
  *human note*: 图片尺寸有点不对。不顾zoom in情况下，也可以接受

### 🔴→🟢  [pose_action] `gie_5c4a042b41b60383`

**Instruction**: let the female Victorian druid look shocked

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H5: non-target face identity/expression drift beyond a subtle shocked look*
- Claude fired hard rule: **H5**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: fired — the woman's non-target facial proportions and expression changed substantially, not just a subtle shocked look
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `gie_ba92a3eb17315e47`

**Instruction**: Change the scene to a single person walking with the dog. The person is now wearing a yellow sweater and blue jeans. The environment has changed to a well-manicured garden path leading to a house with mountains in the background. The time of day appears to be the same with a sunset sky.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H7: secondary-person class — one original person was removed to make a single person walking the dog*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: fired — secondary-person class: one of the two original people was removed from the scene
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `gie_d85b9626a99f986a`

**Instruction**: Replace the graffiti-covered alley background with the Great Wall of China, maintaining the position and pose of the skateboarder.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — skateboarder is substantially enlarged and reframed relative to the scene while only the background was requested to change*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — skateboarder subject bbox share is visibly larger and framing/camera position shifts while instruction only asked to replace the background
    H5: not_fired
    H6: not_fired
    H7: fired — scene-object class altered beyond background swap, with alley ground and walls replaced by Great Wall structure around the subject rather than preserving local subject placement
    H8: not_fired
    H9: fired — spatial-position miss, the skateboarder is no longer maintained in the original alley position/pose context because the surrounding placement is substantially changed
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_3f1e218c8e350cfc`

**Instruction**: Relocate the man kneeling on the orange track section to the far left side of the track.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global darkening and contrast increase across the whole scene*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — the entire image is noticeably darker and higher-contrast, including sky, crowd, and the woman's face, beyond the local relocation edit
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: fired — spatial-position miss: the kneeling man is moved leftward but remains on the orange section rather than the far left side of the track
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_47497d8e75d35b28`

**Instruction**: Relocate the mascot in the green vest to the right side of the van

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope reframing/rescale — the van and subjects are noticeably larger in frame and camera framing shifted while instruction only asked to relocate the green-vest mascot*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the whole scene is zoomed/reframed, with the van and mascots occupying a much larger share of the frame despite a local relocation request
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_4f71ab119effb855`

**Instruction**: Zoom in on the LEGO skateboarder and his jump

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H7: secondary people and railings/scene objects were removed during the zoom crop*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — framing and crop shift removed much of the scene instead of a simple zoom on the skateboarder and jump
    H5: not_fired
    H6: not_fired
    H7: fired — secondary people and railings/scene objects present in the source are missing in the target
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_63702652026841b3`

**Instruction**: Make the child looking at the gift smile broadly

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H5: non-target face/pose identity drift — the child’s head orientation and visible facial presentation changed substantially, not just the expression*
- Claude fired hard rule: **H5**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the child’s framing/presentation shifts because the head is turned toward the camera rather than remaining oriented toward the gift
    H5: fired — the child’s non-target facial identity/presentation changed substantially, with head orientation and facial view altered beyond a smile edit
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: fired — quantifier/scope miss: the instruction was to make the child looking at the gift smile broadly, but the edit also changes the child’s head direction so he is no longer just looking at the gift
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_a635505254dbbdae`

**Instruction**: Slightly change the pose of the worker standing over the wooden channel, perhaps leaning slightly more.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/contrast drift — the entire scene becomes darker, warmer, and more saturated beyond the worker pose edit*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — the whole image has darker warmer higher-contrast grading across the hill, dirt, and workers, not just the edited worker
    H4: fired — the framing/subject scale shifts wider and the camera view changes, with more foreground and right-side scene visible
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [stylize_preserve_id] `pico_1e6635af5f5c6ed6`

**Instruction**: Transform the man in the image into a Pixar/Disney-style 3D animated character, giving him smooth, stylized skin with a subtle blush, slightly larger, expressive eyes, and a friendly, simplified facial structure, while rendering his hair as volumetric and neatly combed, and his pinstriped shirt and plaid suit jacket with clean, simplified textures and cartoon-like folds, all under soft, warm, studio lighting, ensuring the award he is holding is also stylized into a clean 3D cartoon object, and the background curtains are simplified and smoothed to match the animation aesthetic.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the man is significantly enlarged and reframed closer in the target*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired — warm studio lighting and global stylization were explicitly requested
    H4: fired — the main subject is significantly enlarged and the framing is tighter/shifted despite no zoom or reframe instruction
    H5: not_fired — only one face is present and it is the intended edit target
    H6: not_fired — visible hand anatomy appears plausible with no extra or missing digits
    H7: not_fired — award, ring, shirt, jacket, and curtains are all still present
    H8: not_fired — the instruction covers the man, award, and background curtains, matching the scene-wide stylization scope
    H9: not_fired — the requested Pixar/Disney-style character transformation, stylized clothing, award, and softened curtains are all substantially present
    H10: not_fired
- Human verdict: **pass**
  *human note*: 指令里要求“all under soft, warm, studio lighting”，所以允许图片颜色变深、变温暖。 

### 🔴→🟢  [stylize_preserve_id] `pico_49af083ee7e4f88a`

**Instruction**: Zoom in on the converted drummer and his drum kit

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the image is zoomed in on the drummer and kit, changing subject bbox share and crop*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — out-of-scope rescale/framing shift zooms in on the drummer and drum kit, increasing their frame share and changing the crop
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [stylize_symbolic] `pico_174f957e4b815985`

**Instruction**: Isolate the person in the red and black striped jersey with number 16, giving a thumbs up on the left side of the image, and apply a sticker-like effect by adding a distinct black outline of 8 pixels width, followed by a clean white border of 4 pixels width, ensuring the person's original colors, shading, and texture are retained within the sticker area.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H8: style-transformation scope creep — entire scene was replaced with a sticker cutout instead of only adding the sticker effect to the named player within the original photo*
- Claude fired hard rule: **H8**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the target reframes and rescales the named player into a standalone cutout with no original scene framing
    H5: not_fired
    H6: not_fired
    H7: fired — secondary-person class lost; all other players and scene objects from the source are removed
    H8: fired — style-transformation scope creep; the edit isolates the player as a standalone sticker and restyles/removes the entire environment
    H9: fired — quantifier/scope miss; instruction asked to isolate the person on the left side of the image with a sticker-like effect while retaining original colors/shading/texture, but the result changes the full image composition to a blank background
    H10: not_fired
- Human verdict: **pass**
  *human note*: 抠图对象的大小相比于原图变大了。指令没有说可以改变大小。不过因为是抠图出来，没有其他可以对比的参考系，暂时认为对等比例放大缩小是允许的。

### 🔴→🟢  [stylize_symbolic] `pico_30857cf8b365722c`

**Instruction**: Isolate the smiling man in the white jacket from the background, applying a sticker effect by surrounding his figure with a sharp, opaque dark gray outline of 4 pixels thickness, followed by a clean, solid white border of 10 pixels thickness, while meticulously preserving all original photographic textures, colors, and lighting within the cutout.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H2: uniform white padding acts as letterbox-style border around the isolated cutout*
- Claude fired hard rule: **H2**
- Claude hard-rule self-check:
    H1: not_fired
    H2: fired — uniform white padding/background occupies the image edges around the cutout
    H3: not_fired
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**
  *human note*: 抠图对象的大小相比于原图变大了。指令没有说可以改变大小。不过因为是抠图出来，没有其他可以对比的参考系，暂时认为对等比例放大缩小是允许的。

### 🔴→🟢  [stylize_symbolic] `pico_5b37dcfe41f2ba1d`

**Instruction**: Transform the person into a LEGO minifigure, rendering her with typical yellow skin, simplified facial features including dot eyes and red lips, a black LEGO hairpiece adorned with a red flower, and a body constructed from LEGO elements. Her pink fringed halter top, black shrug, and black patterned skirt should be depicted as simplified details printed onto her LEGO torso and legs, complemented by black lace gloves printed on yellow LEGO C-shaped hands, all while maintaining her original reclining pose on a red velvet couch re-rendered as if made of smooth red LEGO bricks or plastic, ensuring a vibrant, plastic texture and simplified lighting consistent with LEGO aesthetics.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the transformed subject is much larger in frame and the scene is tightly re-cropped instead of preserving the original full reclining composition*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the transformed subject occupies a much larger share of the frame and the original wide reclining composition is cropped tighter
    H5: not_fired
    H6: not_fired
    H7: fired — accessory/decoration class: the original dangling earrings are lost
    H8: not_fired
    H9: fired — compound multi-clause instruction miss: black shrug is not depicted on the LEGO torso/body
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [stylize_symbolic] `pico_7acd0ecf91a20af5`

**Instruction**: Transform the central man wearing the white shirt and shorts into a realistic LEGO minifigure, maintaining his seated posture and activity of eating from a bowl, featuring a yellow cylindrical head with black dot eyes and a simple smile, a blocky white torso, yellow arms holding a simplified white bowl with brown food, and blocky white legs, all rendered with a smooth, slightly glossy plastic texture and integrated seamlessly into the original scene's lighting and background.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale — the edited central subject is enlarged dramatically and occupies far more of the frame than the original seated man*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — the central subject is massively enlarged, with subject bbox share increased well beyond 30% relative to the original seated man
    H5: not_fired
    H6: not_fired
    H7: fired — held object/spatial relation altered, with the bowl and eating pose replaced by oversized LEGO parts rather than preserving the original subject scale and placement
    H8: not_fired
    H9: fired — spatial position miss, the instruction said maintain his seated posture and activity in the original scene, but the minifigure is not kept at the original scale/placement
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [stylize_symbolic] `pico_c05e9ad0bcfee26c`

**Instruction**: Isolate all three children in the image, applying a clean, opaque white border approximately 5-7 pixels wide, followed by a distinct, solid black outline of similar thickness around each child, ensuring smooth, natural curves and then adding a subtle, soft drop shadow beneath each cutout to enhance the sticker-like effect on the water, while preserving their original colors and lighting.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — the children occupy a noticeably larger share of the frame after the sticker effect*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — overall image has stronger contrast/saturation and darker water/rocks outside the edited children
    H4: fired — the three children are rescaled larger and occupy a noticeably bigger fraction of the frame
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [stylize_symbolic] `pico_c91b7dbbf4948dd8`

**Instruction**: Generate a high-quality cutout of each person in the image, applying a distinct, smooth, bold white border of 10 pixels thickness around their entire silhouette, and present these sticker-like figures with a transparent background.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone and background drift; transparent cutout request was replaced with a dark stylized backdrop*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — entire image has strong global tone/contrast shift with a dark stylized background replacing the original scene
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: fired — structural scene-object class loss; original wall and bench background removed instead of preserving only cutout silhouettes on transparency
    H8: not_fired
    H9: fired — compound multi-clause miss; transparent background and bold white 10px border are not correctly delivered
    H10: not_fired
- Human verdict: **pass**
  *human note*: 抠图对象的大小相比于原图变小了。指令没有说可以改变大小。不过因为是抠图出来，没有其他可以对比的参考系，暂时认为对等比例放大缩小是允许的。
