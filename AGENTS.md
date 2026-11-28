# Repository Guidelines

## Project Structure & Module Organization

This directory is a workspace containing projects under `work/`; it is not itself a Git repository. Run Git commands inside the project being changed.

The face-editing project is `work/t2i_10_concept_grounded_face_edit/`. Paths below are relative to that project:

- `src/dataset_collection/`: image filtering, instruction matching, target generation, and augmentation.
- `src/verifier_skill_refinement/sampling_and_filter/`: versioned verifier implementations, including `rubric_learning_v10/`.
- `data/`: datasets plus maintained download, parsing, sampling, and annotation code. Do not treat the entire directory as generated content.
- `docs/`: research notes and configuration guidance; module directories contain additional READMEs and tests.

Other projects, including `HumanCentricEdit/`, have separate layouts; consult their documentation before editing.

## Build, Test, and Development Commands

From the face-editing project root:

- `python -m pip install -r requirements.txt`: install the listed Python dependencies; consult module documentation for additional requirements.
- `git submodule update --init --recursive`: fetch the third-party image-editing dependency.

From `src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/`:

- `bash scripts/run_one_sample.sh`: run evaluation after configuring paths, models, thresholds, and a single sample ID.
- `bash scripts/generate_report.sh --input /path/to/result.json --candidate-index 0 --output report.html`: render a candidate report.

There is no shared workspace build command.

## Coding Style & Naming Conventions

Follow adjacent Python code: four-space indentation, `snake_case` functions and modules, `PascalCase` classes, and type annotations where practical. Preserve numbered pipeline stages and versioned directories. Older verifiers may still have active callers. No project-wide formatter or lint configuration was found; avoid unrelated formatting changes.

## Testing Guidelines

Validation is module-specific; no central test framework or coverage threshold is documented. Follow existing `test_*.py` naming. From `rubric_learning_v9/`, `python tests/test_single_case.py` provides a documented smoke check. V10 modules expose manual `test()` examples. Configure local inputs first: model-backed checks send real API requests. Record the sample, command, and observed result when reporting validation.

## Commit & Pull Request Guidelines

History includes `fix:` and `feat:` subjects with phase identifiers. Use concise, descriptive subjects and retain phase identifiers when relevant. In pull requests, describe the affected module, behavior change, validation, and related issues; include report screenshots for visual changes.

## Security & Configuration

Copy module-local `config.example.py` and `model_registry.example.py` templates for credentials. Keep secrets, downloaded datasets, generated images, weights, and outputs out of commits. Follow `docs/GIT_SYNC.md` and review staged files before committing.
