"""Build a self-contained HTML page for pairwise candidate annotation.

The page embeds the candidate manifest but not image bytes.  Open it directly
for ``file://`` image URLs, or serve it with ``pairwise_annotation_server`` so
the server can proxy the absolute source/target paths.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from rubric_learning_v7.validators.candidate_group_validator import (
    load_candidate_groups,
    validate_candidate_group,
)


HERE = Path(__file__).resolve().parents[1]
TEMPLATE = HERE / "annotation" / "pairwise_annotate.html"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skip-path-check", action="store_true")
    args = parser.parse_args(argv)

    groups = load_candidate_groups(args.manifest)
    errors = []
    for group in groups:
        errors.extend(validate_candidate_group(
            group,
            require_labels=False,
            check_paths=not args.skip_path_check,
        ))
    if errors:
        parser.error("invalid manifest:\n" + "\n".join(errors[:20]))

    data = json.dumps(groups, ensure_ascii=True, separators=(",", ":"))
    # A literal closing script tag would terminate the inline data block.
    data = data.replace("<", "\\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    marker = "__PAIRWISE_DATA__"
    if marker not in template:
        parser.error(f"template does not contain {marker}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(template.replace(marker, data), encoding="utf-8")
    print(f"groups: {len(groups)}")
    print(f"candidate images: {sum(len(g.get('candidates') or []) for g in groups)}")
    print(f"wrote: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
