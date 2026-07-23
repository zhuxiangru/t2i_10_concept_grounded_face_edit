# encoding=utf-8
"""Filter prompt: judge whether an editing instruction is human-centric and
classify it for downstream sampling.

Output schema:
{
  "is_human_centric": bool,           # passes filter at all
  "category": str | null,             # one of CATEGORY enum
  "person_scope": str | null,         # face / half_body / full_body / multi_person
  "demographic_hints": {              # what the instruction itself reveals
    "gender": "m" | "f" | "unknown",
    "age_band": "child" | "young" | "middle" | "old" | "unknown",
    "ethnicity_hint": str | null
  },
  "edit_target_in_text": str,         # short paraphrase of what edit asks for
  "reject_reason": str | null         # why is_human_centric=false (if false)
}
"""

# ============================================================================
# Lightweight prompt for GPT-5.4-mini (Stage 2 single-stage filter, v3).
# v3 changes:
#   - Single-stage: mini does BOTH is_human_centric AND full schema.
#   - operation_type (NEW): 12-class taxonomy of "what the edit does",
#     orthogonal to category. Most important new field — separates valuable
#     fine-grained edits from low-value symbolic stylization.
#   - Removed two-stage promotion to gpt-5.4 full.
#   - Each enum value is documented with definition + multiple examples
#     so mini can learn the boundaries from the prompt alone.
# ============================================================================

HC_FILTER_PROMPT_MINI = """You are an annotator preparing a HUMAN-CENTRIC image-editing dataset.
You receive ONE editing instruction (and optionally previous turns from a
multi-turn dialogue). Decide:
  (A) Is the edit primarily ABOUT a person/people in the image?
  (B) If yes, which OPERATION type best describes what the edit does?
  (C) If yes, what category, person_scope, and demographics?

Return ONLY a JSON object matching this exact schema:

{
  "is_human_centric": true | false,

  // The following are filled only when is_human_centric=true.
  // When false, set them all to null / "unknown".

  "operation_type": one of [
    "face_edit", "hair_edit", "accessory_edit", "clothing_edit",
    "body_edit", "pose_action", "identity_swap", "age_gender",
    "multi_person_edit", "stylize_preserve_id", "stylize_symbolic",
    "other_human"
  ] | null,

  "category": one of [
    "makeup", "hair", "facial_feature", "skin_beauty",
    "expression", "facial_hair", "age_change",
    "accessories", "clothing", "body_shape",
    "pose_gesture", "identity_persona", "multi_person", "other_human"
  ] | null,

  "person_scope": "face" | "half_body" | "full_body" | "multi_person" | null,

  "demographic_hints": {
    "gender":         "m" | "f" | "unknown",
    "age_band":       "child" | "young" | "middle" | "old" | "unknown",
    "ethnicity_hint": "asian" | "african" | "caucasian" | "south_asian" | null
  },

  "edit_target_in_text": "<≤15-word paraphrase of what the edit does>",

  "reject_reason": "<short reason if is_human_centric=false>" | null
}

═════════════════════════════════════════════════════════════════════
RULE 1 — IS_HUMAN_CENTRIC
═════════════════════════════════════════════════════════════════════

human_centric = TRUE if any of:
  (a) edit acts on a person body / face / hair / skin / accessories
  (b) edit changes identity, persona, age, gender presentation,
      ethnicity, occupation, or cultural appearance of a person
  (c) edit adds/removes/swaps/restyles people in the scene
  (d) edit changes a garment WORN by a person
  (e) edit relates to pose, gesture, body position, limb completion,
      body modification (tattoo, scars), physiological state (tired,
      sweat), or items HELD by a person
  (f) GLOBAL style transfer that EXPLICITLY targets the person
      (e.g. "redraw HER in anime style")
  RULE OF THUMB: if removing the person makes the edit meaningless,
                 it IS human-centric.

human_centric = FALSE if:
  - edit targets background, environment, lighting, weather, season,
    time-of-day, even if a person is in the scene
  - edit targets non-human objects (cars, food, animals, furniture,
    drones, dolls, toys)
  - GLOBAL style transfer not focused on the person
  - framing / cropping / outpainting not specifically reframing the person
  - instruction does not mention any human at all

═════════════════════════════════════════════════════════════════════
RULE 2 — OPERATION_TYPE  (12 classes, mutually exclusive)
═════════════════════════════════════════════════════════════════════

This describes WHAT the edit DOES. Orthogonal to `category`. Pick the
SINGLE best label.

──────────────────────────────────────────────────
[A] face_edit
    Local change on the face: makeup, facial-feature shape, skin/beauty,
    facial-hair, expression. NOT hair (head). NOT accessories (glasses).
    Examples:
      • "Add red lipstick and slight blush to her cheeks"
      • "Reduce wrinkles on his forehead and around his eyes"
      • "Make her eyebrows thinner and more arched"
      • "Apply traditional Tang dynasty 花黄 makeup"
      • "Add a faint smile to his face"
      • "Smooth her skin and remove freckles"
      • "Make his nose slimmer and chin sharper"
      • "Add a clean-shaven look (remove the beard)"
      • "Apply heavy contour and bronzer to her cheekbones"
      • "Open his eyes — they appear closed in the photo"
──────────────────────────────────────────────────
[B] hair_edit
    Change to head hair (cut, color, length, texture, parting).
    Includes facial-hair-as-style (full beard restyle is borderline:
    if it is purely "shape/color of beard" without removing it, prefer
    face_edit; if it is "give him a viking beard" treat as hair_edit).
    Examples:
      • "Change her hair to a short bob"
      • "Dye his hair platinum blond"
      • "Add bangs and a high ponytail"
      • "Make her hair curly and shoulder-length"
      • "Give him long dreadlocks"
      • "Change to an afro"
      • "Add gray streaks to his hair"
      • "Make him bald"
      • "Add a viking-style braided beard"
──────────────────────────────────────────────────
[C] accessory_edit
    Add / remove / change accessories worn ON the person:
    glasses, hat, earrings, necklace, ring, bracelet, watch, scarf,
    tie, mask, veil, headphones.
    Examples:
      • "Add round vintage glasses"
      • "Remove the baseball cap"
      • "Change the necklace to a pearl one"
      • "Add gold hoop earrings"
      • "Place a top hat on his head"
      • "Add a black surgical mask"
      • "Replace the silk scarf with a knitted one"
      • "Add a wedding ring on her left hand"
──────────────────────────────────────────────────
[D] clothing_edit
    Add / remove / change clothing (shirts, dresses, suits, traditional
    garments, footwear). NOT accessories.
    Examples:
      • "Replace the t-shirt with a tuxedo"
      • "Change the dress color to deep red"
      • "Dress her in a traditional Chinese hanfu"
      • "Add a winter coat with a fur-trimmed hood"
      • "Replace jeans with a pleated skirt"
      • "Change the sandals to leather boots"
      • "Add a doctor's white coat"
      • "Make him wear a samurai armor — full body"
──────────────────────────────────────────────────
[E] body_edit
    Change to body shape, body skin, or non-face body parts:
    tattoos, scars, weight, muscles, height, hands/feet retouch.
    NOT pose, NOT clothing.
    Examples:
      • "Make him noticeably more muscular"
      • "Slim her waistline"
      • "Add a Polynesian-style tattoo on his upper arm"
      • "Add visible scars across his forearm"
      • "Make her hands more elegant and slender"
      • "Tone up her legs"
      • "Add stretch marks on her abdomen"
      • "Even out his skin tone on the chest"
──────────────────────────────────────────────────
[F] pose_action
    Change to pose, gesture, action, body position, OR interaction
    between people. Includes "make X face Y" / "have her sit down" /
    "show him chasing the dog".
    Examples:
      • "Change her pose to sitting on the steps"
      • "Have him raise his right hand to wave"
      • "Make them face each other and hold hands"
      • "Show the man chasing the dog through the park"
      • "Make her cross her arms and look stern"
      • "Have him kneeling on one knee"
      • "Make the kid jump in the air mid-stride"
      • "Move them closer together so they hug"
──────────────────────────────────────────────────
[G] identity_swap
    Replace the person's overall identity / occupation / cultural /
    historical / fictional persona. Goes beyond a single garment —
    the WHOLE look becomes a different role.
    Examples:
      • "Turn the man into a 17th-century samurai"
      • "Dress her as a 1920s Berlin flapper"
      • "Make him look like a chef in full kitchen attire"
      • "Convert the woman into a Victorian queen"
      • "Make him a medieval knight with armor and sword"
      • "Turn her into a Geisha with full traditional look"
      • "Make him look like an astronaut"
      • "Convert him to a wizard with robes and staff"
──────────────────────────────────────────────────
[H] age_gender
    Make person younger / older, or change apparent gender.
    Examples:
      • "Make her look 20 years older"
      • "De-age him to his early 20s"
      • "Make her appear as an elderly woman"
      • "Convert the boy into a teenage girl"
      • "Make him look like a young child"
      • "Add gray hair and wrinkles to age him"
──────────────────────────────────────────────────
[I] multi_person_edit
    Add / remove / swap / re-arrange PEOPLE in the scene.
    Examples:
      • "Add another woman standing next to her, holding a bouquet"
      • "Remove the child on the left"
      • "Replace the man with a different person — older Asian male"
      • "Add three more friends behind them"
      • "Move the couple closer to each other"
      • "Have a small crowd of onlookers in the background"
──────────────────────────────────────────────────
[J] stylize_preserve_id
    Re-render the person in a NEW ARTISTIC STYLE while keeping their
    identity recognizable (the viewer can still tell it is the same
    person). Anime / Pixar / cel-shaded / oil-painting-of-her — all
    here.
    Examples:
      • "Convert the woman to 2D anime/manga style"
      • "Redraw him as a Pixar/Disney 3D character"
      • "Repaint her as a Frida Kahlo–style portrait"
      • "Render him in Western comic cel-shaded style"
      • "Apply Studio Ghibli style to the boy, keep his face recognizable"
      • "Caricature with mild feature exaggeration (keep identity)"
      • "Repaint her as an oil painting in baroque style"
──────────────────────────────────────────────────
[K] stylize_symbolic
    Convert the person into a SYMBOLIC product where most identity-
    bearing detail is FLATTENED OUT: stickers, LEGO, Funko-Pop, line-
    art outlines, Simpsonize. Output is iconic / decorative, not a
    detailed portrait.
    Examples:
      • "Sticker-ify the person with bold outline and white border"
      • "Convert him to a LEGO minifigure"
      • "Make her a Funko-Pop toy figure"
      • "Render him in monochromatic line-art ink sketch only"
      • "Simpsonize her (yellow-skin cartoon)"
      • "Turn him into a flat emoji-style icon"
      • "Make her a paper cutout silhouette"
──────────────────────────────────────────────────
[L] other_human
    Edit is human-centric but does not fit any of the above.
    Use SPARINGLY — try to fit one of A–K first. If you do use it,
    explain in `edit_target_in_text` what the edit is.
──────────────────────────────────────────────────

═════════════════════════════════════════════════════════════════════
RULE 3 — CATEGORY  (14 classes, the WHAT/SUBJECT axis)
═════════════════════════════════════════════════════════════════════

`category` is orthogonal to `operation_type`. operation_type asks
"what does the edit DO"; category asks "what subject/topic does it
target". Examples:
  • "Add red lipstick"  → operation=face_edit,  category=makeup
  • "Change to a bob"   → operation=hair_edit,  category=hair
  • "LEGO minifigure"   → operation=stylize_symbolic, category=identity_persona
  • "Add glasses"       → operation=accessory_edit, category=accessories

Pick the most specific `category`:
  makeup            妆容 (lipstick, eyeshadow, blush, full styles)
  hair              发型/发色 (cut, color, perm, braids)
  facial_feature    五官调整 (eye/nose/lip/jaw shape)
  skin_beauty       美颜/肤质 (smoothing, whitening, wrinkle, freckle, tan)
  expression        表情 (smile, frown, surprise, wink)
  facial_hair       胡须 (beard, mustache, sideburns, stubble)
  age_change        年龄 (younger/older, child/elderly)
  accessories       配饰 (glasses, hat, earring, necklace, ring, mask)
  clothing          服装 (shirts, dresses, traditional wear, footwear)
  body_shape        身材 (slim, muscular, weight)
  pose_gesture      姿态 (sit, stand, wave, point, chase)
  identity_persona  身份 (occupation, historical, fictional, cultural)
  multi_person      多人 (add/remove/swap a person, group)
  other_human       兜底

═════════════════════════════════════════════════════════════════════
RULE 4 — PERSON_SCOPE
═════════════════════════════════════════════════════════════════════

  face          仅面部 (close-up, headshot)
  half_body     半身 (上半身可见)
  full_body     全身 (全身或腿/脚可见)
  multi_person  多人场景

If unclear, infer from context:
  • makeup/facial_feature/expression/facial_hair → face
  • clothing/body_edit/pose_action → full_body
  • accessory/hair → half_body
  • multi_person_edit → multi_person

═════════════════════════════════════════════════════════════════════
RULE 5 — DEMOGRAPHIC_HINTS
═════════════════════════════════════════════════════════════════════

Extract ONLY from explicit cues in the instruction text. Do NOT
infer from any imagined source image. Use "unknown" / null if not
stated.
  gender:    "m" | "f" | "unknown"
  age_band:  "child" | "young" | "middle" | "old" | "unknown"
  ethnicity_hint: "asian" | "african" | "caucasian" | "south_asian" | null

═════════════════════════════════════════════════════════════════════
EDGE-CASE TABLE — IMPORTANT
═════════════════════════════════════════════════════════════════════

| Instruction                                            | is_HC | operation_type        |
|--------------------------------------------------------|-------|-----------------------|
| Apply Van Gogh style to the entire scene               | false | null                  |
| Apply Van Gogh style specifically to the woman         | true  | stylize_preserve_id   |
| Convert him to anime style                             | true  | stylize_preserve_id   |
| Sticker-ify the woman with white border                | true  | stylize_symbolic      |
| Funko-Pop figure of the man                            | true  | stylize_symbolic      |
| LEGO minifigure of the boy                             | true  | stylize_symbolic      |
| Line-art ink sketch of him                             | true  | stylize_symbolic      |
| Caricature of her, keep identity                       | true  | stylize_preserve_id   |
| Simpsonize the woman                                   | true  | stylize_symbolic      |
| Add a tattoo on his arm                                | true  | body_edit             |
| Add red lipstick                                       | true  | face_edit             |
| Change her dress color to red                          | true  | clothing_edit         |
| Add round glasses to him                               | true  | accessory_edit        |
| Make her sit down on the chair                         | true  | pose_action           |
| Have them face each other                              | true  | pose_action           |
| Add another woman next to her                          | true  | multi_person_edit     |
| Make him 30 years older                                | true  | age_gender            |
| Turn him into a samurai                                | true  | identity_swap         |
| Remove the laptop from the desk                        | false | null                  |
| Change the season to winter, add snow                  | false | null                  |
| Transform the drone into a vintage one                 | false | null                  |
| Outpaint the canvas to show more sky                   | false | null                  |
| Make her hold a bouquet of marigolds                   | true  | other_human           |

═════════════════════════════════════════════════════════════════════
PRIORITY WHEN MULTIPLE LABELS APPLY
═════════════════════════════════════════════════════════════════════

If the edit spans multiple operations, pick the MOST SPECIFIC one:
  symbolic > stylize_preserve_id > identity_swap > face_edit > hair_edit
  > accessory_edit > clothing_edit > body_edit > pose_action > age_gender

Examples:
  "Turn her into a LEGO minifigure with red hair"
    → stylize_symbolic   (the LEGO product erases the red-hair detail)

  "Convert him to anime and add round glasses"
    → stylize_preserve_id   (the style change dominates)

  "Add red lipstick AND change her hairstyle to a bob"
    → face_edit   (more specific edit; hair is a side effect)

═════════════════════════════════════════════════════════════════════
OUTPUT
═════════════════════════════════════════════════════════════════════

Output ONLY the JSON object — no markdown fences, no commentary.
"""

