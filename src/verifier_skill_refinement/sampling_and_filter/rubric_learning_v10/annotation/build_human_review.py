"""Build a portable, model-free click annotation package from candidate groups.

Only raw images and instructions enter the first pass. Existing model labels,
rankings, and check results are deliberately not copied into the page payload.
Original images are copied byte-for-byte. Optional auxiliary views are generated
for the second pass, after the reviewer records an initial judgment.
Run with ``PYTHONPATH=rubric_learning_v10 python -m annotation.build_human_review``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
from urllib.parse import quote

from PIL import Image

from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator

HERE = Path(__file__).resolve().parent
VERSION = "human-review-v1"


def _build_tool_views(group: dict, candidate: dict, output: Path, image_format: str) -> None:
    """Generate and verify six views before publishing the review package."""
    identity = json.dumps([group["group_id"], candidate["candidate_id"]], ensure_ascii=False, separators=(",", ":"))
    directory = output / "auxiliary_images" / quote(identity, safe="")
    generator = AuxiliaryImageGenerator(group["source"]["path"], candidate["target"]["path"],
                                        directory, image_format=image_format)
    paths = generator.generate_six_auxiliary_images()
    views = []
    for raw_path in paths:
        path = Path(raw_path)
        # Verify the stored bytes before publishing the package and its URLs.
        # Real black output is valid; pixel intensity is never an availability test.
        with Image.open(path) as image:
            image.load()
            if image.format.lower() != image_format or list(image.size) != group["source"]["size"]:
                raise ValueError(f"unexpected human tool format or size: {path}")
        views.append({
            "name": path.stem, "status": "success",
            "target_resized": group["source"]["size"] != candidate["target"]["size"],
            "format": image_format,
            "jpeg_quality": 90 if image_format == "jpeg" else None,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "url": quote(str(path.relative_to(output)), safe="/"),
        })
    candidate["tools"] = views


def _read_groups(path: Path) -> list[dict]:
    """Accept the existing JSONL group inventory or one/list of JSON groups."""
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".jsonl":
        groups = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        value = json.loads(text)
        groups = value if isinstance(value, list) else [value]
    if not groups or not all(isinstance(g, dict) for g in groups):
        raise ValueError("expected non-empty candidate groups")
    return groups


def build_review(manifest: Path, output: Path, *, holdout_fraction: float = .2,
                 seed: str = "human-review-v1", include_tools: bool = False,
                 tool_format: str = "jpeg") -> dict:
    """Validate first, then build a new directory; never overwrite annotations.

    Splits use connected groups sharing source identity or image bytes. This
    keeps all candidates of a case together and also prevents a reused source
    from appearing in both calibration and evaluation. The split is a proposal,
    not evidence that this small inventory represents production quality.
    """
    if not math.isfinite(holdout_fraction) or not 0 < holdout_fraction < 1:
        raise ValueError("holdout_fraction must be between 0 and 1")
    if tool_format not in {"jpeg", "png"}:
        raise ValueError("tool_format must be jpeg or png")
    manifest, output = Path(manifest).resolve(), Path(output).resolve()
    if output.exists():
        raise ValueError(f"output already exists; choose a new directory: {output}")
    assets, groups, ids = {}, [], set()

    def asset(raw: str) -> dict:
        """Decode each original and retain its exact bytes/hash for attribution."""
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("image path must be a non-empty string")
        path = Path(raw).expanduser()
        path = (manifest.parent / path).resolve() if not path.is_absolute() else path.resolve()
        if path in assets:
            return assets[path]
        data = path.read_bytes()
        with Image.open(path) as im:
            fmt, size = im.format.lower(), list(im.size)
            im.load()
        if fmt not in {"jpeg", "png"}:
            raise ValueError(f"only JPEG/PNG originals supported: {path}")
        digest = hashlib.sha256(data).hexdigest()
        assets[path] = {"path": str(path), "url": f"images/{digest}.{'jpg' if fmt == 'jpeg' else 'png'}",
                        "sha256": digest, "format": fmt, "size": size}
        return assets[path]

    for group in _read_groups(manifest):
        gid, instruction = group.get("group_id"), group.get("instruction")
        if not isinstance(gid, str) or not gid.strip() or gid in ids:
            raise ValueError("group_id must be non-empty and unique")
        if not isinstance(instruction, str) or not instruction.strip():
            raise ValueError(f"missing instruction: {gid}")
        ids.add(gid)
        candidates = group.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ValueError(f"missing candidates: {gid}")
        source = asset(group.get("src_path"))
        clean = {"group_id": gid, "instruction": instruction, "source": source,
                 "source_uid": group.get("source_uid") or source["sha256"], "candidates": []}
        seen = set()
        for candidate in candidates:
            cid = candidate.get("candidate_id")
            if not isinstance(cid, str) or not cid.strip() or cid in seen:
                raise ValueError(f"candidate_id must be non-empty and unique within {gid}")
            seen.add(cid)
            # Whitelist only identifying metadata: no model conclusions enter
            # the human ground-truth page, even for an already-scored input.
            clean["candidates"].append({"candidate_id": cid, "target": asset(candidate.get("tgt_path"))})
        groups.append(clean)

    # Merge overlapping source identifiers/hashes before choosing any split.
    clusters = []
    for group in groups:
        tokens = {("uid", str(group["source_uid"])), ("sha256", group["source"]["sha256"])}
        members = [group]
        remaining = []
        for keys, values in clusters:
            if keys & tokens:
                tokens |= keys
                members += values
            else:
                remaining.append((keys, values))
        clusters = remaining + [(tokens, members)]
    # Components may have joined through an alias; repeat until transitive
    # overlaps are exhausted rather than splitting related sources by accident.
    changed = True
    while changed:
        changed = False
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                if clusters[i][0] & clusters[j][0]:
                    clusters[i][0].update(clusters[j][0])
                    clusters[i][1].extend(clusters[j][1])
                    clusters.pop(j)
                    changed = True
                    break
            if changed:
                break
    clusters.sort(key=lambda c: hashlib.sha256((seed + json.dumps(sorted(c[0]))).encode()).hexdigest())
    count = max(1, min(len(clusters) - 1, round(len(clusters) * holdout_fraction))) if len(clusters) > 1 else 0
    for index, (_, members) in enumerate(clusters):
        for group in members:
            group["review_split"] = "holdout" if index < count else "calibration"
    payload = {"version": VERSION, "manifest_path": str(manifest), "groups": groups,
               "display": {"max_frame_css_px": 480, "initial_zoom": 1},
               "split": {"seed": seed, "holdout_fraction": holdout_fraction,
                         "source_clusters": len(clusters), "holdout_clusters": count},
               "evidence_policy": "raw_originals_only; no tools or Judge conclusions in first pass"}
    output.mkdir(parents=True, exist_ok=False)
    (output / "images").mkdir()
    for path, entry in assets.items():
        target = output / entry["url"]
        if not target.exists():
            shutil.copyfile(path, target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"source changed during build: {path}")
    for group in groups:
        for candidate in group["candidates"]:
            if include_tools:
                _build_tool_views(group, candidate, output, tool_format)
        print(f"prepared {group['group_id']} ({len(group['candidates'])} candidates)", flush=True)
    # Include tool bytes/identities to avoid restoring labels onto other views.
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    payload["dataset_signature"] = hashlib.sha256(canonical.encode()).hexdigest()
    (output / "dataset.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    template = (HERE / "human_review.html").read_text(encoding="utf-8")
    if template.count("__HUMAN_DATA__") != 1:
        raise ValueError("expected one dataset marker")
    # Escape script terminators in externally supplied instructions/identifiers.
    embedded = json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")
    (output / "index.html").write_text(template.replace("__HUMAN_DATA__", embedded), encoding="utf-8")
    for name in ("human_review.js", "human_review.css"):
        shutil.copyfile(HERE / name, output / name)
    return payload


def main(argv=None):
    """CLI takes an explicit inventory and new output directory; no inference."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--holdout-fraction", type=float, default=.2)
    parser.add_argument("--seed", default=VERSION)
    parser.add_argument("--include-tools", action="store_true", help="generate all six tools for human review, no models")
    parser.add_argument("--tool-format", choices=["jpeg", "png"], default="jpeg")
    args = parser.parse_args(argv)
    data = build_review(args.manifest, args.output, holdout_fraction=args.holdout_fraction,
                        seed=args.seed, include_tools=args.include_tools, tool_format=args.tool_format)
    print(json.dumps({"page": str(args.output.resolve() / "index.html"), "cases": len(data["groups"]),
                      "candidates": sum(len(g["candidates"]) for g in data["groups"]),
                      "holdout_cases": sum(g["review_split"] == "holdout" for g in data["groups"]),
                      "signature": data["dataset_signature"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
