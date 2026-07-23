# Task Definition: Concept-Grounded Fine-Grained Face Editing

## 1. Task Formulation

**Input**: 
- Source face image `x ∈ R^{H×W×3}`
- Abstract concept-level instruction `i` (natural language, bilingual CN/EN)

**Output**:
- Structured concept-to-attribute grounding program `p` (intermediate, interpretable)
- Edited face image `y ∈ R^{H×W×3}`

**Formal definition**:
Given `(x, i)`, the system must:
1. **Ground**: Decompose `i` into a structured program `p = g(x, i)` that specifies target regions, attributes, operations, magnitudes, styles, and preservation constraints
2. **Execute**: Generate `y = f(x, p)` that realizes the grounded program faithfully

## 2. Scope

### In Scope
- Abstract/concept-level face editing instructions (e.g., "韩系清冷感", "European makeup", "高级脸")
- Knowledge-rich cultural makeup instructions (e.g., "唐代花钿妆", "唐代额黄妆", "清代小唇妆", "样板戏舞台妆")
- Compositional instructions combining multiple concepts or concept + constraint
- Instructions requiring concept → visual attribute reasoning (not directly executable from text alone)
- Portrait images: frontal to 3/4 view, single person, face clearly visible

### Out of Scope
- Non-face image editing (landscapes, objects, etc.)
- Literal/atomic instructions that don't require concept decomposition (e.g., "make eyes bigger")
- Full-body editing
- Video editing
- Image generation from scratch (no source image)

## 3. Success Criteria

An edit is successful if and only if ALL of the following hold:

1. **Concept Fidelity**: The output visually realizes the intended concept — a human can identify which concept was applied (measured by CD-4)
2. **Decomposition Correctness**: The intermediate program correctly maps the concept to appropriate visual attributes (measured by Prog-F1)
3. **Identity Preservation**: The person in the output is recognizably the same person (measured by ID-Cos ≥ threshold)
4. **Non-target Preservation**: Regions not specified in the program are unchanged (measured by Pres-LPIPS-out, Overreach)
5. **Visual Naturalness**: The output looks like a real photograph, no artifacts (measured by Artifact-Free Rate)

An edit FAILS if any of:
- The wrong concept is realized (e.g., 韩系 when 日系 was requested)
- Identity changes (different person)
- Unintended regions are modified
- Visible artifacts (blurring, color bleeding, distortion)

## 4. Key Distinctions

### This task is NOT:
- **Beautification**: If the user says "make me look uglier", the model should comply
- **Style transfer**: We don't transfer style from a reference image; we ground from text concepts
- **Prompt expansion**: We don't just rewrite the prompt longer; we produce structured, slot-based programs
- **General image editing**: We focus on faces as the strictest testbed for fine-grained instruction following

### This task IS:
- **Concept grounding**: Mapping abstract human concepts to executable visual specifications
- **Knowledge-rich makeup grounding**: Mapping historical, cultural, or media-specific makeup concepts to visible facial attributes and negative constraints
- **Fine-grained instruction following**: Tested in the domain where human perception is most sensitive
- **Interpretable editing**: The intermediate program is human-readable and user-overridable

See `KNOWLEDGE_RICH_MAKEUP.md` for the refined motivation around historical and cultural makeup concepts.

## 5. Structured Program Schema (Summary)

```
Program p = {
  global_constraints: {preserve_identity, preserve_pose, preserve_background, edit_strength_cap},
  negative_constraints: [list of forbidden changes],
  steps: [
    {region, attribute, operation, magnitude, style, locality, protect}
  ]
}
```

Controlled vocabulary: see PAPER_PROPOSAL_FINAL.md Section on Structured Edit Program Schema.

## 6. Evaluation Protocol (Summary)

| Level | What's Evaluated | Primary Metric |
|-------|-----------------|----------------|
| Grounding | Was the concept decomposed correctly? | Prog-F1 |
| Execution | Was the grounded plan realized correctly? | Exec-Pref, CD-4 |
| Preservation | Were non-target regions kept intact? | Pres-LPIPS-out, ID-Cos |
| Quality | Does it look natural? | Artifact-Free Rate |
| Interpretability | Does user override help? | Override Gain |

## 7. Relationship to Prior Work

| Prior Approach | What They Do | What We Add |
|---------------|-------------|-------------|
| MGIE | Free-form prompt expansion via MLLM | Structured, slot-based grounding (not free text) |
| ReasonEdit / EditThinker | Free-form CoT reasoning before editing | Formal concept → attribute decomposition with controlled vocabulary |
| FRAM | Region-aware face makeup transfer | Concept-level understanding, not reference-based transfer |
| InstructPix2Pix | Direct text → edit | No intermediate reasoning or grounding |
