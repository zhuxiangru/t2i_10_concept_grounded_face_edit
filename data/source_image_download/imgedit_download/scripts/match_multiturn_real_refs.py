#!/usr/bin/env python3
"""Match referenced multi-turn images against other cases' real_image_ref."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path

from match_multiturn_natural_images import (ARCHIVED_OUTPUTS, ARCHIVED_RECORDS,
    OUTPUTS, RECEIPTS, TARGET_SUBSETS, physical_ref, read_jsonl, write_jsonl)

ROOT = Path(__file__).resolve().parents[1]
B05 = ROOT.parents[1] / "source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path/imgedit/imgedit"
DEST = ROOT / "data/multiturn_real_ref_matches"
REF_SUBSETS = ("action", "add", "adjust_canny", "background", "remove", "replace", "style_transfer")


def candidate_path(ref):
    archived = ARCHIVED_OUTPUTS / ref
    return archived if archived.is_file() else OUTPUTS / ref


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def hash_candidates(paths):
    DEST.mkdir(parents=True, exist_ok=True)
    cache_path = DEST / "verified_hash_cache.jsonl"
    old = {row["path"]: row for row in read_jsonl(cache_path)} if cache_path.exists() else {}
    def check(path):
        try:
            stat = path.stat()
            prior = old.get(str(path))
            if prior and (prior["size"], prior["mtime_ns"]) == (stat.st_size, stat.st_mtime_ns):
                return path, prior
            return path, {"path": str(path), "size": stat.st_size,
                          "mtime_ns": stat.st_mtime_ns, "sha256": digest(path)}
        except FileNotFoundError:
            return path, None
    result = {}
    with cache_path.open("a", encoding="utf-8", buffering=1) as stream, ThreadPoolExecutor(max_workers=16) as pool:
        for index, (path, entry) in enumerate(pool.map(check, sorted(paths)), 1):
            if entry:
                result[path] = entry["sha256"]
                if old.get(str(path)) != entry:
                    stream.write(json.dumps(entry) + "\n")
            if index % 500 == 0:
                print(f"Hashed {index}/{len(paths)} files", flush=True)
    return result


def refs(row):
    local = row["local_images"]
    result = []
    def add(role, value):
        if isinstance(value, str) and (role, value) not in result:
            result.append((role, value))
        elif isinstance(value, list):
            for item in value:
                add(role, item)
    add("src", local.get("src_image_ref"))
    add("tgt", local.get("tgt_image_ref"))
    for turn in local.get("turns", []):
        add("src", turn.get("input_images"))
        add("tgt", turn.get("output_images"))
    add("tgt", local.get("intermediate_images"))
    add("tgt", local.get("final_image_ref"))
    return result


def main():
    records = {subset: list(read_jsonl(ARCHIVED_RECORDS / subset / "hc_labeled.jsonl")) for subset in TARGET_SUBSETS}
    candidates = {physical_ref(ref) for rows in records.values() for row in rows for _, ref in refs(row)}
    receipt_index = {}
    for path in sorted(RECEIPTS.glob("*.images.json")):
        if not path.name.startswith(tuple("results_" + s for s in TARGET_SUBSETS)):
            continue
        for ref, info in json.loads(path.read_text()).items():
            key = physical_ref(ref)
            if key in candidates:
                receipt_index[key] = (info["size"], info["sha256"])
    wanted = set(receipt_index.values())
    reference_receipts = defaultdict(list)
    for path in sorted(RECEIPTS.glob("*.images.json")):
        if not path.name.startswith(tuple(["action_part"] + ["results_" + s for s in REF_SUBSETS if s != "action"])):
            continue
        for ref, info in json.loads(path.read_text()).items():
            key = (info["size"], info["sha256"])
            if key in wanted:
                reference_receipts[physical_ref(ref)].append(key)
    references = defaultdict(list)
    seen = set()
    for subset in REF_SUBSETS:
        for row in read_jsonl(B05 / subset / "hc_labeled.jsonl"):
            ref = row.get("real_image_ref")
            if not isinstance(ref, str):
                continue
            path = physical_ref(ref)
            for key in reference_receipts.get(path, []):
                item = (subset, path, key)
                if item not in seen:
                    references[key].append((subset, path))
                    seen.add(item)
    print(f"Indexed {len(candidates)} referenced images, {len(receipt_index)} receipts, {len(seen)} reference images", flush=True)
    counts = Counter()
    selections = []
    paths = {candidate_path(ref) for ref, key in receipt_index.items() if key in references}
    paths.update(OUTPUTS / ref for items in references.values() for _, ref in items)
    cache = hash_candidates(paths)
    for subset, rows in records.items():
        selected_rows = []
        for row in rows:
            matches = []
            for role, ref in refs(row):
                key = receipt_index.get(physical_ref(ref))
                if key is None:
                    counts["images_without_receipt"] += 1
                    continue
                if key not in references:
                    continue
                path = candidate_path(physical_ref(ref))
                if not path.is_file():
                    counts["candidate_missing"] += 1
                    continue
                # Receipts identify candidates; current bytes confirm each selected match.
                if path not in cache:
                    cache[path] = digest(path)
                if cache[path] != key[1]:
                    counts["candidate_changed"] += 1
                    continue
                evidence = []
                for ref_subset, ref_path in references[key]:
                    image = OUTPUTS / ref_path
                    if not image.is_file():
                        counts["reference_missing"] += 1
                        continue
                    if image not in cache:
                        cache[image] = digest(image)
                    if cache[image] == key[1]:
                        evidence.append({"subset": ref_subset, "reference_ref": ref_path})
                    else:
                        counts["reference_changed"] += 1
                if evidence:
                    matches.append({"role": role, "candidate_ref": ref, "sha256": key[1], "references": evidence})
            if not matches:
                continue
            selected = dict(row)
            selected["real_image_refs"] = list(dict.fromkeys(match["candidate_ref"] for match in matches))
            unique_images = {match["sha256"] for match in matches}
            selected["real_image_ref"] = matches[0]["candidate_ref"] if len(unique_images) == 1 else None
            selected["real_image_ref_status"] = "verified" if len(unique_images) == 1 else "multiple_verified_images"
            selected["provenance_match"] = {"matches": matches}
            selected_rows.append(selected)
            selections.append({"uid": row["uid"], "subset": subset, "real_image_ref": selected["real_image_ref"], "matches": matches})
            counts["selected_" + subset] += 1
            roles = {match["role"] for match in matches}
            counts["both" if len(roles) == 2 else next(iter(roles)) + "_only"] += 1
        write_jsonl(DEST / subset / "hc_labeled.jsonl", selected_rows)
        print(f"Completed {subset}: {len(selected_rows)}", flush=True)
    write_jsonl(DEST / "selection.jsonl", selections)
    (DEST / "report.json").write_text(json.dumps(dict(counts), indent=2) + "\n")
    print(json.dumps(dict(counts), indent=2), flush=True)
    finalize_selections()


def finalize_selections():
    review = []
    selections = []
    for subset in TARGET_SUBSETS:
        path = DEST / subset / "hc_labeled.jsonl"
        rows = list(read_jsonl(path))
        for row in rows:
            matches = row["provenance_match"]["matches"]
            row["real_image_refs"] = list(dict.fromkeys(m["candidate_ref"] for m in matches))
            unique = {m["sha256"] for m in matches}
            row["real_image_ref"] = matches[0]["candidate_ref"] if len(unique) == 1 else None
            row["real_image_ref_status"] = "verified" if len(unique) == 1 else "needs_manual_review"
            selection = {"uid": row["uid"], "subset": subset,
                         "real_image_ref": row["real_image_ref"],
                         "real_image_refs": row["real_image_refs"],
                         "real_image_ref_status": row["real_image_ref_status"], "matches": matches}
            selections.append(selection)
            if len(unique) > 1:
                review.append(selection)
        write_jsonl(path, rows)
    write_jsonl(DEST / "selection.jsonl", selections)
    write_jsonl(DEST / "manual_review.jsonl", review)
    report_path = DEST / "report.json"
    report = json.loads(report_path.read_text())
    report["needs_manual_review"] = len(review)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Cases needing manual review: {len(review)}", flush=True)


if __name__ == "__main__":
    main()
