"""Build OmniEdit Original B/05 using the required official download-scope index.

The real_image_links JSONL is authoritative for the included UID set and for
each row's official image paths and selected side. It is not an optional cache.
"""

import argparse
from collections import Counter
import json
from pathlib import Path


BRANCHES = ("original", "rewrite", "complex")


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".partial")
    with temporary.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)


def enrich(record, link, image_root):
    side_paths = {"src": link["src_path"], "tgt": link["tgt_path"]}
    selected_side = link["real_image_side"]
    selected_ref = side_paths[selected_side]
    if link["real_image_ref"] != selected_ref:
        raise ValueError(f"selected reference/side mismatch: {record['uid']}")

    for side, ref in side_paths.items():
        path = image_root / ref
        if not path.is_file():
            raise FileNotFoundError(f"official {side} image missing: {path}")

    row = dict(record)
    row.update(
        {
            "omni_edit_id": link["omni_edit_id"],
            "official_task": link["official_task"],
            "src_image_path": side_paths["src"],
            "tgt_image_path": side_paths["tgt"],
            "ref_image_path": selected_ref,
            "real_image_ref": selected_ref,
            "real_image_side": selected_side,
            "instruction_pair_status": link["instruction_pair_status"],
            "real_image_ref_info": {
                "src_path": side_paths["src"],
                "tgt_path": side_paths["tgt"],
                "selection_basis": link["selection_basis"],
                "category_for_real_image_rule": link[
                    "category_for_real_image_rule"
                ],
                "category_status": link["category_status"],
            },
            "c05_input_image_root": str(image_root),
            "c05_input_image_root_relative_ref": True,
        }
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, required=True)
    parser.add_argument(
        "--links-file",
        type=Path,
        required=True,
        help=(
            "required official real_image_links.jsonl; defines B/05 download-scope "
            "UIDs and the official image paths/sides"
        ),
    )
    parser.add_argument("--image-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()

    image_root = args.image_root.resolve()
    if not args.links_file.is_file():
        raise FileNotFoundError(
            "required official download-scope/image-reference index is missing: "
            f"{args.links_file}"
        )
    links = {}
    for link in read_jsonl(args.links_file):
        uid = link["gie_uid"]
        if uid in links:
            raise ValueError(f"duplicate official link UID: {uid}")
        links[uid] = link
    if not links:
        raise ValueError(
            "required official download-scope/image-reference index is empty: "
            f"{args.links_file}"
        )

    excluded_file = image_root / "data/omniedit/manifests/excluded_cases.jsonl"
    excluded = {row["gie_uid"] for row in read_jsonl(excluded_file)}
    counts = Counter()
    matched = set()
    seen = set()

    for branch in BRANCHES:
        input_file = args.input_root / branch / "hc_labeled.jsonl"
        output_rows = []
        for record in read_jsonl(input_file):
            uid = record["uid"]
            if uid in seen:
                raise ValueError(f"duplicate B/04 UID: {uid}")
            seen.add(uid)
            counts["input_records"] += 1

            link = links.get(uid)
            if link is None:
                if uid in excluded:
                    counts["excluded_by_download_plan"] += 1
                elif (record.get("label") or {}).get("is_human_centric") is not True:
                    counts["not_human_centric"] += 1
                else:
                    counts["no_official_link_unclassified"] += 1
                continue

            if Path(record["src_image_ref"]).stem != link["omni_edit_id"]:
                raise ValueError(f"source image ID mismatch: {uid}")
            if any(Path(ref).stem != link["omni_edit_id"] for ref in record["tgt_image_ref"]):
                raise ValueError(f"target image ID mismatch: {uid}")
            output_rows.append(enrich(record, link, image_root))
            matched.add(uid)
            counts["linked_records"] += 1
            counts[f"linked_{branch}"] += 1

        write_jsonl(args.output_root / branch / "hc_labeled.jsonl", output_rows)

    missing = sorted(set(links) - matched)
    summary = {
        "input_root": str(args.input_root),
        "links_file": str(args.links_file),
        "image_root": str(image_root),
        "output_root": str(args.output_root),
        "records": dict(counts),
        "links_without_b04_record": len(missing),
        "excluded_manifest": str(excluded_file),
        "unlinked_records_are_filtered_by_official_download_scope": True,
    }
    summary_path = args.output_root / "summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if missing:
        raise RuntimeError(f"{len(missing)} official links have no B/04 record")
    if counts["no_official_link_unclassified"]:
        raise RuntimeError(
            f"{counts['no_official_link_unclassified']} human-centric records have no link or exclusion"
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
