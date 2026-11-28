#!/usr/bin/env python3
"""Stage and install the provenance-verified Hybrid selection."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil


DOWNLOAD = Path(__file__).resolve().parents[1]
PROJECT = DOWNLOAD.parents[2]
OUTPUTS = DOWNLOAD / "outputs"
STAGING = DOWNLOAD / "data/hybrid_traceable_restore"
SELECTION = DOWNLOAD / "data/hybrid_traceable_selection.jsonl"
REPORT = STAGING / "report.json"
REVIEW = OUTPUTS / "previews/imgedit_hybrid_source_review.json"
ARCHIVE = DOWNLOAD / "archive/hybrid_full/processed_records"
STAGES = {
    "B05": PROJECT / "data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path/imgedit/imgedit/hybrid/hc_labeled.jsonl",
    "C05_resolution": PROJECT / "src/dataset_collection/C_image_processing/05_filter_src_image/outputs/01_resolution_measuring/imgedit/imgedit/hybrid/hc_labeled.jsonl",
    "C05_aesthetic": PROJECT / "src/dataset_collection/C_image_processing/05_filter_src_image/outputs/02_aesthetic_scoring/imgedit/imgedit/hybrid/hc_labeled.jsonl",
}
MISSING_TARGET_MATCHES = {
    "img_hybrid_results_compose_part0_00112_00002_000022193_origin_0_v0": [
        ("adjust_canny", "source_images/results_adjust_canny_laion_part0/00112_00002_000022193/original.png")],
    "img_hybrid_results_compose_part0_00009_00005_000051967_origin_0_v0": [
        ("add", "target_images/results_add_laion_part1/00009_00005_000051967/result.png"),
        ("remove", "source_images/results_remove_laion_part1/00009_00005_000051967/original.png"),
        ("replace", "source_images/results_replace_laion_part1/00009_00005_000051967/original.png")],
    "img_hybrid_results_compose_part0_00052_00013_000130460_origin_0_v0": [
        ("add", "target_images/results_add_laion_part1/00052_00013_000130460/result.png"),
        ("remove", "source_images/results_remove_laion_part1/00052_00013_000130460/original.png"),
        ("replace", "source_images/results_replace_laion_part1/00052_00013_000130460/original.png")],
    "img_hybrid_results_compose_part0_00107_00026_000261361_origin_0_v0": [
        ("add", "target_images/results_add_laion_part1/00107_00026_000261361/result.png"),
        ("adjust_canny", "source_images/results_adjust_canny_laion_part0/00107_00026_000261361/original.png")],
}


def rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def build_selection():
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    selected = {}
    for row in review["records"]:
        if not row["matched_subsets"]:
            continue
        reference = Path(row["matched_reference"])
        source = OUTPUTS / row["src_image_ref"]
        if not reference.is_relative_to(OUTPUTS) or not source.is_file() or not reference.is_file():
            raise ValueError("Missing or external reference: " + row["uid"])
        source_hash = sha256(source)
        if source_hash != sha256(reference):
            raise ValueError("Provenance hash changed: " + row["uid"])
        if not (OUTPUTS / row["tgt_image_ref"]).is_file():
            raise ValueError("Selected complete pair lost its target: " + row["uid"])
        selected[row["uid"]] = dict(uid=row["uid"], source_ref=row["src_image_ref"],
                                    matched_subsets=row["matched_subsets"],
                                    representative_ref=str(reference.relative_to(OUTPUTS)),
                                    source_sha256=source_hash, pair_complete=True)

    b05 = STAGES["B05"]
    for row in rows(b05):
        matches = MISSING_TARGET_MATCHES.get(row["uid"])
        if not matches:
            continue
        if row["local_image_status"]["complete"]:
            raise ValueError("Expected missing target: " + row["uid"])
        source_ref = row["real_image_ref"]
        if source_ref != row["local_images"]["src_image_ref"]:
            raise ValueError("Hybrid natural reference is not source: " + row["uid"])
        source_hash = sha256(OUTPUTS / source_ref)
        for _, ref in matches:
            if source_hash != sha256(OUTPUTS / ref):
                raise ValueError("Missing-target provenance changed: " + row["uid"])
        selected[row["uid"]] = dict(uid=row["uid"], source_ref=source_ref,
                                    matched_subsets=sorted({subset for subset, _ in matches}),
                                    representative_ref=matches[0][1], source_sha256=source_hash,
                                    pair_complete=False)

    if len(selected) != 2915 or sum(row["pair_complete"] for row in selected.values()) != 2911:
        raise ValueError("Hybrid selection count changed")
    STAGING.mkdir(parents=True, exist_ok=True)
    temporary = SELECTION.with_suffix(".jsonl.tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        for uid in sorted(selected):
            stream.write(json.dumps(selected[uid], ensure_ascii=False) + "\n")
    temporary.replace(SELECTION)
    return selected


def prepare():
    selected = build_selection()
    selected_uids = set(selected)
    files = {}
    for stage, source in STAGES.items():
        if not source.is_file():
            raise FileNotFoundError(source)
        staged = STAGING / "staged" / stage / "hc_labeled.jsonl"
        staged.parent.mkdir(parents=True, exist_ok=True)
        seen = set()
        total = 0
        with source.open(encoding="utf-8") as incoming, staged.open("w", encoding="utf-8") as outgoing:
            for line in incoming:
                row = json.loads(line)
                uid = row["uid"]
                total += 1
                if uid in seen:
                    raise ValueError("Duplicate UID in " + str(source))
                seen.add(uid)
                if uid not in selected_uids:
                    continue
                choice = selected[uid]
                if (row["real_image_ref"] != choice["source_ref"] or
                        row["local_image_status"]["complete"] != choice["pair_complete"]):
                    raise ValueError("Stage does not match selection: " + uid)
                outgoing.write(line)
        if seen & selected_uids != selected_uids or total not in (8539, 2915):
            raise ValueError("Unexpected Hybrid stage coverage: " + stage)
        files[stage] = {"source": str(source), "source_sha256": sha256(source),
                        "source_records": total, "staged": str(staged),
                        "staged_sha256": sha256(staged),
                        "archive": str(ARCHIVE / stage / "hc_labeled.jsonl")}
    counts = Counter()
    for row in selected.values():
        subsets = set(row["matched_subsets"])
        counts["matched_any"] += 1
        counts["complete_pairs" if row["pair_complete"] else "missing_targets"] += 1
        counts["add_only" if subsets == {"add"} else
               "other_only" if "add" not in subsets else "add_and_other"] += 1
        counts["part" + row["uid"].split("results_compose_part", 1)[1].split("_", 1)[0]] += 1
        for subset in subsets:
            counts["matched_" + subset] += 1
    report = {"selection_sha256": sha256(SELECTION), "counts": dict(counts),
              "review_sha256": sha256(REVIEW), "files": files,
              "scope": "Hybrid source SHA-256 equals Add target or another active subset source; other subset targets excluded"}
    write_json(REPORT, report)
    print(json.dumps({"counts": report["counts"], "files": files}, ensure_ascii=False, indent=2))


def apply():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    if sha256(SELECTION) != report["selection_sha256"]:
        raise ValueError("Selection changed since preparation")
    states = {}
    for stage, info in report["files"].items():
        source, staged, archive = map(Path, (info["source"], info["staged"], info["archive"]))
        if archive.exists():
            if sha256(archive) != info["source_sha256"]:
                raise ValueError("Full Hybrid backup changed: " + stage)
            if source.is_file():
                current_hash = sha256(source)
                if current_hash == info["staged_sha256"]:
                    states[stage] = "installed"
                    continue
                if current_hash != info["source_sha256"]:
                    raise ValueError("Unexpected active Hybrid file: " + stage)
                states[stage] = "backed_up"
            else:
                states[stage] = "archived"
        else:
            if not source.is_file() or sha256(source) != info["source_sha256"] or info["source_records"] != 8539:
                raise ValueError("Active full Hybrid input changed: " + stage)
            states[stage] = "pending"
        if not staged.is_file() or sha256(staged) != info["staged_sha256"]:
            raise ValueError("Staged file changed: " + stage)
    for stage, info in report["files"].items():
        source, staged, archive = map(Path, (info["source"], info["staged"], info["archive"]))
        if states[stage] == "installed":
            print("already installed", stage, source, flush=True)
            continue
        archive.parent.mkdir(parents=True, exist_ok=True)
        if states[stage] == "pending":
            backup_tmp = archive.with_suffix(".jsonl.tmp")
            shutil.copyfile(source, backup_tmp)
            if sha256(backup_tmp) != info["source_sha256"]:
                raise ValueError("Hybrid backup copy failed: " + stage)
            os.replace(backup_tmp, archive)
        install_tmp = source.with_suffix(".jsonl.hybrid_restore.tmp")
        shutil.copyfile(staged, install_tmp)
        if sha256(install_tmp) != info["staged_sha256"]:
            raise ValueError("Hybrid install copy failed: " + stage)
        os.replace(install_tmp, source)
        staged.unlink()
        print("installed", stage, source, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "apply"))
    args = parser.parse_args()
    (prepare if args.mode == "prepare" else apply)()


if __name__ == "__main__":
    main()
