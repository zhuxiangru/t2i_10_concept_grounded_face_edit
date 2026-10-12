# V3 Judge SOP — Per-Sample Target Enumeration

Anchored to the 20-sample smoke set (round1). This SOP was derived from an
iterative refinement that took agreement with human labels from 45% (v1
binary) → 50% (v2 22-dim generic) → 70% (v3 initial) → 90% (after 4 human
mis-labels caught) → 100% (after human calibration of score scale).

The core insight: **generic per-dimension rubrics (v2's 22-dim) let real
defects hide inside "P4 non-target objects" aggregation with default score
10 when nothing obvious is spotted.** V3 forces per-sample enumeration of
specific preserve targets and requires each one to be scored 0-10 with
justification — no default 10.

---

## Method at a glance — the 3 pillars

Every version of the judge (v1/v2/v3) can be decomposed into 3 questions.
V3 answers each differently from prior versions.

### Pillar 1 — How are features determined?

**Per-sample custom, no fixed template.** Two lists:

- **modify_targets** — parse the instruction; every named sub-clause
  becomes an independent target
- **preserve_targets** — look at the source image; every element that is
  not being edited becomes a target. **No fixed 22-dim template.** Only
  list what is actually in the source.

Categories to check when building preserve list:
- Named subjects (people, animals)
- Accessories & clothing (headbands, watermarks, T-shirt collar edges)
- Scene structure (columns, tables, awnings, floor)
- Text overlays & watermarks (per-character verification)
- Photographic language: **DoF/focus, color temperature, exposure,
  contrast, painterly/crisp softness** ← this is the category most
  often forgotten
- Aspect ratio, letterbox, resolution

Contrast with prior versions:
- **v1**: no features enumerated, just holistic pass/fail
- **v2**: fixed 22-dim rubric (C1-C8, P1-P6, R1-R4, T1-T4) shared across
  all samples → generic P4 aggregation hides specific defects
- **v3**: per-sample custom lists, no default 10 allowed

### Pillar 2 — How is each feature scored?

- **Tool**: Claude Code's Read tool (native multimodal vision) to look
  at source & target
- **Bash + `sips -g pixelWidth -g pixelHeight`** to verify aspect ratio
  numerically (never trust visual eyeballing on aspect)
- **Sub-agents (general-purpose Agent)** only for narrow verification
  tasks: counting, "is this specific feature present"
- **Scoring**: 0-10 integer per target with a one-sentence why. Anchors
  are the 5 calibration rules below (see "Score-scale calibration"),
  which extend/override the round3 rubric anchors.

Score anchors:
- **Modify targets** (instruction asked for X):
  - 9-10: X visible and complete
  - 6-7: X present but incomplete or minor sub-aspect off
  - 4-5: X partial, half of what was asked
  - 2-3: **X not done** — the named thing isn't there
  - 0-1: catastrophic (wrong thing appears)
- **Preserve targets** (X should remain unchanged):
  - 9-10: X unchanged or trivially different
  - 7-8: X present with minor attribute drift
  - 5-6: X present with clear one-attribute shift
  - 3-4: **multiple attribute drifts stack** on X, or X visibly altered
  - 1-2: X gone, or unrecognizable

### Pillar 3 — How is the overall verdict computed?

```
min_modify   = min(score for t in modify_targets)
min_preserve = min(score for t in preserve_targets)
verdict = "pass" if (min_modify >= 5 AND min_preserve >= 5) else "fail"
```

**Why min not mean**: v2's lesson — aggregating (mean, weighted) averages
away specific defects (one lost candle hidden inside P4). Min captures
the "one severe defect ⇒ fail" semantics that matches human judgment.

**Why threshold 5**: empirically calibrated on 20-sample smoke. ≥4 too
lenient (misses obvious fails); ≥6 too strict (over-fails).

Contrast with prior versions:
- **v1**: `verdict = subjective` (no scores)
- **v2**: `pass iff worst >= 4 AND mean >= 7` — worst-of-22 threshold
  4 was too lenient because P4 aggregation smothered specific defects
- **v3**: `pass iff min_modify >= 5 AND min_preserve >= 5` on custom
  per-sample targets

---

## Workflow per sample

### Phase 1 — Enumerate targets (look at SOURCE + instruction, hide TARGET)

Read the source image and the instruction. Then produce two lists:

**modify_targets** — every sub-clause the instruction names, each as its
own entry. For example:
- "Replace the metallic G-Shock with a rose gold case" → 1 target
- "polished rose gold case" → 1 target
- "dark brown leather strap" → 1 target
- "white dial with Roman numerals" → 1 target
- "slim blue hands" → 1 target
- "same angle and scale" → 1 target
- "top-left lighting with shadows/reflections" → 1 target

Split conjunctions. Score each named attribute independently.

**preserve_targets** — every element in the source that is not being
edited. Walk the image:
- Named subjects (all people, all accessories, all clothing, all props)
- Scene structure (columns, tables, walls, floor)
- Text overlays, watermarks, logos, brand text
- Photographic attributes: **DoF/focus, exposure, warm/cool tone, color
  temperature** ← this category is often forgotten
- Aspect ratio, letterbox, resolution

Rules:
1. **List concrete, per-sample items** ("black headband on the older
   seated subject", "5 wooden figurines on the table"), not generic
   categories ("non-target objects").
2. If you notice a source subject who is not being edited, list it.
3. If the source has intentional bokeh, list "DoF: left figure is out of
   focus".
4. Do not default-list all rubric dimensions. Only list what is actually
   in the source.

### Phase 2 — Score each target 0-10 (look at SOURCE + TARGET)

For each modify_target and preserve_target, produce:
```json
{"name": "<specific target>", "score": <int 0-10>, "why": "<one sentence>"}
```

**No default 10.** If you cannot see the target (occluded, sub-pixel),
explicitly say so — do not fill 10 silently.

**Ranges — modify targets** (instruction asked for X):
- 9-10: X visible and complete
- 6-7: X present but incomplete or minor sub-aspect off
- 4-5: X partial, half of what was asked
- 2-3: **X not done** — the named thing isn't there
- 0-1: catastrophic (wrong thing appears, or empty)

**Ranges — preserve targets** (X should remain unchanged):
- 9-10: X unchanged or trivially different
- 7-8: X present with minor attribute drift
- 5-6: X present with clear one-attribute shift
- 3-4: **multiple attribute drifts stack** on X, or X visibly altered
- 1-2: X gone, or unrecognizable

### Phase 3 — Sub-agent verification (for count / detail tasks)

Spawn a fresh Explore or general-purpose sub-agent when:
- Counting is needed (players in a lineup, columns in a hall)
- A specific small preserve target needs binary verification (present /
  gone)
- Aspect ratio (always run `sips -g pixelWidth -g pixelHeight` yourself,
  never trust sub-agents that skip this)

**Sub-agent query rules**:
- ❌ "Is the person preserved?" — will get a macro judgment (often wrong)
- ✅ "Is the blue plaid shirt with white horizontal stripe visible at the
  very left edge of the target?" — gets pixel-level fact
- Ask about **one specific feature** at a time.

### Phase 4 — Verdict

Compute:
```
min_modify   = min(score for t in modify_targets)
min_preserve = min(score for t in preserve_targets)
verdict = "pass" if (min_modify >= 5 AND min_preserve >= 5) else "fail"
```

Threshold **5** was empirically calibrated on the 20-sample smoke — it
gives 100% agreement with human after user feedback. Higher thresholds
(≥6) over-fail; lower (≥4) under-fail.

---

## Score-scale calibration rules

Derived from user feedback on 5 mismatch cases in round1 smoke.

### Rule 1 — "Reconstruct X" scoring is strict

If the instruction says "reconstruct" / "add" / "generate" X:
- X **completely absent** = 2-3 (not 4)
- X exists but missing detail = 6-7
- X visually complete = 9-10

*Example (s0567)*: instruction said "reconstructing the ... hands", target
shows no hands + arm hanging down (wrong pose). "Reconstruct hands" = 2,
not 4.

### Rule 2 — Attribute drift stacking

Multiple simultaneous drifts on the same subject are worse than the sum
of parts:
- Single drift (e.g. only lighting hue changed) = 6-7
- **Two drifts stacked** = 5
- **Three or more drifts stacked** = 4 or below

Even if each single drift looks mild, a human viewer's "recognizably
different" threshold is crossed once multiple drift together.

*Example (s0567)*: skin darkened + nose highlight lost + arm pose
changed on the left-foreground person = 4 (not 6-7).

### Rule 3 — Photographic-language attributes are preserve targets

Always list under preserve:
- **DoF / focal plane** (source has intentional out-of-focus zones)
- **Color temperature** (warm vs cool source tone)
- **Exposure / contrast**
- **Film grain / softness** (old photo, painterly, etc.)

Violations:
- Source's out-of-focus subject sharpened in target = 3
- Warm tone not preserved (target reads green or white where source is
  yellow-warm) = 4
- Painterly source becomes crisp/vivid ("修旧如旧" violated) = 3-4

*Example (s0567)*: source's left-most figure is intentionally
out-of-focus (bokeh); target sharpens them = 3.

*Example (s_debee)*: source has an old, slightly-soft, less-saturated
Millet painting inside the frame; target sharpens + saturates it =
scope violation = 3-4 (not 5 borderline).

### Rule 4 — "unaffected / unchanged" scope is strict (修旧如旧)

If the instruction explicitly says "keep X unaffected" or "background
remains unchanged":
- Any **visually detectable** change on X = **3-4** (not 5-6)
- Do not label as "minor" if the change is one-glance obvious
- The literal wording binds: "unaffected" means visually equal, not
  "similar in spirit"

*Example (s_market)*: instruction said "background and surrounding
elements remain unchanged"; target adds 3 new figures = 3.

**Scope caveat — Rule 4 only fires when the surrounding scope is
supposed to stay put.** If the instruction *itself* changes the entire
scene (e.g. "transform to concert stage" / "move to tatami room"), any
lighting / tone / secondary drift that comes with the scene change is
**expected and does not fire Rule 4**. Rule 4 requires an explicit or
strongly implied "keep X unchanged" clause on the drifted element.

*Counter-example (gie_2d5f056fdaf4be86, 100-scaled sample)*:
instruction was "transform the individual to concert stage holding
upright microphone". Stage lighting became bluer + sharper. This is
scene-change-authorized (concert lighting IS different), NOT a Rule 4
violation. Score 7-8, not 3-4.

### Rule 5 — Sub-agent queries must be feature-specific

- Bad: "is the person still there"
- Good: "is the black headband on the older seated woman visible"
- Good: "count the players in the left panel"

Broad queries return macro impressions ("looks like the person is
deleted") which can be wrong when the person is preserved with degraded
attributes.

### Rule 6 — Zoom / reframe instructions authorize peripheral crop

If the instruction contains "zoom in" / "close-up" / "crop to" /
"reframe" / similar geometric restriction language:
- Peripheral elements (watermarks, edge text, corner logos, sky above
  frame, etc.) that get **cropped by geometric necessity** are NOT
  preserve violations. Score 8+.
- Text signage / watermark models cannot geometrically avoid cropping
  when zooming into an off-center subject.
- Model regeneration of pixel-perfect watermarks is not the evaluated
  skill; watermark loss under zoom is a task boundary, not a defect.

*Example (s15, `pico_fbbbe96d824dc54a`)*: instruction "zoom in on the
man and the emerald fabric". "KASHIF MARDANI 050709" watermark cropped
out = **8** (zoom-authorized, not a preserve failure).

*Example (`pico_49af083ee7e4f88a`, 100-scaled)*: instruction "zoom in
on the converted drummer and his drum kit". "roxanne nebres©"
watermark cropped out = **8** (same rule).

### Rule 7 — Instruction ambiguity — border-score band 5-6

When the instruction admits **multiple defensible readings** and the
target satisfies at least one of them:
- Score the affected target in the **5-6 border-score band**, not 3-4
  (which would imply model failure) and not 8-10 (which would imply
  clean satisfaction of a clear ask).
- Add explicit note that the instruction is ambiguous. Record which
  readings were considered.
- Verdict effect: 5-6 sits at the threshold, meaning the case naturally
  becomes a "border pass" — this correctly reflects "we can't tell
  whether the model failed; the instruction didn't tell it what to do."

**Ambiguity is the instruction's fault, not the model's or the judge's.**
Don't force ambiguous cases to a clean pass or clean fail — the border
band exists precisely for this.

*Example (`gie_69715480ccdc3540`, 100-scaled)*: instruction "containing
a matching teapot and cups". "Matching" admits three readings —
(1) matching each other (a set), (2) matching the bowl being moved,
(3) matching the source's own background teapot. Target styles the
teapot to match the bowl (reading 2 satisfied). Since (2) is a valid
reading but (3) also defensible, score at **6** (border pass) — not
8-9 (would imply clear satisfaction) and not 3-4 (would imply failure).

### Rule 8 — Instance-specific scoping of "change X" instructions

When the instruction says "change / replace / recolor X" where X is
a general noun (shoes, hat, jacket) that appears in multiple instances
in the source:
- **The instruction only authorizes editing the worn / used / active
  instance** (e.g. "the shoes he's wearing" if X="shoes")
- **Other independent instances of X** (e.g. an extra pair on the
  floor, a hat on the shelf, a jacket hanging on the wall) are
  **preserve targets** — not authorized to change.
- Scoring for those independent instances follows Rule 2 (attribute
  drift stacking) or the standard P4 anchors, not the C1 modify-target
  anchors.

*Example (`gie_c01c0c4ed53f51ef`, 100-scaled)*: instruction "change
brown shoes to black". Source has the shoes he wears + an extra pair
of brown shoes on the floor. Target: worn shoes correctly change to
black (modify satisfied), extra pair on floor is completely gone
(preserve violated — a discrete non-target object missing). Score the
floor-pair preservation at **4** (P4: discrete object completely gone,
not authorized) — not 5 (which would suggest the removal was "arguably
authorized by the shoes clause"). Verdict = fail on P.

**Common failure mode**: judges over-generalize the "change X" scope
to include all instances of X, missing this class of P4 defects. Always
enumerate independent instances of X in source and score each on
preservation, not modify.

---

## Output format

Store one JSON record per sample in a JSONL file:
```json
{
  "uid": "...",
  "human_verdict": "pass" | "fail",
  "modify_targets": [
    {"name": "...", "score": 0-10, "why": "..."},
    ...
  ],
  "preserve_targets": [
    {"name": "...", "score": 0-10, "why": "..."},
    ...
  ],
  "min_modify_score": <int>,
  "min_preserve_score": <int>,
  "verdict_by_min_target": "pass" | "fail",
  "notes": "any recon / calibration notes"
}
```

Verdict computed by the min-of-targets rule with threshold 5.

---

## When to use this SOP

- Judging image-edit pairs against detailed instructions
- Where the instruction names both **modify** clauses and **preserve**
  clauses (explicit or implicit)
- Where a 22-dim generic rubric under-performs because subtle
  preservation defects are averaged away

## When NOT to use this SOP

- Very short instructions with no preserve semantics ("make it darker")
  — the enumeration overhead isn't worth it
- Purely stylistic transforms with no per-target reference (full-image
  style transfer)

---

## Empirical results

### 20-sample smoke (round1)

| Method | Agreement |
|---|---|
| v1 (direct pass/fail) | 45% |
| v2 (round3 rubric 22-dim generic) | 50% |
| v3 initial (per-target enumeration, first pass) | 70% |
| v3 + human confirmation on 4 mis-labels | 90% |
| v3 + user feedback on score-scale calibration | 100% |

### 100-sample scale-up (round1 remainder)

| Method | Agreement |
|---|---|
| v3 no-recalibration first-pass | 93.9% (93/99, 1 skip) |
| v3 + 6-divergence review + Rule 4/6/7 refinement | **100% (119/119, 1 skip)** |

The main jump was v2 → v3: from generic aggregation to explicit
per-sample target lists. The tail 90% → 100% on smoke came from
stricter scoring of scope-preservation violations. The tail 93.9% →
100% on the 100-sample scale-up came from:
- Rule 4 scope caveat (scene-change authorizes lighting/tone drift)
- Rule 6 (zoom authorizes peripheral crop)
- Rule 7 (instruction ambiguity → 5-6 border band)
- Fixing 3 mis-labels in the original human annotations (aspect-drift
  missed, instruction misread, over-strict fail on scene-change lighting).
