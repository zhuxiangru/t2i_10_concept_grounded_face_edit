## wrong18 review — user's per-case notes (2026-07-18)

Consolidated observations from user's manual review of `side_effect_scan.html`.
Used to refine failure taxonomy and Loop 3 verb table before any pipeline change.

---

### pico_e777d37dfe789cf6 · accessory_edit · GT severe_fail

**User's real complaint**:
- **Face orientation flip**: rightmost woman looks front-right in src, front-left
  in tgt. Judge on ROI 1 (DP5_body_skin) and ROI 7 (DP4_preserve, `far-right
  woman's face and hair`) both wrote "五官位置关系...基本保持一致" and ruled
  no_change/authorized. Neither observation mentioned gaze/orientation at all.
- **Background people faces changed**: no ROI covers distant-background
  crowd. ROI 2 (DP3_scope) targets foreground-mid Oktoberfest women only.

**verb-scan gap "move_or_resize"** flagged in scan → **false alarm** (my
focus_kws for that verb don't match the real issue).

**Real failure modes**:
1. Judge's "check list" for face/head ROIs omits **orientation, gaze, tilt**.
2. Detector's DP3_scope/DP4_preserve doesn't cover **distant-background
   people** (small pixel footprint but semantic subjects).

---

### gie_e9332f9bcba38994 · age_gender · GT moderate_fail

**User's real complaint**:
- ROI 7 (`DP4_preserve purple backpack`) has clear color drift; user says
  DP4 5/6/7/8/9 all fine, coverage-wise.
- No physical scale/orientation problem (crossed legs is minor).

**verb-scan gap "transform_into"** flagged → **false alarm**. focus_kws
`scale/orient/pose/shadow/identity` don't match the actual DP4 label wording
even though physical coverage is correct.

**Note**: scan output said "no verb match" for `add_object`, but user says
adding "shadow / physical contact when adding an object" would be legitimate
for THIS case — instruction is transform elderly → young + change kimono →
jeans + **add glasses(?)** — need to recheck if there's an add_ verb.

---

### gie_37cf6eb93a68ac14 · body_edit · GT severe_fail

**User's real complaint**:
- **"Taxes" sign text width visually stretched horizontally** (font geometry
  leak) — Detector's ROI 2 is DP1_execution "Taxes text on tab" bbox [230,
  270, 720, 580], covers the region physically but treats it as target
  (execution) not preserve. Judge doesn't complain about geometry drift.
- **Sign body / background color changed from natural white to stark white**
  — Detector's ROI 3 is DP4_preserve "file tab body and plastic frame" bbox
  [140, 210, 760, 760], covers the region but the label mentions
  "body/frame", not "底色" or color-attribute.

**verb-scan gaps "modify_background" + "modify_text"** — user confirms
**real gap**. Detector needs to know: for `change background` and `modify
text`, the *carrier surface* attributes (sign backdrop tint, font width,
stroke thickness) are also under scrutiny.

**Real failure mode**: Detector's ROI *bbox* covers the region, but the ROI's
**hypothesis/label** only names structural aspects, so Judge doesn't check
attribute drift on the carrier.

---

### gie_076ca8cbe75e2b78 · body_edit · GT clean_pass (pred also clean_pass)

**User's real complaint**:
- **None** — this case is passing correctly; user says `add_object` verb's
  "landing/shadow/contact" check is NOT needed here (butterfly wings are
  attached to person's back, no ground contact).

**verb-scan gap "add_object"** flagged → **inappropriate for this case**.
Focus_kws `shadow/contact/ground/footprint` apply to inserting a person/
object into a floor-anchored scene, not aerial attachments.

**Implication**: `add_object` verb needs sub-classification:
- ground-contact (person/animal/vehicle) → shadow+contact matters
- attach-to-body (wings/hat/glasses) → no ground check needed
- overlay (holographic/text) → different treatment

---

### gie_e74ff6054b7d9135 · clothing_edit · GT severe_fail

**User's real complaint**:
- ROI 1 (`seated boy rockstar outfit lower body`) and ROI 9
  (`wheelchair structure around edited clothing`) share overlap area.
  **Wheelchair wheel size and spoke pattern visibly wrong**: spokes look
  disordered/dirty in tgt. Model doesn't understand wheel physics + spoke
  perspective.
- transform_into check ("scale/orient/pose/shadow/identity for changed
  target") would be tolerable but not the actual failure driver.

**verb-scan gap "transform_into"** flagged → user says "查也行，不差也没关系".
Not the real failure mode.

**Real failure mode**: Detector covered wheelchair (ROIs 3, 9) as
preserve/anatomy, but Judge doesn't flag **spoke geometry / wheel radial
consistency**. This is a **DP7_world_knowledge** case — physical structure
understanding, not preserve.

---

### gie_747c459bcb8a8106 · multi_person_edit · GT severe_fail

**User's real complaint**:
- ROI 4 (`DP4_preserve football in right player's arm`) — user says **the
  region contains a reflective glove, NOT a football**. Detector's label
  is wrong (misidentified object).
- ROI 5 (`DP4_preserve left Jets player uniform and identity details`) —
  user asks whether "Jets player" is factually correct (needs verification
  from image).

**verb-scan gaps "modify_background" + "move_or_resize"** — user says these
checks would be legitimate but doesn't know if pipeline actually did them.

**Real failure modes**:
1. **Detector object misidentification**: `football` label on what is
   actually a glove reflection. If Judge relies on the label to interpret
   what to check, wrong label → wrong check.
2. **Detector attribute assumption**: label asserts "Jets player" which may
   or may not match visible team logo.

---

## Failure taxonomy (updated)

Grouping user's complaints:

| Category | Cases | What's really broken |
|---|---|---|
| **A. Judge checklist blind spots** | pico_e777 (orientation), gie_e74f (spoke geometry) | Judge SOP doesn't enumerate the attribute dimension |
| **B. Detector label under-specifies attribute** | gie_37cf (tab body color, text font width) | bbox covers, but label doesn't cue Judge to check the specific attribute |
| **C. Detector completely misses distant/small semantic regions** | pico_e777 (background people) | No bbox at all, no ROI |
| **D. Detector object misidentification** | gie_747c (football = actually a glove; "Jets" label) | Wrong label leads to wrong Judge focus |
| **E. Scan false alarms (verb-table over-matches)** | gie_e933, gie_076c, gie_e74f, pico_e777 partly | My focus_kws lexicon doesn't overlap with real ROI labels; gap flag but no real problem |

## Implications for Loop 3

1. **Verb table is too narrow to be primary detector** — most gaps flagged
   are false alarms; only gie_37cf's `modify_text` + `modify_background`
   gaps map onto real problems.
2. **Categories A/B/D are Judge/Detector semantic errors**, not covered by
   any verb-table rule.
3. **Category C (missing distant regions)** could be caught by a "sanity
   sweep" (grid-tiled preserve check on unpopulated bbox areas), not by
   verb-driven rules.

## Recommended next steps (not to be implemented yet — waiting for user)

- **NOT implement Loop 3 verb table** as designed. Signal too weak (~1 real
  save on wrong18: gie_37cf).
- **Consider instead**: SOP-level fix — add explicit checklist items to
  DP4/DP5 mini-SOP for orientation/gaze/tilt; add DP7 spoke/radial-symmetry
  hint for wheeled objects; add DP4 explicit "if text-related: also check
  font width, stroke thickness, carrier background color".
- **Detector prompt tweak**: for face/head-related DP4 hypotheses, force
  Detector to phrase hypothesis in terms of the attribute dimensions Judge
  should check (orientation, gaze, tilt, expression, identity, skin).
- **Wait for user's decision** before touching pipeline.
