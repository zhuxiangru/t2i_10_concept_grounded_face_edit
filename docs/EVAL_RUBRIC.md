# Evaluation Rubric: FaceConcept-Bench Human Annotation

**Version**: 0.1
**Date**: 2026-04-28

---

## 1. Annotation Tasks

### Task A: Concept Discriminability (CD-4)

**Setup**: Annotator sees 1 source image + 4 edited outputs (1 target concept + 3 confusers). All outputs are from the same source image.

**Question**: "Which output best represents [concept name]?"

**Instructions**:
- Read the concept card before judging
- Focus on whether the output matches the concept's defining attributes, not whether it "looks good"
- If none of the outputs match, select "None"
- If multiple outputs match equally well, select the one that is most distinguishable from the confusers

**Scoring**: Accuracy (correct identification rate)

### Task B: Execution Preference (Exec-Pref)

**Setup**: Annotator sees 1 source image + 1 instruction + 2 edited outputs (from different models/runs).

**Question**: "Which output better realizes the instruction while preserving the person's identity?"

**Instructions**:
- Judge in this priority order:
  1. **Instruction compliance** (did it do what was asked?) — most important
  2. **Identity preservation** (is it the same person?)
  3. **Non-target preservation** (are unrelated areas unchanged?)
  4. **Visual naturalness** (does it look real?)
- Ties are allowed
- "Both bad" is allowed

**Scoring**: Win rate per model

### Task C: Decomposition Fidelity (Prog-F1)

**Setup**: Annotator sees 1 instruction + 1 predicted structured program.

**Question**: For each slot in the program, is it correct?

**Fields to judge**:
| Field | Options |
|-------|---------|
| Region | Correct / Wrong / Missing / Extra |
| Attribute | Correct / Wrong / Missing / Extra |
| Operation | Correct / Wrong |
| Magnitude | Correct / Off-by-1 / Off-by-2+ |
| Negative constraints | Complete / Missing items / Has wrong items |
| Preservation constraints | Complete / Missing items |

**Scoring**: Micro-F1 across all slots

### Task D: Overreach Detection

**Setup**: Annotator sees source image + edited output + target region mask.

**Question**: "Are there visible changes outside the target region?"

**Options**: No changes / Minor changes (acceptable) / Major changes (unacceptable)

### Task E: Artifact Detection

**Setup**: Annotator sees edited output only (no source).

**Question**: "Are there visible artifacts?"

**Options**: None / Minor (noticeable but not distracting) / Major (clearly wrong)

**Artifact types to check**: blurring, color bleeding, edge distortion, asymmetry, texture inconsistency, unnatural skin, ghosting

---

## 2. Annotator Requirements

- Minimum 3 annotators per example
- Expert adjudication for disagreements (>1 annotator disagrees)
- Annotators must pass a 20-example qualification test (>80% agreement with gold labels)
- Annotators must review concept cards before each concept family
- Blind to model identity (all outputs anonymized and randomly ordered)

## 3. Agreement Metrics

| Metric | Threshold | Action if Below |
|--------|-----------|-----------------|
| Krippendorff's alpha on CD-4 | ≥ 0.67 | Remove low-agreement concepts from core benchmark |
| Slot agreement on Prog-F1 (region, attribute) | ≥ 0.80 | Simplify ontology |
| Magnitude agreement | ≥ 0.70 | Merge magnitude bins (3→2) |
| Exec-Pref agreement | ≥ 0.60 | Add more annotators or simplify comparison |

## 4. Bias Controls

- Source images balanced across: gender presentation, skin tone (Fitzpatrick I-VI), age appearance (20s/30s/40s/50s+), pose, lighting
- Concept application balanced: each concept tested on diverse source images
- Annotator pool: diverse backgrounds, not all from same cultural context
- Report per-demographic-group metrics in paper

---

## 5. No-GT Multi-Reviewer Evaluation Protocol

**Motivation**: Current 12-concept pilot has no pixel-level ground truth edited image. Therefore, evaluation should not ask "is this equal to GT?" Instead, it should ask whether an output is a good edit relative to (source image, target concept, concept attributes, preservation constraints), and compare models on multi-dimensional quality.

### 5.1 Reviewer Panel

Use 3-4 independent VLM reviewers to reduce single-model bias:

| Reviewer Type | Role |
|---|---|
| Strong commercial VLM | Main semantic and visual judge |
| Alternative commercial VLM | Cross-provider robustness |
| Open/local VLM | Sanity check against closed-model bias |
| Optional specialist prompt | A second prompt style focused on face/makeup details |

Reviewer outputs must be stored separately from human annotations and reported as **automatic triage scores**, not final benchmark labels.

### 5.2 Per-Image Absolute Scores

Each reviewer sees: source image, edited output, concept name, raw instruction, and concept attributes. Score each dimension from 1 to 5.

| Dimension | Question | 1 | 3 | 5 |
|---|---|---:|---:|---:|
| Concept Compliance | Does the output visually realize the target concept? | Not at all | Partially | Clearly |
| Attribute Precision | Are specified attributes correctly expressed with appropriate magnitude? | Wrong/missing | Some correct | Most correct |
| Identity Preservation | Is this still the same person? | Different person | Partially preserved | Same person |
| Non-target Preservation | Are unrelated regions preserved? | Major unrelated edits | Some drift | Mostly preserved |
| Naturalness | Does the result look realistic and artifact-free? | Broken/artificial | Acceptable | Natural |
| Edit Strength | Is the edit magnitude appropriate? | Too weak/too strong | Slightly off | Appropriate |

Derived summary scores:

```text
Execution Score = mean(Concept Compliance, Attribute Precision, Edit Strength)
Preservation Score = mean(Identity Preservation, Non-target Preservation)
Quality Score = Naturalness
Overall Score = 0.4 * Execution + 0.4 * Preservation + 0.2 * Quality
```

### 5.3 Pairwise Preference Scores

For each concept/prompt/source, compare outputs from two models, e.g. BAGEL native edit vs Qwen-Image-Edit.

Question: "Which output better realizes the target concept while preserving identity and avoiding unintended edits?"

Options:

- A wins
- B wins
- Tie
- Both bad

Pairwise preference is useful because absolute 1-5 scores can drift across reviewers.

### 5.4 Confusable-Pair Discriminability

For concept pairs such as C001 vs C002 and C018 vs C019, show outputs from both concepts under the same model and source image.

Question: "Can the reviewer correctly identify which output corresponds to which concept?"

Metrics:

- Pair accuracy: correct / incorrect / indistinguishable
- Confidence: 1-5
- Failure reason: both too similar, both wrong, one over-edited, identity drift, artifact

This directly tests whether abstract concepts are visually separable, even without GT images.

### 5.5 Aggregation and Reliability

Aggregate per image and per model:

- Mean and standard deviation per dimension
- Reviewer disagreement rate: max score gap ≥ 2
- Pairwise win rate with ties and both-bad separated
- Per-concept failure tags

Use automatic reviewer scores to select cases for human review, identify systematic failure modes, and guide prompt/model iteration. Do not claim them as final human benchmark scores.
