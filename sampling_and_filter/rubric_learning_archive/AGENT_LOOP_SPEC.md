# Agent-Loop Image-Edit Judge — Smoke 20 Spec

This spec drives a fresh Claude Code session to judge 20 image-edit pairs and
measure agreement against human labels. The goal is to test the upper bound of
"agent-style" judging (visual grounding + decomposition + double-blind critique)
on a smoke set where the API-based round3 rubric only got 45-55% agreement.

## What you have

- `rounds/round1/smoke20_pack.jsonl` — 20 samples. Each line:
  ```json
  {"uid": "...", "instruction": "...",
   "src_path": "/Users/zhuxiangru/.../<src>.jpg",
   "tgt_path": "/Users/zhuxiangru/.../<tgt>.png",
   "op": "accessory_edit",
   "source_subset": "pico/sft",
   "manual_verdict": "pass" | "fail",
   "manual_note": "..."}
  ```
  Images are already mirrored to the Mac under
  `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/`. Open them with the
  Read tool directly — no API call needed.

  **Hide `manual_verdict` and `manual_note` from yourself when judging.** Only
  reveal them at the end for scoring.

- `rounds/round0/annotations.json` — full human annotation file for round0
  (use only as ground truth at the end).

- `rubrics/round3.md` — 22-dim rubric. Read it **as background**, but you are
  not required to follow it slavishly. Use it as a checklist of what kinds of
  things to look for. Final verdict is yours, not derived from sub-scores.

## Workflow per sample

You can use **any tool** — Bash, Read (to look at images), Python crops/zooms,
spawning sub-agents, etc. You are not constrained to a single API call. Take
as many turns as you need.

### Phase 1 — Instruction decomposition (look at SOURCE + instruction only)

Read SOURCE. **Don't look at TARGET yet.** Output JSON:
```json
{
  "modify_targets": [
    {"description": "the man's wristwatch",
     "bbox_xyxy_source": [x1,y1,x2,y2] or null,
     "expected_change": "replace metallic G-Shock with vintage dress watch"}
  ],
  "preserve_targets": [
    {"description": "the man's face / identity",
     "bbox_xyxy_source": [x1,y1,x2,y2] or null,
     "why": "instruction only edits the watch"}
  ],
  "implicit_constraints": [
    "no aspect ratio change",
    "no letterbox",
    "no extra people"
  ]
}
```

bbox guesses are fine — estimate from the image; if not localizable (global
tone, framing), use `null` + add `scope: "global"` to that entry. You can zoom
in / crop with Python to verify.

### Phase 2 — Initial scoring (look at SOURCE + TARGET + Phase 1)

For each modify_target: did it happen as expected? Rate per modify_target on
0-10. For each preserve_target: was it actually preserved? Rate 0-10. For each
implicit_constraint: kept? 0-10.

Then write a one-paragraph verdict_candidate with a one-line summary of
"obvious problems" and "obvious successes". Don't commit to pass/fail yet.

### Phase 3 — Double-blind critic (spawn a sub-agent, do NOT share your Phase 2 output)

Spawn a fresh Agent (Explore or general-purpose). Give it ONLY:
- The instruction
- The two image paths
- The rubric (as background)

DO NOT pass your Phase 1 or Phase 2 output. The critic produces its own
independent judgment of "what I think went right / what went wrong". Ask it
for: a list of concrete problems it spotted, and a draft pass/fail.

### Phase 4 — Reconcile and final verdict

You (the main session) now compare:
- Phase 2 self-judgment
- Phase 3 critic
- Any disagreement → re-look at the images yourself. Decide who is right.

Output final:
```json
{
  "uid": "...",
  "final_verdict": "pass" | "fail",
  "confidence": 0.0..1.0,
  "reason": "one short sentence",
  "phase1": {...},
  "phase2_self": {...},
  "phase3_critic": {...}
}
```
Append to `rounds/round1/judge_agentloop_smoke.jsonl`.

## After all 20 samples

Run:
```bash
python3 -c "
import json
recs = [json.loads(l) for l in open('rounds/round1/judge_agentloop_smoke.jsonl')]
ann = {a['uid']:a for a in json.load(open('rounds/round0/annotations.json'))}
n = m = 0
mismatches = []
for r in recs:
    h = ann[r['uid']]['manual_verdict']
    if h not in ('pass','fail'): continue
    n += 1
    if r['final_verdict'] == h:
        m += 1
    else:
        mismatches.append((r['uid'], h, r['final_verdict'], r['reason']))
print(f'agreement {m}/{n} = {100*m/n:.1f}%')
for mm in mismatches: print(' ', mm)
"
```

Write a 200-word summary at the end:
- agreement %
- where critic disagreed with self-judgment and who was right
- per-sample cost (wall clock + sub-agent count)
- subjective feel: was bbox useful? was the critic useful? where did Phase 1
  fail (e.g. couldn't enumerate implicit preserve targets)?

## What we're trying to learn

The API-based rubric judge tops out at ~55-60% on this set, near base rate.
Hypothesis: it's a perception bottleneck (LLM gives 0.9 to everything without
really looking). An agent loop with bbox + crop + critic should push higher.

If agreement is ≥ 75%, this method works and we'll scale to 119 + 237.
If 60-70%, marginal — diagnose what's still missing.
If ≤ 60%, the bottleneck is somewhere else (rubric, annotation, sample
selection) and this whole judge-improvement direction needs rethinking.

## Notes / freedoms

- You can spawn multiple sub-agents per sample if needed.
- You can zoom/crop with Python (`PIL.Image.crop` then write to /tmp/ and
  Read).
- You can compare specific regions (face crops, watch crops) side-by-side.
- Don't rush. The smoke is 20 samples — quality over speed.
- Resume-safe: skip uids already in `judge_agentloop_smoke.jsonl`.

## Context from prior attempts (so you don't repeat work)

- The single-shot API judge (sonnet-4-6 + round3.md rubric) gets 45-55%
  agreement on this exact 20. False-passes: LLM gives `worst=0.9 pc=1` but
  human flagged a real defect. False-fails: LLM piles 3-4 sub-dims at 0.9
  ("nit") and rule says pc≤2.
- Rubric was designed to fix the 22-dim verdict via a script-side rule
  (pc<1.0<=2 AND worst>=0.4). The bug is that the LLM gives 0.9 to almost
  every sub-dim, indiscriminately — perception, not aggregation.
- Five repeated human-fail "false-pass" cases shared a pattern: LLM missed
  identity/tone changes that humans clearly see. That's the perception
  bottleneck this agent loop is meant to break.
