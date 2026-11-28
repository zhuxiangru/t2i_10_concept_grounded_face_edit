#!/usr/bin/env python3
"""Find previously unselected Hybrid targets matching trusted reference images."""

from collections import Counter, defaultdict
import json
from pathlib import Path

from build_hybrid_source_review import physical_path, read_jsonl, sha256

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"
RECEIPTS = ROOT / "logs/image_pairs"
FULL = ROOT / "archive/hybrid_full/processed_records/B05/hc_labeled.jsonl"
PREVIOUS = ROOT / "data/hybrid_traceable_selection.jsonl"
DEST = ROOT / "data/hybrid_target_traceable"
SUBSETS = {"action", "add", "adjust_canny", "background", "remove", "replace", "style_transfer"}


def main():
    previous = {row["uid"] for row in read_jsonl(PREVIOUS)}
    candidates = [row for row in read_jsonl(FULL) if row["uid"] not in previous]
    target_refs = {ref for row in candidates for ref in row["local_images"]["tgt_image_ref"]}
    target_receipts = {}
    for path in sorted(RECEIPTS.glob("results_hybrid_part*.images.json")):
        for ref, info in json.loads(path.read_text()).items():
            if ref in target_refs:
                target_receipts[ref] = (info["size"], info["sha256"])
    # The part0 receipt may use the original compose name.
    for path in sorted(RECEIPTS.glob("results_compose_part*.images.json")):
        for ref, info in json.loads(path.read_text()).items():
            if ref in target_refs:
                target_receipts[ref] = (info["size"], info["sha256"])
    wanted = set(target_receipts.values())
    receipt_index = defaultdict(list)
    for path in sorted(RECEIPTS.glob("*.images.json")):
        if not path.name.startswith(tuple(["action_part"] + ["results_" + s for s in SUBSETS if s != "action"])):
            continue
        for ref, info in json.loads(path.read_text()).items():
            key = (info["size"], info["sha256"])
            if key in wanted:
                receipt_index[str(physical_path(ref))].append(key)
    references = defaultdict(list)
    seen = set()
    for path in sorted((OUTPUTS / "records").glob("*.jsonl")):
        for row in read_jsonl(path):
            subset = row["source_subset"].rsplit("/", 1)[-1]
            if subset not in SUBSETS:
                continue
            local = row["local_images"]
            refs = local["tgt_image_ref"][:1] if subset == "add" else [local["src_image_ref"]]
            for ref in refs:
                physical = physical_path(ref)
                for key in receipt_index.get(str(physical), []):
                    item = (subset, str(physical), key)
                    if item not in seen:
                        references[key].append((subset, physical))
                        seen.add(item)
    print(f"Indexed {len(candidates)} unselected records, {len(target_receipts)} target receipts, {len(seen)} candidate references", flush=True)
    counts = Counter(previous_selection=len(previous), unselected_records=len(candidates))
    output, selection = [], []
    hash_cache = {}
    for row in candidates:
        for ref in row["local_images"]["tgt_image_ref"]:
            key = target_receipts.get(ref)
            if key is None:
                counts["targets_without_receipt"] += 1
                continue
            if key not in references:
                continue
            target = physical_path(ref)
            if not target.is_file():
                counts["candidate_target_missing"] += 1
                continue
            digest = sha256(target).hex()
            if digest != key[1] or target.stat().st_size != key[0]:
                counts["candidate_target_changed"] += 1
                continue
            matches = []
            for subset, reference in references[key]:
                if not reference.is_file():
                    counts["reference_missing"] += 1
                    continue
                if reference not in hash_cache:
                    hash_cache[reference] = sha256(reference).hex()
                if hash_cache[reference] == digest:
                    matches.append({"subset": subset, "reference_ref": str(reference.relative_to(OUTPUTS))})
                else:
                    counts["reference_changed"] += 1
            if matches:
                selected = dict(row)
                selected["real_image_ref"] = ref
                selected["provenance_match"] = {"role": "tgt", "sha256": digest, "matches": matches}
                output.append(selected)
                selection.append({"uid": row["uid"], "real_image_ref": ref, "sha256": digest, "matches": matches})
                counts["new_records"] += 1
                for subset in {m["subset"] for m in matches}:
                    counts["matched_" + subset] += 1
                break
    DEST.mkdir(parents=True, exist_ok=True)
    for name, rows in (("hc_labeled.jsonl", output), ("selection.jsonl", selection)):
        temp = DEST / (name + ".tmp")
        with temp.open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        temp.replace(DEST / name)
    (DEST / "report.json").write_text(json.dumps(dict(counts), indent=2) + "\n")
    print(json.dumps(dict(counts), indent=2), flush=True)


if __name__ == "__main__":
    main()
