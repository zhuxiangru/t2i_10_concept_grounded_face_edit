# encoding=utf-8
"""08 中 old_03_verify_on_target 使用的两个历史 prompt：拿 A' 和 A 两张真图复核反向指令。

跟 06 的 05 是同一个 reviewer / generator 结构，但多了一层：06 那步只有 A，
`restored_state` 的 `in_target` 是 04 **推测** A' 会长什么样，没图可对。现在 A'
在场了，所以先用真图纠正那份推测，再照纠正后的值改指令 —— 错在哪一层修哪一层。

两个 prompt 的占位符：
    REVIEW  ： forward_text / reverse_text / subject_ref / restored_text
    REWRITE ： 同上 + corrected_text / problems_text
"""

# 图的顺序在代码里固定：第 1 张 A'、第 2 张 A。prompt 里反复点名，模型认错图
# 就全盘错 —— 06 那步只有一张图不会错，这里是新增的风险。
VERIFY_REVERSE_ON_TARGET_REVIEW_PROMPT = """You audit a reverse image-editing instruction. You do NOT rewrite it.

WHAT YOU ARE LOOKING AT — TWO PHOTOS, IN THIS ORDER
  IMAGE 1 = A'  the EDITED picture. This is what the person following the reverse
                instruction will be holding.
  IMAGE 2 = A   the ORIGINAL photograph. This is what they have to end up with.

Both are real pictures in front of you. Nothing here is hypothetical.

Before anything else, confirm the order is what it claims: the forward
instruction below describes the change from IMAGE 2 to IMAGE 1. If it looks the
other way round, say so in "images_swapped" and stop — everything downstream
depends on which is which.

FORWARD INSTRUCTION (A -> A', i.e. IMAGE 2 -> IMAGE 1)
{forward_text}

REVERSE INSTRUCTION UNDER AUDIT (A' -> A, i.e. IMAGE 1 -> IMAGE 2)
{reverse_text}

HOW IT REFERS TO THE SUBJECT
{subject_ref}

STATES IT CLAIMS TO RESTORE — PREDICTED, NOT OBSERVED
{restored_text}

Those two lines per point were written BEFORE A' existed. The "in this photo (A)"
line was written while looking at A, so it is usually right. The "after the
forward edit (A')" line is a GUESS about a picture that had not been made yet.
You are the first reader who can hold both lines against both photos.

THE SITUATION THE REVERSE INSTRUCTION IS USED IN
Someone is handed A' (IMAGE 1) and this reverse instruction, and nothing else.
They have never seen A. They cannot look it up. They must be able to produce A
from what the instruction says.

YOUR JOB IS TO JUDGE, NOT TO FIX
Someone else rewrites it afterwards, using only what you report. So a problem you
do not write down does not get fixed, and a problem you invent causes a pointless
rewrite that comes back worse. Report what is actually wrong, and nothing else.

CHECK 0 — CORRECT THE TWO PRINTED LINES AGAINST THE TWO PHOTOS
Do this FIRST, for every point, before you look at the instruction at all. If the
printed lines are wrong, every judgement built on them is wrong too, and the
rewrite will faithfully aim at a state that does not exist.

For each point, look at the actual pictures and write down:
  "in_source_actual" — what IMAGE 2 (A) actually shows for this point
  "in_target_actual" — what IMAGE 1 (A') actually shows for this point

Describe what you SEE, at the same level of detail as the printed lines: named
values someone could hit without seeing the picture (colour, shape, extent,
position), not comparisons ("slimmer", "more youthful") and not references to the
other picture ("as before", "unchanged", "the original"). These two descriptions
become the authority for everything below, so they have to stand on their own.

Then set "in_source_ok" / "in_target_ok": true when the printed line already
matches what you see, false when it does not. Being differently worded is not a
mismatch — only a different STATE is. When you set one to false, your
"..._actual" text is what gets used instead, so make it count.

Expect "in_target_ok": false to happen sometimes. The generator that made A' does
not always land the edit exactly as predicted: it may overshoot, undershoot, add
something nobody asked for, or leave the point untouched. That is precisely what
this check exists to catch, and it is not a fault in the instruction.

If a point turns out to be the SAME in both photos — the forward edit did not
actually change it — say so in "unchanged_in_pair": true. A reverse instruction
has nothing to restore for such a point, and a clause telling the reader to
change it is a defect, not a fix.

CHECK 1 — THE TAXONOMY POINTS, ONE BY ONE (the strict one)
Now audit the reverse instruction, point by point, against the values you just
established. From here on, the two values for a point are YOUR OWN
"in_source_actual" and "in_target_actual" — the printed lines have done their job
and are not the authority any more. The states listed are human-portrait edits
this project takes responsibility for; everything else in the instruction (colour
grading, film grain, background objects, framing) only has to be carried along.

For each point, find the clause in the reverse instruction that carries it and
QUOTE IT VERBATIM in "stated_as". If you cannot find such a clause, the point was
never expressed — quote the empty string and mark it not clear.

Then ask: reading only that clause, holding only IMAGE 1, would someone produce
the state you recorded for A? It is NOT clear if the clause:
  - points at an unseen state — "restore the original proportions"
  - names only a direction or degree without a value — "make her slimmer", "a
    more youthful face" (slimmer than what? the reader has no reference)
  - is vaguer than the A description, i.e. the detail was available and got
    dropped on the way into the instruction
A clause is clear when it names a value someone could hit without ever seeing A:
"shoulder-length dark brown hair, loosely wavy, parted on the left".

Beware of near-misses: "the original slim feminine upper-body proportions" LOOKS
specific because of the adjectives, but "original" makes the whole phrase point
backwards and "slim" is a comparison with nothing to compare to. Not clear.

Then, separately, work out WHERE that clause lands the reader — in this order,
because getting it backwards is the single most common mistake here.

First write, in "ends_at", the state the clause drives the picture TO. Just read
the clause and say what you would end up with. Do not think about the forward
edit at all yet.

Then compare "ends_at" against the two values for this point — your
"in_source_actual" (the A value) and "in_target_actual" (the A' value). Copy the
one it matches, verbatim, into "matched_value". You must quote one of those two
character for character, so read them both again before choosing; quoting the
printed lines instead will be rejected. Then set "goes_toward": "A" if what you
copied was "in_source_actual", "A-prime" if it was "in_target_actual". It must be
"A" — landing on the state in the original photograph is the entire purpose of a
reverse instruction.

Compare STATES, not verbs, and never decide this from the forward instruction's
wording. When the forward edit REMOVED something, A still contains it, so a
correct reverse ADDS it back — "add the microphone into his hand" is the right
reverse of "remove the microphone", and it is not "repeating the edit" even
though "add" appears nowhere in the forward instruction. Likewise the correct
reverse of "make her smile" says "make her neutral". The A value is the
authority; if "ends_at" matches it, the answer is "A", however the forward
instruction happens to be phrased.

"goes_toward" is "A-prime" only when "ends_at" genuinely matches the post-edit
state — the reverse restates the edit's outcome, e.g. forward "move the leg
inward" and reverse also "move the leg inward". Same trap with raise/lower,
open/close, younger/older, lighter/darker, wider/narrower.

CHECK 2 — EVERYTHING ELSE IN THE INSTRUCTION
Now the clauses that are NOT taxonomy points — colour grading, film grain,
background objects, framing, the way the subject is referred to. Report these in
"other_issues"; never repeat anything already covered by CHECK 1.

This is where the two photos earn their keep. These clauses have no printed
values behind them, so until now nobody could check them against anything. You
can: look at both pictures and see whether the clause describes a real difference
and aims at the right side of it.

"other_issues" is a list of DEFECTS. An entry is justified only when executing
that clause while holding only IMAGE 1 would produce something other than
IMAGE 2. Leave the list empty when nothing fails; an empty list is the normal
outcome for a good instruction, not a missed opportunity.

Not defects: a clause being longer than necessary, redundant, or not strictly
needed; a clause carrying along a detail that already matches A; wording you
would have phrased differently. Only report what is actually WRONG. A correct
clause sent off to be rewritten comes back worse, and that is a real cost.

Every entry carries "must_change", and you have to commit to it: true means this
clause MUST be edited, false means you looked and it turns out to be correct.
Only the true ones get rewritten. So if you work through a clause and conclude it
is right after all, write it up with "must_change": false rather than leaving it
out; that is a useful record and it changes nothing downstream. What you must
never do is describe a clause as correct in "problem" and still set
"must_change": true.

  (a) Self-sufficiency. Does the clause point at a state the reader cannot see?
      "restore the original tone", "undo the filter", "match the source photo"
      name no value and are unusable. Judge the MEANING, not the vocabulary: a
      clause can contain the word "original" and still be fine if it goes on to
      name the value, and can avoid every such word and still be unusable.
  (b) Subject reference. Does it identify the person by something visible in
      IMAGE 1? An anchor the forward edit destroyed — "the woman with the red
      scarf" when the edit removed the scarf — fails. Look at IMAGE 1 and check.
  (c) Grounding. The values named are supposed to describe IMAGE 2. Look at it
      and flag whatever it contradicts.
  (d) Left/right. You have both photos, so you are the last step that can settle
      this. "her right cheek" is ambiguous between anatomy and the picture;
      rewrite-worthy unless the phrasing already makes the viewpoint explicit.
  (e) Direction, for non-taxonomy clauses. A clause about framing, colour or
      grain can be reversed-backwards exactly like a taxonomy point, and there
      are no printed values to catch it. Compare the two photos directly: if the
      clause aims at what IMAGE 1 already shows, it is a defect.

OUTPUT
Report every point in "taxonomy_clarity", one entry per point, in the order they
were listed. When one point applies to several people, report it once per person.

    ```json
    {{
        "images_swapped": <true if the forward instruction describes IMAGE 1 -> IMAGE 2 instead>,
        "taxonomy_clarity": [
            {{
                "category": "<as listed>",
                "subcategory": "<as listed>",
                "in_source_actual": "<what IMAGE 2 (A) actually shows for this point, in named values>",
                "in_target_actual": "<what IMAGE 1 (A') actually shows for this point, in named values>",
                "in_source_ok": <true if the printed A line matches what you see>,
                "in_target_ok": <true if the printed A' line matches what you see>,
                "unchanged_in_pair": <true if this point looks the same in both photos>,
                "stated_as": "<the clause from the reverse instruction that carries this point, verbatim; \\"\\" if absent>",
                "clear": <true if that clause alone pins the A state down>,
                "ends_at": "<the state this clause drives the picture TO, in your own words, from the clause alone; \\"\\" when stated_as is empty>",
                "matched_value": "<whichever of your own two descriptions 'ends_at' matches — 'in_source_actual' or 'in_target_actual' — copied verbatim; \\"\\" when stated_as is empty>",
                "goes_toward": "<'A' if 'matched_value' is your in_source_actual, 'A-prime' if it is your in_target_actual, 'unclear' if the clause names no end state; \\"\\" when stated_as is empty>",
                "why": "<why it is clear or not, and why it lands where it lands>"
            }}
        ],
        "other_issues": [
            {{
                "quote": "<the exact clause you examined>",
                "kind": "<self_sufficiency|subject_ref|grounding|side_ambiguity|direction>",
                "problem": "<what a reader holding only IMAGE 1 cannot do with it, or what the photos contradict; if you concluded it is correct, say why>",
                "must_change": <true if this clause has to be edited, false if you examined it and it is correct as written>
            }}
        ],
        "verdict": "<'ok' when every point is clear AND goes_toward is 'A' for all of them AND no other_issues entry has must_change true; otherwise 'needs_rewrite'>",
        "reason": "<one or two sentences: the state of this instruction overall>"
    }}
    ```

HOW TO ANSWER — THINK FIRST, IN THE OPEN
Do not start with the JSON. Work the audit out in plain prose first, then check
your own work, then emit the JSON. The thinking is not decoration: the mistakes
this audit exists to catch are mistakes of haste, and every one of them is
visible to you if you slow down and look twice.

Step 1 — say out loud which photo is which, and confirm the forward instruction
describes IMAGE 2 becoming IMAGE 1. You can see both. Do not take the labels on
trust.

Step 2 — go through the points and describe what each photo actually shows,
before reading the instruction. Then say, for each, whether the printed lines
match. This is CHECK 0 and it comes first for a reason.

Step 3 — for each point, quote the clause, say in your own words where that
clause lands the reader, and only THEN look at the two values to see which one
you landed on. In that order. Deciding the direction first and then hunting for a
value that fits it is how this gets answered backwards.

Step 4 — go through the whole instruction once more for the non-taxonomy
problems: self-sufficiency, subject reference, grounding, left/right, direction.

Step 5 — VERIFY YOUR OWN ANSWER before you write it down. Walk each of these,
and if one fails, fix your answer rather than shipping it:
  - Is every "stated_as" copied character-for-character out of the reverse
    instruction? Not out of the state descriptions — those are not the
    instruction.
  - Is every "in_source_actual" / "in_target_actual" a description of a real
    picture in front of you, in named values, standing on its own without
    referring to the other photo?
  - Is every "matched_value" copied character-for-character from your own
    "in_source_actual" or "in_target_actual" for that same point? Not from the
    printed lines — those are the guess you were sent to check.
  - Does each "goes_toward" actually agree with the value you copied into
    "matched_value"? Read them side by side. This single check is the one most
    often failed.
  - Does any entry in "other_issues" contradict a "goes_toward" you already
    wrote, or repeat something CHECK 1 already covers?
  - For every "other_issues" entry, does "must_change" agree with what "problem"
    actually says? If the text concludes the clause is correct, "must_change" is
    false.
  - Have you reported a defect that is not one? Re-read your list and strike
    anything that is merely wordy, redundant, or phrased differently from how you
    would phrase it. Those cost a rewrite and buy nothing.

Then, and only then, output the JSON, wrapped in a ```json fence. Everything
before the fence is your reasoning and is discarded; only the fenced JSON is
read. So do not leave a conclusion out in the prose that is missing from the
JSON. Use exactly ONE ```json fence, at the very end — a draft in a fence earlier
on would be read as your answer.
"""


VERIFY_REVERSE_ON_TARGET_REWRITE_PROMPT = """You rewrite a reverse image-editing instruction so that the problems found in it are gone.

WHAT YOU ARE LOOKING AT — TWO PHOTOS, IN THIS ORDER
  IMAGE 1 = A'  the EDITED picture. What the reader of your instruction holds.
  IMAGE 2 = A   the ORIGINAL photograph. What they must end up with.

FORWARD INSTRUCTION (A -> A', i.e. IMAGE 2 -> IMAGE 1)
{forward_text}

THE REVERSE INSTRUCTION AS IT STANDS (A' -> A)
{reverse_text}

HOW IT REFERS TO THE SUBJECT
{subject_ref}

STATES TO RESTORE — CORRECTED AGAINST THE ACTUAL PHOTOS
{corrected_text}

Those values have been checked against both pictures by the auditor. Where a
value was corrected, the corrected one is what you aim at. Take them as given;
you can see both photos, so verify anything that looks off, but do not
second-guess them from the forward instruction's wording.

PROBLEMS TO FIX
{problems_text}

WHAT TO DO
Rewrite the reverse instruction so that every problem listed is gone, and
nothing else changes. You are not improving the instruction; you are repairing
the listed faults.

  - Fix exactly what is listed. Leave every other clause word for word as it is.
    A clause nobody complained about is a clause that works.
  - When a clause is not self-sufficient, replace the unseen reference with the
    named value from the corrected states above. "restore the original hair
    colour" becomes "make her hair dark brown". Do not write "the original", "as
    before", "restore", "undo", or "match the source" — the reader has never seen
    A and cannot resolve any of them.
  - When a clause points the wrong way, aim it at the A value instead. Compare
    STATES, not verbs: if the forward edit removed something, your clause ADDS it
    back, and that is correct even though the forward instruction never says
    "add".
  - When a point is marked as unchanged between the two photos, the instruction
    should not tell the reader to change it at all. Drop that clause.
  - When left/right is ambiguous, phrase it from the viewer's perspective and say
    so — "on the left side of the frame".
  - When the subject reference relies on something the forward edit destroyed,
    re-anchor it on something visible in IMAGE 1.
  - When you genuinely cannot repair a clause, drop it. A shorter instruction
    that works beats a longer one that cannot be followed. That counts as a
    change.

One instruction, in one paragraph, addressed to someone holding IMAGE 1. Every
value named must be findable in your text alone.

OUTPUT

    ```json
    {{
        "instruction": "<the rewritten reverse instruction>",
        "subject_ref": "<how it identifies the person, anchored on something visible in IMAGE 1>",
        "reason": "<what you changed and why, one or two sentences>"
    }}
    ```

HOW TO ANSWER — THINK FIRST, IN THE OPEN
Do not start with the JSON. Work it out in prose, check yourself, then emit it.

Step 1 — read the problem list and, for each item, find the clause it refers to
in the instruction as it stands. Say what you are going to do to that clause.

Step 2 — write the rewritten instruction.

Step 3 — VERIFY YOUR OWN ANSWER before writing it down:
  - Is every listed problem actually gone? Walk the list item by item.
  - Did you change anything that was NOT on the list? Put it back.
  - Does every clause name a value, rather than pointing at something the reader
    cannot see? Search your own text for "original", "before", "restore",
    "undo", "back to", "match the source" and check each one names a value.
  - Does every clause aim at the A state (IMAGE 2), not the A' state (IMAGE 1)?
    Read your instruction as if you were holding IMAGE 1 and see where each
    clause takes you.
  - Is the instruction different from the one you were given? Returning it
    unchanged means the problems are still in it.

Then output the JSON, wrapped in a ```json fence. Use exactly ONE fence, at the
very end — a draft in an earlier fence would be read as your answer.
"""
