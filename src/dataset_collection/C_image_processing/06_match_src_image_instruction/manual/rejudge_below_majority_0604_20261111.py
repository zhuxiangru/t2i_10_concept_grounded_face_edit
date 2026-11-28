#!/usr/bin/env python3
"""Rejudge the 16 low-vote rows against their current production instructions."""
import hashlib
import importlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))

RUN_DIR = ROOT / "manual/rerun_0604_low_votes_20261111"
OUT_DIR = ROOT / "manual/rejudge_below_majority_0604_20261111"
MODELS = ["qwen3.8-flash", "MiniMax-M3.1-Flash", "gpt-6-sol"]


def judge_one(uid, record, source, data_root, module, resolve_image_path):
    dataset = "pico" if "pico-banana-400k" in str(source) else "imgedit"
    image_root = (data_root / "pico_download/outputs/source_images" if dataset == "pico"
                  else data_root / "imgedit_download/outputs")
    ref = ((record.get("local_images") or {}).get("real_image_ref")
           or record.get("real_image_ref")
           or (record.get("local_images") or {}).get("src_image_ref"))
    if not ref:
        raise ValueError(f"missing source image ref: {uid}")
    image = resolve_image_path(image_root, ref)
    instruction = record.get("forward_info", {}).get("summary", {}).get("instruction")
    if not instruction:
        raise ValueError(f"missing current production instruction: {uid}")
    judged = module.judge_forward_with_ensemble(
        [instruction], record["classify_info"]["categories"], image, MODELS)
    return {
        "uid": uid,
        "dataset": dataset,
        "source_file": str(source),
        "instruction": instruction,
        "models": MODELS,
        "verdict": judged["verdict"],
        "grounding": judged["grounding"],
        "fail_reasons": judged.get("fail_reasons", []),
        "model_votes": judged["model_votes"],
    }


def main():
    manifest = [json.loads(line) for line in
                (RUN_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()]
    sources = sorted({Path(row["source_file"]) for row in manifest})
    manifest_uids = {row["uid"] for row in manifest}
    rows = {}
    for source in sources:
        for line in source.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record.get("uid") not in manifest_uids:
                continue
            votes = (record.get("forward_info", {}).get("judge_info", {})
                     .get("model_votes", []))
            if len(votes) == 3 and sum(v.get("verdict") == "pass" for v in votes) < 2:
                rows[record["uid"]] = (record, source)

    errors = [json.loads(line) for line in
              (RUN_DIR / "apply_errors.jsonl").read_text(encoding="utf-8").splitlines()
              if line.strip()]
    if len(rows) != 12 or len(errors) != 4:
        raise ValueError(f"expected 12 applied low-vote rows and 4 skipped rows; got {len(rows)} and {len(errors)}")
    for item in errors:
        checkpoint = RUN_DIR / "checkpoints" / (hashlib.sha256(item["uid"].encode()).hexdigest() + ".json")
        failed = json.loads(checkpoint.read_text(encoding="utf-8"))
        source = Path(failed["source_file"])
        for line in source.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record.get("uid") == item["uid"]:
                if item["uid"] in rows:
                    raise ValueError(f"duplicate target UID: {item['uid']}")
                rows[item["uid"]] = (record, source)
                break
    if len(rows) != 16:
        raise ValueError(f"expected 16 unique target UIDs, found {len(rows)}")

    from image_paths import resolve_image_path
    module = importlib.import_module("src.04_judge_and_fix_forward")
    data_root = ROOT.parents[3] / "data/source_image_download"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results_path = OUT_DIR / "results.jsonl"
    results = ({row["uid"]: row for row in
                (json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines()
                 if line.strip())} if results_path.exists() else {})
    if not set(results) <= set(rows):
        raise ValueError("checkpoint contains unexpected UIDs")
    for uid, result in results.items():
        record, source = rows[uid]
        if (result["instruction"] != record["forward_info"]["summary"]["instruction"]
                or result["source_file"] != str(source) or result["models"] != MODELS
                or len(result["model_votes"]) != 3):
            raise ValueError(f"stale or incomplete checkpoint: {uid}")

    pending = [(uid, *rows[uid]) for uid in sorted(rows) if uid not in results]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(judge_one, uid, record, source, data_root, module,
                               resolve_image_path): uid for uid, record, source in pending}
        for future in as_completed(futures):
            result = future.result()
            uid = result["uid"]
            results[uid] = result
            temp = results_path.with_suffix(".jsonl.tmp")
            temp.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n"
                                     for row in results.values()), encoding="utf-8")
            temp.replace(results_path)
            print(json.dumps({"completed": len(results), "total": 16, "uid": uid,
                              "verdict": result["verdict"]}, ensure_ascii=False), flush=True)

    summary = {
        "total": len(results),
        "models": MODELS,
        "pass_vote_distribution": {
            f"{count}/3": sum(sum(v.get("verdict") == "pass" for v in row["model_votes"]) == count
                              for row in results.values())
            for count in range(4)
        },
        "ensemble_verdicts": {v: sum(row["verdict"] == v for row in results.values())
                              for v in ("pass", "fail")},
        "production_modified": False,
    }
    (OUT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
