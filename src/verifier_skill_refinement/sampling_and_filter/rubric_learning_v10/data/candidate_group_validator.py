"""Schema and leakage checks for same-source candidate groups."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import List, Mapping, Sequence

GROUP_FIELDS = ("group_id", "split", "source_uid", "src_path", "instruction", "candidates")


def validate_candidate_group(
    group: Mapping,
    expected_split: str | None = None,
    require_labels: bool = False,
    check_paths: bool = False,
    path_base: str | Path | None = None,
) -> List[str]:
    """Return human-readable validation errors for one candidate group.

    ``require_labels`` is enabled for supervised training/evaluation manifests;
    inference manifests may keep preference labels private and disable it.
    Image existence is opt-in so schema validation can run before assets are
    mounted on a worker.
    """
    if not isinstance(group, Mapping):
        return [f"entry must be a JSON object, got {type(group).__name__}"]

    errors: List[str] = []
    gid = group.get("group_id", "<missing>")
    prefix = f"group {gid!r}"

    for field in GROUP_FIELDS:
        if field not in group:
            errors.append(f"{prefix}: missing field {field!r}")

    for field in ("group_id", "source_uid", "src_path", "instruction"):
        value = group.get(field)
        if field in group and (not isinstance(value, str) or not value.strip()):
            errors.append(f"{prefix}: {field} must be a non-empty string")

    split = group.get("split")
    if "split" in group:
        if split not in ("train", "test"):
            errors.append(f"{prefix}: split must be 'train' or 'test' (got {split!r})")
        elif expected_split is not None and split != expected_split:
            errors.append(f"{prefix}: expected split {expected_split!r}, got {split!r}")

    def _resolve(value: str) -> Path:
        path = Path(value)
        if not path.is_absolute() and path_base is not None:
            return Path(path_base) / path
        return path

    if check_paths and isinstance(group.get("src_path"), str):
        if not _resolve(group["src_path"]).exists():
            errors.append(f"{prefix}: source image does not exist: {group['src_path']}")

    candidates = group.get("candidates")
    if "candidates" in group and not isinstance(candidates, list):
        errors.append(f"{prefix}: candidates must be a list")
    elif isinstance(candidates, list):
        if len(candidates) < 2:
            errors.append(f"{prefix}: candidates must contain at least two entries")

        seen_ids: List[str] = []
        ranks: List[int] = []
        winner_ranks: List[int] = []
        winners = 0
        for index, candidate in enumerate(candidates):
            cprefix = f"{prefix} candidate[{index}]"
            if not isinstance(candidate, Mapping):
                errors.append(f"{cprefix}: must be a JSON object")
                continue

            cid = candidate.get("candidate_id")
            if not isinstance(cid, str) or not cid.strip():
                errors.append(f"{cprefix}: candidate_id must be a non-empty string")
            else:
                seen_ids.append(cid)

            tgt = candidate.get("tgt_path")
            if not isinstance(tgt, str) or not tgt.strip():
                errors.append(f"{cprefix}: tgt_path must be a non-empty string")
            elif check_paths and not _resolve(tgt).exists():
                errors.append(f"{cprefix}: target image does not exist: {tgt}")

            for field in ("source_uid", "src_path", "instruction"):
                if field in candidate and candidate[field] != group.get(field):
                    errors.append(f"{cprefix}: {field} conflicts with group value")

            rank = candidate.get("preference_rank")
            valid_rank = None
            if rank is not None:
                if isinstance(rank, bool) or not isinstance(rank, int) or rank < 1:
                    errors.append(f"{cprefix}: preference_rank must be a positive integer")
                else:
                    valid_rank = rank
                    ranks.append(rank)
            elif require_labels:
                errors.append(f"{cprefix}: preference_rank is required for labelled data")

            is_winner = candidate.get("is_winner")
            if is_winner is not None:
                if not isinstance(is_winner, bool):
                    errors.append(f"{cprefix}: is_winner must be boolean")
                elif is_winner:
                    winners += 1
                    if valid_rank is not None:
                        winner_ranks.append(valid_rank)
            elif require_labels:
                errors.append(f"{cprefix}: is_winner is required for labelled data")

        if len(seen_ids) != len(set(seen_ids)):
            errors.append(f"{prefix}: candidate_id values must be unique")

        # The winner must be the best-ranked candidate, otherwise the label set
        # is self-contradictory and top-1 accuracy would be measured against a
        # target the ranking itself disagrees with.
        if ranks and winner_ranks and min(winner_ranks) != min(ranks):
            errors.append(f"{prefix}: is_winner must have the best preference_rank")

        if require_labels:
            if ranks and 1 not in ranks:
                errors.append(f"{prefix}: at least one candidate must have preference_rank=1")
            if winners != 1:
                errors.append(f"{prefix}: exactly one candidate must have is_winner=true")

    return errors


def load_candidate_groups(path: str | Path) -> List[dict]:
    """Load JSONL groups, raising with line context for malformed input."""
    groups: List[dict] = []
    with open(path) as handle:
        for lineno, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                groups.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
    return groups


def validate_manifests(
    train_groups: Sequence[Mapping],
    test_groups: Sequence[Mapping],
    require_labels: bool = False,
    train_require_labels: bool | None = None,
    test_require_labels: bool | None = None,
    check_paths: bool = False,
    train_path_base: str | Path | None = None,
    test_path_base: str | Path | None = None,
) -> List[str]:
    """Validate both splits and reject group/source leakage."""
    errors: List[str] = []

    if train_require_labels is None:
        train_require_labels = require_labels
    if test_require_labels is None:
        test_require_labels = require_labels

    for groups, split, needs_labels, base in (
        (train_groups, "train", train_require_labels, train_path_base),
        (test_groups, "test", test_require_labels, test_path_base),
    ):
        for group in groups:
            errors.extend(validate_candidate_group(
                group,
                expected_split=split,
                require_labels=needs_labels,
                check_paths=check_paths,
                path_base=base,
            ))

    train_ids = {g.get("group_id") for g in train_groups if isinstance(g, Mapping)}
    for group in test_groups:
        if isinstance(group, Mapping) and group.get("group_id") in train_ids:
            errors.append(f"duplicate group_id {group.get('group_id')!r} in train and test")

    # A source image reused across the split would let the judge see the same
    # scene in training and evaluation, so the split must be by source.
    train_sources = {g.get("source_uid") for g in train_groups if isinstance(g, Mapping)}
    for group in test_groups:
        if isinstance(group, Mapping) and group.get("source_uid") in train_sources:
            errors.append(
                f"source_uid {group.get('source_uid')!r} leaks across train/test "
                f"({group.get('group_id')!r})"
            )

    return errors


def _summarise(label: str, groups: list) -> None:
    n_cands = sum(len(g["candidates"]) for g in groups)
    sources = {g["source_uid"] for g in groups}
    # Counted separately: if source_uid were set to the per-record uid it would
    # look unique per group while the underlying image repeated, silently
    # disabling the train/test leakage check.
    images = {g.get("real_image_ref") for g in groups if g.get("real_image_ref")}
    sizes = Counter(len(g["candidates"]) for g in groups)
    labelled = sum(
        1 for g in groups
        if any(c.get("preference_rank") is not None for c in g["candidates"])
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
    parser.add_argument("manifest", type=Path, nargs="?")
    parser.add_argument("--train", type=Path)
    parser.add_argument("--test", type=Path)
    parser.add_argument("--require-labels", action="store_true")
    parser.add_argument("--skip-path-check", action="store_true")
    args = parser.parse_args(argv)
    if not args.manifest and not (args.train or args.test):
        parser.error("pass a manifest, or --train/--test")
    if args.manifest and (args.train or args.test):
        parser.error("pass either a single manifest or --train/--test, not both")

    check_paths = not args.skip_path_check
    if args.manifest:
        groups = load_candidate_groups(args.manifest)
        errors = [error for group in groups for error in validate_candidate_group(
            group, require_labels=args.require_labels, check_paths=check_paths,
        )]
        summaries = [(args.manifest, groups)]
    else:
        train = load_candidate_groups(args.train) if args.train else []
        test = load_candidate_groups(args.test) if args.test else []
        errors = validate_manifests(train, test, require_labels=args.require_labels, check_paths=check_paths)
        summaries = [(path, groups) for path, groups in ((args.train, train), (args.test, test)) if path]
    if errors:
        print(f"FAILED with {len(errors)} error(s):", file=sys.stderr)
        print("\n".join(errors), file=sys.stderr)
        return 1
    for path, groups in summaries:
        _summarise(str(path), groups)
    print("OK: manifest(s) valid" + ("" if check_paths else " (image existence not checked)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
