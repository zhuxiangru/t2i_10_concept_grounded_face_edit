# Distill Round 1 Rubric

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
2. **Cluster patterns by edit category** when relevant (some ops have
   harder requirements: e.g. `face_edit`, `identity_swap`, `stylize_*`).
3. **Update the rubric** by:
   - Adding **hard rules** for issues the human treats as automatic fails
     (e.g. "any meaningful drop in resolution → fail").
   - Sharpening **anchor descriptions** for each scored dimension, with
     concrete language that ties to disagreement examples.
   - **Adjusting weights** if a dimension is consistently underweighted.
   - **Adjusting the threshold** only as a last resort — prefer fixing the
     rubric structure first.
4. Inline **traceability comments** linking new rules to specific
   disagreement uids, e.g. `<!-- added in round1 from gie_xxx -->`.
5. Avoid bloating the rubric. Each new rule should fix at least 2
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

### `current_rubric` (rubrics/round0.md)

# Rubric — Round 0 (baseline, PICO-Banana-400K)

This is the starting rubric, copied verbatim from `judge_targets.py`. It is
the same generic rubric PICO-Banana-400K uses. Round 1 onward will rewrite
this based on the human's preferences.

## Hard rules (automatic fail before scoring)

- **Aspect ratio mismatch**: if `|src_ratio − tgt_ratio| / src_ratio > 5%`,
  fail. (Local check, no LLM call.)
- **Letterbox borders**: if the target image has uniform-color padding
  occupying ≥2% on both top/bottom or both left/right edges, fail.
  (Local check, no LLM call.)

## Scored dimensions

When the hard rules pass, the LLM judge scores the edit on four dimensions,
each in `[0.0, 1.0]`:

### 1. Compliance — weight 40%

Did the TARGET actually carry out what the instruction asked?

- **1.0**: every part of the instruction is reflected in the target.
- **0.5**: the requested edit is partially applied or applied inconsistently.
- **0.0**: the requested edit is not visible in the target at all.

### 2. Realism — weight 25%

Does the edit look natural and plausible?

- **1.0**: photorealistic, no artifacts.
- **0.5**: noticeable but tolerable artifacts (slight warping, mild lighting
  mismatch).
- **0.0**: severely cartoonish, distorted, or impossible.

### 3. Preservation — weight 20%

Are unrelated parts of the SOURCE preserved (people's identity, background,
composition, things the instruction did NOT mention)?

- **1.0**: everything outside the edit region is identical.
- **0.5**: minor unintended changes to background or framing.
- **0.0**: the entire scene is regenerated; identity is lost.

### 4. Technical Quality — weight 15%

Is the TARGET free of artifacts, blur, distortion, weird borders?

- **1.0**: clean, sharp, no compression artifacts, no resolution drop.
- **0.5**: some softness or compression, but interpretable.
- **0.0**: heavy blur, mosaicing, or bizarre output.

## Threshold

`weighted = 0.40·compliance + 0.25·realism + 0.20·preservation + 0.15·technical`

- **PASS** if `weighted ≥ 0.70`
- **FAIL** otherwise

## Output format (LLM should produce)

```json
{
  "compliance": <0..1>,
  "realism": <0..1>,
  "preservation": <0..1>,
  "technical": <0..1>,
  "reason": "<one short sentence>"
}
```

## Round 0 result

Applied to 120 user-labeled images, this rubric agreed with the human only
**46.2%** of the time. Specifically:

- Claude=PASS, human=FAIL: **55** (Claude is far too lenient)
- Claude=PASS, human=PASS: 52
- Claude=FAIL, human=PASS: 9
- Claude=FAIL, human=FAIL: 3

Tuning the threshold alone does not help (best is 51% at threshold 0.95).
The rubric itself needs structural changes — that's what Round 1 produces.


### `agreement_metrics` (rounds/round0/agreement.json)

```json
{
  "rubric": "round0",
  "n": 119,
  "agree": 55,
  "agreement_pct": 46.2,
  "confusion": {
    "claude_pass_human_pass": 52,
    "claude_pass_human_fail": 55,
    "claude_fail_human_pass": 9,
    "claude_fail_human_fail": 3
  },
  "claude_pass_rate": 89.9,
  "human_pass_rate": 51.3,
  "per_op": {
    "accessory_edit": {
      "n": 9,
      "agree": 6,
      "claude_pass": 9,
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
      "agree": 7,
      "claude_pass": 10,
      "human_pass": 7
    },
    "clothing_edit": {
      "n": 10,
      "agree": 4,
      "claude_pass": 10,
      "human_pass": 4
    },
    "face_edit": {
      "n": 10,
      "agree": 5,
      "claude_pass": 4,
      "human_pass": 5
    },
    "hair_edit": {
      "n": 10,
      "agree": 3,
      "claude_pass": 10,
      "human_pass": 3
    },
    "identity_swap": {
      "n": 10,
      "agree": 2,
      "claude_pass": 10,
      "human_pass": 2
    },
    "multi_person_edit": {
      "n": 10,
      "agree": 7,
      "claude_pass": 10,
      "human_pass": 7
    },
    "other_human": {
      "n": 10,
      "agree": 2,
      "claude_pass": 10,
      "human_pass": 2
    },
    "pose_action": {
      "n": 10,
      "agree": 4,
      "claude_pass": 6,
      "human_pass": 8
    },
    "stylize_preserve_id": {
      "n": 10,
      "agree": 2,
      "claude_pass": 9,
      "human_pass": 3
    },
    "stylize_symbolic": {
      "n": 10,
      "agree": 6,
      "claude_pass": 9,
      "human_pass": 7
    }
  }
}
```

### `diff_report` (rounds/round0/diff_report.md)

# Diff Report — round0

Total annotated: **119**  (skips excluded)
Agreement: **46.2%** (55/119)
Claude pass rate: 89.9%   Human pass rate: 51.3%

## Confusion matrix

|              | Human=PASS | Human=FAIL |
|---|---:|---:|
| Claude=PASS | 52 | 55 **(too lenient)** |
| Claude=FAIL | 9 **(too strict)** | 3 |

## Per-op

| op | n | Claude pass | Human pass | agree |
|---|---:|---:|---:|---:|
| accessory_edit | 9 | 9 | 6 | 6 |
| age_gender | 10 | 10 | 7 | 7 |
| body_edit | 10 | 10 | 7 | 7 |
| clothing_edit | 10 | 10 | 4 | 4 |
| face_edit | 10 | 4 | 5 | 5 |
| hair_edit | 10 | 10 | 3 | 3 |
| identity_swap | 10 | 10 | 2 | 2 |
| multi_person_edit | 10 | 10 | 7 | 7 |
| other_human | 10 | 10 | 2 | 2 |
| pose_action | 10 | 6 | 8 | 4 |
| stylize_preserve_id | 10 | 9 | 3 | 2 |
| stylize_symbolic | 10 | 9 | 7 | 6 |

## Disagreement cases

### Claude=PASS, human=FAIL  (55 cases — Claude too lenient)

### 🟢→🔴  [accessory_edit] `gie_411b185d5bd65fbf`

**Instruction**: Change the central character's necktie color to royal blue and reduce the size of the hat to half its original dimensions. Add the text "Traditional celebration" in an elegant serif font at the bottom center of the image.

- Claude verdict: **pass**, weighted=0.905
  - compliance=0.90, realism=0.95, preservation=0.90, technical=0.85
- Claude reason: *Tie color correctly changed to royal blue, smaller hat added, and text placed at bottom center; slight unnatural shading on the resized hat reduces technical and preservation scores.*
- Human verdict: **fail**
  *human note*: 图片中其他人物的颜色变深、阴影加重了。非修改信息的保持做的不好。引入额外加深和锐化了

### 🟢→🔴  [accessory_edit] `gie_68c4d9962008ffeb`

**Instruction**: Replace the graffiti background with a vibrant abstract art mural, replace the sunglasses with mirrored aviator-style ones, and change the clothing colors to a purple and black palette.

- Claude verdict: **pass**, weighted=0.930
  - compliance=0.90, realism=0.95, preservation=0.95, technical=0.95
- Claude reason: *The vibrant abstract mural, mirrored aviator sunglasses, and purple-black clothing changes are well executed with natural lighting and preserved unrelated details.*
- Human verdict: **fail**
  *human note*: 太阳镜的位置不对

### 🟢→🔴  [accessory_edit] `pico_13b6d075e588ec5a`

**Instruction**: Change the black and silver embroidered band on her cap to a vibrant gold and emerald green

- Claude verdict: **pass**, weighted=0.975
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *The embroidered band was changed to vibrant gold and emerald green as requested with natural appearance and no visible artifacts.*
- Human verdict: **fail**
  *human note*: 图片尺寸不对，虽然编辑的结果是对的

### 🟢→🔴  [age_gender] `pico_8daa810b4aa7c8c1`

**Instruction**: Transform the young boy and girl into adults in their late 20s to early 30s, updating the man's attire to a sharp, modern dark suit with a contemporary tie and the woman's attire to an elegant, flowing midi-length dress in a jewel tone, ensuring their facial features, hairstyles, and postures naturally reflect their new age while seamlessly integrating with the original lighting and environment.

- Claude verdict: **pass**, weighted=0.963
  - compliance=1.00, realism=0.95, preservation=0.95, technical=0.90
- Claude reason: *The adults in modern formal attire fit the instruction very well with natural aging, lighting, and preserved background, though some minor softness in edges is visible.*
- Human verdict: **fail**
  *human note*: 后面植被的纹理、远处灌木的稀疏程度都变化了。引入额外加深和锐化了。

### 🟢→🔴  [age_gender] `pico_d302cf94638bdeff`

**Instruction**: Transform the person in the image into an adult male, replacing the reddish-brown hair bun with a short, neat dark brown haircut, adjusting the visible neck and arm contours to appear more masculine, and subtly altering the texture of the visible skin to reflect a male, while preserving the original lighting, the intimate pose with the dog, and the overall background details.

- Claude verdict: **pass**, weighted=0.950
  - compliance=1.00, realism=0.90, preservation=0.95, technical=0.90
- Claude reason: *The person is convincingly transformed into an adult male with short dark hair and masculine contours, maintaining the pose, lighting, and background with slight softness visible.*
- Human verdict: **fail**
  *human note*: 小狗的面部颜色有点色差。引入额外色彩加深了

### 🟢→🔴  [age_gender] `pico_feb1dc666a823f81`

**Instruction**: Transform the standing woman into a young man with short, dark hair and casual attire, the older seated woman into a middle-aged man with a neatly trimmed beard and a relaxed posture, and the younger seated woman into a teenage girl with long, wavy hair and modern casual clothing, ensuring all new subjects have realistic skin textures, appropriate lighting, and natural expressions that maintain the original interaction and scene composition.

- Claude verdict: **pass**, weighted=0.910
  - compliance=0.90, realism=0.90, preservation=0.95, technical=0.90
- Claude reason: *The edit successfully changes the subjects' age, gender, hairstyles, and clothing consistent with the instruction while maintaining natural skin texture and lighting; the scene and background remain well preserved with minor artifact-free blending.*
- Human verdict: **fail**
  *human note*: 桌面的光线从黄色变为浅土黄色，这是有点不对劲的。引入额外加深了

### 🟢→🔴  [body_edit] `gie_3e089032b56140d6`

**Instruction**: Reduce the muscular definition on the subject's arms to make them appear less prominent.

- Claude verdict: **pass**, weighted=0.750
  - compliance=0.60, realism=0.70, preservation=1.00, technical=0.90
- Claude reason: *Muscular definition on arms is somewhat reduced but still prominent; rest of image well preserved and natural with minor softening artifacts.*
- Human verdict: **fail**
  *human note*: 人面部变瘦了。脸上的高光变弱了。指令只要求改手臂肌肉

### 🟢→🔴  [body_edit] `gie_3e8782ca3ecfe9b1`

**Instruction**: Create a vivid fiery scene as the background, transform the subject's skin texture to appear molten and glowing, and add chains drooped over the subject's shoulders.

- Claude verdict: **pass**, weighted=0.927
  - compliance=1.00, realism=0.85, preservation=0.90, technical=0.90
- Claude reason: *The target perfectly implements all requested edits with a vivid fiery background, molten glowing skin, and chains over shoulders, though slight unnatural glow and minor blending artifacts reduce realism slightly.*
- Human verdict: **fail**
  *human note*: 蜡烛不见了，弄丢了蜡烛。其他改的很好。

### 🟢→🔴  [body_edit] `gie_8e52d05054933f82`

**Instruction**: Add dirt and grime to the person's hands and a silver ring on the ring finger.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The dirt and grime and silver ring are added convincingly on the hand with no impact on other parts; slight minor softness around the ring.*
- Human verdict: **fail**
  *human note*: 图片尺寸不对。原图没有hands。所以原图这个例子也不好。

### 🟢→🔴  [clothing_edit] `gie_107cd7f960917e55`

**Instruction**: Replace the background with a living room setting, change the hoodie color to maroon, and add the stylized text 'Autumn Escape' above the book.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The background is replaced with a living room, hoodie color changed to maroon, and stylized text 'Autumn Escape' is added above the book, all convincingly done with very natural blending and no visible artifacts.*
- Human verdict: **fail**
  *human note*: 图片尺寸不对。

### 🟢→🔴  [clothing_edit] `gie_2f26f3d851d79b24`

**Instruction**: Change the drummer's attire to a black t-shirt with a gold chain, a patterned baseball cap worn backwards, dark pants, white socks, and a pair of black and blue as well as red and white high-top sneakers.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The edit correctly changes the attire as instructed with natural details and good preservation, minor slight edge blending on the cap.*
- Human verdict: **fail**
  *human note*: 鞋子不对。不是black and blue as well as red and white high-top sneakers. 这是一双上面有四种颜色，不是两只分别有两个颜色。

### 🟢→🔴  [clothing_edit] `gie_5a9036e17ab9e012`

**Instruction**: Change the uniform to read New York instead

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The uniform text is correctly changed to 'NEW YORK' with natural appearance, and all other image elements remain intact and artifact-free.*
- Human verdict: **fail**
  *human note*: 人物的脸有一些细微变化，引入额外加深和锐化了

### 🟢→🔴  [clothing_edit] `gie_663fe5018ee890de`

**Instruction**: Modify the attire to feature clothing of silk texture and enlarge the central necklace pendant. Add the label 'Vintage Elegance' positioned below the pendant.

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.95, preservation=0.90, technical=0.95
- Claude reason: *The attire clearly shows a silk texture, the central pendant is enlarged, and the label 'Vintage Elegance' is correctly positioned below, with minor slight differences in lighting and hand pose but no major artifacts.*
- Human verdict: **fail**
  *human note*: 图片尺寸不对，引入额外色彩加深了

### 🟢→🔴  [clothing_edit] `gie_c7a257c8fa8b91a4`

**Instruction**: Replace the background with an Egyptian wall mural, change the color of the dress of the woman on the left to deep crimson, and place a golden scepter into the hand of the woman on the right.

- Claude verdict: **pass**, weighted=0.948
  - compliance=1.00, realism=0.90, preservation=0.90, technical=0.95
- Claude reason: *The background was replaced with an Egyptian mural, the left woman's dress changed to deep crimson, and a golden scepter was added to the right woman's hand with mostly natural appearance and preserved unrelated elements.*
- Human verdict: **fail**
  *human note*: 原图的左侧右侧女孩的手存在遮挡关系。露在外面的是右边女孩的手。target image里，这个手给了左边女孩，但是大拇指的方向没有扭转过来，模型不理解大拇指的方向和人的位置关系。并且把左边女孩和右边女孩的手的相对位置改变了

### 🟢→🔴  [clothing_edit] `pico_cbe3a40c38ee4fb5`

**Instruction**: Change the black wetsuits of both divers to a vibrant royal blue color, ensuring the texture and sheen of the wetsuits remain realistic and consistent with the underwater lighting and reflective bubbles in the aquarium environment.

- Claude verdict: **pass**, weighted=0.948
  - compliance=1.00, realism=0.85, preservation=1.00, technical=0.90
- Claude reason: *Wetsuits changed to vibrant royal blue as requested with preserved texture and lighting; slight unnatural saturation on the blue wetsuits affects realism mildly.*
- Human verdict: **fail**
  *human note*: “a vibrant royal blue color”这个颜色，经过水的折射，要发生一定的颜色变化。但是target image没有体现这种变化。哪怕原图的纯黑，经过折射，其实也不是纯黑的。模型不懂得这个物理规律。

### 🟢→🔴  [face_edit] `gie_3fa6dcc0b270d074`

**Instruction**: Change the red scarf to a deep green color, reduce the size of the left ear slightly, and replace the background with a sunset sky.

- Claude verdict: **pass**, weighted=0.950
  - compliance=1.00, realism=0.90, preservation=0.95, technical=0.90
- Claude reason: *The scarf color is changed to deep green, the left ear is slightly reduced, and the background replaced with sunset sky, all with natural integration and minor artifacts.*
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [face_edit] `pico_7f469cb08b77e997`

**Instruction**: Modify the boy's current expression from neutral to a natural, joyful smile, ensuring his mouth is still slightly obscured by the green object he is eating, while maintaining the original outdoor lighting, textures of his clothing, and the overall composition of the scene.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The boy's expression is changed to a natural, joyful smile with his mouth still slightly obscured, and all other elements are preserved with no artifacts.*
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [hair_edit] `gie_27a88845950008ad`

**Instruction**: Place the subject in an outdoor garden setting, render their hair with a smooth silk texture, and adorn it with a small orange flower.

- Claude verdict: **pass**, weighted=0.897
  - compliance=0.90, realism=0.85, preservation=0.95, technical=0.90
- Claude reason: *The subject is placed outdoors with a garden background and a small orange flower is added in the hair; hair texture looks smooth though slightly stylized, and other elements are well preserved with minimal artifacts.*
- Human verdict: **fail**
  *human note*: 图片尺寸不对。引入额外加深和锐化了

### 🟢→🔴  [hair_edit] `gie_4a98db87b02bd82d`

**Instruction**: Change the background to a royal court scene, replace the hand armor with black leather gloves, and adjust the curly hair color to bright red.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The edit fully implements the background change, glove replacement, and hair color adjustment with realistic and well-preserved details, though slight softness is visible on glove edges.*
- Human verdict: **fail**
  *human note*: 面部发生了变化。变得色彩不均匀。

### 🟢→🔴  [hair_edit] `gie_5729df2d4fb87528`

**Instruction**: Duplicate one strand of hair from the image, change its color to vibrant red, and rotate the red strand by 45 degrees, positioning it adjacent to the original strands.

- Claude verdict: **pass**, weighted=0.815
  - compliance=0.70, realism=0.80, preservation=1.00, technical=0.90
- Claude reason: *The red strand is duplicated and colored correctly adjacent to originals but is not visibly rotated by 45 degrees as requested.*
- Human verdict: **fail**
  *human note*: 无“rotate the red strand by 45 degrees“

### 🟢→🔴  [hair_edit] `gie_821cd0f87787848d`

**Instruction**: Change the hair color to black, replace the peacock feathers with plain black clips, and substitute the background with a beach scenery at sunset.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The hair color is changed to black, peacock feathers are replaced with black clips, and the background is a beach sunset; edits look natural and unrelated elements are preserved without artifacts.*
- Human verdict: **fail**
  *human note*: 图片尺寸不对。原图除了最外面的白边，还有里面黑边。瞳孔颜色也变深了。人物肤色也变深了。

### 🟢→🔴  [hair_edit] `gie_9ad2591db6c2c6ad`

**Instruction**: Replace the blue wig with a red one, recolor the shirt to purple, and substitute the background with a forest scene.

- Claude verdict: **pass**, weighted=0.950
  - compliance=1.00, realism=0.90, preservation=0.95, technical=0.90
- Claude reason: *All requested edits are present with a natural look; the background is changed to a forest, wig is red, shirt purple, and other elements mostly preserved without major artifacts.*
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [hair_edit] `gie_ab5fd8a65f196ae0`

**Instruction**: edit the hair to be long, wavy, and with a gradient of purple to red tones

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The hair is extended, wavy, and features a smooth purple-to-red gradient; the rest of the image is well preserved and natural with minor softness.*
- Human verdict: **fail**
  *human note*: 头发编辑得很好。但是人物面部变化了，变小了。

### 🟢→🔴  [hair_edit] `gie_bbf7cd15d6aef5e0`

**Instruction**: Replace the background with a blue-white gradient, smooth and straighten the hair texture, and reduce the phone's size held by the person.

- Claude verdict: **pass**, weighted=0.755
  - compliance=0.60, realism=0.80, preservation=0.90, technical=0.90
- Claude reason: *Background correctly replaced with blue-white gradient; hair is smoothed but not well straightened; phone size is not obviously reduced.*
- Human verdict: **fail**
  *human note*: 图片尺寸不对

### 🟢→🔴  [identity_swap] `gie_06399fad547b9f53`

**Instruction**: Replace the Maasai warriors' attire with detailed astronaut suits while maintaining the original jewelry and accessories. Alter the environment to simulate a Martian landscape with an orange-hued sky, and add more cats and birds to the scene.

- Claude verdict: **pass**, weighted=0.968
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.95
- Claude reason: *The edit fully replaced attire with astronaut suits, changed landscape and sky to Mars-like, and added cats and birds naturally while preserving jewelry and background details with minor artifact-free technical quality.*
- Human verdict: **fail**
  *human note*: “simulate a Martian landscape” 这种情况下，“detailed astronaut“应该包含宇航服的头盔。图中没有🌹头盔

### 🟢→🔴  [identity_swap] `gie_3618578415d2b868`

**Instruction**: turn the overalls into a tuxedo and add a top hat

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.95, preservation=0.90, technical=0.95
- Claude reason: *The overalls were fully replaced with a tuxedo and a top hat was added; the edit looks natural with only minor slight face lighting changes and the background and teddy's fur are well preserved without artifacts.*
- Human verdict: **fail**
  *human note*: 背景植被颜色加深了。玩具熊的颜色也加深了

### 🟢→🔴  [identity_swap] `gie_581b5185dba325cf`

**Instruction**: Depict a firefighter holding a water hose, dressed in a jacket with a wet sheen texture, standing in a city street scene at night.

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.95, preservation=0.90, technical=0.95
- Claude reason: *The TARGET shows a firefighter holding a water hose with a wet sheen jacket in a believable city street night scene, with minimal artifact and good preservation of original elements.*
- Human verdict: **fail**
  *human note*: 图像尺寸不对。人物面部有一点不一样。

### 🟢→🔴  [identity_swap] `gie_635caa948959d92b`

**Instruction**: The right side of the diptych has been updated to show a futuristic astronomer in a space observatory. The astronomer is a female figure wearing a detailed space suit with mechanical elements on her back, observing a holographic display of a planet and its orbiting structures. The setting includes advanced computer screens and interfaces, contrasting with the historical setting of Vermeer's painting.

- Claude verdict: **pass**, weighted=0.968
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.95
- Claude reason: *The right side successfully updates to a female astronaut in a detailed space suit with holographic displays, preserving the original left side fully and showing high technical quality with minor blending differences.*
- Human verdict: **fail**
  *human note*: 原图的尺寸在第二张图的左侧不应该改变。或者target image的全图和原图长宽一致，要么target image的左侧一半的图和原图比例长宽一致

### 🟢→🔴  [identity_swap] `gie_73a296143f8cc64d`

**Instruction**: Swap the viking raider with a Roman warrior wearing silver armor with a snake design.

- Claude verdict: **pass**, weighted=0.968
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.95
- Claude reason: *The Viking raider is fully replaced by a Roman warrior in silver armor with a snake design; the edit is natural and unrelated elements are well preserved with minor artifacting.*
- Human verdict: **fail**
  *human note*: 背景天空的纹理不一样。引入额外颜色加深了

### 🟢→🔴  [identity_swap] `gie_bba8a5d9bb8cdce6`

**Instruction**: Replace the rabbit with a female magician holding a wand over the hat, from which sparkles are emanating, and remove the surrounding flowers and fairytale landscape to feature a spotlight effect behind the magician.

- Claude verdict: **pass**, weighted=0.892
  - compliance=0.90, realism=0.95, preservation=0.80, technical=0.90
- Claude reason: *The rabbit was replaced by a female magician with sparkles emanating from the wand and the background is changed to a spotlight, although some cape detail unrelated to the instruction remains visible.*
- Human verdict: **fail**
  *human note*: “Replace the rabbit with a female magician ” 女魔术师没有能够在帽子里，同时“holding a wand over the hat”。动作变化太大了。

### 🟢→🔴  [identity_swap] `gie_c01c0c4ed53f51ef`

**Instruction**: Change the man's traditional Bavarian outfit to a navy blue modern business suit with a white shirt, a red tie, and a red pocket square. Replace the green hat with a feather with a neat hairstyle. Change the white and green striped socks to navy blue dress pants and the brown shoes to polished black dress shoes.

- Claude verdict: **pass**, weighted=0.920
  - compliance=0.90, realism=0.95, preservation=0.90, technical=0.95
- Claude reason: *The man is dressed in a navy blue suit, white shirt, and red tie with a neat hairstyle replacing the hat, and socks/shoes changed as requested; slight deviation is the tie and pocket square color being a darker red than bright red.*
- Human verdict: **fail**
  *human note*: “Replace the green hat with a feather with a neat hairstyle. ” 帽子没有了

### 🟢→🔴  [identity_swap] `gie_c26aeeef4f4d0fff`

**Instruction**: Alter the angel's attire to have a glittery fabric texture. Add a glowing halo above the angel's head and overlay glowing text reading 'Harmony' above the book.

- Claude verdict: **pass**, weighted=0.975
  - compliance=1.00, realism=0.90, preservation=1.00, technical=1.00
- Claude reason: *The target adds a glittery texture to the attire, a glowing halo above the head, and glowing 'Harmony' text above the book without altering other parts or showing artifacts.*
- Human verdict: **fail**
  *human note*: 图片的光线的颜色变了。指令没有要求改光线颜色。

### 🟢→🔴  [multi_person_edit] `gie_1399ef2f8aa14d46`

**Instruction**: Remove portraits of dr aysha qureshi, peace abilowale, mrs jones, dr charles talbot and julie strong, with appropriate labels and job titles underneath each person.

- Claude verdict: **pass**, weighted=1.000
  - compliance=1.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *All specified portraits and labels were fully removed except for Julie Strong, with no artifacts or distortions and all unrelated parts preserved naturally.*
- Human verdict: **fail**
  *human note*: 这个指令有歧义。要么是全删图，要么是删掉图和labels and titles。不管是哪一种指令，都不会只剩下一个图。图片编辑的也不对。这个例子不好，不好的原因在于指令歧义。

### 🟢→🔴  [multi_person_edit] `pico_26b5feead2f73458`

**Instruction**: Add a construction worker wearing a yellow hard hat, an orange high-visibility vest, and blue work pants, positioned at the base of the main rusty I-beam structure on the right side of the image, holding a tablet or clipboard, with natural sunlight illuminating them from the top-right, casting soft shadows consistent with the scene, and ensuring their attire has a slightly worn texture to blend with the industrial environment.

- Claude verdict: **pass**, weighted=0.960
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.90
- Claude reason: *The worker with specified attire is added precisely at the base of the right I-beam, holding a tablet, with consistent lighting and natural shadows; minor slight unnatural sharpness on the worker slightly reduces realism and technical quality.*
- Human verdict: **fail**
  *human note*: “with natural sunlight illuminating them from the top-right”光线方向来源不对，应该是右上角，图中是左上角

### 🟢→🔴  [multi_person_edit] `pico_d2951d00e5b21bfb`

**Instruction**: Replace all the football players in the foreground with a group of early 20th-century baseball players, ensuring their uniforms, poses, and expressions match the sepia-toned, vintage aesthetic and soft, diffused lighting of the original photograph, while maintaining the current background and overall composition.

- Claude verdict: **pass**, weighted=0.945
  - compliance=1.00, realism=0.95, preservation=0.90, technical=0.85
- Claude reason: *The edit successfully replaced the football players with early 20th-century baseball players in sepia tone with matching poses and lighting, preserving the background and composition, though minor boundary artifacts slightly reduce technical quality.*
- Human verdict: **fail**
  *human note*: 左侧缺少一个人，原图的左二的位置，再编辑后的图片消失了

### 🟢→🔴  [other_human] `gie_1e2dd76708b95ce0`

**Instruction**: Replace the bookshelf background with a garden scene, apply a glossy finish to the notepad held by the subject, and insert the text 'Knowledge through Exploration' above the book held by the subject.

- Claude verdict: **pass**, weighted=0.760
  - compliance=0.60, realism=0.90, preservation=0.80, technical=0.90
- Claude reason: *Background replaced with a garden scene, but text 'Knowledge through Exploration' is placed too far right, not above the book, and no obvious glossy finish on the notepad itself.*
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [other_human] `gie_4e0725dde28cc05a`

**Instruction**: Add a blue toy airplane with flame details on the tail, held by the man.

- Claude verdict: **pass**, weighted=0.968
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.95
- Claude reason: *The blue toy airplane with flame details is clearly added and held by the man, looking mostly natural with no disruption to unrelated areas or artifacts.*
- Human verdict: **fail**
  *human note*: 引入额外颜色加深了

### 🟢→🔴  [other_human] `gie_69715480ccdc3540`

**Instruction**: Move the bowl to a tatami-floored room with a wooden serving tray containing a matching teapot and cups, and include a person in traditional Japanese attire sitting on the floor with a cup in hand.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The bowl is correctly moved to a tatami room with a matching wooden tray, teapot, cups, and a person in traditional attire holding a cup, all integrated naturally and cleanly.*
- Human verdict: **fail**
  *human note*: “ containing a matching teapot and cups” 这个应该是原图里后面虚化的壶和茶杯吧？

### 🟢→🔴  [other_human] `gie_7e67bbb87d9164a7`

**Instruction**: Add a black and pink Entity Boardshop sticker held by the hand.

- Claude verdict: **pass**, weighted=0.980
  - compliance=1.00, realism=0.95, preservation=1.00, technical=0.95
- Claude reason: *The black and pink Entity Boardshop sticker is clearly added and held by the hand naturally, with no unrelated areas altered and minor blending artifacts.*
- Human verdict: **fail**
  *human note*: 手畸形

### 🟢→🔴  [other_human] `gie_85fce2d646bd5d98`

**Instruction**: Swap the large candy cane with a lever-action rifle held across the man's lap.

- Claude verdict: **pass**, weighted=0.968
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.95
- Claude reason: *The candy cane is fully replaced by a lever-action rifle held naturally across the man's lap with consistent lighting and preserved background.*
- Human verdict: **fail**
  *human note*: “a lever-action rifle held across the man's lap.”没有表现出来

### 🟢→🔴  [other_human] `gie_a661f5281ea55faa`

**Instruction**: Replace the exploding phone in mid-air with a smaller bouquet of roses positioned closer to the hand holding the other phone.

- Claude verdict: **pass**, weighted=0.895
  - compliance=0.90, realism=0.80, preservation=1.00, technical=0.90
- Claude reason: *The exploding phone is replaced by a bouquet of roses held closer to the phone, preserving all other elements cleanly and naturally, though the bouquet is larger than requested.*
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了，人物面部的高光对比度更强的

### 🟢→🔴  [other_human] `gie_c83e216755a9fda2`

**Instruction**: Add a large sand sculpture resembling a sphinx in the scene, replacing the mound of sand and extending over portions of the floor. Also, add a human figure climbing a rope attached to the ceiling near the sculpture. Maintain the architectural elements of the columns and ceiling as they are.

- Claude verdict: **pass**, weighted=0.890
  - compliance=1.00, realism=0.80, preservation=1.00, technical=0.60
- Claude reason: *The sphinx sculpture and climbing figure are added as requested, columns and ceiling preserved, but the sphinx face has a clear rectangular blur artifact affecting realism and technical quality.*
- Human verdict: **fail**
  *human note*: 左侧柱子没有保持住

### 🟢→🔴  [other_human] `pico_7f8ad2d8674b9216`

**Instruction**: Replace the 'Certificado de Reconocimiento' documents held by the three men with sleek, polished golden statuette trophies, ensuring the trophies are realistically rendered with reflections of the surrounding environment and emit a warm, celebratory glow that integrates seamlessly with the existing lighting and shadows of the scene, while maintaining the men's current poses and expressions.

- Claude verdict: **pass**, weighted=0.775
  - compliance=0.80, realism=0.60, preservation=1.00, technical=0.70
- Claude reason: *The certificates were replaced by golden statuettes, fulfilling the main directive, but the trophies lack strong realistic reflections and warm glow as requested, and some edges appear slightly unnatural.*
- Human verdict: **fail**
  *human note*: 这个例子不好，指令说held by the three men ，但是拿'Certificado de Reconocimiento' 的只有两个人。引入额外颜色加深了

### 🟢→🔴  [pose_action] `gie_2d5f056fdaf4be86`

**Instruction**: Transform the image to depict the individual standing on a concert stage, holding an upright microphone instead of a brush.

- Claude verdict: **pass**, weighted=0.920
  - compliance=1.00, realism=0.90, preservation=0.80, technical=0.90
- Claude reason: *The brush is replaced with an upright microphone on a concert stage, with natural lighting and preserved background, though the pose changes slightly and some crop differs.*
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [pose_action] `gie_943e8607e0f29c11`

**Instruction**: Move the person a bit further from the podium towards the center. Replace the background with a similar artistic depiction featuring lighter, warmer tones. Add the text 'Welcome to Renaissance Hall' on the top arch using a classical font.

- Claude verdict: **pass**, weighted=0.708
  - compliance=0.60, realism=0.80, preservation=0.70, technical=0.85
- Claude reason: *Background replaced with warmer tones and text added as requested, but the person was not moved further from the podium toward the center as instructed.*
- Human verdict: **fail**
  *human note*: “Move the person a bit further from the podium towards the center. ” 没有移离人物，反而把podium去掉了。指令只说说podium中心和人物分开。图像尺寸不对。

### 🟢→🔴  [stylize_preserve_id] `pico_06067e87669ee7c5`

**Instruction**: Transform the motocross image into a vibrant comic book art style, featuring bold, cel-shaded colors with strong black outlines for all elements, exaggerated highlights and deep shadows to enhance depth and dynamic motion, simplified textures for the rider's gear and muddy bike, and a stylized, slightly blurred background to emphasize the airborne action while clearly retaining the rider's focus and the bike's number '77'.

- Claude verdict: **pass**, weighted=0.958
  - compliance=1.00, realism=0.90, preservation=0.95, technical=0.95
- Claude reason: *The edit fully applies comic book style with bold outlines, cel-shading, and stylized background while preserving the rider, bike number '77', and other details without visible artifacts.*
- Human verdict: **fail**
  *human note*: the rider's focus的尺寸变大了。指令里没有说要变大，也无法通过推理得到图片内容要放大。

### 🟢→🔴  [stylize_preserve_id] `pico_2565c88df5d17651`

**Instruction**: Zoom in on the two central women's faces within the artistic style.

- Claude verdict: **pass**, weighted=0.968
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.95
- Claude reason: *The target image zooms in on the two central women and applies an artistic style while preserving unrelated elements and maintaining high image quality.*
- Human verdict: **fail**
  *human note*: zoom in，但是背景被模糊掉了。指令没有这个要求

### 🟢→🔴  [stylize_preserve_id] `pico_79c8a09c4f56565c`

**Instruction**: Transform her portrait into a classical Renaissance painting style.

- Claude verdict: **pass**, weighted=0.892
  - compliance=0.90, realism=0.95, preservation=0.80, technical=0.90
- Claude reason: *The target convincingly transforms the portrait into a Renaissance painting style with natural lighting and texture, though background and frame differ from the source.*
- Human verdict: **fail**
  *human note*: 图中portrait的比例和大小不对

### 🟢→🔴  [stylize_preserve_id] `pico_8e507d72b269b6a3`

**Instruction**: Convert the guitarist and his guitar to a graphic novel comic book style with bold outlines

- Claude verdict: **pass**, weighted=0.955
  - compliance=1.00, realism=0.90, preservation=0.90, technical=1.00
- Claude reason: *The guitarist and guitar are convincingly converted to a graphic novel style with bold outlines, while the background and other elements remain preserved and cleanly rendered.*
- Human verdict: **fail**
  *human note*: 指令里只说“Convert the guitarist and his guitar”，但是图中也convert了舞台、灯光和歌手

### 🟢→🔴  [stylize_preserve_id] `pico_a2e1a8ee94b0c9dc`

**Instruction**: Zoom in on the father and child in that style

- Claude verdict: **pass**, weighted=0.950
  - compliance=0.90, realism=1.00, preservation=0.95, technical=1.00
- Claude reason: *The target image is a clear zoom-in on the father and child as requested, maintaining natural look and mostly preserving background and composition without artifacts.*
- Human verdict: **fail**
  *human note*: 引入额外加深了。比如白衬衫变透了、人物肤色变深了

### 🟢→🔴  [stylize_preserve_id] `pico_c9c74613bc8c08a8`

**Instruction**: Transform the image into a vibrant, high-contrast comic book illustration, applying bold, clean black outlines to all elements, rendering the elaborate sparkling gold jacket, colorful fur, and braided details with stylized, simplified textures and rich, saturated cell-shaded colors, while maintaining the dramatic spotlighting and dynamically posed figure with visible background audience and their cameras.

- Claude verdict: **pass**, weighted=0.948
  - compliance=1.00, realism=0.90, preservation=0.90, technical=0.95
- Claude reason: *The edit fully transforms the image into a vibrant comic book style with bold outlines and stylized textures while preserving the posing, audience, and spotlighting with minimal artifacts.*
- Human verdict: **fail**
  *human note*: 指令只是要求改变风格。图片右腿右侧的深蓝色东西，没有被保留下来。

### 🟢→🔴  [stylize_preserve_id] `pico_debee4f45baf417c`

**Instruction**: Transform the realistic cutout figure sitting on the painting frame into a 2D anime/manga style, applying distinct black outlines, flat or cel-shaded coloring with sharp highlights and shadows, stylized yet identity-preserving facial features (such as slightly larger eyes and simplified nose/mouth), and simplified clothing folds and textures, ensuring the figure's original pose, skin tone, and overall character remain recognizable and integrated within the existing scene.

- Claude verdict: **pass**, weighted=0.915
  - compliance=0.90, realism=0.85, preservation=1.00, technical=0.95
- Claude reason: *The figure is distinctly transformed into a styled anime/manga look with clear outlines and simplified shading, preserving pose, skin tone, and setting integration while maintaining background and other elements untouched and free of artifacts.*
- Human verdict: **fail**
  *human note*: 引入额外加深和锐化了

### 🟢→🔴  [stylize_symbolic] `pico_204b0281dd811428`

**Instruction**: Transform the two individuals standing near the escalator into classic LEGO minifigures, meticulously replacing their human forms with blocky, yellow-skinned figures wearing simple, solid-colored clothing that casts realistic shadows on the ground, while maintaining their approximate scale and interaction with the surrounding mall environment's lighting.

- Claude verdict: **pass**, weighted=0.968
  - compliance=1.00, realism=0.90, preservation=1.00, technical=0.95
- Claude reason: *The two individuals are convincingly replaced by LEGO minifigures with appropriate scale, lighting, shadows, and no artifacts, while the rest of the scene is unchanged.*
- Human verdict: **fail**
  *human note*: “maintaining their approximate scale and interaction with the surrounding mall environment's lighting.”没有做到保持大致比例以及和周围环境的互动，尤其是和围栏的关系，就没有保持住。

### 🟢→🔴  [stylize_symbolic] `pico_61cb84f2a57f065f`

**Instruction**: Transform the bat in the image into a highly detailed LEGO animal figure, meticulously rendering its body with a simplified, blocky plastic texture in dark brown and black hues, while preserving its upside-down hanging pose, the natural lighting, and the realistic green foliage background.

- Claude verdict: **pass**, weighted=0.818
  - compliance=0.90, realism=0.85, preservation=0.70, technical=0.70
- Claude reason: *The bat is transformed into a detailed LEGO figure with appropriate colors and pose, natural lighting and foliage are mostly preserved, but a large blurred patch on the left affects preservation and technical quality.*
- Human verdict: **fail**
  *human note*: 指令只说要求Transform为乐高风格，没说要放大蝙蝠

### 🟢→🔴  [stylize_symbolic] `pico_f18d39fabde51540`

**Instruction**: Sticker-ify the person in the blue coat near the statue with a bold outline and white border

- Claude verdict: **pass**, weighted=0.935
  - compliance=1.00, realism=0.80, preservation=1.00, technical=0.90
- Claude reason: *The person in the blue coat near the statue is clearly 'sticker-ified' with a bold outline and white border, other image parts remain unchanged, and the edit is clean though slightly less natural.*
- Human verdict: **fail**
  *human note*: 贴纸部分的大小变化了，变得比原来大的多。但是指令没有要求单独放大person

### Claude=FAIL, human=PASS  (9 cases — Claude too strict)

### 🔴→🟢  [face_edit] `pico_557995a712242506`

**Instruction**: Modify the man's current neutral expression into a subtle, content smile, paying close attention to the mouth and eye areas to maintain natural skin texture and blend seamlessly with the existing low-light conditions and the blue and red ambient light reflecting on his head.

- Claude verdict: **fail**, weighted=0.450
  - compliance=0.10, realism=0.30, preservation=1.00, technical=0.90
- Claude reason: *The man's expression remains neutral with no visible subtle smile change, though the rest of the image is well preserved and technically clean with natural lighting.*
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_a18318d3aa92f6b8`

**Instruction**: Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration.

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=0.00, preservation=1.00, technical=1.00
- Claude reason: *No visible change to the man's facial expression is made in the TARGET image.*
- Human verdict: **pass**

### 🔴→🟢  [face_edit] `pico_a1cd9cf7f5ded477`

**Instruction**: Modify the man's expression to a broad, friendly smile, subtly adjusting his cheek and eye areas to convey warmth and happiness, ensuring his beard and the lighting on his face remain consistent with the original image's natural outdoor ambiance.

- Claude verdict: **fail**, weighted=0.600
  - compliance=0.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The man's facial expression is unchanged; no smile or cheek/eye adjustment is visible, but the image is otherwise realistic and well-preserved.*
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `gie_5c4a042b41b60383`

**Instruction**: let the female Victorian druid look shocked

- Claude verdict: **fail**, weighted=0.600
  - compliance=0.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The target image did not change the expression to look shocked as requested.*
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_3f1e218c8e350cfc`

**Instruction**: Relocate the man kneeling on the orange track section to the far left side of the track.

- Claude verdict: **fail**, weighted=0.560
  - compliance=0.00, realism=0.90, preservation=1.00, technical=0.90
- Claude reason: *The kneeling man was not moved to the far left side as instructed but remains near the original position; rest of the scene is well preserved and natural.*
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_4f71ab119effb855`

**Instruction**: Zoom in on the LEGO skateboarder and his jump

- Claude verdict: **fail**, weighted=0.400
  - compliance=0.00, realism=1.00, preservation=0.00, technical=1.00
- Claude reason: *The edit zooms in on the human skateboarder instead of a LEGO skateboarder, so it does not comply with the instruction at all.*
- Human verdict: **pass**

### 🔴→🟢  [pose_action] `pico_63702652026841b3`

**Instruction**: Make the child looking at the gift smile broadly

- Claude verdict: **fail**, weighted=0.350
  - compliance=0.00, realism=0.00, preservation=1.00, technical=1.00
- Claude reason: *The child's face is blurred, so no broad smile is visible and the edit does not comply with the instruction.*
- Human verdict: **pass**

### 🔴→🟢  [stylize_preserve_id] `pico_1e6635af5f5c6ed6`

**Instruction**: Transform the man in the image into a Pixar/Disney-style 3D animated character, giving him smooth, stylized skin with a subtle blush, slightly larger, expressive eyes, and a friendly, simplified facial structure, while rendering his hair as volumetric and neatly combed, and his pinstriped shirt and plaid suit jacket with clean, simplified textures and cartoon-like folds, all under soft, warm, studio lighting, ensuring the award he is holding is also stylized into a clean 3D cartoon object, and the background curtains are simplified and smoothed to match the animation aesthetic.

- Claude verdict: **fail**, weighted=0.600
  - compliance=0.00, realism=1.00, preservation=1.00, technical=1.00
- Claude reason: *The TARGET image looks like a realistic photo with no Pixar/Disney animated style transformation as requested.*
- Human verdict: **pass**
  *human note*: 指令里要求“all under soft, warm, studio lighting”，所以允许图片颜色变深、变温暖。 

### 🔴→🟢  [stylize_symbolic] `pico_c91b7dbbf4948dd8`

**Instruction**: Generate a high-quality cutout of each person in the image, applying a distinct, smooth, bold white border of 10 pixels thickness around their entire silhouette, and present these sticker-like figures with a transparent background.

- Claude verdict: **fail**, weighted=0.265
  - compliance=0.40, realism=0.30, preservation=0.00, technical=0.20
- Claude reason: *The cutout is incomplete and uneven with no smooth bold white border and background is dark, not transparent as required.*
- Human verdict: **pass**
  *human note*: 抠图对象的大小相比于原图变小了。指令没有说可以改变大小。不过因为是抠图出来，没有其他可以对比的参考系，暂时认为对等比例放大缩小是允许的。


================================

## Output

Write the full new rubric below the line. It should be saved to
`rubrics/round1.md` and re-judged on the same image set
(or a superset) to verify agreement improvement.

----
