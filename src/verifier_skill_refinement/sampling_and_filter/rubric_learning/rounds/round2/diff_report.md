# Diff Report — round2_v6_OOD

Total annotated: **236**  (skips excluded)
Agreement: **54.7%** (129/236)
Claude pass rate: 61.4%   Human pass rate: 43.2%

## Confusion matrix

|              | Human=PASS | Human=FAIL |
|---|---:|---:|
| Claude=PASS | 70 | 75 **(too lenient)** |
| Claude=FAIL | 32 **(too strict)** | 59 |

## Per-op

| op | n | Claude pass | Human pass | agree |
|---|---:|---:|---:|---:|
| accessory_edit | 20 | 14 | 11 | 15 |
| age_gender | 20 | 10 | 8 | 10 |
| body_edit | 20 | 11 | 10 | 13 |
| clothing_edit | 20 | 11 | 7 | 12 |
| face_edit | 19 | 13 | 12 | 12 |
| hair_edit | 20 | 14 | 6 | 8 |
| identity_swap | 18 | 6 | 9 | 11 |
| multi_person_edit | 20 | 10 | 7 | 11 |
| other_human | 20 | 14 | 14 | 12 |
| pose_action | 19 | 10 | 7 | 8 |
| stylize_preserve_id | 20 | 18 | 5 | 7 |
| stylize_symbolic | 20 | 14 | 6 | 10 |

## Disagreement cases

### Claude=PASS, human=FAIL  (75 cases — Claude too lenient)

### 🟢→🔴  [accessory_edit] `gie_10df5aeb6514ae5c`

**Instruction**: Swap the viking helmet with a metallic, toothed, single red-eyed ghoul mask covering the lower half of his face.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Instruction fully satisfied with no scope creep or errors; mask replaced helmet as specified.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone or skin tone shift detected
    H4: not_fired — no subject rescale or framing shift
    H5: not_fired — face identity features on non-target regions unchanged
    H6: not_fired — no hand/limb deformation
    H7: not_fired — no loss of non-target objects or accessories
    H8: not_fired — style change localized only to target mask region
    H9: not_fired — all named concrete attributes met (metallic, toothed, red-eyed mask covering lower face)
    H10: not_fired — source and instruction valid and consistent
- Human verdict: **fail**

### 🟢→🔴  [accessory_edit] `gie_4b15a7b8e27301c9`

**Instruction**: Change the scarf color to deep green; replace the background with a cityscape at sunset, and add the text 'Expert Class' in white below the 'MASTERCLASS' logo at the bottom right corner.

- Claude verdict: **pass**, weighted=0.910
  - compliance=1.00, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *Instruction fully applied with scarf color changed to deep green, background replaced with cityscape at sunset, and 'Expert Class' text added below 'MASTERCLASS' logo; slight out-of-scope background replacement reduces preservation slightly.*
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
  *human note*: 人物面部锐化了。右下角logo颜色不一样。原图偏银色，字体粗。生成图偏白，字体细

### 🟢→🔴  [accessory_edit] `gie_f2bf66acab72d660`

**Instruction**: Add a golden retriever puppy sitting on the ground among the scattered items in the foreground, slightly to the right of the person wearing a gas mask.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Golden retriever puppy correctly added right of gas mask person with no unintended changes*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged with no recrop
    H2: not_fired — no letterbox uniform padding visible
    H3: not_fired — no global or local tone/contrast/skin tone drift detected
    H4: not_fired — no out-of-scope rescale or framing shift, main subject size and position stable
    H5: not_fired — no identity or face drift on any non-target or target subjects
    H6: not_fired — no hand/limb deformation visible in any subject
    H7: not_fired — no loss or alteration of non-targeted objects or decorations
    H8: not_fired — no out-of-scope style transform beyond added puppy
    H9: not_fired — concrete literal match: puppy added correctly as stated
    H10: not_fired — source clearly supports and instruction unambiguous
- Human verdict: **fail**

### 🟢→🔴  [accessory_edit] `pico_8509f64e6c7e238a`

**Instruction**: Change the mariachi's red bow tie to a deep blue color

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules clear; bow tie color changed precisely as instructed with full preservation of scene and realism.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding detected
    H3: not_fired — no out-of-scope tone or skin tone shift; skin tones consistent
    H4: not_fired — no subject rescale or framing shift observed
    H5: not_fired — no identity or face drift outside edit region detected
    H6: not_fired — no hand or limb deformations visible
    H7: not_fired — no non-targeted objects lost or altered (all accessories and secondary people intact)
    H8: not_fired — no style transformation beyond scoped bow tie
    H9: not_fired — compliance with changing only the mariachi's bow tie color from red to deep blue matched; correct concrete attribute edit
    H10: not_fired — source and instruction are valid and non-contradictory
- Human verdict: **fail**
  *human note*: 图片整体色点变冷了

### 🟢→🔴  [age_gender] `gie_e58e2dcfa2519d06`

**Instruction**: Alter the painting to show the man with white hair and more pronounced wrinkles, suggesting advanced age.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The man shows white hair and more pronounced wrinkles as requested; no other unintended changes were observed.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match
    H2: not_fired — no letterbox padding found
    H3: not_fired — no out-of-scope tone or skin tone drift detected
    H4: not_fired — no out-of-scope rescale or framing shift; subject size and position consistent
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted objects lost or altered
    H8: not_fired — no style-transformation scope creep
    H9: not_fired — no concrete literal misses; white hair and wrinkles added as requested
    H10: not_fired — source is sufficient for instruction
- Human verdict: **fail**
  *human note*: 背景树林的颜色变深了。老人肤色变黄了。老人的帽子帽檐形状和颜色都和原图不一样。

### 🟢→🔴  [age_gender] `gie_e9332f9bcba38994`

**Instruction**: Transform the elderly woman into a young woman, change the kimono to a denim jacket and skirt to jeans, and adjust the hair to a pink color.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All edit instructions were fully met with no out-of-scope changes or errors.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no out-of-scope global tone or skin tone shifts beyond edit
    H4: not_fired — no out-of-scope rescale or framing shifts detected
    H5: not_fired — no identity/face drift outside edit region; only one subject
    H6: not_fired — no hand or limb deformations visible
    H7: not_fired — no non-targeted object lost or altered; backpack, bench preserved
    H8: not_fired — style changes limited to target subject as instructed
    H9: not_fired — all concrete literals met: elderly → young woman, kimono → denim jacket and jeans, hair pink
    H10: not_fired — source and instruction consistent and valid
- Human verdict: **fail**
  *human note*: 画面的色调更加显眼了。但是指令没有要求对比度加强，色彩要变得鲜艳

### 🟢→🔴  [age_gender] `pico_057bad62f7efdcf8`

**Instruction**: Transform the male subject into a young woman, ensuring her facial features, hairstyle, and body shape are distinctly feminine while retaining the iconic tweed jacket, bow tie, and cowboy hat, and seamlessly integrating her into the existing desert town setting with accurate lighting and shadows.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All concrete instruction elements applied precisely with perfect preservation and photorealistic quality.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no uniform-color padding borders detected
    H3: not_fired — no out-of-scope tone or skin tone shifts outside edit area
    H4: not_fired — no rescale or framing shift of subject or background
    H5: not_fired — identity of any secondary subjects or secondary faces unchanged
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — all secondary objects (hats, bow tie, jacket, background crates, poles) preserved
    H8: not_fired — style change only on primary subject as instructed
    H9: not_fired — all named literal edits applied (female transformation, jacket, bow tie, cowboy hat, lighting and setting integration)
    H10: not_fired — instruction is clear and source image fully satisfies requirements
- Human verdict: **fail**
  *human note*: "retaining the iconic tweed jacket, bow tie, and cowboy hat" 这些概念虽然保留了，但是和原图不一样，没有全部保留

### 🟢→🔴  [age_gender] `pico_3b4506cc25133329`

**Instruction**: Transform the swimming dog into a playful, fluffy brown puppy, maintaining the natural lighting and water texture, ensuring the existing harness and leash are scaled appropriately to its new size.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits correctly applied with no out-of-scope changes or artifacts*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — natural lighting and water texture preserved with no tone shift
    H4: not_fired — no out-of-scope zoom, framing or camera shift
    H5: not_fired — only one subject (dog), identity not altered outside edit
    H6: not_fired — no hand/limb deformation visible
    H7: not_fired — existing harness and leash preserved and scaled appropriately
    H8: not_fired — style transformation scoped only to the dog
    H9: not_fired — concrete sub-clauses (fluffy brown puppy, harness and leash scaled) met
    H10: not_fired — source and instruction compatible and clear
- Human verdict: **fail**
  *human note*: 看不出狗狗有existing harness

### 🟢→🔴  [age_gender] `pico_5183682ffc7db91b`

**Instruction**: Transform the older man on the left into a young woman with a youthful appearance and the younger man on the right into an older woman with a graceful, mature look, ensuring realistic skin textures, appropriate hairstyles, and natural facial expressions that blend seamlessly into the existing image's lighting and background.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Successful gender and age transformation with natural facial expressions and hair, no out-of-scope changes or errors.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio closely matched, no canvas change detected
    H2: not_fired - no uniform letterbox padding ≥2% on edges
    H3: not_fired - no out-of-scope tone, skin tone, or lighting shifts detected
    H4: not_fired - subject bounding boxes similarly sized, no framing or camera shifts
    H5: not_fired - no identity or face feature drift outside edit regions
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no non-target objects lost or altered (accessories, secondary people, furniture)
    H8: not_fired - style transformation scoped to target subjects only
    H9: not_fired - all concrete sub-clauses in instruction satisfied (age and gender transforms, facial expression/natural hairstyles)
    H10: not_fired - source and instruction consistent and coherent
- Human verdict: **fail**
  *human note*: 背景窗户和楼梯的颜色和原图不一样，对比度或者亮度不一样了

### 🟢→🔴  [age_gender] `pico_b262ec1017c20fe1`

**Instruction**: Replace the visible adult male hands with slender, smooth adult female hands, ensuring consistent skin tone, lighting, and shadow details that seamlessly integrate with the cookie-making process and existing objects, while removing any visible arm hair or tattoos, maintaining the original composition and realism.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All specified edits applied with consistent skin tone and lighting, original scene composition perfectly preserved, and hands anatomically plausible.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio unchanged and no canvas crop
    H2: not_fired - no letterbox or uniform-color padding visible
    H3: not_fired - skin tone on hands consistent with original, no global tone drift
    H4: not_fired - framing and sizing of hands and scene unchanged
    H5: not_fired - no identity drift on any faces (no faces visible)
    H6: not_fired - hands anatomically correct, no extra/missing digits
    H7: not_fired - no accessories or objects lost; all cookie shapes and background items preserved
    H8: not_fired - style change limited to hands only, no scene restyle
    H9: not_fired - all literal and concrete sub-clauses including removing arm hair, tattoos and slender smooth female hand shape met
    H10: not_fired - source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: “ensuring consistent skin tone, lighting, and shadow details that seamlessly integrate with the cookie” 左边图手的光影不一样。

### 🟢→🔴  [body_edit] `gie_587e17043d5dbe0f`

**Instruction**: Adjust the color of the leaf on the man's chest from bright red to a darker shade of red.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Perfect compliance with subtle color change on leaf, no unintended alterations, anatomically and technically flawless.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match exactly
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no global tone or skin tone drift outside leaf
    H4: not_fired — no change in framing or subject rescale
    H5: not_fired — no face or identity drift on any subject
    H6: not_fired — hands and limbs anatomically consistent
    H7: not_fired — no non-target objects lost or altered
    H8: not_fired — style consistent, no scope creep
    H9: not_fired — the leaf color changed as instructed
    H10: not_fired — source and instruction coherent
- Human verdict: **fail**
  *human note*: “ a darker shade of red.”，编辑后的图没找到深红色。原图其实也没找到“bright red leaf”，这个例子也不好

### 🟢→🔴  [body_edit] `gie_7294cbbf754d7341`

**Instruction**: Swap the robotic hand with a human hand resting on the chin.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; robotic hand successfully swapped with human hand as instructed with no other changes.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone or skin tone shifts detected
    H4: not_fired — no rescale or framing shift; subject size and angle unchanged
    H5: not_fired — identity and expression of face unchanged
    H6: not_fired — no obvious hand or limb deformation
    H7: not_fired — no loss or alteration of non-targeted objects or accessories
    H8: not_fired — no style transformation beyond edit zone
    H9: not_fired — instruction literal met; robotic hand replaced by human hand on chin
    H10: not_fired — source and instruction consistent and valid
- Human verdict: **fail**
  *human note*: 面部细节反而变得模糊了，色调也变暖了，胡茬不明显了

### 🟢→🔴  [body_edit] `pico_2fb166cdf17418d0`

**Instruction**: Seamlessly remove the 'Pillsbury Traditional Sugar' bag from the woman's hand, extending the white apron fabric with its natural folds and texture, and blending the skin tone of her hand to match the surrounding arm, ensuring consistent lighting and shadow to make the removal appear natural and untouched.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Successful seamless removal of bag with natural fabric extension, skin tone blending, and consistent lighting; no unrelated changes.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no uniform letterbox borders present
    H3: not_fired — skin tone and lighting consistent on all faces and background
    H4: not_fired — no rescale or framing shift of main subject
    H5: not_fired — primary subject face unchanged as only hand/apron edited
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted object lost or altered outside instruction scope
    H8: not_fired — no style transformation scope creep detected
    H9: not_fired — literal instruction to remove bag and extend apron fully satisfied
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: 人物肤色变暖了

### 🟢→🔴  [body_edit] `pico_5e4c38c8f6e847ec`

**Instruction**: Remove the small golden cymbals (zills) from the dancer's fingers, seamlessly reconstructing her fingers and palm with a natural skin tone and texture that matches her arm, ensuring the surrounding bracelets and the red and black costume fabric appear undisturbed and complete.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All cymbals removed cleanly; fingers and palm naturally reconstructed; surrounding bracelets and costume preserved perfectly; no hard rules triggered.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding added
    H3: not_fired — consistent skin tone and lighting on primary and secondary subjects
    H4: not_fired — no rescale or framing shift detected
    H5: not_fired — identity and facial features of all faces unchanged
    H6: not_fired — hands and fingers anatomically correct
    H7: not_fired — no loss or alteration of secondary accessories or objects; bracelets and costume intact
    H8: not_fired — no out-of-scope style transformation
    H9: not_fired — cymbals removed as instructed, no sub-clause misses
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: 人物肤色变冷了。“reconstructing her fingers” 但是效果并不好。保留了small golden cymbals (zills) ，而且重建也不自然，非常模糊，手指的位置也变化了

### 🟢→🔴  [clothing_edit] `gie_2e3163b87148aaaf`

**Instruction**: Transform the background into a modern cityscape at sunset. Change the figure's attire color from white to crimson red, and insert 'Legacy of Queens' on the tablet held by the figure in an elegant font.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All requested edits applied precisely; background replaced with cityscape at sunset; attire color changed to crimson red; text added on tablet in elegant font; minor slight lighting change on skin is barely noticeable.*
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
  *human note*: 人物肤色变深了

### 🟢→🔴  [clothing_edit] `gie_7250508b53da8151`

**Instruction**: Create a scene where the bouquet held by the person no longer contains flowers, change the color of the person’s outfit to light blue, and place a butterfly resting on the person’s shoulder.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All edits executed as requested with no violations: bouquet flowers removed, outfit color changed to light blue, butterfly added on shoulder.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone or skin-tone shift
    H4: not_fired — no framing or subject rescale, viewpoint unchanged
    H5: not_fired — identity and face details unchanged outside edit region
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted object lost or altered; secondary elements intact
    H8: not_fired — stylization scope complies with instruction
    H9: not_fired — all named attributes and counts respected
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: 女孩肤色变深了

### 🟢→🔴  [clothing_edit] `gie_7abcb1fdbbeee408`

**Instruction**: Change the outfit on the subject from medieval armor to a modern horseback riding gear with a black padded vest labeled 'Fouganza' and a black helmet. Update the background slightly to match the context, ensuring the colors and lighting are consistent with the new outfit.

- Claude verdict: **pass**, weighted=0.805
  - compliance=0.70, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *Main outfit changed to modern riding gear with black padded vest labeled 'Fouganza' and helmet, background updated with consistent lighting; slight background color and subject pose shifts reduce compliance and preservation slightly.*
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
  *human note*: 动作位置和背后的手，原图和生成图不太一样

### 🟢→🔴  [clothing_edit] `gie_7be2c72144b37d83`

**Instruction**: Position the parrot on the pirate's shoulder, modify the pirate's coat to have a leather texture, and annotate the image with the caption 'Pirate Life' at the bottom center.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction sub-clauses satisfied with no out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas preserved
    H2: not_fired — no uniform padding borders detected
    H3: not_fired — no out-of-scope tone or skin color shift
    H4: not_fired — no rescale or framing/camera shifts detected
    H5: not_fired — no identity or face drift on non-target parts
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-target objects; all accessories present
    H8: not_fired — style changes scoped only to the pirate's coat and text annotation
    H9: not_fired — all concrete sub-clauses including parrot position, leather texture, and exact caption with placement are fulfilled
    H10: not_fired — source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 海盗肤色变深色了

### 🟢→🔴  [clothing_edit] `gie_a9011e6547ac42c9`

**Instruction**: Change the person's hair from blonde to a pink head covering and adjust their clothing to have a dark skirt with colorful patterns instead of a plain skirt. Also, modify the Unicef box on their back to have pink accents instead of red.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits applied accurately; no out-of-scope changes or artifacts*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no tone or skin color shift outside edit zone
    H4: not_fired — framing and subject scale consistent, no camera shift
    H5: not_fired — identity of non-target faces unchanged (no other faces)
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — UNICEF box present with changed color, no object lost
    H8: not_fired — style edit confined to specified person only
    H9: not_fired — all concrete instruction items appear satisfied
    H10: not_fired — source image can satisfy the instruction
- Human verdict: **fail**
  *human note*: 这个例子很好。1. ”modify the Unicef box on their back to have pink accents instead of red.“ 箱子上的logo是红色的，并没有改为粉色。2. 背带改为粉色，但是放大看，原图白色背带另一端在人的肩膀上，并且完全揽住整个箱子，绑带延伸到箱底。但是生成图，粉色绑带连接了粉色头盔和箱子上半部分，完全看不出是要人背的东西。

### 🟢→🔴  [clothing_edit] `pico_e28e7c94004b2c96`

**Instruction**: Change the clothing of the two people walking on the road to bright, modern outfits.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All concrete sub-clauses fulfilled; no hard rules triggered.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone or skin color shifts
    H4: not_fired — no rescale or framing shift on main subjects
    H5: not_fired — no identity/face changes outside edit region
    H6: not_fired — no hand/limb deformation visible
    H7: not_fired — no non-target objects missing or altered
    H8: not_fired — entire scene not stylized, only targets changed
    H9: not_fired — literal edits match sub-clauses (two people, clothing brightness and modern style)
    H10: not_fired — source and instruction are unambiguous
- Human verdict: **fail**
  *human note*: 路上的人的尺寸变大了，变得离镜头更近了

### 🟢→🔴  [face_edit] `pico_469e4ae159151cd7`

**Instruction**: Realistically modify the expressions of the visible individuals in the image, specifically transforming the neutral or serious expression of the man on the far right into a subtle, gentle smile, and subtly adjusting the speaker on the screen to also display a calm, slightly positive expression, ensuring all facial alterations maintain natural skin tones, lighting conditions, and realistic muscle contractions consistent with the overall image.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Instruction followed exactly with subtle realistic expression edits, no unintended changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders detected
    H3: not_fired — skin tones and lighting consistent with instruction
    H4: not_fired — no rescale or framing shift of main subject
    H5: not_fired — face identities unchanged outside edit
    H6: not_fired — no hand or limb deformities observed
    H7: not_fired — all accessories, secondary persons, scene objects intact
    H8: not_fired — style change limited to facial expression only
    H9: not_fired — all concrete sub-clauses satisfied
    H10: not_fired — source and instruction coherent and feasible
- Human verdict: **fail**
  *human note*: 最右边人物的肤色变黄了 

### 🟢→🔴  [face_edit] `pico_527610dc428889d9`

**Instruction**: Give the person on the bicycle a slight smile

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Slight smile correctly added to the person on the bicycle; no other changes or errors.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone/contrast/skin-tone shift
    H4: not_fired — no rescale or framing shift on main or other subjects
    H5: not_fired — no identity or face drift on non-target subjects
    H6: not_fired — hands and limbs correctly formed
    H7: not_fired — no loss or alteration of non-targeted objects (e.g. hats, necklace, pillars, signage, secondary people)
    H8: not_fired — style transformation scoped to the person on the bicycle only
    H9: not_fired — slight smile present on the person on the bicycle as requested, no literal misses
    H10: not_fired — source and instruction compatible
- Human verdict: **fail**
  *human note*: 黄车的颜色变深了。骑自行车的人的表情看不清，更加模糊了

### 🟢→🔴  [face_edit] `pico_8d4df54921dda8a1`

**Instruction**: Modify the expressions of all individuals in the image, ensuring all adults display warm, genuine smiles with subtly crinkled eyes, and all children exhibit gentle, natural smiles or cheerful neutral expressions, while maintaining consistent facial lighting, skin texture, and natural facial contours to blend seamlessly with the original image's composition and overall mood.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All individuals' expressions modified as instructed with consistent lighting and natural appearance; no hard rule violations.*
- Claude hard-rule self-check:
    H1: not_fired — image aspect and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone or lighting drift visible, skin tones consistent
    H4: not_fired — no rescale or camera shift, subject framing preserved
    H5: not_fired — identity/face features consistent outside edit scope
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — no non-targeted object lost or altered
    H8: not_fired — style transform consistent with full-group expression edit
    H9: not_fired — all literal sub-clauses met (all adults warm genuine smiles with crinkled eyes, children gentle or cheerful neutral smiles)
    H10: not_fired — source and instruction are valid
- Human verdict: **fail**
  *human note*: 最右边的男性的面部朝向的方向变化了。右下角的儿童，面部朝向也变化了。指令只要求成年人都要面带微笑。没有要求儿童，所以改变儿童表情是不对的。全图的肤色都变暖变白了

### 🟢→🔴  [face_edit] `pico_f5cf28a4d1b2b50c`

**Instruction**: Remove the small mole on the cheek to the right of the eye

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Mole on cheek successfully removed with no side effects or artifacts*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox border visible
    H3: not_fired — no tone or skin color shift outside edit area
    H4: not_fired — no framing or zoom shift detected
    H5: not_fired — face identity, pupil and expression unchanged
    H6: not_fired — no hand or limb deformation present
    H7: not_fired — no non-target accessory or object lost or altered
    H8: not_fired — style unchanged outside edit region
    H9: not_fired — mole removal satisfied; no literal misses
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **fail**

### 🟢→🔴  [hair_edit] `gie_3aee6047a7387a8d`

**Instruction**: Swap the braided twin pigtails with a wavy, side-parted, rolled-up hairstyle.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The braided twin pigtails are swapped with wavy, side-parted, rolled-up hairstyles exactly as instructed with no unintended changes.*
- Claude hard-rule self-check:
    H1: not_fired — no aspect-ratio or canvas mismatch
    H2: not_fired — no letterbox borders detected
    H3: not_fired — no out-of-scope global tone or skin tone shifts
    H4: not_fired — no out-of-scope rescale or framing shifts
    H5: not_fired — no identity or face drift on non-target regions
    H6: not_fired — no hand or limb deformation observed
    H7: not_fired — no loss or alteration of non-targeted objects (earrings, background, secondary person intact)
    H8: not_fired — no style-transformation scope creep, editing only hair as requested
    H9: not_fired — no literal misses (hair swapped as instructed, style matches description)
    H10: not_fired — source and instruction are clear and satisfiable
- Human verdict: **fail**
  *human note*: 右侧女子的眼睛不一样了。指令没有要求修改。

### 🟢→🔴  [hair_edit] `gie_441933f25592c208`

**Instruction**: Add long dreadlocks to the Saints player numbered 96.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; long dreadlocks added correctly to player 96 with no unintended changes.*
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
  *human note*: 这个原图不好，看不出96号的球衣编号。修改后的图的号码清晰了。但是原来队员的球衣颜色（肩头）、人物的肤色，都变了。球衣肩头变黑。人肤色变黑。

### 🟢→🔴  [hair_edit] `gie_9d3d1eae5cac8482`

**Instruction**: Swap the bright blue mohawk with blonde hair in a similar tousled high ponytail style.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction details met with accurate hair color and style swap; no out-of-scope changes.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio roughly preserved, no canvas change visible
    H2: not_fired — no uniform-color letterbox/padding on edges
    H3: not_fired — no global tone or skin color shift beyond the edit zone
    H4: not_fired — no rescale or framing/camera shift; subject size and position consistent
    H5: not_fired — no face or identity drift outside the hair edit area
    H6: not_fired — hands and limbs appear anatomically normal
    H7: not_fired — no non-target objects or accessories lost or altered
    H8: not_fired — no style changes outside the hair swap region
    H9: not_fired — all literal sub-clauses met, high ponytail style preserved
    H10: not_fired — no defect or ambiguity in source or instruction
- Human verdict: **fail**
  *human note*: 指令要求发型改为” high ponytail style“ ，但是这个生成图里看不出来。

### 🟢→🔴  [hair_edit] `gie_b41aab7fac997187`

**Instruction**: Add blonde hair to the bartender.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Blonde hair correctly added to bartender with no unintended changes*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone or skin tone shifts beyond bartender's hair change
    H4: not_fired — no rescale or framing shift visible
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — stylization limited to bartender's hair only
    H9: not_fired — literal sub-clause (blond hair) correctly applied to bartender
    H10: not_fired — source and instruction valid and consistent
- Human verdict: **fail**
  *human note*: 画质变清晰了。如果还是原画质会好一些

### 🟢→🔴  [hair_edit] `gie_b59e2c72400343e0`

**Instruction**: change hair color to a more uniform gray tone

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Hair color changed to a more uniform gray tone as instructed; no other changes or artifacts observed*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no visible out-of-scope tone or skin color shift
    H4: not_fired — no rescale or framing shift detected
    H5: not_fired — identity and face features stable outside hair
    H6: not_fired — hands/limbs anatomically consistent
    H7: not_fired — no non-target object lost or altered
    H8: not_fired — style change scoped to hair only
    H9: not_fired — hair color changed as instructed with no literal miss
    H10: not_fired — instruction clear and source adequate
- Human verdict: **fail**
  *human note*: 人物肤色

### 🟢→🔴  [hair_edit] `gie_bc56ec2285dea830`

**Instruction**: Change her headwrap to long wavy hair.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The hair replacement from headwrap to long wavy hair was perfectly executed with no collateral changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding visible
    H3: not_fired — skin tone and lighting preserved outside edit
    H4: not_fired — no rescale or framing shift, subject size and camera stable
    H5: not_fired — identity of non-target faces and features unchanged
    H6: not_fired — no hand or limb deformation present
    H7: not_fired — no loss or alteration of non-target objects (earrings, background people intact)
    H8: not_fired — style limited to hair replacement only
    H9: not_fired — literal change from headwrap to long wavy hair correctly done
    H10: not_fired — source supports instruction and instruction is clear
- Human verdict: **fail**
  *human note*: 肤色，衣服的颜色

### 🟢→🔴  [hair_edit] `gie_c38cbc25ee0ae31c`

**Instruction**: Add long flowing brown hair to the climber.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Long flowing brown hair added to the climber with no other changes or issues.*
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

### 🟢→🔴  [hair_edit] `gie_cfa0b761352674fb`

**Instruction**: Replace the star-filled background with an urban nighttime scene, insert the text 'Mystery' in the top-right corner in italic font, and enhance the hair texture with a silk effect.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All concrete edits (background replaced with urban night, italic 'Mystery' text in top-right, enhanced silk hair texture) done with no out-of-scope changes or artifacts.*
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
  *human note*: 背景不是an urban nighttime scene

### 🟢→🔴  [hair_edit] `gie_e3c8d0ac62de6dc5`

**Instruction**: Replace the background with an open terrace during evening time. Change the hair color to silver with purple highlights and remove the logo from the vest.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All edits performed correctly; background replaced with evening terrace, hair color changed to silver with purple highlights, logo removed; minor background detail changes acceptable*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope skin tone or lighting shift on faces; tone shift matches explicit evening mood
    H4: not_fired — no visible subject rescale or framing shift
    H5: not_fired — no identity or expression drift on non-target faces (only one person)
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no loss or alteration of non-target objects; all visible accessories intact
    H8: not_fired — style change scoped to hair and background per instruction; no extra restyling
    H9: not_fired — all literal sub-clauses satisfied: background replaced with terrace at evening, hair has silver and purple highlights, vest logo removed
    H10: not_fired — source not defective; instruction achievable
- Human verdict: **fail**
  *human note*: 头发看不出是”silver with purple highlights“ 还是掺杂着黑头发。人物肤色变深、哑光了。从面部可以看出来

### 🟢→🔴  [hair_edit] `pico_145e939b71979139`

**Instruction**: Remove the strands of hair covering the person's eyes

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Strands of hair covering eyes successfully removed with no collateral changes or defects.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders present
    H3: not_fired - no out-of-scope tone or skin tone shift
    H4: not_fired - no rescale or framing shift noted
    H5: not_fired - identity and eye features preserved
    H6: not_fired - no hand or limb deformation
    H7: not_fired - no lost or altered non-targeted objects
    H8: not_fired - no out-of-scope style transformations
    H9: not_fired - literal sub-clause (hair strands covering eyes removed) satisfied
    H10: not_fired - source and instruction compatible
- Human verdict: **fail**
  *human note*: 瞳孔颜色变身了

### 🟢→🔴  [identity_swap] `gie_55547b64e81dfc85`

**Instruction**: Swap the silhouette with Gemma Chan as Sersi in a green superhero outfit, facing the same direction.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The TARGET correctly swaps in Gemma Chan as Sersi in a green superhero outfit facing the same direction with no errors or out-of-scope edits.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders
    H3: not_fired - no global tone or skin tone shift outside edit
    H4: not_fired - no out-of-scope rescale or framing shift
    H5: not_fired - no identity or face drift on non-targets (only one subject)
    H6: not_fired - no limb or hand deformation
    H7: not_fired - no non-targeted object lost or altered
    H8: not_fired - style transform scope matches instruction
    H9: not_fired - literal match for named character and outfit, direction
    H10: not_fired - source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 编辑生成的人物发型和 Gemma Chan 饰演的 Sersi这个角色的发型不符

### 🟢→🔴  [identity_swap] `pico_9f364391430a22e8`

**Instruction**: Replace the academic gowns and mortarboards with medieval knight armor and helmets.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All medieval knight armor and helmets replaced the academic gowns and mortarboards exactly; no other changes outside scope.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding observed
    H3: not_fired — no out-of-scope tone, lighting or skin tone changes
    H4: not_fired — no zoom, crop, or viewpoint shift detected
    H5: not_fired — no identity or face drift on non-target faces
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-target objects
    H8: not_fired — style transformation scoped only to gowns and hats
    H9: not_fired — all literal sub-clauses (replacing gowns and hats with knight armor and helmets) are met
    H10: not_fired — source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 1.背景的门的位置，门变长了，左下角的人漏出的部分多了。推测是因为右侧空间被压缩了。2. 画面颜色变浅、灰，对比度变低，尤其表现在讲台（中黄色）颜色

### 🟢→🔴  [multi_person_edit] `gie_19804a65e0277e25`

**Instruction**: Transform the first hairstyle by changing its color to pastel blue. Modify the second hairstyle's texture to make it appear curly. Enhance the third hairstyle by placing a sun hat atop.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hairstyle edits done correctly with no violations or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired — no aspect-ratio or canvas mismatch
    H2: not_fired — no letterbox padding observed
    H3: not_fired — no out-of-scope tone or skin tone drift
    H4: not_fired — no framing or camera shift, all subjects same size
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand or limb deformities visible
    H7: not_fired — no non-target objects or accessories lost or altered
    H8: not_fired — no style transformation beyond scoped hairstyles
    H9: not_fired — all literal sub-clauses appear satisfied
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: 第二个人加上了眼妆。指令里没有要求加眼妆。第三个人的肤色变黄了一点

### 🟢→🔴  [multi_person_edit] `gie_21b6f4a722371172`

**Instruction**: Remove the man, the chair, and the newspaper. Add a table with a white tablecloth in the foreground, with two chairs, a steaming cup of coffee, a croissant, a sugar bowl, and a small vase with pink flowers on it. Change the café name to 'EFENKA' and add a black umbrella hanging on one of the chairs. The weather remains rainy, and there are now silhouettes of people walking with umbrellas in the background.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All required objects removed and added as instructed; background, tone, and framing preserved; realistic and high quality.*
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
  *human note*: 1. 咖啡店的灯光变暗了，建筑二楼墙体变暗了 2. 咖啡店旁边加了一个路灯。这些在输入指令里没有提到。

### 🟢→🔴  [multi_person_edit] `gie_3eca2fa8204c8c5b`

**Instruction**: Swap the male character wearing a jetpack with a blonde female character wearing an explorer outfit with a yellow scarf and brown backpack

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All concrete instruction elements fulfilled, no out-of-scope changes, photorealistic and artifact-free.*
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
  *human note*: 1. 原图右下角的文字没有保留住 

### 🟢→🔴  [multi_person_edit] `gie_6e4f66c50fb7ddb3`

**Instruction**: Add three large, concrete busts of human heads, one suspended from the crane and two sitting on the back of the truck.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All three large concrete busts added as instructed with no unintended changes*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone, color, or skin tone drift detected
    H4: not_fired — subject framing and scale stable; no camera shift
    H5: not_fired — no identity or face changes outside edit regions
    H6: not_fired — hands and limbs intact and unaltered
    H7: not_fired — no non-target objects lost or altered without instruction
    H8: not_fired — style change limited to added busts only
    H9: not_fired — three concrete busts added as instructed, with correct placement
    H10: not_fired — source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: busts指半身像或者胸像，具体包括人的头部、颈部，以及一部分胸部和肩膀。不是只有头。如果纯粹只是一个脑袋（没有脖子、锁骨和胸部结构），在英文里一般会直接叫 "head sculpture" 或 "sculpted head"（头像）。这个例子很好，是专有名词或者需要解释的概念的例子。

### 🟢→🔴  [multi_person_edit] `gie_b00c35c1332b89f9`

**Instruction**: Insert a humanoid figure gazing at the snowy terrain towards the foreground, set against a futuristic cityscape, and remove the foreground wreck.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All instruction sub-clauses satisfied, wreck removed, humanoid figure added gazing forward; minor slight shift in background fog but not distracting*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders or uniform padding
    H3: not_fired — no global tone, contrast, or skin tone drift; city lights are natural
    H4: not_fired — no out-of-scope rescale or camera shift; framing matches source
    H5: not_fired — no identity or face drift on non-targets
    H6: not_fired — humanoid figure anatomy correct, no limb deform
    H7: not_fired — no lost objects or secondary persons; wreck removed as instructed
    H8: not_fired — style consistent; no out-of-scope stylization
    H9: not_fired — all concrete instruction points met, figure inserted and wreck removed
    H10: not_fired — source sufficient to fulfill instruction
- Human verdict: **fail**
  *human note*: 雪地的山、星空、极光保留得不好。指令没有要求改这里，但是这里有一些不一样了。

### 🟢→🔴  [multi_person_edit] `gie_cd16135908079a72`

**Instruction**: Swap the two medics in teal scrubs and hair coverings with three workers in green overalls carrying a water pump and wearing dark green rubber boots and black gloves.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All named medic figures swapped with three workers in green overalls with water pump and correct boots/gloves; source preserved outside edit zone; anatomically plausible; sharp and artifact-free*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders detected
    H3: not_fired — no out-of-scope tone or skin tone drift
    H4: not_fired — no out-of-scope rescale or framing shift
    H5: not_fired — no identity or face drift on non-target faces
    H6: not_fired — limbs and hands anatomically correct
    H7: not_fired — no non-target objects lost or altered
    H8: not_fired — scope of style and edit limited to intended subjects
    H9: not_fired — instruction's concrete sub-clauses satisfied
    H10: not_fired — source and instruction are consistent
- Human verdict: **fail**
  *human note*: 左侧男性的影子比较奇怪。这是单纯是否遵循物理规律的例子。这个例子也很好

### 🟢→🔴  [other_human] `gie_5ec52547e2999999`

**Instruction**: let Captain Hazel Hank Murphy be sad

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Instruction to make Captain Hazel sad was clearly and correctly executed with no unwanted changes.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio/canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no global tone or skin-tone shift unrelated to edit
    H4: not_fired — no rescale, cropping, or framing shift
    H5: not_fired — identity of Captain Hazel unchanged outside facial expression
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted objects lost or altered
    H8: not_fired — style transformation limited to intended region
    H9: not_fired — literal sub-clause (expression change to sad) correctly applied
    H10: not_fired — source and instruction consistent and satisfiable
- Human verdict: **fail**
  *human note*: 脸上打光变化了，肤色深了

### 🟢→🔴  [other_human] `gie_67f758118ec850f4`

**Instruction**: Replace the violin and bow in the person's hands with colorful juggling balls in mid-air, and add an open violin case with money and juggling balls inside on the ground.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction components met with no hard rule violations; edit is precise and high quality*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders visible
    H3: not_fired - no out-of-scope tone/contrast or skin tone shift outside edit
    H4: not_fired - no framing or camera shift; subject crop stable
    H5: not_fired - identity/face features on main subject consistent outside edit
    H6: not_fired - no hand/limb deformation; hands anatomically correct
    H7: not_fired - no loss of non-targeted objects; background pedestrians preserved
    H8: not_fired - no out-of-scope stylization; background and lighting consistent
    H9: not_fired - all named objects replaced or added per instruction
    H10: not_fired - source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 小提琴盒看起来不像放在地上。视野可能还需要变大

### 🟢→🔴  [other_human] `gie_684f34d594e79cde`

**Instruction**: Remove two wooden oars, one in each hand of the child in the boat.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Two wooden oars held by the child are removed as instructed with no side effects.*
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
  *human note*: 男孩的手位置变化了

### 🟢→🔴  [other_human] `pico_ae06dde0bc62e33f`

**Instruction**: Change the color of the boxer's red gloves to a deep, royal blue, ensuring the reflective sheen, material texture, and existing lighting conditions are realistically maintained.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; gloves color changed correctly with preservation of texture and lighting.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope tone or skin tone shifts
    H4: not_fired — no framing, rescale, or camera position shifts
    H5: not_fired — no identity or expression changes outside edit region
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no loss or alteration of non-targeted objects
    H8: not_fired — no style transformation outside glove area
    H9: not_fired — glove color changed as instructed, no literal misses
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: 面部肤色变深了

### 🟢→🔴  [pose_action] `gie_66c79c79f972637a`

**Instruction**: Position the figure to extend their hands forward, holding an open book whose cover texture is aged and embossed with arcane symbols, while a glowing mystical artifact floats above the book.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Full compliance with instruction; figure arms extended holding an open aged book with embossed arcane symbols and a glowing mystical artifact floating above, no unwanted changes; mild minor artifact on glowing object but overall realistic and sharp.*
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
  *human note*: 原图只需要修改“extend their hands forward, holding an open book whose cover texture is aged”。其他内容都应该保留。人物肤色变深了

### 🟢→🔴  [pose_action] `gie_99ee3401d98ac11f`

**Instruction**: Place a person with a neutral facial expression standing at the center of the bridge, facing the horizon, and introduce a slight misty haze to the background.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested edits (person centered facing horizon, neutral expression, misty haze) perfectly applied with no out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no uniform padding borders
    H3: not_fired - no out-of-scope tone, skin tone or lighting shift
    H4: not_fired - no framing shift or rescale of background or camera
    H5: not_fired - no identity/face drift outside edit region
    H6: not_fired - no hand or limb deformation
    H7: not_fired - no loss or alteration of non-target objects or accessories
    H8: not_fired - no style transformation scope creep
    H9: not_fired - all concrete sub-clauses satisfied
    H10: not_fired - instruction and source compatible
- Human verdict: **fail**
  *human note*: 这个例子不好，面向地平线，那么就看不出“a person with a neutral facial expression”。虽然增加了淡雾，但是靠近镜头处的两侧纸杯，尤其是左上方和右上方的纸杯，和原图不一样，而且颜色更加偏黄绿

### 🟢→🔴  [pose_action] `gie_af37cb1e14c6b296`

**Instruction**: Introduce an emissary figure on the rocky ridge slightly to the right of the main figure, both facing the city in the distance. Modify the sky by incorporating glowing stars or meteor traces to enhance its vibrancy. Adjust the posture of the main character to convey a dynamic stepping-forward motion.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instructed elements present with no out-of-scope changes; high quality and realistic*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no uniform-color letterbox borders
    H3: not_fired — sky vibrancy change requested, no out-of-scope tone drift
    H4: not_fired — no out-of-scope rescale or camera shift; framing consistent
    H5: not_fired — main figure's face subtly changed posture, no other faces altered
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-targeted objects or accessories
    H8: not_fired — stylization limited to edit scope as instructed
    H9: not_fired — all concrete literal components (emissary figure right of main, both facing city, stars/meteors in sky, main posture stepped-forward) present
    H10: not_fired — source and instruction consistent and not defective
- Human verdict: **fail**
  *human note*: 1. 原图这个人物的动作和位置，在生成图里变化了。衣服的纹理和状态（静止还是被风吹起）也不一样。2. 岩石的形状原图和生成图不一样。这里没有保留好。

### 🟢→🔴  [pose_action] `pico_0b8c850a9018f9fa`

**Instruction**: Subtly adjust the orca's mouth to be slightly more closed, reducing the visible opening by approximately 10-15%, ensuring the change seamlessly integrates with the mural's painted texture, lighting, and existing color palette for a natural and plausible appearance.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; subtle mouth closure fully compliant, preservation perfect, no artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox borders observed
    H3: not_fired - no out-of-scope tone or lighting changes
    H4: not_fired - no rescale or framing shift detected
    H5: not_fired - no identity/face drift on non-target subjects
    H6: not_fired - no hand or limb deformation
    H7: not_fired - no loss or alteration of non-targeted objects such as fish or mural details
    H8: not_fired - style transformation limited to orca mouth only
    H9: not_fired - compliance with subtle mouth closure properly met without literal misses
    H10: not_fired - source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: 虎鲸是在左侧。嘴巴微弱闭合，但是画的不好

### 🟢→🔴  [pose_action] `pico_397c79bb3e9e5b48`

**Instruction**: Relocate the banner to be held by the person in the green jacket

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Banner successfully relocated to be held by person in green jacket with no unintended changes*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders observed
    H3: not_fired — no out-of-scope tone or lighting drift, skin tones unchanged
    H4: not_fired — no out-of-scope rescale or framing shift on main subject
    H5: not_fired — no identity or facial expression drift on non-target faces
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — all non-target accessories and objects preserved, no lost secondary persons
    H8: not_fired — style consistent, no style transformation scope creep
    H9: not_fired — concrete literal sub-clause matches, banner relocated correctly
    H10: not_fired — instruction and source are not defective
- Human verdict: **fail**
  *human note*: 穿绿夹克的人的面部肤色和原图不一样，变深了

### 🟢→🔴  [pose_action] `pico_653979c400159934`

**Instruction**: Subtly adjust the woman's pose by having her gently raise her head and shift her gaze to make direct eye contact with the man, maintaining her pleasant smile and the natural, soft overhead lighting of the exhibition hall, while keeping her hands holding the booklet in a similar manner.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The woman's head is subtly raised, gaze shifted to the man with maintained smile and hand position; lighting and background unchanged.*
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
  *human note*: 编辑生成的图的色调，尤其是男性肤色，比原图深

### 🟢→🔴  [pose_action] `pico_cdaa26172f3be0e0`

**Instruction**: Replace the wooden church pews with sleek, individual, dark metal chairs with subtle cushioned seating, ensuring the chairs are arranged in the same rows and maintain the current natural lighting and perspective, while preserving the people's positions and prayerful postures.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All pews replaced by dark metal chairs in same rows with cushioned seats; lighting, perspective, and people preserved with no artifacts or framing shifts.*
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
  *human note*: 1. 原图人物肤色偏红，编辑后图人物肤色偏暗偏黄。最左侧的2人尤其明显。2. 最左侧低头女士的大小比例不一样。3. 最左侧女士的包的大小和昌都变小了。被截断了。说明编辑模型没有理解透视和遮挡关系。

### 🟢→🔴  [stylize_preserve_id] `pico_04d7fb6bb5f47a6d`

**Instruction**: Transform the person in the foreground wearing the elaborate silver costume and face paint into a Pixar/Disney-like 3D animated character, featuring smooth, stylized silver skin, simplified yet expressive facial features with large, bright eyes, and a polished, exaggerated metallic sheen on the silver crown and collar, all rendered with soft, volumetric lighting and vibrant, clean colors, while retaining the original background with a slightly softened, complementary style.

- Claude verdict: **pass**, weighted=0.930
  - compliance=1.00, realism=0.80, preservation=0.90, technical=1.00
- Claude reason: *All concrete instruction clauses satisfied with stylized edit only on foreground subject; background preserved with intended soft complementary style*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas framing consistent with source
    H2: not_fired - no visible letterbox padding in target
    H3: not_fired - background tone slightly softened but consistent with instruction;
    pixaresque stylization on subject only; no skin tone shift on non-edited faces
    H4: not_fired - subject framing and scale stable; no camera position shift
    H5: not_fired - secondary subject identities and expressions preserved; no eye color changes
    H6: not_fired - hands and limbs anatomically correct; no deformation
    H7: not_fired - no accessory, object, secondary person or logo lost or altered unintentionally
    H8: not_fired - stylization scoped only to foreground person as instructed; background softened but original content preserved
    H9: not_fired - all concrete sub-clauses from instruction visible including stylized smooth silver skin, large bright expressive eyes, polished metallic sheen on crown and collar, complementary softened background
    H10: not_fired - source and instruction consistent and non-contradictory
- Human verdict: **fail**
  *human note*: 指令只要求改“the person in the foreground wearing the elaborate silver costume .....”，但是其他人物也被改了。

### 🟢→🔴  [stylize_preserve_id] `pico_1f586b671e41a181`

**Instruction**: Apply a mild caricature effect by subtly exaggerating the groom's slight smile and the definition of his facial contours, while gently enhancing the volume and intricate texture of the bride's hair bun and the delicate lace details on her dress straps, ensuring natural lighting and skin tones are maintained to preserve their distinct identities without distortion.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All requested subtle caricature and texture enhancements were applied without out-of-scope changes or artifacts.*
- Claude hard-rule self-check:
    H1: not_fired - canvas ratio consistent with no visible cropping or extension
    H2: not_fired - no uniform letterbox borders on edges
    H3: not_fired - natural lighting and skin tones preserved, no out-of-scope tone shift
    H4: not_fired - no out-of-scope rescale or framing shift, subject size consistent
    H5: not_fired - no identity or face drift on non-targeted bride or groom
    H6: not_fired - no hand or limb deformation visible
    H7: not_fired - no loss or alteration of non-targeted objects like flowers, microphone, boutonniere
    H8: not_fired - style change scoped only to groom's face and bride's hair dress elements
    H9: not_fired - all literal sub-clauses met: groom smile exaggerated, bride hair bun volume and lace enhanced, natural tones maintained
    H10: not_fired - instruction clear and source valid for requested edits
- Human verdict: **fail**
  *human note*: 1. 人物肤色变深了，主要是这位女性的背部。背景色调也变深了。2. 指令要求增加头发纹理，但是编辑后的图片，纹理和原图不一样，不是简单的增强，而是重绘

### 🟢→🔴  [stylize_preserve_id] `pico_31a4d0cea0b0f04f`

**Instruction**: Gently caricature the woman's profile by subtly exaggerating her nose and chin, slightly increasing their prominence and roundness, while meticulously preserving her natural skin tone, hair texture, and the overall soft lighting to ensure her identity is clearly recognizable.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Subtle nose and chin exaggeration applied, all other attributes preserved with no artifacts*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — skin tone, lighting and background preserved without shift
    H4: not_fired — no rescale, crop, or camera shift detected
    H5: not_fired — face identity preserved outside edit region
    H6: not_fired — no hand/limb deformation observed
    H7: not_fired — all accessories and background elements preserved
    H8: not_fired — style transformation confined to the woman’s profile only
    H9: not_fired — subtle exaggeration applied as instructed, no literal miss
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **fail**
  *human note*: 指令要求“exaggerating her nose and chin”，但是编辑后的图把整个头也增大了，下巴的位置都不在一个水平线。没有严格遵循指令。

### 🟢→🔴  [stylize_preserve_id] `pico_48eba201a9e48443`

**Instruction**: Convert the man in the billboard playing guitar to 2D anime/manga style (identity-preserving)

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *Accurate anime-style conversion of the billboard man with preserved identity and no out-of-scope changes; minor slight unnatural smoothness in painting style but plausible.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders detected
    H3: not_fired — no out-of-scope tone/contrast shifts visible outside billboard
    H4: not_fired — no framing or zoom shifts outside edit zone
    H5: not_fired — no identity/face drift on secondary subjects
    H6: not_fired — no hand/limb deformation visible
    H7: not_fired — no non-targeted objects lost or altered
    H8: fired — style transformation scoped only to billboard subject as requested
    H9: not_fired — no concrete literal misses noted
    H10: not_fired — source and instruction not defective
- Human verdict: **fail**
  *human note*: 1. 只改这个人物。其他部分不改。结果生成图把其他部分也改了。2. 生成图的纸杯相比原图要更加茂盛。3. 原图的人物立牌的角度，和生成图的任务立牌角度不一样。

### 🟢→🔴  [stylize_preserve_id] `pico_713a7b2205e2a6ac`

**Instruction**: Transform the two individuals in the yellow kayak into expressive, Pixar/Disney-style 3D animated characters, featuring simplified yet friendly facial structures, smooth, brightly colored clothing textures with soft, volumetric lighting, ensuring they maintain their interaction with the realistic kayak and water while appearing as if rendered in a high-quality animated film.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All instruction sub-clauses met; style transform limited to specified subjects with no out-of-scope edits*
- Claude hard-rule self-check:
    H1: not_fired — source and target aspect ratios match with no canvas change
    H2: not_fired — no letterbox or uniform-color padding on edges
    H3: not_fired — no out-of-scope tone or color shifts; changes limited to subjects as instructed
    H4: not_fired — framing and subject scale stable, no camera shift
    H5: not_fired — no identity/face drift outside subjects edited; only two people replaced as instructed
    H6: not_fired — no visible hand or limb deformations
    H7: not_fired — no loss or alteration of non-targeted objects like kayak, water, whale
    H8: fired — style transformation scoped only to the two people in kayak, rest remains photorealistic, fully compliant
    H9: not_fired — all required sub-clauses met; 3D animated Pixar-style faces, clothing textures, lighting
    H10: not_fired — source and instruction both are valid and unambiguous
- Human verdict: **fail**
  *human note*: 1. 图片比例不对。原图的皮划艇和人物那么小。生成图的比例也应该小。2. 原图的皮划艇和鲸鱼的距离很远。生成图的距离改得很近。指令并没有这样要求。

### 🟢→🔴  [stylize_preserve_id] `pico_7782c149344c7ce4`

**Instruction**: Convert the person eating pizza to Western comic cel-shaded style

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Instruction to convert the person eating pizza to Western comic cel-shaded style fully satisfied with no other changes or errors.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone or skin tone shifts detected
    H4: not_fired — no rescale or framing shift, subject preserved
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-target objects lost or altered without instruction
    H8: not_fired — style change scoped only to person eating pizza
    H9: not_fired — instruction about style applied, no concrete attribute miss
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: 只要求改人物风格。没要求改全图风格。但是全图的杯子、水瓶都被改了

### 🟢→🔴  [stylize_preserve_id] `pico_81a900e746d76ee5`

**Instruction**: Transform the person into a Pixar/Disney-style 3D animated character, exaggerating facial features with larger, more expressive eyes and a smoother jawline, rendering skin with a soft, uniform, and subtly glowing texture, stylizing hair into a sculpted, simplified form with a gentle sheen, and converting the chef's coat to a smooth, volumetric cartoon fabric while maintaining the white color and 'Daniel Campbell' text, all under soft, idealized lighting that enhances the 3D aesthetic without altering the background.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All instructed stylizations applied correctly with preserved background and objects, no hard violations.*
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
  *human note*: 指令只要求放大头部，没要求放大衣服，只改衣服的面料。所以衣服大小需要遵守原图。而原图和编辑后的图的围裙系带位置不一样，没有保留不被编辑的地方。可能原因是因为那盘子的手位置低了，或者整个人的身体被放大了，导致围裙的位置低了。

### 🟢→🔴  [stylize_preserve_id] `pico_8988f5ea706aa6f7`

**Instruction**: Transform the man in the image into a 2D anime/manga character, preserving his identity, facial expression, and pose; apply clean, distinct outlines to all features, stylize his eyes with anime proportions while retaining their original color, simplify his long hair and beard into flowing, shaded forms with stylized highlights, smooth his skin with cell-shaded highlights and shadows, and render his black jacket with simplified folds and textures, maintaining the peace sign pin, all while keeping the original background intact and applying a vibrant anime color palette.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *Successful anime-style transformation with all specified literal attributes; background preserved; no hard rule violations*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas identical, no cropping or canvas change
    H2: not_fired — no letterbox or uniform padding visible
    H3: not_fired — no unintended global tone/contrast shifts in untouched regions; background and secondary objects retain natural look
    H4: not_fired — no re-scaling or framing shifts; subject size and position preserved
    H5: not_fired — identity preserved; facial proportions and expression consistent with source
    H6: not_fired — hands and limbs anatomically plausible with no extra/missing digits
    H7: not_fired — accessories like peace pin retained; no loss of non-target objects or background items
    H8: not_fired — style transformation scoped only to main subject as instructed, background unchanged
    H9: not_fired — all literal sub-clauses satisfied (anime style eyes with original color, simplified hair and beard with stylized highlights, jacket folds simplified, peace pin present, background preserved)
    H10: not_fired — source fully supports instruction with no ambiguity or defect
- Human verdict: **fail**
  *human note*: 原图人物眼睛是看向下的。编辑图的任务眼睛是看向镜头的。不一样。指令没有要求改眼神

### 🟢→🔴  [stylize_preserve_id] `pico_97df4b1d7094f40e`

**Instruction**: Convert the woman in the maroon jumpsuit to a 2D anime/manga style

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *The anime/manga style transform applies only to the woman in the maroon jumpsuit as requested, with all accessories, secondary objects, and framing preserved; the style change is plausible for the instruction; no hard rules fired.*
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
  *human note*: 指令只要求改这位女性的风格。没有要改背景风格。但是生成图都改了。

### 🟢→🔴  [stylize_preserve_id] `pico_a61903fde04a411d`

**Instruction**: Convert the singing man in sunglasses to a Pixar/Disney-like 3D cartoon look

- Claude verdict: **pass**, weighted=0.930
  - compliance=1.00, realism=0.80, preservation=0.90, technical=1.00
- Claude reason: *Instruction to convert singing man to Pixar-style 3D cartoon is fully met, with appropriate consistent style applied and no out-of-scope changes.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: not_fired — no out-of-scope color or tone shift beyond the cartoon style edit zone
    H4: not_fired — no rescale or framing shift, primary subject size consistent
    H5: not_fired — no identity drift on non-target faces, all secondary faces also cartooned per style
    H6: not_fired — no hand/limb deformation visible in the cartoon style
    H7: not_fired — no loss or alteration of objects, accessories (glasses, instruments) preserved
    H8: not_fired — style transformation scoped correctly to only the singing man in sunglasses (and related group)
    H9: not_fired — no literal sub-clause misses, cartoon style applied as requested
    H10: not_fired — source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 指令要求只改唱歌的人，其他人没要求改。但是生成图把所有人都改了。

### 🟢→🔴  [stylize_preserve_id] `pico_a9fbecf1338bf290`

**Instruction**: Transform the person in the image into a vibrant 2D anime/manga style, preserving their exact facial features, blue eye color, blonde hair with brown roots, and light facial hair, using clean line art, cel-shaded coloring, expressive large eyes, simplified facial contours, and a stylized representation of their green and white cap, black sweater, and patterned scarf, ensuring their identity is perfectly maintained.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *No hard rules fired; all edit criteria met appropriately*
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas unchanged
    H2: not_fired - no letterbox padding detected
    H3: not_fired - tone and skin color shifts match instructed stylization
    H4: not_fired - no out-of-scope rescale or framing shift
    H5: not_fired - no identity drift outside edit region visible
    H6: not_fired - no hand or limb deformation noted
    H7: not_fired - all accessories (cap, earring, scarf) preserved
    H8: not_fired - style transformation scoped only to main subject
    H9: not_fired - all concrete literal attributes respected
    H10: not_fired - source and instruction are consistent
- Human verdict: **fail**
  *human note*: 围巾的风格化描绘差异过大。原图的围巾纹理和图案与风格化后的图片差异较大

### 🟢→🔴  [stylize_preserve_id] `pico_abbc10e8bfe25320`

**Instruction**: Convert his broad, joyful smile to a comic book style illustration

- Claude verdict: **pass**, weighted=0.965
  - compliance=1.00, realism=0.90, preservation=0.95, technical=1.00
- Claude reason: *No hard rule triggered; comic book style applied only to main smile area as instructed*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no uniform padding borders
    H3: not_fired — global tone/mood changes match stylization request
    H4: not_fired — no framing or camera position shifts
    H5: not_fired — identity and expression on non-target faces preserved
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no loss or alteration of non-target objects (helmet, light, building features intact)
    H8: not_fired — style transformation scoped to main subject's face as requested
    H9: not_fired — no literal miss on smile or expression
    H10: not_fired — instruction and source image coherent and satisfiable
- Human verdict: **fail**
  *human note*: 指令只要求改这个人的微笑。其他没说要改

### 🟢→🔴  [stylize_preserve_id] `pico_d54fd0c523312796`

**Instruction**: Transform the male hiker in the red shirt, beige shorts, and hat into a 2D anime/manga style illustration, preserving his facial identity and body proportions, by applying crisp dark outlines, cel-shaded lighting with vibrant, slightly desaturated colors for his clothing and skin, and simplifying textile textures, while ensuring the mountainous background remains realistic and untouched.

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.80, preservation=1.00, technical=1.00
- Claude reason: *The anime-style edit fully satisfies the instruction for the male hiker with preserved background, proportions, and facial identity; slight stylization reduces photorealism realism score slightly but is expected.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio preserved, no canvas change
    H2: not_fired — no letterbox borders detected
    H3: not_fired — background, secondary subjects, and skin tone preserved without unintended tone shift
    H4: not_fired — no framing or subject rescale or camera shift visible
    H5: not_fired — facial identity preserved on the target subject, no other faces altered
    H6: not_fired — no hand or limb deformation present
    H7: not_fired — all accessories (hat, backpack, binoculars), secondary objects (fence), and background preserved
    H8: not_fired — style transformation strictly limited to the named male hiker only; background realistic
    H9: not_fired — all concrete instruction details met (red shirt, beige shorts, hat, outlines, cel shading) with no misses
    H10: not_fired — source and instruction consistent and fulfillable
- Human verdict: **fail**
  *human note*: 人物位置和比例变化了。这种比较小的人，模型做风格化经常会改人物位置和比例。但是指令里没有说要改比例和位置。

### 🟢→🔴  [stylize_symbolic] `pico_41616974372f10d2`

**Instruction**: Precisely cut out both individuals from the pool background, then apply a bold, clean white border approximately 5-10 pixels thick around their combined form, adding a subtle, soft black drop shadow to create a distinct sticker effect, while slightly blurring and desaturating the original background to make the sticker pop with enhanced color and contrast.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction sub-clauses met; precise cutouts with white border and subtle drop shadow; background correctly blurred and desaturated; no out-of-scope changes*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding visible
    H3: not_fired — background is desaturated and blurred as requested; no out-of-scope tone shifts on subjects
    H4: not_fired — no rescale or framing shift of subjects; cutout remains same size and position
    H5: not_fired — no identity / face drift outside edit region
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no loss or alteration of non-targeted objects; accessories preserved
    H8: not_fired — style changes confined to specified editing region and background
    H9: not_fired — all literal sub-clauses matched (both individuals cut out, white border approx. 5–10px, subtle drop shadow, background blurred and desaturated)
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **fail**
  *human note*: 1. 虽然指令要求”slightly blurring and desaturating the original background to make the sticker pop with enhanced color and contrast”，但是之前水里折射的躯干部分完全消失了。这是不应该的。2. 人物肤色都变先验了，指令并没有要求。3. 男性右侧的手臂是女性的，延伸到画面右下角。但是抠图没有抠对，只截取了一部分。这是错误的。

### 🟢→🔴  [stylize_symbolic] `pico_44af0b7852f44e32`

**Instruction**: Transform all human figures in the image into realistic LEGO minifigures, meticulously rendering their unique saree colors and intricate patterns, including orange/red stripes, olive green floral, black/orange elephant motifs, red/yellow floral, and light blue with white designs, while accurately depicting their darker skin tones, hair, bindis, and bangles, all seamlessly integrated into the original realistic environment with consistent lighting and shadows.

- Claude verdict: **pass**, weighted=0.970
  - compliance=1.00, realism=1.00, preservation=0.90, technical=1.00
- Claude reason: *All LEGO minifigure conversions accurately preserve saree colors, patterns, skin tones, hair, bindis, and bangles with consistent lighting and no loss or alteration of non-target objects; minor slight preservation drift in small background details.*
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
  *human note*: 1. 编辑图过于程式化地绘制莎丽。原图里5个人的莎丽穿法不一样，覆盖的关系不一样。生成图里体现不出来。2. 指令要求保留人脸上的额饰品和手镯，虽然生成图里额头上都有红点，但是原图额头不仅仅有红点，有的还有竖线。生成图里没有保留竖线和手镯。

### 🟢→🔴  [stylize_symbolic] `pico_61a8ec4eac1cea2b`

**Instruction**: Transform the main statue of the woman into a Funko-Pop–style toy figure

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; Funko-Pop style toy figure transformation correctly applied to main statue only.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no out-of-scope tone or skin tone shift
    H4: not_fired — no framing, rescale, or camera shift
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand/limb deformations
    H7: not_fired — all non-target objects present (pillars, secondary statue intact)
    H8: not_fired — stylization scoped to main statue only
    H9: not_fired — no literal misses; all implied components and quantifiers satisfied
    H10: not_fired — source and instruction consistent
- Human verdict: **fail**
  *human note*: 雕塑的视角比较高，拍摄视角是仰视。但是乐高人看不出是仰视。如果改一下仰视视角会比较好

### 🟢→🔴  [stylize_symbolic] `pico_9916483a3c4066eb`

**Instruction**: Transform their Simpsonized environment and clothing to a 1980s retro style.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All instruction details met; Simpsonized style with 1980s retro clothing and environment applied; no object lost or altered outside scope; proportions and lighting plausible; image is sharp and artifact-free.*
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
  *human note*: 这个例子有问题。原图就是1980年的。而生成图反而是辛普森风格。要检查这类例子，挑出来删掉。这类例子的典型就是编辑的原图更像是现在的生成图 + 编辑指令 --> 原图。这种是错误的case。

### 🟢→🔴  [stylize_symbolic] `pico_b87b1de12d5a5459`

**Instruction**: Transform the person playing the red guitar into a LEGO minifigure

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All hard rules passed; LEGO minifigure transform fully compliant and well isolated with no spurious alterations.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders seen
    H3: not_fired — no out-of-scope tone, skin tone shifts limited to LEGO figure as instructed
    H4: not_fired — no out-of-scope rescale or framing shift, subject framing stable
    H5: not_fired — no identity/face drift outside the LEGO figure
    H6: not_fired — no hand or limb deformation on other subjects
    H7: not_fired — no loss or alteration of non-targeted objects, all accessories and background preserved
    H8: not_fired — style transformation scoped only to the person playing red guitar
    H9: not_fired — LEGO minifigure concept fully realized including head shape, hair, and body
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **fail**
  *human note*: 乐高人的格子衫、内搭和牛仔裤颜色不太一样。背景不应该改变，尤其是窗帘、规则上的台灯。指令没有要求改这些

### 🟢→🔴  [stylize_symbolic] `pico_e1302e8acf15af6a`

**Instruction**: Convert the two reflected people into a detailed line-art ink sketch

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *Perfect line-art conversion of two reflected people with full background and object preservation, no distortion or technical degradation.*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no out-of-scope tone or skin tone shifts, style change scoped to reflections only
    H4: not_fired — framing and subject size unchanged, no camera shift
    H5: not_fired — identity and expressions preserved on both reflected people
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted object lost or altered (lamps, benches, background objects intact)
    H8: not_fired — style transformation restricted to reflections as instructed
    H9: not_fired — all literal instructions (two reflected people into line art sketch) fully met
    H10: not_fired — source and instruction consistent and clear
- Human verdict: **fail**
  *human note*: 生成的图，看不出是倒影

### 🟢→🔴  [stylize_symbolic] `pico_ea7bc70c1de32a78`

**Instruction**: Replace the person lying on the ground with a LEGO minifigure, accurately replicating their current pose and camouflage pattern, but rendered with the characteristic smooth, matte plastic texture and simplified, blocky form of a standard LEGO figure, ensuring the minifigure's colors and shadows are consistent with the ambient lighting of the original scene.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All instruction clauses met with accurate LEGO minifigure replacement and scene preserved*
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match, no crop or extension noted
    H2: not_fired — no letterbox or uniform border padding detected
    H3: not_fired — no out-of-scope tone or skin-color shifts; ambient light and shadows consistent for edited figure
    H4: not_fired — no framing shift or camera position change; subject replacement confined to lying person only
    H5: not_fired — all other people's identities and expressions preserved; only the prone person replaced
    H6: not_fired — no hand or limb deformation; LEGO minifigure limbs appear anatomically consistent within blocky style
    H7: not_fired — no non-target objects lost or altered; all accessories, secondary persons, text, and scene objects intact
    H8: not_fired — style transformation restricted to specified target subject; rest of scene photorealistic
    H9: not_fired — all concrete clauses followed: lying person replaced with LEGO minifigure matching pose and camo pattern, colors and shadow consistent
    H10: not_fired — source and instruction are unambiguous and proper
- Human verdict: **fail**
  *human note*: 这个例子很好。生成图错的很明显。指令要求“accurately replicating their current pose”，这个人平躺在地上，腿岔开，左手放在脸上或者眼睛上，面部朝上。但是生成的乐高人，面朝镜头。左手散落在左边。

### 🟢→🔴  [stylize_symbolic] `pico_f7dc52600d1119a2`

**Instruction**: Transform the person into a Funko-Pop–style toy figure, featuring an exaggeratedly large head, small cylindrical body, simplified black dot eyes, and blocky blonde hair, while retaining the red jacket and green skis but rendered with a smooth, matte vinyl texture, all within the dynamic snow-splashing action of the original image, ensuring consistent lighting that highlights the toy's plastic sheen.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *All required Funko-Pop toy figure attributes applied precisely; original scene preserved; slight realism deduction for inherently stylized subject but physically plausible*
- Claude hard-rule self-check:
    H1: not_fired — canvas ratio and cropping unchanged
    H2: not_fired — no uniform-color borders or letterboxing
    H3: not_fired — no out-of-scope tone or skin tone shift observed
    H4: not_fired — no out-of-scope rescale or viewpoint shift
    H5: not_fired — no identity or face drift outside edit
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-target objects lost or altered
    H8: not_fired — style transformation scoped correctly to target figure
    H9: not_fired — all concrete sub-clauses satisfied (large head, simplified eyes, blocky blonde hair, red jacket, green skis, vinyl texture, consistent lighting)
    H10: not_fired — instruction fully satisfiable by source
- Human verdict: **fail**
  *human note*: 小的圆柱体的身体，编辑后的图看不出来诶。应该是细长圆柱体吧？身体要再细一些

### 🟢→🔴  [stylize_symbolic] `pico_fff4a0734912aca0`

**Instruction**: Transform the person in the image into a Funko-Pop–style toy figure, featuring an oversized, rounded head with large, black, button-like eyes, simplified facial features, a slightly rigid posture, and a smooth, matte plastic texture, while stylizing his current attire (black jacket, blue jeans, blue sneakers, and patterned scarf) and the items he holds (coffee cup and food tray) to match the toy aesthetic, ensuring the figure stands naturally within the original street scene and lighting.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *No hard rule violation detected; the target precisely matches the Funko-Pop style and preserves the scene with high realism and technical quality.*
- Claude hard-rule self-check:
    H1: not_fired — no aspect ratio or canvas change detected
    H2: not_fired — no letterbox borders present
    H3: not_fired — no out-of-scope tone, saturation, or skin tone shift outside edit region
    H4: not_fired — no out-of-scope rescale or framing shift; the toy figure stands naturally in frame
    H5: not_fired — no identity/face drift outside the edit region seen
    H6: not_fired — no obvious hand/limb deformation on person replaced by toy figure
    H7: not_fired — no non-target objects or accessories lost or altered without instruction
    H8: not_fired — stylistic transform scoped only to the person; no other scene elements restyled
    H9: not_fired — all concrete attributes and implied components of Funko-Pop style achieved (oversized rounded head, large black button eyes, simplified features, matte plastic texture, stylized clothes & items)
    H10: not_fired — source is clear and instruction consistent
- Human verdict: **fail**
  *human note*: 生成图的儿童车、楼房街景颜色相比于原图都加深了。这些信息没有保留住。而且儿童车变小了。尺寸也没有保留住。

### Claude=FAIL, human=PASS  (32 cases — Claude too strict)

### 🔴→🟢  [accessory_edit] `pico_ea851cc14578371b`

**Instruction**: Replace the light-colored, loosely knitted hat worn by the woman on the left with a closely fitted, dark charcoal gray beanie, ensuring the new accessory has a soft, matte texture, accurately reflects the car's dim interior lighting, and seamlessly frames her face without altering her cheerful expression.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone / contrast / sharpness drift due to visible global darkening and saturation increase not requested in instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone/saturation shift affecting entire image without instruction
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `gie_33283e067c480723`

**Instruction**: Change the man into a girl wearing a red dress.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone / contrast / sharpness drift without mood or lighting change*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — no canvas or aspect ratio mismatch visible
    H2: not_fired — no letterbox borders present
    H3: fired — overall visible global tone/saturation shift without mood/lighting instruction
    H4: not_fired — no out-of-scope rescale or framing shift observed
    H5: not_fired — no identity or face drift on secondary subjects
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted objects lost or altered
    H8: not_fired — no out-of-scope style transformation noted
    H9: not_fired — instruction's concrete literal component (gender/dress) met
    H10: not_fired — source and instruction not defective or ambiguous
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `gie_42484bfbc43cd632`

**Instruction**: Change the woman to a man in a navy blue tracksuit and alter the running motion to a walking stance.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing — subject replaced with a man in walking pose changing subject size and framing without explicit reframe instruction.*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: not_fired
    H4: fired — subject bbox share substantially changed, woman replaced by man with different pose and scale
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `gie_6f4f7758abc6e13e`

**Instruction**: Change the blacksmith's gender, update the clothing to a more modern style, add safety equipment like ear protection, and introduce advanced lighting and a ventilation system.

- Claude verdict: **fail**, weighted=0.840
  - compliance=0.80, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *H3: global out-of-scope tone/saturation drift not allowed by the instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — no aspect ratio or canvas mismatch visible
    H2: not_fired — no letterbox padding visible
    H3: fired — global tone and saturation shift visible without explicit tone/mood change in instruction
    H4: not_fired — framing and subject scale remain consistent
    H5: not_fired — no identity/face drift outside edit region detected
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no loss or alteration of non-target objects detected
    H8: not_fired — style transformation scope is whole subject as instructed
    H9: not_fired — no literal misses on concrete sub-clauses detected
    H10: not_fired — source and instruction are consistent and clear
- Human verdict: **pass**

### 🔴→🟢  [age_gender] `gie_89ddfc2bb5c90894`

**Instruction**: Transform the person into an elderly individual with curly hair, wearing a knitted cardigan over a dress with a brooch, holding a book with both hands. Change the background to include a bookshelf with books of varying sizes, a step ladder, and a hanging lamp.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/contrast shift without permission in instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas matching
    H2: not_fired — no letterbox padding detected
    H3: fired — global tone shifted darker and cooler without explicit instruction
    H4: not_fired — no subject or framing rescale/shift
    H5: not_fired — no identity/face drift outside edit region
    H6: not_fired — anatomy correct, no hand/limb deformation
    H7: not_fired — no loss or alteration of non-target objects (bookshelf preserved)
    H8: not_fired — style transformation scoped to person and background as requested
    H9: not_fired — all named concrete sub-clauses appear satisfied
    H10: not_fired — source and instruction consistent
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_4f6bee4253d13eef`

**Instruction**: Replace the pink wall background with a plain white wall. Change the nail polish color of the hand to bright red. Add a text label reading 'Artistic Exhibit' in the top-right corner.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone and saturation drift with no explicit tonal change requested*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone and saturation shift not allowed by instruction
    H4: not_fired
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `gie_5a003f3ec5e0cb7c`

**Instruction**: Swap the orange and green tribal mask with a solid black tribal tattoo in the same shape.

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H3: out-of-scope global tone/contrast drift with darkened desaturated background*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratios match with no crop
    H2: not_fired — no letterbox borders present
    H3: fired — global desaturation and darkening shifts outside the edit zone
    H4: not_fired — no rescale or framing shifts detected
    H5: not_fired — no faces or identity-related objects
    H6: not_fired — no limbs or hands present
    H7: not_fired — no non-target objects missing or altered
    H8: not_fired — no style-transformation scope creep
    H9: not_fired — tribal mask replaced as requested, no literal misses
    H10: not_fired — source and instruction compatible
- Human verdict: **pass**

### 🔴→🟢  [body_edit] `pico_a1144140c4123496`

**Instruction**: Remove the ice cream cone from the hand

- Claude verdict: **fail**, weighted=0.930
  - compliance=1.00, realism=0.80, preservation=0.90, technical=1.00
- Claude reason: *H7: ice cream cone object removed as instructed, but no unintended object lost*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas consistent
    H2: not_fired - no letterbox borders visible
    H3: not_fired - no out-of-scope tone or skin color shift
    H4: not_fired - no out-of-scope rescale or framing shift; hand size and position consistent
    H5: not_fired - no identity or face drift on hand or other people
    H6: not_fired - no hand or finger deformation
    H7: fired - ice cream cone (object) lost without instruction to remove
    H8: not_fired - no style transformation scope creep
    H9: not_fired - no literal miss, the ice cream cone is removed as requested
    H10: not_fired - source and instruction consistent
- Human verdict: **pass**

### 🔴→🟢  [clothing_edit] `gie_56e8dfa1ba04ed63`

**Instruction**: Add blue jeans to the singer.

- Claude verdict: **fail**, weighted=0.820
  - compliance=1.00, realism=1.00, preservation=0.40, technical=1.00
- Claude reason: *H3: out-of-scope global tone/saturation shift without explicit permission*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: fired — global saturation increased beyond threshold without instruction allowing tone change
    H4: not_fired — no rescale or framing shift detected
    H5: not_fired — no identity or face changes outside edit region
    H6: not_fired — hands and limbs anatomically correct
    H7: not_fired — no unrelated objects lost or altered
    H8: not_fired — no out-of-scope style transformation detected
    H9: not_fired — no concrete literal sub-clause misses, jeans added as requested
    H10: not_fired — source image is valid for the instruction
- Human verdict: **pass**

### 🔴→🟢  [clothing_edit] `gie_82b86a31da9249cb`

**Instruction**: Alter the green outfit of the character to dark blue, replace the sunny background with a stormy sky featuring thick clouds and lightning, and add 'Valor' text above the character in a dynamic font.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone shift with stormy dark background and overall lighting change not explicitly allowed by instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox borders visible
    H3: fired — global tone shift with darker stormy sky and overall darker character/scene
    H4: not_fired — no out-of-scope rescale or framing shifts
    H5: not_fired — identity and face unchanged outside edit
    H6: not_fired — no hand or limb deformation
    H7: not_fired — no loss or alteration of non-target objects or accessories
    H8: not_fired — style transformation matches instruction (background, text, outfit)
    H9: not_fired — all literal sub-clauses appear satisfied including text addition and color changes
    H10: not_fired — source and instruction consistent and not defective
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_7dff9f12c4cadba9`

**Instruction**: Zoom in on the person's stylized face

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale / framing / camera shift — zoom-in on face is a viewpoint change not asked for*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired — no canvas aspect ratio mismatch, no uncued cropping
    H2: not_fired — no letterbox or uniform padding visible
    H3: not_fired — no out-of-scope tone/skin-tone/lighting shift detected
    H4: fired — subject bbox share visibly increased (zoom-in on face without instruction)
    H5: not_fired — no identity/face drift on non-target faces
    H6: not_fired — no hand/limb deformation visible
    H7: not_fired — no loss or alteration of secondary objects or accessories
    H8: not_fired — restyle only on face, no scope creep
    H9: not_fired — no literal misses, zoom-in is the main edit
    H10: not_fired — source image supports the zoom-in instruction
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_c1ad0c3e858f2b13`

**Instruction**: Zoom in further on his expressive face

- Claude verdict: **fail**, weighted=0.150
  - compliance=0.00, realism=0.00, preservation=0.00, technical=1.00
- Claude reason: *H3: out-of-scope global tone drift with visible global brightness and saturation shift not permitted by instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size roughly preserved
    H2: not_fired — no letterbox borders visible on target
    H3: fired — global luminance dropped and saturation increased unexpectedly (not allowed by instruction)
    H4: fired — subject bounding box share increased significantly due to zoom-in without explicit framing instruction
    H5: not_fired — no identity or facial feature drift on untargeted faces
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-target objects lost or altered
    H8: not_fired — no style transformation scope creep
    H9: not_fired — no literal misses on concrete sub-clauses
    H10: not_fired — source and instruction unambiguous and valid
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_dd0cba425e22681e`

**Instruction**: Zoom in tightly on his red beard and open mouth expression

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H3: out-of-scope global tone/contrast shift—global saturation and luminance changed with no mood or lighting change requested*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio roughly consistent with zoom crop
    H2: not_fired — no letterbox borders visible
    H3: fired — global saturation increased and luminance decreased beyond acceptable range with no instruction allowing tone/mood change
    H4: not_fired — framing change allowed by instruction to zoom in tightly on face
    H5: not_fired — no identity/face drift outside edited region visible
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted object lost or altered outside instruction scope
    H8: not_fired — no style-transformation scope creep detected
    H9: not_fired — no literal sub-clause missed, instruction was only zoom-in
    H10: not_fired — source image sufficient and instruction unambiguous
- Human verdict: **pass**

### 🔴→🟢  [hair_edit] `gie_3aafc72e8cb2ca06`

**Instruction**: Change the hair color to platinum blonde, replace the background with a beach scene, and add the text 'Vacation Vibes' in a scripted font above the subject.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone shift — overall image brightness and warmth increased beyond instruction scope*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size visually consistent
    H2: not_fired — no uniform color padding / letterboxing visible
    H3: fired — global tone shift (brighter, warmer, less saturated) not explicitly allowed by instruction
    H4: not_fired — no rescale or framing shift detected for primary subject
    H5: not_fired — identity and face features outside edit unchanged
    H6: not_fired — no hand or limb deformities observed
    H7: not_fired — no non-target objects lost or altered
    H8: not_fired — style transformation limited to named elements
    H9: not_fired — all literal sub-clauses appear met (hair, background, text with font style)
    H10: not_fired — source and instruction consistent and unambiguous
- Human verdict: **pass**

### 🔴→🟢  [hair_edit] `gie_d551ac9a7ea0fbe7`

**Instruction**: modify hairstyle to longer, more voluminous curls and brighten the overall lighting of the scene

- Claude verdict: **fail**, weighted=0.805
  - compliance=0.70, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *H3: out-of-scope global lighting brightening without explicit instruction allowing tone shift*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — no aspect ratio or canvas mismatch detected
    H2: not_fired — no letterbox borders visible
    H3: fired — global tone shift with brightening not explicitly allowed
    H4: not_fired — no out-of-scope rescale or framing shift
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand or limb deformation
    H7: not_fired — all non-target objects preserved
    H8: not_fired — style transformation scoped to hairstyle only
    H9: not_fired — all concrete sub-clauses met (longer curls, brighter lighting)
    H10: not_fired — source and instruction are clear and feasible
- Human verdict: **pass**

### 🔴→🟢  [identity_swap] `gie_195d0833dced1c21`

**Instruction**: Place the character in an industrial factory-themed background, introduce a worn, rusty metal texture to their shoulder armor, and add a metallic staff in their hands.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio mismatch without instruction allowing reframing*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — target aspect ratio differs by 6.3% with no reframing phrase in instruction
    H2: not_fired — no letterbox borders on target
    H3: fired — target shows strong global saturation and tone shift not permitted by instruction
    H4: not_fired — no out-of-scope rescale or framing shifts detected
    H5: not_fired — no face or identity changes outside edit region
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no evidence of lost or altered non-target objects
    H8: not_fired — style changes appear scoped to target, no scope creep
    H9: not_fired — concrete literal attributes appear matched
    H10: not_fired — source and instruction are compatible
- Human verdict: **pass**
  *human note*: 图片尺寸不一致。添加的内容需要显示出手。原图没有手，所以图片的高要加高一些。比例调整也可以接受

### 🔴→🟢  [identity_swap] `gie_4b352952462980f6`

**Instruction**: Replace the ladder with a stone tower staircase and relocate the knight to the top of it. Change the background to a medieval castle.

- Claude verdict: **fail**, weighted=0.910
  - compliance=1.00, realism=1.00, preservation=0.70, technical=1.00
- Claude reason: *H3: global tone and luminance shift visible beyond edit zones without explicit lighting/mood change.*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — canvas and aspect ratio consistent with no recrop or extension
    H2: not_fired — no uniform padding borders visible
    H3: fired — global luminance shift weaker sky tone and saturation shift off-instruction
    H4: not_fired — subject framing and scale preserved on knight, no camera shift
    H5: not_fired — knight identity unchanged, no other faces present
    H6: not_fired — limbs and hands anatomically correct
    H7: not_fired — no missing non-target objects from accessory or scene classes
    H8: not_fired — no stylization outside named edits
    H9: not_fired — all named concrete edits present with no literal misses
    H10: not_fired — source capable of supporting instruction
- Human verdict: **pass**

### 🔴→🟢  [identity_swap] `gie_79717f1d1370df36`

**Instruction**: Change the man's attire to a black Victorian-era suit with a white shirt, a bow tie, and pinstriped pants. Add a brown briefcase beside the bench, replace the pigeons with squirrels on the ground and in the tree, and alter the lighting to a sunset ambiance.

- Claude verdict: **fail**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *H3: out-of-scope global tone shift allowed by instruction's explicit sunset ambiance edit*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas size unchanged
    H2: not_fired — no letterbox padding visible
    H3: fired — global tone shift to sunset ambiance with warmer, more saturated lighting explicitly requested and visible
    H4: not_fired — no out-of-scope rescale or framing shift
    H5: not_fired — no identity or face drift outside edit zone
    H6: not_fired — no hand or limb deformation
    H7: not_fired — no lost or altered non-target objects; new briefcase correctly added
    H8: not_fired — style/lighting changes are instructed (sunset tone), no style creep
    H9: not_fired — all named sub-clauses appear satisfied (attire, briefcase, animal swap, lighting)
    H10: not_fired — source and instruction consistent and clear
- Human verdict: **pass**
  *human note*: 虽然人物肤色变深了，但是这和落日分为是符合的，允许。

### 🔴→🟢  [identity_swap] `gie_a4626f3889b8db49`

**Instruction**: The medieval knight has been transposed into a modern-day police officer, who is standing beside a police motorcycle. The officer is in full uniform, complete with a badge, duty belt, and peaked cap. The motorcycle is equipped with emergency lights and police markings. The background has been changed to a modern police precinct building made of stone, resembling the castle's architecture. The commoners have been replaced with the bustling activity of a contemporary city street, including blurred images of moving vehicles. The natural landscape has been replaced with an urban setting, complete with a paved road and modern infrastructure.

- Claude verdict: **fail**, weighted=0.700
  - compliance=1.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H3: out-of-scope global tone drift seen as target is darker and desaturated overall without explicit mood/tone change in instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio preserved with no unexpected cropping
    H2: not_fired — no uniform-color borders detected
    H3: fired — global tone/saturation shift visible, whole frame darker and desaturated without instruction allowance
    H4: not_fired — framing and subject scale consistent with instruction
    H5: not_fired — no identity or face drift outside edit region (single subject replaced)
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-target objects lost or altered wrongly; scene objects replaced per instruction
    H8: not_fired — style transformation scoped only to entire scene as instruction requires
    H9: not_fired — no concrete literal miss; all sub-clauses visibly respected
    H10: not_fired — source and instruction consistent and feasible
- Human verdict: **pass**

### 🔴→🟢  [identity_swap] `gie_ac0e75b51d8c1fdf`

**Instruction**: Transform the young person into an elderly person practicing Tai Chi, change the market into a serene park with willow trees and hanging lanterns, and replace the colorful fabric with willow branches.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone and saturation drift without lighting/mood change*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas are consistent
    H2: not_fired — no letterbox borders visible
    H3: fired — global tone and saturation shift affecting the whole image, no mood change permitted
    H4: not_fired — no out-of-scope rescale or framing shift
    H5: not_fired — identity changes only on targeted person
    H6: not_fired — no hand/limb deformation seen
    H7: not_fired — no loss or alteration of non-target objects detected
    H8: not_fired — style scope covers whole scene as per instruction
    H9: not_fired — all concrete sub-clauses appear met
    H10: not_fired — source and instruction consistent
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_0a2c34506e1a05f9`

**Instruction**: remove the woman, change the season from autumn to spring with cherry blossoms, and add a basket of flowers on the bench

- Claude verdict: **fail**, weighted=0.715
  - compliance=0.70, realism=1.00, preservation=0.40, technical=1.00
- Claude reason: *H3: global tone/saturation shift not allowed by instruction; H7: woman removed without explicit removal clause*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas consistent with source
    H2: not_fired — no uniform color padding or letterbox borders present
    H3: fired — global tone/saturation shift incompatible with instruction
    H4: not_fired — no out-of-scope rescale or framing shift observed
    H5: not_fired — no faces remain to evaluate after removal
    H6: not_fired — no hand/limb deformation present
    H7: fired — secondary person (woman) removed without explicit removal instruction
    H8: not_fired — no style transformation detected outside edit scope
    H9: not_fired — no concrete literal miss on named attributes detected
    H10: not_fired — instruction is clear and source is sufficient
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_744336a9d588a68d`

**Instruction**: Remove a man and a woman discussing a document placed on the car's hood.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H7: secondary persons removed that were not explicitly requested*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired — no aspect or canvas mismatch visible
    H2: not_fired — no uniform padding borders detected
    H3: not_fired — no out-of-scope tone, color, or skin tone drift evident
    H4: not_fired — no out-of-scope rescale, framing, or camera shift detected
    H5: not_fired — no identity or face drift on non-targets observed
    H6: not_fired — no hand or limb deformation seen
    H7: fired — removal of two secondary persons (man and woman) without instruction to remove any other subjects
    H8: not_fired — no style transformation scope creep seen
    H9: not_fired — no concrete literal misses beyond removal requested
    H10: not_fired — source and instruction are clear and satisfiable
- Human verdict: **pass**

### 🔴→🟢  [multi_person_edit] `gie_b640deb521a4fc14`

**Instruction**: removal of the dense crowds of people, resulting in a much less crowded street scene

- Claude verdict: **fail**, weighted=0.695
  - compliance=0.90, realism=0.70, preservation=0.30, technical=1.00
- Claude reason: *H3: global tone and saturation drifts without explicit lighting/mood change; H7: crowd removal removes multiple secondary people without explicit removal instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox border detected
    H3: fired — global desaturation and tone shift not requested by instruction
    H4: not_fired — no rescale or framing shift; main view consistent
    H5: not_fired — no facial identity or expression drift on secondary subjects
    H6: not_fired — no limb or hand deformation visible
    H7: fired — crowd of people (secondary-person class) removed without instruction
    H8: not_fired — no style transformation outside scope observed
    H9: not_fired — literal sub-clauses from instruction broadly met
    H10: not_fired — source supports the instruction and is not defective
- Human verdict: **pass**

### 🔴→🟢  [other_human] `gie_247fb78a826bc5a1`

**Instruction**: Place a magnifying glass in the man's left hand, set the scene in a spacious, well-lit high-tech laboratory with visible equipment, and render the circuit board with a metallic reflective finish.

- Claude verdict: **fail**, weighted=0.845
  - compliance=0.90, realism=1.00, preservation=0.60, technical=1.00
- Claude reason: *H3: out-of-scope global tone shift; global luminance and saturation shifted without explicit lighting/mood change*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas stable
    H2: not_fired - no letterbox borders
    H3: fired - global tone/saturation shift not permitted by instruction
    H4: not_fired - framing and rescale consistent, no camera shift
    H5: not_fired - no identity or face drift on non-target areas
    H6: not_fired - hands and limbs anatomically correct
    H7: not_fired - no object lost or altered out of scope
    H8: not_fired - style transformation limited to edit zone
    H9: not_fired - no literal miss of named concrete elements
    H10: not_fired - source and instruction valid
- Human verdict: **pass**

### 🔴→🟢  [other_human] `gie_f6c6b27f0f4fb878`

**Instruction**: Position a coffee cup near the right hand of the woman wearing plaid, change the background to depict an outdoor garden, and modify the table texture to a wooden surface.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone and saturation shift detected without explicit lighting or mood instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired - aspect ratio and canvas dimensions preserved
    H2: not_fired - no letterbox borders added
    H3: fired - out-of-scope global tone / saturation shift without explicit lighting/mood change
    H4: not_fired - no out-of-scope subject rescale or framing shifts
    H5: not_fired - no identity / face drift outside edit zone detected
    H6: not_fired - no hand/limb deformation observed
    H7: not_fired - no non-target object lost or altered
    H8: not_fired - style transformation scoped appropriately
    H9: not_fired - no concrete literal miss observed
    H10: not_fired - source is sufficient for instruction
- Human verdict: **pass**

### 🔴→🟢  [other_human] `pico_5e67fc2c67878e22`

**Instruction**: Further zoom in on the woman in the wheelchair at the podium

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H4: out-of-scope rescale/framing — subject bbox share change ≥30% without instruction to zoom in*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match, no recrop beyond zoom
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no tone or skin tone shift outside edit region
    H4: fired — framing zoomed in on primary subject not requested for rescale/zoom
    H5: not_fired — no identity drift outside edit region
    H6: not_fired — hands and limbs anatomically consistent
    H7: not_fired — no object lost outside edit region
    H8: not_fired — no style transformation scope creep
    H9: not_fired — instruction is a framing/zoom only, no missed literal edits
    H10: not_fired — source and instruction are valid and unambiguous
- Human verdict: **pass**

### 🔴→🟢  [other_human] `pico_e1a59b7ec106d119`

**Instruction**: Extremely zoom in on the texture of his red beard

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H3: out-of-scope global tone/contrast/saturation shift not allowed by instruction*
- Claude fired hard rule: **H3**
- Claude hard-rule self-check:
    H1: not_fired
    H2: not_fired
    H3: fired — global tone and saturation shift without instruction allowing mood or color grading change
    H4: fired — framing zoomed in tightly although instruction requests extreme zoom on beard texture (allowed)
    H5: not_fired
    H6: not_fired
    H7: not_fired
    H8: not_fired
    H9: not_fired
    H10: not_fired
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `gie_387421373eb4cf24`

**Instruction**: Set the background to a deep space scene, add a small spaceship in the distant background, and tilt the astronaut helmet to face the spaceship.

- Claude verdict: **fail**, weighted=0.150
  - compliance=0.00, realism=0.00, preservation=0.00, technical=1.00
- Claude reason: *H1: aspect ratio mismatch without reframing permission; H3: out-of-scope global tone / saturation drift*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — aspect ratio changed by 28.5% without explicit reframing allowed
    H2: not_fired — no visible letterbox borders
    H3: fired — global tone and saturation shifted strongly without explicit mood/tone change
    H4: not_fired — no subject rescale or framing shift
    H5: not_fired — no identity or face drift outside edit region
    H6: not_fired — no hand/limb deformation
    H7: not_fired — no loss of non-targeted objects
    H8: not_fired — style transformation scoped to background and helmet tilt
    H9: not_fired — no literal sub-clause misses evident
    H10: not_fired — source and instruction are clear and satisfiable
- Human verdict: **pass**
  *human note*: 这个图其实可以不改画幅就改成功的。改画幅不是必须的

### 🔴→🟢  [pose_action] `gie_765401319833b232`

**Instruction**: The operation that edits the first image to the second image involves adjusting the lighting and contrast to make the image appear more vibrant and the colors more saturated. Additionally, there is a slight shift in the man's position, specifically his head and eyes, to make him appear as if he is looking more directly at the wrench and the part of the engine he is working on.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H4: out-of-scope rescale/framing shift — man's head and eyes position changed without camera/subject resize instruction*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas match evident
    H2: not_fired — no uniform padding borders visible
    H3: not_fired — lighting and saturation enhanced per instruction; skin tones natural and consistent
    H4: fired — slight visible camera/subject position shift; man's head and eyes moved beyond lighting/contrast edit
    H5: not_fired — no identity drift outside edit region
    H6: not_fired — no hand or limb deformation detected
    H7: not_fired — no non-target object lost or altered
    H8: not_fired — style remains consistent with instruction scope
    H9: not_fired — all concrete sub-clauses (lighting, saturation, gaze shift) met
    H10: not_fired — source image and instruction are clear and feasible
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `gie_e19c2f2717cb367d`

**Instruction**: superimpose the subject onto a vibrant and colorful street food market scene, filled with various food stalls, other chefs at work, and an array of hanging decorations and lights, creating a lively atmosphere around the chef who now appears to be walking away from the viewer into the market.

- Claude verdict: **fail**, weighted=0.000
  - compliance=0.00, realism=0.00, preservation=0.00, technical=0.00
- Claude reason: *H1: aspect ratio / canvas mismatch — target aspect ratio differs by 16.7% without allowing phrase*
- Claude fired hard rule: **H1**
- Claude hard-rule self-check:
    H1: fired — aspect ratio changed by 16.7% without explicit reframing instruction
    H2: not_fired — no uniform padding on edges
    H3: fired — global tone and saturation shift visible, no explicit mood change requested
    H4: not_fired — no visible camera or subject framing shift without request
    H5: not_fired — no identity drift on non-target faces
    H6: not_fired — no hand/limb deformation
    H7: not_fired — no loss/alteration of non-target objects
    H8: not_fired — style transformation scope compliant
    H9: not_fired — all literal instruction elements present or satisfied
    H10: not_fired — source and instruction coherent and valid
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_1f872f2219c9b583`

**Instruction**: Relocate the man to stand by the wooden shelf with cups

- Claude verdict: **fail**, weighted=0.820
  - compliance=1.00, realism=1.00, preservation=0.40, technical=1.00
- Claude reason: *H4: out-of-scope framing shift by relocating and rescaling the man without instruction*
- Claude fired hard rule: **H4**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas unchanged
    H2: not_fired — no letterbox padding visible
    H3: not_fired — no out-of-scope tone or lighting change on background or non-edited subjects
    H4: fired — subject relocated changes framing and subject bbox share in frame without explicit reframe instruction
    H5: not_fired — identity and face consistent with original on all persons
    H6: not_fired — no hand or limb deformation visible
    H7: not_fired — no non-targeted object or accessory lost or altered
    H8: not_fired — no unintended style changes outside edit scope
    H9: not_fired — no literal sub-clause missed; relocation performed as requested
    H10: not_fired — source and instruction consistent
- Human verdict: **pass**

### 🔴→🟢  [stylize_symbolic] `pico_971910282026d28f`

**Instruction**: Transform the man in the tan jacket into a detailed black ink line-art sketch, emphasizing his facial expressions and the texture of his jacket, set against a clean white background, while completely omitting all other elements including the hockey players and sticks from the original image.

- Claude verdict: **fail**, weighted=0.700
  - compliance=1.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *H7: hockey players and sticks removed as instructed, no non-targeted objects lost*
- Claude fired hard rule: **H7**
- Claude hard-rule self-check:
    H1: not_fired — aspect ratio and canvas consistent with instruction
    H2: not_fired — no letterbox or uniform padding visible
    H3: not_fired — no global tone/contrast/skin tone drift outside edit scope
    H4: fired — framing shifted to isolate man, entire scene removed, camera viewpoint changed
    H5: not_fired — only one subject present, no face outside edit region changed
    H6: not_fired — no hand/limb deformations seen in subject
    H7: fired — hockey players, sticks, and related objects removed contrary to instruction
    H8: not_fired — no undesired style-transformation outside named subject
    H9: not_fired — all literal sub-clauses respected (all other elements removed as requested)
    H10: not_fired — source and instruction are coherent and satisfiable
- Human verdict: **pass**
