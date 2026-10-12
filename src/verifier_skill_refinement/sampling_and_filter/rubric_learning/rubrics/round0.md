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
