#!/usr/bin/env python3
"""Move full multi-turn downloads back to outputs; publish matched B05 cases."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat

from match_multiturn_natural_images import TARGET_SUBSETS, read_jsonl, write_jsonl

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parents[2]
RESTORE = ROOT / "data/multiturn_traceable_restore"
SELECTION = ROOT / "data/multiturn_real_ref_matches"
B05 = PROJECT / "data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing"
GROUPS = {"content_memory": "results_content_memory_part2",
          "content_understanding": "results_content_understanding_part2",
          "version_backtracking": "results_version_backtracking_part0"}


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b""):
            result.update(block)
    return result.hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def refs(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from refs(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key != "turn_index":
                yield from refs(item)


def moves():
    for group in GROUPS.values():
        for relative in (Path("source_images") / group, Path("target_images") / group,
                         Path("records") / (group + ".jsonl")):
            yield ROOT / "archive/outputs" / relative, ROOT / "outputs" / relative


def prepare():
    files, counts, selections, image_counts = [], {}, {}, {}
    for source, target in moves():
        if source.exists() == target.exists():
            raise ValueError("Expected exactly one location: " + str(source))
        if source.is_symlink() or target.is_symlink():
            raise ValueError("Unexpected symlink")
    cache_path = SELECTION / "verified_hash_cache.jsonl"
    cache = {row["path"]: row for row in read_jsonl(cache_path)}
    for subset in TARGET_SUBSETS:
        group = GROUPS[subset]
        chosen_path = SELECTION / subset / "hc_labeled.jsonl"
        chosen = list(read_jsonl(chosen_path))
        original = {row["uid"]: row for row in read_jsonl(ROOT / "archive/processed_records/B05/00_resolve_local_path" / subset / "hc_labeled.jsonl")}
        receipts = json.loads((ROOT / "logs/image_pairs" / (group + ".images.json")).read_text())
        selected_uids = set()
        image_roots = {role: ROOT / ("archive/outputs" if (ROOT / "archive/outputs" / role / group).is_dir() else "outputs")
                       for role in ("source_images", "target_images")}
        natural_checks = []
        for row in chosen:
            uid, ref = row["uid"], row["real_image_ref"]
            if uid in selected_uids or uid not in original:
                raise ValueError("Invalid selected UID: " + uid)
            selected_uids.add(uid)
            if any(row.get(k) != value for k, value in original[uid].items() if k != "real_image_ref"):
                raise ValueError("Original case changed: " + uid)
            own_refs = set(refs(row["local_images"]))
            matches = row["provenance_match"]["matches"]
            if (ref not in own_refs or row["real_image_ref_status"] != "verified"
                    or ref not in {m["candidate_ref"] for m in matches}
                    or len({m["sha256"] for m in matches}) != 1):
                raise ValueError("Unverified own-case natural image: " + uid)
            if any(Path(item).is_absolute() or ".." in Path(item).parts or Path(item).parts[1] != group for item in own_refs):
                raise ValueError("Image outside case group: " + uid)
            if receipts[ref]["sha256"] != matches[0]["sha256"]:
                raise ValueError("Natural image receipt changed: " + uid)
            archived = ROOT / "archive/outputs" / ref
            active = ROOT / "outputs" / ref
            path = image_roots[Path(ref).parts[0]] / ref
            natural_checks.append((path, archived, active, matches[0]["sha256"]))
        def check_natural(item):
            path, archived, active, expected = item
            info = path.stat()
            prior = cache.get(str(archived)) or cache.get(str(active))
            if not prior or (prior["size"], prior["mtime_ns"], prior["sha256"]) != (info.st_size, info.st_mtime_ns, expected):
                if sha256(path) != expected:
                    raise ValueError("Selected image changed: " + str(path))
        with ThreadPoolExecutor(max_workers=16) as pool:
            for _ in pool.map(check_natural, natural_checks):
                pass
        # Directory renames preserve every image, including unselected cases.
        def check_image(item):
            ref, receipt = item
            path = image_roots[Path(ref).parts[0]] / ref
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size != receipt["size"]:
                raise ValueError("Missing or changed image: " + ref)
        with ThreadPoolExecutor(max_workers=16) as pool:
            for _ in pool.map(check_image, receipts.items()):
                pass
        staged = RESTORE / "staged/B05" / subset / "hc_labeled.jsonl"
        write_jsonl(staged, chosen)
        files.append({"staged": str(staged), "target": str(B05 / "outputs/00_resolve_local_path/imgedit/imgedit" / subset / "hc_labeled.jsonl"), "sha256": sha256(staged)})
        counts[subset], selections[subset] = len(chosen), sha256(chosen_path)
        image_counts[subset] = {"files": len(receipts), "bytes": sum(item["size"] for item in receipts.values())}
        print("Prepared", subset, len(chosen), "matched cases;", len(receipts), "full image files", flush=True)
    target = B05 / "src/imgedit/resolve_local_path.py"
    staged = RESTORE / "code/resolve_local_path.py"
    backup = RESTORE / "code_before/resolve_local_path.py"
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copyfile(target, backup)
    files.append({"staged": str(staged), "target": str(target), "sha256": sha256(staged), "before_sha256": sha256(backup)})
    write_json(RESTORE / "activation_plan.json", {"files": files, "counts": counts,
               "selection_sha256": selections, "image_counts": image_counts,
               "image_policy": "move_full_source_target_directories_and_pairing_records"})


def apply():
    plan = json.loads((RESTORE / "activation_plan.json").read_text())
    for item in plan["files"]:
        staged, target = Path(item["staged"]), Path(item["target"])
        if sha256(staged) != item["sha256"]:
            raise ValueError("Staged file changed: " + str(staged))
        if target.exists() and sha256(target) not in {item["sha256"], item.get("before_sha256")}:
            raise ValueError("Active file changed: " + str(target))
    for subset, expected in plan["selection_sha256"].items():
        if sha256(SELECTION / subset / "hc_labeled.jsonl") != expected:
            raise ValueError("Selection changed: " + subset)
    for source, target in moves():
        if source.exists() == target.exists():
            raise ValueError("Conflicting image locations: " + str(source))
        if source.exists() and source.stat().st_dev != target.parent.stat().st_dev:
            raise ValueError("Cross-filesystem move refused")
    for source, target in moves():
        if source.exists():
            os.rename(source, target)
            print("Moved", source, "->", target, flush=True)
    for item in plan["files"]:
        staged, target = Path(item["staged"]), Path(item["target"])
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".multiturn_restore.tmp")
        shutil.copyfile(staged, temporary)
        if target.exists():
            temporary.chmod(target.stat().st_mode)
        if sha256(temporary) != item["sha256"]:
            raise ValueError("Install checksum changed")
        os.replace(temporary, target)
        print("Installed", target, flush=True)
    write_json(RESTORE / "installed.json", {k: plan[k] for k in ("counts", "selection_sha256", "image_counts", "image_policy")})


def verify():
    plan = json.loads((RESTORE / "activation_plan.json").read_text())
    for item in plan["files"]:
        if sha256(Path(item["target"])) != item["sha256"]:
            raise ValueError("Installed file differs: " + item["target"])
    for source, target in moves():
        if source.exists() or not target.exists():
            raise ValueError("Directory move incomplete: " + str(source))
    counts = {}
    for subset, group in GROUPS.items():
        path = B05 / "outputs/00_resolve_local_path/imgedit/imgedit" / subset / "hc_labeled.jsonl"
        records = list(read_jsonl(path))
        if len(records) != plan["counts"][subset]:
            raise ValueError("B05 record count differs")
        receipts = json.loads((ROOT / "logs/image_pairs" / (group + ".images.json")).read_text())
        images = {ROOT / "outputs" / row["real_image_ref"]: row["provenance_match"]["matches"][0]["sha256"] for row in records}
        def check_natural(item):
            path, expected = item
            if sha256(path) != expected:
                raise ValueError("Natural image differs: " + str(path))
        with ThreadPoolExecutor(max_workers=16) as pool:
            for index, _ in enumerate(pool.map(check_natural, images.items()), 1):
                if index % 500 == 0:
                    print(f"Verified {subset} natural images {index}/{len(images)}", flush=True)
        def check_present(item):
            ref, receipt = item
            path = ROOT / "outputs" / ref
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size != receipt["size"]:
                raise ValueError("Incomplete full image directory: " + ref)
        with ThreadPoolExecutor(max_workers=16) as pool:
            for _ in pool.map(check_present, receipts.items()):
                pass
        counts[subset] = {"cases": len(records), "verified_natural_images": len(images), "full_image_files": len(receipts)}
        print("Verified B05", subset, counts[subset], flush=True)
    write_json(RESTORE / "b05_verified.json", {"counts": counts, "installed_sha256": sha256(RESTORE / "installed.json")})


def activate_c05():
    verified = json.loads((RESTORE / "b05_verified.json").read_text())
    if verified["installed_sha256"] != sha256(RESTORE / "installed.json"):
        raise ValueError("B05 installation changed after verification")
    c05 = PROJECT / "src/dataset_collection/C_image_processing/05_filter_src_image"
    for subset in GROUPS:
        for stage in ("01_resolution_measuring", "02_aesthetic_scoring"):
            if (c05 / "outputs" / stage / "imgedit/imgedit" / subset / "hc_labeled.jsonl").exists():
                raise ValueError("Unexpected existing C05 results: " + subset)
    staged = RESTORE / "code/c05_run.sh"
    target = c05 / "scripts/run.sh"
    backup = RESTORE / "code_before/c05_run.sh"
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copyfile(target, backup)
    if sha256(target) not in (sha256(backup), sha256(staged)):
        raise ValueError("C05 script changed before installation")
    temporary = target.with_suffix(".sh.multiturn_restore.tmp")
    shutil.copyfile(staged, temporary)
    temporary.chmod(target.stat().st_mode)
    os.replace(temporary, target)
    write_json(RESTORE / "c05_ready.json", {"script": str(target), "sha256": sha256(target),
               "subsets": list(GROUPS), "status": "ready_for_gpu_recomputation"})
    print("C05 ready:", target, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "apply", "verify", "activate-c05"))
    args = parser.parse_args()
    {"prepare": prepare, "apply": apply, "verify": verify, "activate-c05": activate_c05}[args.mode]()
