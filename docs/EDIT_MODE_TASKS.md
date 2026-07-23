# Edit Mode Task Design

This project separates concept-grounded face editing into four edit modes so that failures can be attributed to different editing skills rather than only to concept understanding.

## Modes

| edit_mode | Input state | Operation sequence | Typical concepts |
|---|---|---|---|
| `add_makeup` | bare/light makeup portrait | preserve identity → add target makeup attributes → harmonize intensity | C001, C002, C008, C012, C013 |
| `transform_makeup` | existing conflicting makeup | identify conflicts → remove/reduce conflicts → neutralize base → apply target attributes | suyan3 heavy glam → C001/C002/C008/C012 |
| `retouch_or_lighting` | existing portrait | preserve identity/makeup semantics → adjust skin/light/photo finish → harmonize | C018, C019, C042, C049, C052 |
| `global_then_local` | concept requires global + local changes | global tone/light/style → local facial attributes → balance changes | C001, C009, C041 |

## Why `transform_makeup` matters

`suyan3.png` is intentionally not treated as a bare-face source. It represents a conflicting source state: heavy Western glam makeup. A target like Japanese genki makeup should be framed as an implicit sequence:

1. reduce smoky eye / sharp brows / strong contour / thick foundation;
2. neutralize toward a clean base;
3. apply warm genki traits such as dewy skin, peach blush, rounder bright eyes, soft aegyo-sal, rosy lips.

Only the input and final output are observed, but the prompt asks the model to perform the hidden sequence. This tests whether a model can transform makeup instead of merely stacking edits.

## Files

- `data/edit_mode_tasks.yaml`: task list with source image, source state, edit mode, concept IDs, and prompt notes.
- `data/source_faces_12_mapping.yaml`: one-source-per-concept mapping for low-cost coverage.
- `data/source_faces_12_mapped/`: convenience copies named with `Cxxx_` prefixes for visual inspection.

## Recommended use

Use `suyan1` and `suyan2` for universal smoke tests across all concepts, `suyan3` for conflicting-makeup transformation tests, and the `S01-S12` mapping for low-cost coverage runs.

## Launcher

`run_all_model.sh` is a simple list-driven launcher. It has no command menu, no dry-run commands, and no separate source-map mode. To run a different experiment, edit the lists at the top of the file:

```bash
# Task format: name|TASK_FILE|OUTPUT_ROOT
TASKS=(
  "edit_mode|data/edit_mode_tasks.yaml|results/edit_mode_smoke"
)

MODELS=(
  "step"
  # "firered"
  # "firered_zoo"
  # "longcat"
  # "bagel"
  # "qwen"
  # "gemini"
  # "gpt"
)

PROMPT_TYPES=(
  "raw"
  # "structured"
  # "expanded"
  # "llm_expanded"
)
```

Then run:

```bash
bash run_all_model.sh
```

If `PROMPT_TYPES` includes `llm_expanded`, prepare fixed offline LLM prompts first. This step asks an LLM to translate non-visual or abstract concept words into visible image attributes such as color, texture, region, shape, lighting, contrast, finish, and intensity; it is not a runtime wrapper and not an operation checklist generator.

```bash
bash prepare_llm_prompts.sh
```

Equivalent direct command:

```bash
python -m scripts.prepare_llm_prompts \
  --concepts data/test_concepts.yaml \
  --task-file data/edit_mode_tasks.yaml \
  --output data/edit_mode_llm_prompts.yaml \
  --env-file configs/.env \
  --lang en \
  --base-prompt-type raw \
  --max-chars 480
```

During baseline runs, `llm_expanded` only reads `data/edit_mode_llm_prompts.yaml`; it does not call an LLM online.

Runtime prompt handling is intentionally simple: `raw`, `expanded`, and `structured` are sent to models exactly as their prompt builders return them. The task metadata (`task_id`, `edit_mode`, `source_state`) is recorded in `progress.csv` for analysis, but it is not automatically wrapped around those prompts. `llm_expanded` is also used as a final offline prompt and is not wrapped again.

The script iterates over every combination of `TASKS × MODELS × PROMPT_TYPES`. Each run writes to:

```text
OUTPUT_ROOT / model / prompt_type
```

For example, the default task writes Step raw outputs to:

```text
results/edit_mode_smoke/step/raw
```

The mapped S01-S12 coverage tasks are already included inside `data/edit_mode_tasks.yaml`, so the launcher only needs the unified `--task-file` path. `data/source_faces_12_mapping.yaml` is kept as a human-readable mapping reference.

### Resume behavior

`scripts/run_baseline_test.py` resumes automatically. A job is skipped if either:

1. `progress.csv` contains the job with `status=ok`; or
2. the expected output image file already exists and is non-empty.

Failed rows such as StepFun `429` rate-limit errors are not treated as done, so rerunning the same script will retry them.
