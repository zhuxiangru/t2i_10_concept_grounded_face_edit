"""Validate candidate-group manifests before spending MLLM budget on them.

Cheap pre-flight for `run_candidate_groups`: a manifest with a missing image or
a duplicate candidate_id fails thousands of calls in, after the budget is gone.

With two manifests it also enforces the split rule: `source_uid` must not
appear in both train and test.  Several groups share a source image, so
splitting by group would leak the same scene across the split.

Usage:
    python -m rubric_learning_v7.scripts.validate_candidate_groups \
        rubric_learning_v7/data/candidate_groups_all.jsonl

    python -m rubric_learning_v7.scripts.validate_candidate_groups \
        --train train.jsonl --test test.jsonl --require-labels
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rubric_learning_v7.validators.candidate_group_validator import (
    load_candidate_groups,
    validate_candidate_group,
    validate_manifests,
)


def _summarise(label: str, groups: list) -> None:
    n_cands = sum(len(g.get("candidates") or []) for g in groups)
    sources = {g.get("source_uid") for g in groups}
    # Counted separately: if source_uid were set to the per-record uid it would
    # look unique per group while the underlying image repeated, silently
    # disabling the train/test leakage check.
    images = {g.get("real_image_ref") for g in groups if g.get("real_image_ref")}
    sizes = Counter(len(g.get("candidates") or []) for g in groups)
    labelled = sum(
        1 for g in groups
        if any(c.get("preference_rank") is not None for c in g.get("candidates") or [])
    )
    print(f"{label}:")
    print(f"  groups:               {len(groups)}")
    print(f"  candidate images:     {n_cands}")
    print(f"  unique source_uid:    {len(sources)}")
    if images:
        print(f"  unique source images: {len(images)}")
        if len(images) != len(sources):
            print(f"    WARNING: source_uid is not the image identity "
                  f"({len(sources)} uids vs {len(images)} images) -- the "
                  f"train/test leakage check would not catch a repeated image")
    print(f"  group sizes:          {dict(sorted(sizes.items()))}")
    print(f"  groups with labels:   {labelled}/{len(groups)}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, nargs="?",
                        help="validate a single manifest")
    parser.add_argument("--train", type=Path, default=None)
    parser.add_argument("--test", type=Path, default=None)
    parser.add_argument("--require-labels", action="store_true",
                        help="require preference_rank/is_winner on every candidate")
    parser.add_argument("--skip-path-check", action="store_true",
                        help="skip image existence checks (schema only)")
    args = parser.parse_args(argv)

    if not args.manifest and not (args.train or args.test):
        parser.error("pass a manifest, or --train/--test")
    if args.manifest and (args.train or args.test):
        parser.error("pass either a single manifest or --train/--test, not both")

    check_paths = not args.skip_path_check
    errors: list = []

    if args.manifest:
        groups = load_candidate_groups(args.manifest)
        for group in groups:
            errors.extend(validate_candidate_group(
                group,
                require_labels=args.require_labels,
                check_paths=check_paths,
            ))
        _summarise(str(args.manifest), groups)
    else:
        train = load_candidate_groups(args.train) if args.train else []
        test = load_candidate_groups(args.test) if args.test else []
        errors.extend(validate_manifests(
            train, test,
            require_labels=args.require_labels,
            check_paths=check_paths,
        ))
        if args.train:
            _summarise(str(args.train), train)
        if args.test:
            _summarise(str(args.test), test)

    print()
    if errors:
        print(f"FAILED with {len(errors)} error(s):", file=sys.stderr)
        for error in errors:
            print(f"  {error}", file=sys.stderr)
        return 1

    print("OK: manifest(s) valid"
          + ("" if check_paths else " (image existence not checked)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())