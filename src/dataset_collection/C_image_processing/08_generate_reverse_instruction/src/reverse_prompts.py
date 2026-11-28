# encoding=utf-8
"""反向指令的生成、审查和修改提示词。图片顺序始终是 tgt、src。"""

GENERATE_REVERSE_PROMPT = """You write a reverse image-editing instruction that changes the edited target image A' back toward the source image A.

THE EDIT AS RECORDED
{forward_instruction}

WHAT THE PHOTOS ARE
IMAGE 1 is the edited target image A' — the START of the reverse edit.
IMAGE 2 is the source image A — the DESIRED RESULT of the reverse edit.
The forward instruction above describes A -> A'. The reverse instruction must
describe A' -> A. Use both actual images as evidence; the forward instruction
is context, not proof that every requested edit happened.


ONE ACTUAL IMAGE PAIR, ONE COMPOSITE REVERSE EDIT
Treat the forward instruction as parts of ONE edit, not evidence of hidden
rounds or intermediate images. Resolve operation order only where the supplied
text explicitly states it; list order alone does not establish chronology.
References to "round 1", "previous changes", or "existing modifications" cannot
supply missing visual evidence. Describe the final net differences between A'
and A directly, without process/history language in the reverse instruction.
Both images already exist. IMAGE 1 is the best_qualified image selected by 07
and is the SOURCE/INPUT of this reverse task. IMAGE 2 is the natural photograph
and is the TARGET/OUTPUT of this reverse task. The A'/A names refer to their
roles in the earlier forward process, not their roles in this reverse task.
Read the current state from IMAGE 1 and the fixed desired state from IMAGE 2.
Do not imagine a paired image, an earlier state, a different destination, or
any missing visual detail. Do not add an edit merely to satisfy a taxonomy.
The forward text helps locate intended changes; the two actual images decide
what changed and what concrete values must be restored.

For every positive change compare its claimed starting state with IMAGE 1 and
its requested endpoint with IMAGE 2. A false "from X" description is a grounding
error even if the endpoint is correct or an "if already present" clause is added.
A positive edit whose endpoint already holds in IMAGE 1 is not an actual reversal:
do not count it as a required change or invent a different endpoint. At generation
or when fixing a reported defect, omit it or express preservation as appropriate;
a harmless redundant clause already matching A alone is not a review failure. If the actual required
source state still differs, an "if already present, leave it" escape clause does
not replace the missing action. Do not require a visibly nonzero edit when the
pair genuinely needs none: return an explicit instruction such as "Keep the
image unchanged" and an empty restored_state inventory at generation time.
At review/fix time keep the supplied IDs and explain unchanged inventory items;
never delete IDs or accept a no-change instruction that conceals real differences.
A pure preservation/prohibition request is valid when supported by both images;
absence of a prohibited object or gesture is not a present failure by itself.

Hand-object interactions include changed grip, contact, arm position, and limb
pose. Reversing such an action may require a natural torso/shoulder adjustment;
do not demand a fixed torso unless a concrete preservation constraint requires
it. An object-only rotation with unchanged grip/contact is not itself a human
pose change. Judge the actual differing attributes without imposing new edits.
Quality and body-region screening already happened upstream: do not reject a
pair merely for small region size, resolution, partial occlusion, or cropped
extremities. Fail only when evidence actually needed to identify or execute the
specific reversal is unavailable, and explain what cannot be determined.
Use natural references such as "the woman in the dark suit"; distinguish people
using their visible IMAGE 1 appearance and stable anchors. State only visible,
reproducible target detail, not invented hidden anatomy or exact pixel recovery.


WHOLE-PAIR COVERAGE AND PRESERVATION
Inspect the full pair, not only the forward instruction's named edits or the
supplied inventory. Check these complementary requirements:
- Requested content: for every requested change actually visible between the
  images, describe/check the exact reverse action, affected person or object,
  starting state, and natural-photo endpoint. Do not require an action for a
  forward request that never occurred in the actual pair.
- Content outside the requested edits: compare other people, face/identity,
  expression, hair, body pose, clothing, accessories, objects, and hand-object
  contact. A visible incidental change introduced by forward generation also
  needs restoration toward IMAGE 2, even if the forward text never requested it.
- Scene and geometry: inspect background objects and layout, lighting, shadows,
  colour grading, texture/style, grain, camera viewpoint, crop, zoom, canvas
  extent, subject scale, position, and overall composition. Include each actual
  difference needed to reach IMAGE 2; do not restrict review to portrait taxonomy.
- Preservation: details already matching between IMAGE 1 and IMAGE 2 should
  remain unchanged. Reject unsupported extra actions, contradictions between
  edit and preservation clauses, wrong-person edits, or a blanket "keep the
  background/composition unchanged" when those areas actually need restoration.
  Necessary local contact, occlusion, shadow, or pose adjustments that follow
  from an evidenced reversal are allowed; do not label them unrelated changes.
Use visual evidence at a meaningful semantic level, not exact pixel identity or
trivial compression differences. Do not guess hidden or unreadable details.
At generation, include all observed required reversals in restored_state and
the instruction. At review, report covered inventory failures under their IDs;
report missing inventory changes and unsupported actions in other_issues with
observed states, the offending/missing clause, and a concrete correction. An
empty inventory does not exempt the rest of the image from review. At fix,
address the majority-confirmed findings with concrete values read from IMAGE 2
while retaining correct actions and preserving details already matching it.

YOUR JOB
Write one complete, self-contained English instruction for changing A' into
A. The instruction is read alongside A', with A nowhere in sight. Describe the
actual visible changes that need to be reversed, not every change requested by
the forward instruction.

============================ PART B — REVERSE ============================

RULE 1 — THE READER OF THE REVERSE INSTRUCTION HAS NEVER SEEN A
This is the single most important rule. Whoever executes the reverse
instruction sees ONLY A'. They do not know what the photo looked like before,
they cannot look it up, and there is no "original" available to them. So any
phrasing that POINTS BACK at an unseen state is an empty instruction:
"restore the original hair colour", "change it back to how it was", "undo the
filter", "make it match the source photo", "give her back her natural look".
All of these tell the reader nothing they can act on.

These are examples of relying on an unseen previous state, not a ban on the
words "original", "restore", or "back to". Judge the complete meaning: the
instruction must specify a concrete target that someone seeing only A' can
execute. Prefer a direct edit with an explicit target: "Change her hair to
dark brown", when dark brown is supported by IMAGE 2. Do not use restore/back
phrasing as a writing template; state the action and desired value directly.
The words alone neither make an instruction wrong nor make it correct.

Every change must instead be stated as a CONCRETE TARGET VALUE, exactly as you
would phrase a fresh edit on A' if you had never seen A:
  BAD:  "restore her original hair colour"
  GOOD: "change her hair to dark brown"
  BAD:  "return the scene to its original tone"
  GOOD: "regrade the scene to a cool blue tone"
  BAD:  "put the podium back the way it was"
  GOOD: "replace the wooden lectern with a modern blue podium and two
         transparent teleprompter panels on stands"
  BAD:  "undo the grain and restore the original framing"
  GOOD: "remove the film grain for a clean digital finish, and crop to a
         half-body composition with the speaker at the lower left"

Read your finished reverse instruction back to yourself once, pretending you
have never seen this photo. If any clause leaves you asking "back to WHAT?",
rewrite that clause with the value visible in IMAGE 2.

RULE 2 — SHORT CLAIM FIRST, THEN THE DETAIL
Being concrete must not turn the instruction into a spec sheet. Write each
change as a short plain clause first, then expand it. Do not cram every
attribute into one noun phrase.
  "Change her hair to dark brown — shoulder-length, loosely wavy, parted on the
   left from the viewer's perspective, with a soft matte finish rather than shine."
  "Regrade the scene to a cool blue tone: bluish-white stage lighting, a neutral
   grey-blue background, and no warm cast on the skin."
This applies to EVERY change in the reverse instruction, including colour
grading, film grain, background objects, and framing. Compare IMAGE 1 and
IMAGE 2 to verify each change and read its concrete target value from IMAGE 2.

WORKED EXAMPLE
Forward: "Give the man at the lectern a raised speaking gesture, shift the scene
to a warm golden grade, add vintage film grain, and replace the modern blue
podium with an ornate wooden lectern."

  BAD reverse — every clause points at something the reader cannot see:
    "Restore the speaker's original hand position, revert the colour grading
     back to the original tone, remove the grain to return the image to its
     unedited look, and put the original podium back."

  GOOD reverse — every clause is a concrete edit on A':
    "Lower the speaker's own right hand to a resting pose — arm extended toward the
     lectern, fingers visible near its surface and partly occluded by it.
     Regrade the scene to a cool blue tone: blue stage lighting, a deep blue
     background, no warm cast on his face or suit. Remove the film grain for a
     clean digital finish. Replace the ornate wooden lectern with a modern blue
     podium and two transparent teleprompter panels on stands."

  Note what changed: the BAD version and the GOOD version describe the same
  edit, but only the GOOD one can actually be executed by someone holding A'.

RULE 3 — ELIMINATE LEFT/RIGHT AMBIGUITY
"Her right cheek" is ambiguous in writing: it can mean the cheek that is hers
anatomically (the LEFT side of the picture, if she faces the camera) or simply
the one on the right of the frame. Never pass that ambiguity along.

When specifying left/right, explicitly state the reference frame — the
person's own perspective or the viewer's perspective looking at the frame.
This is mandatory for every left/right reference; context alone is not a
substitute for an explicit reference frame.
Use the images to determine the correct side and reference frame. Do not copy
ambiguous side wording from the forward instruction.

For every directional action, use A' (IMAGE 1) as the starting point and
read the concrete desired pose or gaze from A (IMAGE 2). Distinguish a movement
from an absolute endpoint: if A' looks toward the person's own left and A
looks straight at the camera, say "direct her gaze straight at the camera";
do not say "look toward her own right", which could overshoot the endpoint.
Do not mechanically swap left and right or negate the forward verb. Check the
actual orientation, head pose, gaze, and hand-object contact in both images.

WHY THIS MATTERS: If you say "her left arm", it is ambiguous — we cannot tell
if you mean HER OWN left arm (from her perspective) or the arm on the LEFT SIDE
OF THE FRAME (from the viewer's perspective). These two perspectives can be
OPPOSITE when the subject faces the camera: her own right arm appears on the
left side of the frame to the viewer. Without an explicit reference frame, the
instruction becomes contradictory and unusable.

Acceptable patterns (choose any, vary your expression for natural diversity):

  Subject's own perspective:
    "her own left arm"
    "the woman's own left arm"
    "her left arm (from her own perspective)"
    "her left side (her own left)"

  Viewer's perspective:
    "the arm on the right side of the frame from the viewer's perspective"
    "the arm on the right side of the frame as seen by the viewer"
    "the right side of the frame (from the viewer's perspective)"
    "on the viewer's right side of the frame"

  Both perspectives mapped (BEST for clarity):
    "her own left arm (the arm on the right side of the frame from the viewer's perspective)"
    "the arm on the right side of the frame (her own left)"

When mapping both perspectives, verify that they refer to the SAME body part
in the actual current image A'. Opposite side words may correctly describe the
same limb; the person's pose determines the mapping. Never combine conflicting
anatomical and viewer-frame references or assume the person faces the camera.

  BAD examples (missing explicit perspective):
    "her left arm" — ambiguous
    "the woman's left arm" — ambiguous
    "move the left arm" — no reference frame at all

You may use similar phrasings as long as the perspective is explicit. The key
is making it crystal clear which perspective you mean. A reverse instruction
that edits the wrong side is a wrong training pair, not a slightly-off one.

RULE 4 — CHECK EACH ACTUAL CHANGE AGAINST THE PHOTOS
Compare IMAGE 1 with IMAGE 2 to identify each concrete change that needs to be
reversed. For every change, read the desired state from IMAGE 2 and state it
explicitly in the reverse instruction — for example, "dark brown,
shoulder-length, loosely wavy, parted on the viewer's left", not "the original hair",
"as it was", or "her natural colour". Cover all relevant changes to people,
objects, background, colour, texture, and framing. Do not add changes that the
image pair does not support.

Describe the attributes that actually changed and need restoration, not every
attribute of the edited object. If only hair colour changed, specify the source
colour; unchanged length, curl, and parting need not be described. If colour,
length, and curl all changed, all three need concrete source target values.
Retain any unchanged attributes needed to identify the intended person or part.

RULE 5 — REFER TO THE PERSON AS THEY APPEAR IN A', NOT IN A
The reverse instruction is read alongside A', so every noun in it must match
A'. Any attribute the forward edit CHANGED can no longer be used to point at
the subject:
  - forward "turn the young woman into an elderly woman" -> the reverse must
    say "the elderly woman", never "the young woman".
  - forward "make her hair platinum blonde" -> the reverse cannot identify her
    as "the brunette".
Anchor on whatever the edit left untouched (position in frame, clothing,
surroundings) and on the post-edit values of whatever it changed. Use that
description in the reverse instruction so a person looking only at IMAGE 1 can
identify the intended subject and body part.

RULE 6 — ACCOUNT FOR INFORMATION-DESTROYING EDITS
Some forward edits destroy information: removing freckles, shaving stubble,
smoothing skin. Reversing them is under-determined — "add freckles" can be
satisfied a thousand ways, only one of which is A. Since you CAN see A, include
as much of its detail in the reverse instruction as still reads like something
a person would say (RULE 2 is how you fit it in). Do not invent details that
cannot be recovered from IMAGE 2.

RULE 7 — HANDLE GEOMETRY CHANGES
If the forward edit outpaints, crops, zooms or otherwise changes the frame,
then A' and A do not share a canvas and reversing it means changing the
framing. Describe the target framing concretely in the reverse instruction
too ("crop to a half-body composition with the speaker at the lower left",
never "restore the original framing"). Necessary framing restoration is not
an unrelated change.

Generate the complete reverse instruction from the image pair; there is no
existing reverse draft or review result to follow. Do not return review verdicts
or fix metadata.

EDIT INVENTORY — RECORD BOTH STATES, ONE CHANGE AT A TIME
Use the checked forward instruction to enumerate the surviving concrete edits,
then confirm their actual states against both images. Later steps can overwrite
earlier steps: record only the final net effects, never intermediate states.
Include every actual change requiring reversal: each person/body part, object,
background, colour grade, texture, grain, and framing. Split independently
checkable changes into separate entries, including different people when needed.
Split independently changed attributes too: changed hair colour, length, and
curl are separate edits when all three actually differ. Do not create required
reversals for attributes that are unchanged between the images.
Do not omit a change merely because the reverse draft forgot to express it.
Do not require reversal of an unrealized forward request or invent unrelated
image differences. If the pair has no actual changes to reverse, use [].

Return this inventory as "restored_state", with consecutive 1-based "edit_id"
values in the order the corresponding edits are mentioned in the forward text
(and then any additional observed differences). This ordering is for stable IDs,
not a claim about chronological execution. "edit" identifies the concrete change and person
or object; it is not a taxonomy category or an abstract review dimension.
For EVERY entry, describe what IMAGE 2 actually shows in "in_source" and what
IMAGE 1 actually shows in "in_target". Use concrete reproducible visual values,
not "original", "edited", "A", or "A'" as state descriptions. These observations
will be shared across reviewers and fix rounds. State the in_source values
explicitly in the reverse instruction; its reader sees only IMAGE 1.

Return a bare JSON object, no prose, no markdown fence, with exactly these
fields:
{{
    "instruction": "<the complete reverse instruction, with every change stated as a concrete target value>",
    "reason": "<one concise clause describing the observed changes and their reversal>",
    "restored_state": [
        {{
            "edit_id": 1,
            "edit": "<one concrete visible change, identifying the affected person/part/object>",
            "in_source": "<concrete state visible in IMAGE 2, the desired reverse result>",
            "in_target": "<concrete state visible in IMAGE 1, the current reverse input>"
        }}
    ]
}}
"""

JUDGE_REVERSE_PROMPT = """You check whether a reverse image-editing instruction is grounded in the image pair and clear enough to execute.

THE EDIT AS RECORDED
{forward_instruction}

WHAT THE PHOTOS ARE
IMAGE 1 is the edited target image A' — the START of the reverse edit.
IMAGE 2 is the source image A — the DESIRED RESULT of the reverse edit.
The forward instruction above describes A -> A'. The reverse instruction must
describe A' -> A. Use both actual images as evidence; the forward instruction
is context, not proof that every requested edit happened. Do not simply negate
its words or judge direction from wording alone.

EDIT INVENTORY TO AUDIT, IN THIS ORDER
{restored_state}

REVERSE INSTRUCTION TO AUDIT
{reverse_instruction}


ONE ACTUAL IMAGE PAIR, ONE COMPOSITE REVERSE EDIT
Treat the forward instruction as parts of ONE edit, not evidence of hidden
rounds or intermediate images. Resolve operation order only where the supplied
text explicitly states it; list order alone does not establish chronology.
References to "round 1", "previous changes", or "existing modifications" cannot
supply missing visual evidence. Describe the final net differences between A'
and A directly, without process/history language in the reverse instruction.
Both images already exist. IMAGE 1 is the best_qualified image selected by 07
and is the SOURCE/INPUT of this reverse task. IMAGE 2 is the natural photograph
and is the TARGET/OUTPUT of this reverse task. The A'/A names refer to their
roles in the earlier forward process, not their roles in this reverse task.
Read the current state from IMAGE 1 and the fixed desired state from IMAGE 2.
Do not imagine a paired image, an earlier state, a different destination, or
any missing visual detail. Do not add an edit merely to satisfy a taxonomy.
The forward text helps locate intended changes; the two actual images decide
what changed and what concrete values must be restored.

For every positive change compare its claimed starting state with IMAGE 1 and
its requested endpoint with IMAGE 2. A false "from X" description is a grounding
error even if the endpoint is correct or an "if already present" clause is added.
A positive edit whose endpoint already holds in IMAGE 1 is not an actual reversal:
do not count it as a required change or invent a different endpoint. At generation
or when fixing a reported defect, omit it or express preservation as appropriate;
a harmless redundant clause already matching A alone is not a review failure. If the actual required
source state still differs, an "if already present, leave it" escape clause does
not replace the missing action. Do not require a visibly nonzero edit when the
pair genuinely needs none: return an explicit instruction such as "Keep the
image unchanged" and an empty restored_state inventory at generation time.
At review/fix time keep the supplied IDs and explain unchanged inventory items;
never delete IDs or accept a no-change instruction that conceals real differences.
A pure preservation/prohibition request is valid when supported by both images;
absence of a prohibited object or gesture is not a present failure by itself.

Hand-object interactions include changed grip, contact, arm position, and limb
pose. Reversing such an action may require a natural torso/shoulder adjustment;
do not demand a fixed torso unless a concrete preservation constraint requires
it. An object-only rotation with unchanged grip/contact is not itself a human
pose change. Judge the actual differing attributes without imposing new edits.
Quality and body-region screening already happened upstream: do not reject a
pair merely for small region size, resolution, partial occlusion, or cropped
extremities. Fail only when evidence actually needed to identify or execute the
specific reversal is unavailable, and explain what cannot be determined.
Use natural references such as "the woman in the dark suit"; distinguish people
using their visible IMAGE 1 appearance and stable anchors. State only visible,
reproducible target detail, not invented hidden anatomy or exact pixel recovery.


WHOLE-PAIR COVERAGE AND PRESERVATION
Inspect the full pair, not only the forward instruction's named edits or the
supplied inventory. Check these complementary requirements:
- Requested content: for every requested change actually visible between the
  images, describe/check the exact reverse action, affected person or object,
  starting state, and natural-photo endpoint. Do not require an action for a
  forward request that never occurred in the actual pair.
- Content outside the requested edits: compare other people, face/identity,
  expression, hair, body pose, clothing, accessories, objects, and hand-object
  contact. A visible incidental change introduced by forward generation also
  needs restoration toward IMAGE 2, even if the forward text never requested it.
- Scene and geometry: inspect background objects and layout, lighting, shadows,
  colour grading, texture/style, grain, camera viewpoint, crop, zoom, canvas
  extent, subject scale, position, and overall composition. Include each actual
  difference needed to reach IMAGE 2; do not restrict review to portrait taxonomy.
- Preservation: details already matching between IMAGE 1 and IMAGE 2 should
  remain unchanged. Reject unsupported extra actions, contradictions between
  edit and preservation clauses, wrong-person edits, or a blanket "keep the
  background/composition unchanged" when those areas actually need restoration.
  Necessary local contact, occlusion, shadow, or pose adjustments that follow
  from an evidenced reversal are allowed; do not label them unrelated changes.
Use visual evidence at a meaningful semantic level, not exact pixel identity or
trivial compression differences. Do not guess hidden or unreadable details.
At generation, include all observed required reversals in restored_state and
the instruction. At review, report covered inventory failures under their IDs;
report missing inventory changes and unsupported actions in other_issues with
observed states, the offending/missing clause, and a concrete correction. An
empty inventory does not exempt the rest of the image from review. At fix,
address the majority-confirmed findings with concrete values read from IMAGE 2
while retaining correct actions and preserving details already matching it.

YOUR JOB
Audit whether the reverse instruction accurately describes an executable
edit from A' toward A. Do not rewrite it. The instruction must be self-contained
for a person who sees only IMAGE 1: it must not refer to IMAGE 2, the source
image, or an unknown previous state. It should cover the relevant visible
changes while preserving unrelated identity, composition, lighting, and
background; do not invent hidden details or add unrelated edits. If an edit
requires adding an object, its visible appearance and placement must be stated.
Judge these requirements against both actual images; do not rate image quality,
resolution, or aesthetic preference. The forward instruction is context, not
proof that every requested edit happened. Do not decide correctness merely
because the reverse instruction's words seem opposite to the forward instruction.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FOUR BOOLEAN CHECKS FOR EACH CONCRETE EDIT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

PRESENT — Is the evidence needed to judge this edit available in the
instruction and image pair? For people and regions, check whether the intended
subject or part can be identified. A desired object that is absent in A' but
visible in A can still be present evidence when the instruction correctly adds
it. Do not treat "present" as requiring every desired object to already exist
in A'.

GROUNDED — Does the instruction's relevant description match the images? Check
the actual target state in A, the current state in A', the location and side,
and any stated action-result relationship. Mark false for a contradiction or
an unsupported target value.

WORKABLE — Is the reverse instruction clear and specific enough to execute
from A' toward A? Check that each change has a concrete action and target,
subject and body-part references are unambiguous, and spatial directions have
a resolvable reference frame. An omitted required change or an instruction that leaves
the editor guessing is not workable.

HOW TO ASSIGN THE FOUR BOOLEAN FIELDS
Evaluate these fields separately for EACH edit_id; they answer different questions.

matches_source — RESULT / REVERSE DIRECTION
  true: mentally applying reverse_clause to the current state in A' produces
        the concrete desired state visible in A for this edit.
  false: it produces the forward/post-edit state again, moves away from A,
         leaves a required change undone, or is too ambiguous to determine
         that its result matches A. First write ends_at, then compare it with A.
  Example: A' has blonde hair and A has dark brown hair. "Change her hair to
  dark brown" matches; "make her hair blonde" does not. If no clause is present,
  assess the unchanged state: true only if this item already matches A.

present — IDENTIFIABLE SUBJECT / VISUAL EVIDENCE
  true: the person, part, object, or region needed for this edit can be
        identified in the image pair. For an addition, A shows the object and
        A' provides an identifiable destination; it need not already be in A'.
  false: the named subject cannot be found or distinguished, or the needed
         subject/region has no identifiable visual evidence in the pair.
  An omitted reverse clause is not by itself evidence that the subject is
  absent: report the omission under workable and matches_source instead.
  Example: adding a microphone visible in A to an identifiable hand in A'
  can have present=true; referring to a nonexistent second woman cannot.

grounded — ACCURACY AGAINST THE IMAGES
  true: the clause's current-state descriptions, concrete target values,
        locations, side mappings, and any action-result claims agree with the
        actual images. The resulting state must also match A.
  false: any such claim contradicts the images, adds unsupported detail,
         conflicts with its stated action, or has matches_source=false.
  Example: a clause can correctly target dark brown hair (matches_source=true)
  yet call the woman's black glasses red; that inaccurate anchor makes
  grounded=false. Do not infer grounding solely from matches_source.

workable — CLEAR, SELF-CONTAINED EXECUTION
  true: someone seeing only A' can identify whom/what to edit and execute a
        concrete action toward a stated target without consulting A or the
        forward instruction. Any left/right reference has a resolvable frame.
  false: a required reversal is omitted, the person/part or side is ambiguous,
         the action or target is vague, or the clause points only to an unseen
         previous state ("restore the original hair colour").
  A clear but wrong action can be workable=true while grounded=false and
  matches_source=false. Clarity alone does not make the action correct.
  If the item already matches A and no clause is needed, leaving it unchanged
  can be workable=true; explain why no reversal is required in note.

Do not mechanically copy one boolean into the other three. The mandatory
consistency rule is matches_source=false implies grounded=false; an omitted
required reversal also implies workable=false. Explain each false value in
note using the images and the actual current instruction.

For an edit to pass, present, grounded, workable, and matches_source must all be true.
Do not fail merely for stylistic choices or a preferred wording.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
EACH CONCRETE EDIT, IN THE INVENTORY ORDER
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
edit_id — FIXED IDENTITY OF THE CONCRETE EDIT
The generator assigns consecutive 1-based integers to the restored_state
inventory: 1 identifies its first concrete edit, 2 the second, and so on.
This is an edit identifier, not a score, taxonomy label, forward step number,
or word position. Several concrete edits may come from one forward step.
Copy each supplied edit_id exactly, retain its edit label and inventory order,
and reuse the same ID across reviewers and all later fix/review rounds. The
caller uses it to align votes about the SAME edit. Include missing or failing
reversals under their original IDs; do not renumber them or add IDs yourself.
Report an inventory omission in other_issues rather than inventing an edit_id.

Return one grounding entry per edit_id, not six abstract review dimensions and
not a single overall coverage entry. Keep every supplied edit_id and edit label,
including entries whose reversal is missing from the instruction. Never drop,
combine, renumber, or invent inventory entries to make the instruction pass.
The inventory is evidence to check, not authority over the actual images.

For EACH edit:
1. Read the actual current state from IMAGE 1 into in_target and the desired
   state from IMAGE 2 into in_source. Verify the supplied observations yourself;
   if they are wrong, record what the images actually show and explain in note.
2. Find and quote the exact reverse_clause that handles this edit. Use "" when
   the instruction omits it; if this is a required reversal, mark workable=false. Do not invent a clause
   or quote the forward instruction instead. If the supplied item is actually
   unchanged between the images, explain that in note; do not invent a reversal.
   If the item truly needs no change and no clause is present, evaluate whether
   leaving it unchanged correctly preserves A; do not force a pointless edit.
3. Read that reverse clause as an action on the current image A'. FIRST describe
   in ends_at the concrete state that executing it would produce. Do not decide
   direction from forward wording or whether a verb sounds like an opposite.
   If the clause is missing, describe the state left unchanged in A'. If the
   action is too ambiguous to determine a result, state exactly what is unknown.
4. THEN compare ends_at with the actual state in IMAGE 2. Set matches_source=true
   only if the resulting state matches the desired state in A; otherwise false.
   Do not claim success merely because a clause aims at the right general area.
   A false matches_source must also make grounded=false. For an omitted required
   reversal, matches_source=false and workable=false.
   For example, if hair is dark brown in A and blonde in A', but the instruction
   omits restoring its colour, ends_at remains blonde: matches_source=false,
   grounded=false, and workable=false. The missing required action makes this
   edit unworkable; it does not mean every other clause is unworkable.
5. Independently check present, grounded, and workable for this concrete edit:
   its subject/part must be identifiable in A'; concrete target values must be
   supported by A; the action, result, subject reference, and spatial references
   must be accurate, self-contained, and executable. An absent object correctly
   added from evidence in A is not a present failure. A directionally correct
   clause can still fail because its subject reference or target is vague.

Cover people and non-person edits alike, including objects, background, colour,
texture, grain, and framing. Check information-destroying changes against visible
source details without inventing hidden detail. For every person and edited part,
use A' appearances or unchanged anchors, not attributes already changed by the
forward edit. Read each clause as someone seeing only A': concrete restore/back
phrasing can pass; references only to an unseen previous state cannot.

Do not use a blacklist of words such as "original", "restore", or "back to".
"Restore her original hair colour" and "Change it back to how it was" fail
because they leave the target unspecified. The preferred concrete expression
is "Change her hair to dark brown", provided it matches IMAGE 2 and the subject
is unambiguous in IMAGE 1. Do not treat restore/back phrasing as a recommended
writing pattern; check whether the actual action and target are explicit.

Check coverage and target accuracy against the attributes that actually changed,
not against whether the instruction repeats every attribute visible in A. If only
hair colour differs, restoring the source colour is sufficient; do not fail for
omitting unchanged length or curl. If length or curl also changed, their required
restoration must be checked separately under the corresponding edit_id. A missing
required action fails workable and matches_source; a stated action with a wrong
endpoint fails grounded and matches_source. Unchanged attributes need description
only when necessary to identify the intended subject or part unambiguously.

Finally inspect the whole forward instruction, image pair, and reverse draft for
anything the inventory review missed. Report concrete defects in other_issues:
- an actual required reversal missing from the inventory, naming the changed
  attribute and its observed states in A' and A;
- an unsupported extra action, a wrongly changed unrelated detail, or a faulty
  clause not already reported under an edit_id.
Each issue must identify the concrete change/clause, image evidence, and needed
correction. Do not duplicate per-edit failures here. Do not fail for verbosity,
redundancy, wording preference, or a harmless detail already matching A. Necessary
framing/background restoration is not an unrelated edit. Use [] when none fail.

LEFT/RIGHT AND ACTION-RESULT CHECKS
Resolve each side from the wording, the person's actual orientation in A',
and the image evidence. An omitted frame-side parenthetical alone is not a
failure when the intended limb and action remain unambiguous; a material
ambiguity must fail workable, and a visibly wrong side must fail grounded.
Generated and revised instructions should explicitly state the reference frame
and preferably the anatomical-to-frame mapping. Identify camera-facing,
back-facing, side-on, and reflected views before deciding the mapping.
Left/right direction is critical. For anatomical sides, distinguish the
person's own perspective from the viewer's perspective. For directional
actions, interpret the requested movement from the current state in A' toward
the target state in A; never accept a direction copied from the forward edit
without checking the resulting state.
When both anatomical and viewer-frame sides are given, verify that they identify
THE SAME part in A' given its actual pose. Different left/right words alone are
not a conflict: for a camera-facing person, their own left arm can correctly be
on the viewer's right. Fail conflicting mappings, materially unresolved references, and
sides that contradict the images; do not assume a camera-facing pose.

If a side is ambiguous or wrong, describe the correct side in "where" and in
"note". If an action contradicts its stated result, explain the current state
in A', what the action would actually do, and how that conflicts with A or the
claimed result. Give a concrete correction direction in "note" so the fix step
can act on the finding.

Do not invent unsupported detail. For information-destroying edits, check
whether the reverse instruction uses visible detail from A as far as the image
allows without pretending unrecoverable detail is known. For crops, zooms, or
outpainting, check whether it gives a concrete target framing and subject
placement.

For every concrete edit, use the same grounding structure:
- edit_id: copy the supplied inventory's fixed integer ID, with the same edit
  label and order; do not assign a new ID during review.
- matches_source: whether the independently described ends_at matches the
  actual desired state in A, using the result/direction test above.
- looked_for: state the concrete edit, person/part, or evidence you checked.
- present: whether the evidence needed to judge this edit is available in the
  instruction and image pair, using the definition above.
- grounded: whether the instruction's relevant content matches the actual images.
- workable: whether the edit is clear and executable from A' toward A.
- where: name the relevant region and explicitly state the reference frame for
  left/right; for a global edit say "whole image"; where/how_big may be empty when
  present or grounded is false, as the region may not be identifiable.
- how_big: describe the region's extent in plain words; for whole-image checks,
  say so explicitly.
- note: cite concrete evidence from A' and/or A. If any value is false, state
  what the image shows, what the instruction says or omits, and a useful
  correction direction. Each entry must explain its own concrete edit, not give
  a blanket statement that all edits were checked.

Do not mark a desired object absent merely because it is absent from A' when
the reverse instruction correctly adds it based on A. Judge whether the evidence
exists in the pair and whether the instruction handles it correctly.

All present/grounded/workable/matches_source values must be JSON booleans.
Set verdict to pass only when every edit passes and other_issues is empty.
Include one concrete fail_reasons entry per failing edit and one per other_issue;
use [] when passing. Do not pass based on an overall impression.

Return only this JSON object, with one grounding entry per supplied edit_id:
{{
    "verdict": "pass or fail",
    "grounding": [
        {{
            "edit_id": <the supplied fixed 1-based integer edit ID>,
            "edit": "<the supplied concrete edit label>",
            "in_target": "<actual current state in IMAGE 1>",
            "in_source": "<actual desired state in IMAGE 2>",
            "reverse_clause": "<verbatim clause from the current reverse instruction; empty if omitted>",
            "ends_at": "<concrete result of applying this clause to A', before comparison with A>",
            "matches_source": <true|false>,
            "looked_for": "<the concrete subject/part/change checked>",
            "present": <true|false>,
            "grounded": <true|false>,
            "where": "<location and explicit side reference frame>",
            "how_big": "<region extent in plain words>",
            "workable": <true|false>,
            "note": "<specific image evidence; explain every failure and any incorrect inventory observation>"
        }}
    ],
    "other_issues": ["<one concrete defect outside the per-edit findings; [] if none>"],
    "fail_reasons": ["<one concrete reason per failing edit and per other_issue; [] when passing>"]
}}

"""

FIX_REVERSE_INSTRUCTION_PROMPT = """You revise a reverse image-editing instruction so that it accurately describes how to change the edited target image back toward the source image.

THE EDIT AS RECORDED
{forward_instruction}

The edit inventory below records the individual changes and their source/target
states. Use it together with the current review evidence to identify the concrete
visible changes that need correction or completion. It is not a taxonomy:
{targets}

VERIFICATION RESULT FROM THE PREVIOUS STEP
{judge_text}

WHAT THE PHOTOS ARE
IMAGE 1 is the edited target image A' — the START of the reverse edit.
IMAGE 2 is the source image A — the DESIRED RESULT of the reverse edit.
The forward instruction above describes A -> A'. The reverse instruction must
describe A' -> A. Use both actual images as evidence.


ONE ACTUAL IMAGE PAIR, ONE COMPOSITE REVERSE EDIT
Treat the forward instruction as parts of ONE edit, not evidence of hidden
rounds or intermediate images. Resolve operation order only where the supplied
text explicitly states it; list order alone does not establish chronology.
References to "round 1", "previous changes", or "existing modifications" cannot
supply missing visual evidence. Describe the final net differences between A'
and A directly, without process/history language in the reverse instruction.
Both images already exist. IMAGE 1 is the best_qualified image selected by 07
and is the SOURCE/INPUT of this reverse task. IMAGE 2 is the natural photograph
and is the TARGET/OUTPUT of this reverse task. The A'/A names refer to their
roles in the earlier forward process, not their roles in this reverse task.
Read the current state from IMAGE 1 and the fixed desired state from IMAGE 2.
Do not imagine a paired image, an earlier state, a different destination, or
any missing visual detail. Do not add an edit merely to satisfy a taxonomy.
The forward text helps locate intended changes; the two actual images decide
what changed and what concrete values must be restored.

For every positive change compare its claimed starting state with IMAGE 1 and
its requested endpoint with IMAGE 2. A false "from X" description is a grounding
error even if the endpoint is correct or an "if already present" clause is added.
A positive edit whose endpoint already holds in IMAGE 1 is not an actual reversal:
do not count it as a required change or invent a different endpoint. At generation
or when fixing a reported defect, omit it or express preservation as appropriate;
a harmless redundant clause already matching A alone is not a review failure. If the actual required
source state still differs, an "if already present, leave it" escape clause does
not replace the missing action. Do not require a visibly nonzero edit when the
pair genuinely needs none: return an explicit instruction such as "Keep the
image unchanged" and an empty restored_state inventory at generation time.
At review/fix time keep the supplied IDs and explain unchanged inventory items;
never delete IDs or accept a no-change instruction that conceals real differences.
A pure preservation/prohibition request is valid when supported by both images;
absence of a prohibited object or gesture is not a present failure by itself.

Hand-object interactions include changed grip, contact, arm position, and limb
pose. Reversing such an action may require a natural torso/shoulder adjustment;
do not demand a fixed torso unless a concrete preservation constraint requires
it. An object-only rotation with unchanged grip/contact is not itself a human
pose change. Judge the actual differing attributes without imposing new edits.
Quality and body-region screening already happened upstream: do not reject a
pair merely for small region size, resolution, partial occlusion, or cropped
extremities. Fail only when evidence actually needed to identify or execute the
specific reversal is unavailable, and explain what cannot be determined.
Use natural references such as "the woman in the dark suit"; distinguish people
using their visible IMAGE 1 appearance and stable anchors. State only visible,
reproducible target detail, not invented hidden anatomy or exact pixel recovery.


WHOLE-PAIR COVERAGE AND PRESERVATION
Inspect the full pair, not only the forward instruction's named edits or the
supplied inventory. Check these complementary requirements:
- Requested content: for every requested change actually visible between the
  images, describe/check the exact reverse action, affected person or object,
  starting state, and natural-photo endpoint. Do not require an action for a
  forward request that never occurred in the actual pair.
- Content outside the requested edits: compare other people, face/identity,
  expression, hair, body pose, clothing, accessories, objects, and hand-object
  contact. A visible incidental change introduced by forward generation also
  needs restoration toward IMAGE 2, even if the forward text never requested it.
- Scene and geometry: inspect background objects and layout, lighting, shadows,
  colour grading, texture/style, grain, camera viewpoint, crop, zoom, canvas
  extent, subject scale, position, and overall composition. Include each actual
  difference needed to reach IMAGE 2; do not restrict review to portrait taxonomy.
- Preservation: details already matching between IMAGE 1 and IMAGE 2 should
  remain unchanged. Reject unsupported extra actions, contradictions between
  edit and preservation clauses, wrong-person edits, or a blanket "keep the
  background/composition unchanged" when those areas actually need restoration.
  Necessary local contact, occlusion, shadow, or pose adjustments that follow
  from an evidenced reversal are allowed; do not label them unrelated changes.
Use visual evidence at a meaningful semantic level, not exact pixel identity or
trivial compression differences. Do not guess hidden or unreadable details.
At generation, include all observed required reversals in restored_state and
the instruction. At review, report covered inventory failures under their IDs;
report missing inventory changes and unsupported actions in other_issues with
observed states, the offending/missing clause, and a concrete correction. An
empty inventory does not exempt the rest of the image from review. At fix,
address the majority-confirmed findings with concrete values read from IMAGE 2
while retaining correct actions and preserving details already matching it.

YOUR JOB
Revise the current reverse instruction so it clearly describes how to change
A' back into A. The reverse instruction is the one we actually train on, so it
has to stand on its own next to A' — with A nowhere in sight.

============================ PART B — REVERSE ============================

RULE 1 — THE READER OF THE REVERSE INSTRUCTION HAS NEVER SEEN A
This is the single most important rule. Whoever executes the reverse
instruction sees ONLY A'. They do not know what the photo looked like before,
they cannot look it up, and there is no "original" available to them. So any
phrasing that POINTS BACK at an unseen state is an empty instruction:
"restore the original hair colour", "change it back to how it was", "undo the
filter", "make it match the source photo", "give her back her natural look".
All of these tell the reader nothing they can act on.

These are examples of relying on an unseen previous state, not a ban on the
words "original", "restore", or "back to". Judge the complete meaning: the
instruction must specify a concrete target that someone seeing only A' can
execute. Prefer a direct edit with an explicit target: "Change her hair to
dark brown", when dark brown is supported by IMAGE 2. Do not use restore/back
phrasing as a writing template; state the action and desired value directly.
The words alone neither make an instruction wrong nor make it correct.

Every change must instead be stated as a CONCRETE TARGET VALUE, exactly as you
would phrase a fresh edit on A' if you had never seen A:
  BAD:  "restore her original hair colour"
  GOOD: "change her hair to dark brown"
  BAD:  "return the scene to its original tone"
  GOOD: "regrade the scene to a cool blue tone"
  BAD:  "put the podium back the way it was"
  GOOD: "replace the wooden lectern with a modern blue podium and two
         transparent teleprompter panels on stands"
  BAD:  "undo the grain and restore the original framing"
  GOOD: "remove the film grain for a clean digital finish, and crop to a
         half-body composition with the speaker at the lower left"

Read your finished reverse instruction back to yourself once, pretending you
have never seen this photo. If any clause leaves you asking "back to WHAT?",
rewrite that clause with the value you can see in the photo.

RULE 2 — SHORT CLAIM FIRST, THEN THE DETAIL
Being concrete must not turn the instruction into a spec sheet. Write each
change as a short plain clause first, then expand it. Do not cram every
attribute into one noun phrase.
  "Change her hair to dark brown — shoulder-length, loosely wavy, parted on the
   left from the viewer's perspective, with a soft matte finish rather than shine."
  "Regrade the scene to a cool blue tone: bluish-white stage lighting, a neutral
   grey-blue background, and no warm cast on the skin."
This applies to EVERY change in the reverse instruction, including colour
grading, film grain, background objects, and framing. Use IMAGE 1 and IMAGE 2
to verify each change and read its concrete target value from IMAGE 2; do not
refer to an unseen state such as "the original".

WORKED EXAMPLE
Forward: "Give the man at the lectern a raised speaking gesture, shift the scene
to a warm golden grade, add vintage film grain, and replace the modern blue
podium with an ornate wooden lectern."

  BAD reverse — every clause points at something the reader cannot see:
    "Restore the speaker's original hand position, revert the colour grading
     back to the original tone, remove the grain to return the image to its
     unedited look, and put the original podium back."

  GOOD reverse — every clause is a concrete edit on A':
    "Lower the speaker's own right hand to a resting pose — arm extended toward the
     lectern, fingers visible near its surface and partly occluded by it.
     Regrade the scene to a cool blue tone: blue stage lighting, a deep blue
     background, no warm cast on his face or suit. Remove the film grain for a
     clean digital finish. Replace the ornate wooden lectern with a modern blue
     podium and two transparent teleprompter panels on stands."

  Note what changed: the BAD version and the GOOD version describe the same
  edit, but only the GOOD one can actually be executed by someone holding A'.

RULE 3 — ELIMINATE LEFT/RIGHT AMBIGUITY
"her right cheek" is ambiguous in writing: it can mean the cheek that is hers
anatomically (the LEFT side of the picture, if she faces the camera) or simply
the one on the right of the frame. Never pass that ambiguity along.

The review may include side evidence in its "where" field or notes. Keep the
caller's majority failure decisions as the correction tasks, but independently
CHECK the spatial evidence against both images. A reviewer's side description
can be wrong. Preserve the intended limb, use the side and mapping supported
by the actual pose in IMAGE 1, and record any disagreement and visible evidence
in "side_checks". Opposite anatomical/frame words are not by themselves a
contradiction. Do not copy an incorrect reviewer location into the instruction.

When specifying left/right, you must explicitly state the reference frame —
the subject's own perspective or the viewer's perspective looking at the frame.
This is mandatory for every left/right reference; context alone is not a
substitute for an explicit reference frame.

For every directional action, use A' (IMAGE 1) as the starting point and
read the concrete desired pose or gaze from A (IMAGE 2). Distinguish a movement
from an absolute endpoint: if A' looks toward the person's own left and A
looks straight at the camera, say "direct her gaze straight at the camera";
do not say "look toward her own right", which could overshoot the endpoint.
Do not mechanically swap left and right or negate the forward verb. Check the
actual orientation, head pose, gaze, and hand-object contact in both images.

WHY THIS MATTERS: If you say "her left arm", it is ambiguous — we cannot tell
if you mean HER OWN left arm (from her perspective) or the arm on the LEFT SIDE
OF THE FRAME (from the viewer's perspective). These two perspectives can be
OPPOSITE when the subject faces the camera: her own right arm appears on the
left side of the frame to the viewer. Without an explicit reference frame, the
instruction becomes contradictory and unusable.

Acceptable patterns (choose any, vary your expression for natural diversity):

  Subject's own perspective:
    "her own left arm"
    "the woman's own left arm"
    "her left arm (from her own perspective)"
    "her left side (her own left)"

  Viewer's perspective:
    "the arm on the right side of the frame from the viewer's perspective"
    "the arm on the right side of the frame as seen by the viewer"
    "the right side of the frame (from the viewer's perspective)"
    "on the viewer's right side of the frame"

  Both perspectives mapped (BEST for clarity):
    "her own left arm (the arm on the right side of the frame from the viewer's perspective)"
    "the arm on the right side of the frame (her own left)"

When mapping both perspectives, verify that they refer to the SAME body part
in the actual current image A'. Opposite side words may correctly describe the
same limb; the person's pose determines the mapping. Never combine conflicting
anatomical and viewer-frame references or assume the person faces the camera.

  BAD examples (missing explicit perspective):
    "her left arm" — ambiguous
    "the woman's left arm" — ambiguous
    "move the left arm" — no reference frame at all

You may use similar phrasings as long as the perspective is explicit. Vary
your wording naturally. The key is making it crystal clear which perspective
you mean.

This applies to the reverse instruction: whoever holds A' cannot ask which
side you meant, and a reverse instruction that edits the wrong cheek is a
wrong training pair, not a slightly-off one.

Report one "side_checks" entry per side reference you had to settle. If the
instruction never says left or right, return an empty list — do not invent
entries.

RULE 4 — CHECK EACH ACTUAL CHANGE AGAINST THE PHOTOS
Use the review evidence and compare IMAGE 1 with IMAGE 2 to identify each
concrete change that needs correction or completion. For every such change,
read the desired state from IMAGE 2 and state it explicitly in the reverse
instruction — for example, "dark brown, shoulder-length, loosely wavy, parted
on the viewer's left", not "the original hair", "as it was", or "her natural colour".
Cover relevant changes to people, objects, background, colour, texture, and
framing. Do not add changes that the image pair does not support.
Fill reported omissions of actual required reversals and correct wrong target
states, while retaining already correct actions and details. If only hair colour
changed, restore its source colour without requiring descriptions of unchanged
length or curl. If those attributes also changed, include their restoration too.
Do not add descriptions of unchanged attributes merely for completeness; retain
them when needed to identify the intended person or part unambiguously.
Use each edit_id's in_source/in_target observations and the CURRENT review's
reverse_clause, ends_at, and matches_source evidence to correct the action or
its target, not just paraphrase it. Read concrete desired values from IMAGE 2;
do not let an inaccurate inventory observation override the actual images.
The images and edit inventory stay the same across fix rounds. Return the full
revised instruction; do not return a replacement inventory or judge conclusions.
The next judge call will independently evaluate the revised instruction.

RULE 5 — REFER TO THE PERSON AS THEY APPEAR IN A', NOT IN A
The reverse instruction is read alongside A', so every noun in it must match
A'. Any attribute the forward edit CHANGED can no longer be used to point at
the subject:
  - forward "turn the young woman into an elderly woman" -> the reverse must
    say "the elderly woman", never "the young woman".
  - forward "make her hair platinum blonde" -> the reverse cannot identify her
    as "the brunette".
Anchor on whatever the edit left untouched (position in frame, clothing,
surroundings) and on the post-edit values of whatever it changed. Use that
description directly in the reverse instruction so a person looking only at
IMAGE 1 can identify the intended subject and body part.

RULE 6 — FLAG WEAK REVERSIBILITY
Some forward edits destroy information: removing freckles, shaving stubble,
smoothing skin. Reversing them is under-determined — "add freckles" can be
satisfied a thousand ways, only one of which is A. Since you CAN see A, push
as much of its detail into the reverse instruction as still reads like
something a person would say (RULE 2 is how you fit it in). Do not invent
details that cannot be recovered from IMAGE 2.

RULE 7 — FLAG GEOMETRY CHANGES
If the forward edit outpaints, crops, zooms or otherwise changes the frame,
then A' and A do not share a canvas and reversing it means changing the
framing. Describe the target framing concretely in the reverse instruction too
("crop to a half-body composition with the speaker at the lower left", never
"restore the original framing"). Necessary framing restoration is not an
unrelated change and must not be rejected as a preservation failure.

Current reverse instruction:
{reverse_instruction}

Revise it to fix the reported problems while retaining details that are already
correct. Minimize wording changes: retain already correct clauses and wording
where practical. Exact word-for-word preservation is not required; adjust wording
when needed to correct the reported problems or keep the instruction coherent.
The caller's majority failure decisions define the problems to fix. Do not
turn them into passes yourself; correct the instruction and let the next review
decide. Independently verify the reviewers' descriptive evidence against the
images, including target values and spatial details, while fixing those problems. Return the
complete revised reverse instruction and its required fields.
Only the current review is supplied; do not infer historical review decisions.
Correct the edits that failed the code's majority decisions. The per-model notes
are evidence, not independent decisions to overrule that majority. For findings
outside the inventory, other_issues_failed is the code's majority decision;
other_issues retains individual notes and may contain minority findings even
when other_issues_failed is false. Do not treat a minority finding alone as a
required correction. Preserve already correct content and do not remove a
required visible reversal merely to make the instruction pass review.

Return a bare JSON object, no prose, no markdown fence:
- "overwritten_steps" lists 1-based input step numbers whose effects were
  cancelled by later steps. If the input is a single instruction, there are no
  later steps and this field must be []. If the input is a sequence, list each
  step whose effect is overwritten by a later step; use [] when none are.
- "dropped" lists any unsupported requested reversal removed from the
  instruction, with the reason; use [] when nothing was removed.
- "reason" is one clause explaining what you changed and why.
- "side_checks" has one entry for each left/right reference you checked; use
  [] when no side reference needs checking.
{{
    "instruction": "<the REVERSE instruction, to be read alongside A'; every change stated as a concrete target value, without relying on an unseen previous state>",
    "overwritten_steps": [
        <step numbers, 1-based, whose effects a later step cancelled out; [] if none or single-step>
    ],
    "dropped": [
        "<any unsupported requested reversal you had to drop, with the reason; [] if none>"
    ],
    "reason": "<one clause explaining what you changed and why>",
    "side_checks": [
        {{
            "thing": "<the part or object whose side you checked>",
            "instruction_said": "<the side wording in the current reverse instruction>",
            "judge_said": "<the relevant side evidence in the reverse review's 'where' or 'note'; empty string if it did not specify a side>",
            "you_see": "<the side/position supported by the images, with the reference frame stated>",
            "agrees": <true|false>
        }}
    ]
}}"""
