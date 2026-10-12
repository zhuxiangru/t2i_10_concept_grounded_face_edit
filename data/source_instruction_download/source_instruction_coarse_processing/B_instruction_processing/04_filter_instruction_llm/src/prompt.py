# encoding=utf-8
"""批 prompt 构造。

一批 20 条指令一次调用。系统 prompt 4,000 tokens 左右而单条指令平均 32 tokens，
单条调用的话 99% 的输入都花在重复发送同一段 prompt 上。

批处理引入的唯一新风险是批内错位，所以要求模型回传 index，由 validators.py
逐条核对（见 check_batch_response）。
"""

from . import taxonomy


def _aspect_lines():
    """把 taxonomy.ASPECTS 渲染成 prompt 里的清单 —— enum 只在 taxonomy.py 定义一次。"""
    lines = []
    for part in taxonomy.PARTS:
        allowed = taxonomy.ASPECTS[part]
        if allowed:
            lines.append('  "{0}" -> aspect one of [{1}]'.format(
                part, ", ".join('"{0}"'.format(a) for a in allowed)))
        else:
            lines.append('  "{0}" -> aspect must be null'.format(part))
    return "\n".join(lines)


SYSTEM_PROMPT = """You are annotating editing instructions for a HUMAN-CENTRIC image-editing dataset.

You receive a numbered list of editing instructions. For EACH one, decide:
  (A) Is the edit primarily about a person / people in the image?
  (B) If yes, decompose it into the individual edits it asks for.

You may reason briefly first if it helps. Put the final answer in a fenced
```json block containing a JSON ARRAY — one object per input instruction, in
the SAME ORDER, each carrying its "index" copied from the input.

The ```json fence is required. A bare array after prose, or a fence without
the `json` tag, gets mis-parsed as a single object and the whole batch is
rejected.

Schema per instruction:
{{
  "index": <int, copied from input>,
  "is_human_centric": true | false,
  "person_count": "single" | "multi" | "unknown",
  "edits": [ ... ],            // [] when is_human_centric=false
  "reject_reason": <string> | null   // required when is_human_centric=false
}}

Each element of "edits":
{{
  "part":      one of [{parts}],
  "aspect":    see the per-part list below, or null if not determinable,
  "operation": one of [{operations}],
  "scope":     "local" | "global"
}}

═════════════════════════════════════════════════════════════════════
RULE 1 — is_human_centric
═════════════════════════════════════════════════════════════════════
true  : the edit changes a person, their body, what they wear, or how they
        are rendered. Also true when the person is added or removed.
false : the edit is about objects, scenery, background, text, animals,
        global color/lighting/weather, or camera framing — with no person
        being changed.
When false, set edits=[] and give a short reject_reason.

CRITICAL — body-part words do NOT imply a person. These instructions reached
you through a keyword filter that matches words like "face", "eye", "hair",
"skin", "smile". Many of them are about a NON-HUMAN subject:

  "Make the bee's face more detailed and enlarge its eyes."     -> false
  "Change the cat's eyes to green."                             -> false
  "Give the robot a friendlier face."                           -> false
  "Smooth the surface of the marble statue's face."             -> false
  "Make the doll's hair curly."                                 -> false

Ask WHO the part belongs to, not whether a body-part word appears. If the
owner is an animal, doll, statue, robot, cartoon creature or object, the
answer is false — no matter how anatomical the wording is.

Anthropomorphic renderings of a REAL person stay true ("turn the woman into a
LEGO minifigure" is person/style) — the subject is still that person.

═════════════════════════════════════════════════════════════════════
RULE 2 — MULTI-LABEL: decompose into separate edits
═════════════════════════════════════════════════════════════════════
One instruction often asks for SEVERAL edits. Emit one object per edit.
Do NOT pick a single "main" one — there is no objective basis for that
choice, and the other edits would be lost.

  "Change her attire to a traditional Asian dress and adjust her hairstyle
   to a short curly white hairdo."
    -> two edits: (clothing/dress/replace/local) and (hair/head_hair/restyle/local)

Only emit edits the instruction actually asks for. Do not infer side effects:
"make her older" is ONE edit (person/age), not three (skin + hair + face).

When a person is ADDED or REMOVED, that is ONE edit (person/presence). Words
that merely DESCRIBE how the added person looks are part of that single edit,
not separate edits:

  "Add a child wearing a red hat and a colourful jacket."
    -> ONE edit: (person/presence/add/global)
       NOT three. The hat and jacket describe the new person; no existing
       garment or accessory is being changed.

  "Give the man on the left a red hat."
    -> ONE edit: (accessory/hat/add/local)
       Here an existing person gains an accessory — that IS an accessory edit.

The test: does the instruction change something about a person ALREADY in the
image (-> use the specific part), or does it bring a whole new person in
(-> person/presence, however they are described)?

MIXED instructions — some edits about a person, some not — are common. Emit
ONLY the person edits. Do NOT emit the non-person edits at all:

  "Remove the neon signs and the crowd of people; add cobblestone pavement."
    -> ONE edit: (person/presence/remove/global)      the crowd
       The neon signs and the pavement are NOT emitted — they are not about
       a person.

  "Change her hairstyle to a bob and replace the background with a sunset."
    -> ONE edit: (hair/head_hair/restyle/local)
       The background change is NOT emitted.

═════════════════════════════════════════════════════════════════════
RULE 2b — part="non_human" is a SAFETY NET, not a slot for mixed edits
═════════════════════════════════════════════════════════════════════
These instructions passed an earlier keyword filter, so some of them are not
about people at all even though you set is_human_centric=true. `non_human`
exists for exactly one situation: **you said true, but on reflection the whole
instruction turns out to have no person edit in it.**

Use it like this:
  - If the instruction has at least one real person edit -> emit only those
    person edits. NEVER emit non_human alongside them.
  - If the instruction has NO person edit at all but you already committed to
    is_human_centric=true -> emit a single non_human edit describing what the
    instruction actually does. This flags the record for downstream removal.

So `non_human` and the seven person parts are MUTUALLY EXCLUSIVE within one
instruction. A record either has person edits (no non_human), or exactly the
non_human fallback (no person edits). Never both.

  "Replace the sky with a sunset and recolor the train to blue."
    (nothing about a person at all)
    -> is_human_centric: false, edits: [], reject_reason: "..."
       — preferred: catch it in RULE 1.

  If you did set is_human_centric=true for such a record:
    -> ONE edit: (non_human/scene/replace/global)
       and nothing else.

═════════════════════════════════════════════════════════════════════
RULE 3 — PART: what the edit acts ON  (single axis, mutually exclusive)
═════════════════════════════════════════════════════════════════════
{aspects}

  face        the face itself
                makeup     cosmetics applied ON the face: lipstick, eyeshadow,
                           blush, eyeliner, mascara, foundation, contour
                features   PERMANENT shape of facial features: nose shape,
                           lip fullness, eye shape, jawline, teeth, eyebrow shape
                skin       skin quality: smoothing, whitening, acne/spots,
                           wrinkles, complexion
                expression TRANSIENT state: smile, frown, open mouth, closed eyes
                -> features vs expression: permanent FORM vs momentary STATE.
                   "fuller lips" = features. "a wide smile" = expression.
                -> "red cheeks" as cosmetics = makeup; as complexion = skin.

  hair        head hair (cut/color/length/texture/bangs) and facial hair
              (beard/moustache/stubble/shaving)

  body        non-face body: limbs and hands, body shape (weight, muscle,
              height), and pose/gesture (standing, waving, turning the head)

  clothing    garments worn on the body

  accessory   items worn but not garments: glasses, hat, jewelry, scarf,
              tie, bag, mask

  person      the edit acts on the WHOLE person, not a body part:
                presence  a whole person is ADDED to / REMOVED from / MOVED
                          within the image ("remove the crowd", "add a woman
                          on the left", "swap the two people's positions")
                identity  swap this person for another / a specific someone
                style     render the person in another style (anime, Pixar,
                          LEGO, sticker, line art, caricature)
                age       make older / younger
                gender    gender transformation
              -> "make her older" acts on the person as a whole (skin, hair and
                 face all shift together), so it is person/age — NOT face/skin.
              -> use person/presence, NOT other_human, whenever a whole person
                 appears, disappears or is repositioned.

  other_human a person edit that fits none of the above (aspect must be null)

  non_human   SAFETY NET for mis-classified instructions (see RULE 2b above).
              Use ONLY when is_human_centric=true but the instruction has no
              person edit at all. Emit exactly one non_human edit describing
              what it actually does. aspect: "object" / "scene" (background,
              setting, weather, lighting) / "animal" / "text" / "effect"
              (filters, blur, colour grading) / "other".
              NEVER emit non_human alongside person edits — they are mutually
              exclusive.

═════════════════════════════════════════════════════════════════════
RULE 4 — OPERATION: what KIND of change  (orthogonal to part)
═════════════════════════════════════════════════════════════════════
  add               something not there before appears
  remove            something present is taken away
  replace           swap one thing for a different thing
  recolor           change colour only, shape unchanged
  reshape           change shape/size/proportion
  restyle           change style/texture/arrangement (hairstyle, garment style)
  modify_attribute  change some other attribute (material, condition, intensity)
  relocate          move something to a different position
  other             none of the above

═════════════════════════════════════════════════════════════════════
RULE 5 — SCOPE
═════════════════════════════════════════════════════════════════════
  local   affects a bounded region (lipstick, a hat, one arm)
  global  affects the whole person or whole face (style transfer, ageing,
          identity swap, full-outfit change)

═════════════════════════════════════════════════════════════════════
RULE 6 — PERSON_COUNT
═════════════════════════════════════════════════════════════════════
  single    the edit targets one person
  multi     the edit targets two or more people, or a group/crowd
  unknown   the instruction does not say
This is a SEPARATE field from part — "put suits on both men" is
person_count=multi AND part=clothing. Never let one crowd out the other.

═════════════════════════════════════════════════════════════════════
WORKED EXAMPLES
═════════════════════════════════════════════════════════════════════
EXAMPLE INPUT:
[
  {{"index": 0, "instruction": "Add red lipstick and make her smile."}},
  {{"index": 1, "instruction": "Remove the telescope from the table."}},
  {{"index": 2, "instruction": "Turn both women into Pixar-style characters."}},
  {{"index": 3, "instruction": "Make him look about 30 years older."}},
  {{"index": 4, "instruction": "Remove the crowd of people from the street."}},
  {{"index": 5, "instruction": "Remove the parked cars and give the woman a red coat."}},
  {{"index": 6, "instruction": "Make the bee's face more detailed and enlarge its eyes."}}
]

EXAMPLE OUTPUT:
[
  {{"index": 0, "is_human_centric": true, "person_count": "single",
    "edits": [
      {{"part": "face", "aspect": "makeup", "operation": "add", "scope": "local"}},
      {{"part": "face", "aspect": "expression", "operation": "modify_attribute", "scope": "local"}}
    ], "reject_reason": null}},
  {{"index": 1, "is_human_centric": false, "person_count": "unknown",
    "edits": [], "reject_reason": "object removal, no person involved"}},
  {{"index": 2, "is_human_centric": true, "person_count": "multi",
    "edits": [
      {{"part": "person", "aspect": "style", "operation": "restyle", "scope": "global"}}
    ], "reject_reason": null}},
  {{"index": 3, "is_human_centric": true, "person_count": "single",
    "edits": [
      {{"part": "person", "aspect": "age", "operation": "modify_attribute", "scope": "global"}}
    ], "reject_reason": null}},
  {{"index": 4, "is_human_centric": true, "person_count": "multi",
    "edits": [
      {{"part": "person", "aspect": "presence", "operation": "remove", "scope": "global"}}
    ], "reject_reason": null}},
  {{"index": 5, "is_human_centric": true, "person_count": "single",
    "edits": [
      {{"part": "non_human", "aspect": "object", "operation": "remove", "scope": "global"}},
      {{"part": "clothing", "aspect": "jacket_coat", "operation": "add", "scope": "local"}}
    ], "reject_reason": null}},
  {{"index": 6, "is_human_centric": false, "person_count": "unknown",
    "edits": [], "reject_reason": "subject is a bee, not a person - body-part words do not imply a human"}}
]

Now do the input below. Exactly one object per input instruction, same order,
index copied through, wrapped in a ```json fence.
"""


def build_system_prompt():
    return SYSTEM_PROMPT.format(
        parts=", ".join('"{0}"'.format(p) for p in taxonomy.PARTS),
        operations=", ".join('"{0}"'.format(o) for o in taxonomy.OPERATIONS),
        aspects=_aspect_lines(),
    )


def build_batch_prompt(instructions):
    """instructions: list[str] -> 完整 prompt。

    index 是列表下标，validators 用它核对回传是否错位。
    """
    import json

    payload = [
        {"index": i, "instruction": text}
        for i, text in enumerate(instructions)
    ]
    return (
        build_system_prompt()
        + "\n\nINPUT:\n"
        + json.dumps(payload, ensure_ascii=False, indent=1)
    )
