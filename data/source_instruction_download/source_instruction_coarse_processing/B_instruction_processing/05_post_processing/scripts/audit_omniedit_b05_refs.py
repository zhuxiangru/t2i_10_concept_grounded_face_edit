"""Audit every official OmniEdit Original B/05 image reference."""

import json
from pathlib import Path
import tempfile


HERE = Path(__file__).resolve().parent
MODULE = HERE.parent
PROJECT = HERE.parents[5]
DOWNLOAD = PROJECT / "data/source_image_download/omniedit_original_download"
OFFICIAL_OUTPUT = MODULE / "outputs/00_resolve_local_path/omniedit_original"
AUDIT_DIR = MODULE / "outputs/00_resolve_local_path/omniedit_ref_audit"
NEW_ROOT = str(DOWNLOAD)
BRANCHES = ("original", "complex", "rewrite")


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def stage_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        stream.flush()
    return temporary


def publish(staged):
    for temporary, destination in staged:
        temporary.replace(destination)


def main():
    links = {}
    for link in read_jsonl(DOWNLOAD / "outputs/manifests/omniedit_original/real_image_links.jsonl"):
        uid = link["gie_uid"]
        if uid in links:
            raise ValueError("Duplicate official link UID: " + uid)
        links[uid] = link

    pairs = {}
    for pair in read_jsonl(DOWNLOAD / "outputs/manifests/omniedit_original/omniedit_pairs.jsonl"):
        pairs[pair["omni_edit_id"]] = pair

    excluded = {}
    for item in read_jsonl(DOWNLOAD / "data/omniedit/manifests/excluded_cases.jsonl"):
        excluded[item["gie_uid"]] = {
            "omni_edit_id": item["omni_edit_id"],
            "reason": item["exclusion_reason"],
        }

    output_files = [OFFICIAL_OUTPUT / branch / "hc_labeled.jsonl" for branch in BRANCHES]
    total_rows = 0
    seen_uids = set()
    pair_file_status = {}
    category_counts = {str(i): 0 for i in range(1, 6)}
    audit_rows = []
    staged_reports = []

    try:
        for source in output_files:
            for record in read_jsonl(source):
                total_rows += 1
                uid = record["uid"]
                if uid in seen_uids:
                    raise ValueError("Duplicate UID in official B/05: " + uid)
                seen_uids.add(uid)
                old_ref = record.get("real_image_ref")
                link = links.get(uid)
                original_side_paths = record.get("real_image_ref_info") or {}

                if link is None:
                    exclusion = excluded.get(uid)
                    if exclusion and exclusion["omni_edit_id"] == record.get("omni_edit_id"):
                        category = 3
                        new_ref = None
                        evidence = {
                            "omni_edit_id": exclusion["omni_edit_id"],
                            "exclusion_reason": exclusion["reason"],
                            "manifest": "data/omniedit/manifests/excluded_cases.jsonl",
                        }
                    else:
                        category = 5
                        new_ref = None
                        evidence = {"reason": "UID/OmniEdit ID is not mapped by official links or exclusions"}
                    src_image_path = original_side_paths.get("src_path")
                    tgt_image_path = original_side_paths.get("tgt_path")
                else:
                    pair = pairs.get(link["omni_edit_id"])
                    if pair is None or pair.get("status") != "complete":
                        category = 5
                        pair = None
                    else:
                        category = 1

                    expected = {"src": link["src_path"], "tgt": link["tgt_path"]}
                    side_sizes = {}
                    side_valid = {}
                    for side in ("src", "tgt"):
                        pair_side = (pair or {}).get("sides", {}).get(side) or {}
                        manifest_path = pair_side.get("path")
                        path = DOWNLOAD / expected[side]
                        valid = (
                            manifest_path == expected[side]
                            and path.is_file()
                            and path.stat().st_size == pair_side.get("bytes")
                        )
                        side_valid[side] = valid
                        side_sizes[side] = {
                            "expected_bytes": pair_side.get("bytes"),
                            "actual_bytes": path.stat().st_size if path.is_file() else None,
                            "path_matches_pair_manifest": manifest_path == expected[side],
                            "exists_and_size_matches": valid,
                        }
                    if not all(side_valid.values()):
                        category = 4

                    side = link["real_image_side"]
                    canonical_ref = expected.get(side)
                    refs_match = (
                        record.get("omni_edit_id") == link["omni_edit_id"]
                        and record.get("official_task") == link["official_task"]
                        and record.get("real_image_side") == side
                        and old_ref == canonical_ref
                        and original_side_paths.get("src_path") == expected["src"]
                        and original_side_paths.get("tgt_path") == expected["tgt"]
                    )
                    if category != 4 and not refs_match:
                        category = 2
                    new_ref = canonical_ref if side_valid.get(side, False) else None
                    src_image_path = expected["src"]
                    tgt_image_path = expected["tgt"]
                    evidence = {
                        "omni_edit_id": link["omni_edit_id"],
                        "official_task": link["official_task"],
                        "selected_side": side,
                        "selection_basis": link["selection_basis"],
                        "pair_manifest": "outputs/manifests/omniedit_original/omniedit_pairs.jsonl",
                        "side_files": side_sizes,
                    }

                category_counts[str(category)] += 1
                audit_rows.append(
                    {
                        "uid": uid,
                        "branch": source.parent.name,
                        "classification": category,
                        "old_ref_image_path": old_ref,
                        "src_image_path": src_image_path,
                        "tgt_image_path": tgt_image_path,
                        "new_ref_image_path": new_ref,
                        "evidence": evidence,
                    }
                )

        if total_rows != 228278 or len(links) != 228278 or len(pairs) != 186406:
            raise ValueError(
                f"Unexpected official scope: rows={total_rows}, links={len(links)}, pairs={len(pairs)}"
            )
        if seen_uids != set(links):
            raise ValueError(
                f"Official B/05/link UID mismatch: missing={len(set(links)-seen_uids)}, "
                f"extra={len(seen_uids-set(links))}"
            )

        audit_path = AUDIT_DIR / "records.jsonl"
        staged_reports.append((stage_jsonl(audit_path, audit_rows), audit_path))
        publish(staged_reports)

        summary = {
            "dataset": "omniedit_original",
            "b05_records": total_rows,
            "unique_official_pairs": len(pairs),
            "classification_counts": category_counts,
            "excluded_uids_in_official_b05": category_counts["3"],
            "reference_policy": "ref_image_path equals the official selected SRC/TGT path; excluded or unresolved refs are null; both official side paths are retained",
            "validation": "UID/task/ID/side/path matched to official links; both side paths checked against pair manifest and filesystem byte sizes",
            "migration_integrity_evidence": "migration report confirms same-filesystem rename and unchanged image bytes; official run summary reports 400459066316 verified bytes and zero incomplete pairs",
            "b05_output_modified": False,
        }
        summary_path = AUDIT_DIR / "summary.json"
        temporary = stage_jsonl(summary_path.with_suffix(".json"), [summary])
        temporary.replace(summary_path)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    except Exception:
        for temporary, _ in staged_reports:
            temporary.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    main()
