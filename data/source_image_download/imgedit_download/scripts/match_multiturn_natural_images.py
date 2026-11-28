#!/usr/bin/env python3
"""Find multi-turn ImgEdit records whose images match active natural-image references."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"
ARCHIVED_OUTPUTS = ROOT / "archive/outputs"
ARCHIVED_RECORDS = ROOT / "archive/processed_records/B05/00_resolve_local_path"
DESTINATION = ROOT / "archive/processed_records/traceable_multiturn"
SELECTION = ROOT / "data/multiturn_traceable_selection.jsonl"
REPORT = ROOT / "data/multiturn_traceable_report.json"
RECEIPTS = ROOT / "logs/image_pairs"
TARGET_SUBSETS = ("content_memory", "content_understanding", "version_backtracking")
SOURCE_REFERENCE_SUBSETS = {
    "action", "adjust_canny", "background", "remove", "replace", "style_transfer",
}


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)


def image_path(ref, archived=False):
    path = Path(ref)
    if len(path.parts) == 2 and path.parts[0] in ("source_images", "target_images"):
        path = Path(path.parts[0]) / "action" / path.parts[1]
    base = ARCHIVED_OUTPUTS if archived else OUTPUTS
    return base / path


def physical_ref(ref):
    path = Path(ref)
    if len(path.parts) == 2 and path.parts[0] in ("source_images", "target_images"):
        path = Path(path.parts[0]) / "action" / path.parts[1]
    return str(path)


def receipt_indexes():
    by_hash = defaultdict(list)
    candidate_receipts = {}
    for receipt_path in sorted(RECEIPTS.glob("*.images.json")):
        name = receipt_path.name
        if not name.startswith((
            "action_part", "results_add", "results_adjust_canny", "results_background",
            "results_remove", "results_replace", "results_style_transfer",
            "results_content_memory", "results_content_understanding", "results_version_backtracking",
        )):
            continue
        entries = json.loads(receipt_path.read_text(encoding="utf-8"))
        for ref, info in entries.items():
            subset = reference_subset(ref)
            if subset:
                digest = bytes.fromhex(info["sha256"])
                by_hash[(info["size"], digest)].append((subset, ref, OUTPUTS / ref, info["size"]))
            elif ref.startswith((
                "source_images/results_content_memory_part2/",
                "target_images/results_content_memory_part2/",
                "source_images/results_content_understanding_part2/",
                "target_images/results_content_understanding_part2/",
                "source_images/results_version_backtracking_part0/",
                "target_images/results_version_backtracking_part0/",
            )):
                candidate_receipts[ref] = info
        print("Indexed receipt", name, len(entries), flush=True)
    return by_hash, candidate_receipts


def reference_subset(ref):
    parts = Path(ref).parts
    if len(parts) < 3:
        return None
    if parts[0] == "target_images" and parts[1].startswith("results_add"):
        return "add"
    if parts[0] != "source_images":
        return None
    directory = parts[1]
    if directory == "action":
        return "action"
    for subset in sorted(SOURCE_REFERENCE_SUBSETS - {"action"}, key=len, reverse=True):
        if directory == subset or directory.startswith("results_" + subset):
            return subset
    return None


def candidate_identity(ref):
    parts = Path(ref).parts
    if len(parts) < 4:
        return None
    directory = parts[1]
    for subset in TARGET_SUBSETS:
        if directory.startswith("results_" + subset + "_"):
            sequence_id = parts[2]
            uid = f"img_{subset}_{directory}_{sequence_id}_origin_0_v0"
            return subset, uid, "src" if parts[0] == "source_images" else "tgt"
    return None


def extract_records(subset, uids):
    source = ARCHIVED_RECORDS / subset / "hc_labeled.jsonl"
    patterns = [f'"uid": "{uid}"' for uid in sorted(uids)]
    if not patterns:
        return {}
    if shutil.which("rg"):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8") as pattern_file:
            pattern_file.write("\n".join(patterns) + "\n")
            pattern_file.flush()
            result = subprocess.run(
                ["rg", "--fixed-strings", "--file", pattern_file.name, str(source)],
                check=False, capture_output=True, text=True,
            )
        if result.returncode not in (0, 1):
            raise RuntimeError("Could not extract selected records: " + result.stderr)
        lines = result.stdout.splitlines()
    else:
        wanted = set(uids)
        lines = [line for line in source.read_text(encoding="utf-8").splitlines()
                 if line.strip() and json.loads(line).get("uid") in wanted]
    records = {}
    for line in lines:
        record = json.loads(line)
        if record["uid"] in uids:
            if record["uid"] in records:
                raise ValueError("Duplicate UID in archived records: " + record["uid"])
            records[record["uid"]] = record
    if set(records) != set(uids):
        raise ValueError("Could not find every matched UID in archived records: " + subset)
    return records


def main():
    references, candidate_receipts = receipt_indexes()
    counts = Counter()
    selections = []
    output_records = defaultdict(list)
    matched = defaultdict(lambda: {"src": [], "tgt": []})
    for ref, receipt in sorted(candidate_receipts.items()):
        identity = candidate_identity(ref)
        if not identity:
            continue
        subset, uid, role = identity
        digest = bytes.fromhex(receipt["sha256"])
        found = matched[(subset, uid)][role]
        known = {(item["subset"], item["reference_ref"], item["candidate_ref"]) for item in found}
        for ref_subset, reference_ref, _, reference_size in references.get((receipt["size"], digest), ()):
            key = (ref_subset, reference_ref, ref)
            if key not in known:
                found.append({
                    "subset": ref_subset,
                    "reference_ref": reference_ref,
                    "candidate_ref": ref,
                    "sha256": digest.hex(),
                    "size": reference_size,
                })
                known.add(key)
    for subset in TARGET_SUBSETS:
        subset_matches = {uid: matches for (which, uid), matches in matched.items()
                          if which == subset and (matches["src"] or matches["tgt"])}
        archived_records = extract_records(subset, set(subset_matches))
        for uid, role_matches in sorted(subset_matches.items()):
            record = archived_records[uid]
            role = "src" if role_matches["src"] else "tgt"
            role_matches[role].sort(key=lambda item: (item["candidate_ref"], item["reference_ref"]))
            selected = dict(record)
            selected["real_image_ref"] = role_matches[role][0]["candidate_ref"]
            representative = role_matches[role][0]
            candidate_path = image_path(selected["real_image_ref"], archived=True)
            reference_path = OUTPUTS / representative["reference_ref"]
            if (not candidate_path.is_file() or not reference_path.is_file() or
                    candidate_path.stat().st_size != representative["size"] or
                    reference_path.stat().st_size != representative["size"]):
                raise ValueError("Selected image is missing or changed size since its download receipt: " + uid)
            match_subsets = sorted({
                item["subset"]
                for matches in role_matches.values()
                for item in matches
            })
            selection = {
                "uid": record["uid"],
                "source_subset": subset,
                "real_image_role": role,
                "real_image_ref": selected["real_image_ref"],
                "matched_subsets": match_subsets,
                "src_matches": role_matches["src"],
                "tgt_matches": role_matches["tgt"],
            }
            selected["provenance_match"] = selection
            selections.append(selection)
            output_records[subset].append(selected)
            counts["matched_records"] += 1
            counts["matched_" + role] += 1
            counts["matched_" + subset] += 1
            for ref_subset in match_subsets:
                counts["matched_reference_" + ref_subset] += 1
        print("Matched", subset, len(subset_matches), "records", flush=True)

    write_jsonl(SELECTION, sorted(selections, key=lambda row: (row["source_subset"], row["uid"])))
    for subset, rows in output_records.items():
        write_jsonl(DESTINATION / subset / "hc_labeled.jsonl", rows)
    report = {
        "method": "Exact SHA-256 match",
        "reference_scope": "Add target images; Action, Adjust Canny, Background, Remove, Replace, and Style Transfer source images",
        "candidate_scope": "Available source inputs and target outputs for all turns in the three archived multi-turn subsets",
        "counts": dict(counts),
        "selection_file": str(SELECTION.relative_to(ROOT)),
        "saved_cases": {
            subset: {
                "records": len(rows),
                "file": str((DESTINATION / subset / "hc_labeled.jsonl").relative_to(ROOT)),
            }
            for subset, rows in sorted(output_records.items())
        },
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    temporary = REPORT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(REPORT)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
