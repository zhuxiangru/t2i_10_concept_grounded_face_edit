#!/usr/bin/env python3
"""Rejudge the four API-blocked rows without changing production records."""
import hashlib
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))

RUN_DIR = ROOT / "manual/rerun_0604_low_votes_20261111"
OUT_DIR = ROOT / "manual/rejudge_blocked_0604_20261111"
MODELS = ["qwen3.8-flash", "MiniMax-M3.1-Flash", "gpt-6-sol"]


def digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def main():
    errors = [json.loads(line) for line in
              (RUN_DIR / "apply_errors.jsonl").read_text(encoding="utf-8").splitlines()
              if line.strip()]
    if len(errors) != 4:
        raise ValueError(f"expected 4 blocked rows, found {len(errors)}")

    records = {}
    for item in errors:
        checkpoint = RUN_DIR / "checkpoints" / (hashlib.sha256(item["uid"].encode()).hexdigest() + ".json")
        failed = json.loads(checkpoint.read_text(encoding="utf-8"))
        source = Path(failed["source_file"])
        for line in source.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record.get("uid") == item["uid"]:
                if item["uid"] in records:
                    raise ValueError(f"duplicate source UID: {item['uid']}")
                records[item["uid"]] = (item, failed, record)
    if len(records) != 4:
        raise ValueError(f"found {len(records)} of 4 source records")

    from image_paths import resolve_image_path
    module = importlib.import_module("src.04_judge_and_fix_forward")
    data_root = ROOT.parents[3] / "data/source_image_download"
    results_path = OUT_DIR / "results.jsonl"
    results = ([json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines()
                if line.strip()] if results_path.exists() else [])
    completed = {row["uid"] for row in results}
    for uid, (item, failed, record) in sorted(records.items()):
        if uid in completed:
            continue
        checkpoint = RUN_DIR / "checkpoints" / (hashlib.sha256(uid.encode()).hexdigest() + ".json")
        if failed.get("status") != "error":
            raise ValueError(f"UID is not an error checkpoint: {uid}")
        if digest(record) != failed["source_record_sha256"]:
            raise ValueError(f"source record changed unexpectedly: {uid}")

        image_root = (data_root / "pico_download/outputs/source_images"
                      if failed["dataset"] == "pico" else data_root / "imgedit_download/outputs")
        ref = ((record.get("local_images") or {}).get("real_image_ref")
               or record.get("real_image_ref")
               or (record.get("local_images") or {}).get("src_image_ref"))
        image = resolve_image_path(image_root, ref)
        original_instruction = record.get("forward_info", {}).get("summary", {}).get("instruction")
        instructions = record.get("instructions")
        if not isinstance(instructions, list) or len(instructions) != 1:
            raise ValueError(f"expected one source instruction: {uid}")

        judged = module.judge_forward_with_ensemble(
            instructions, record["classify_info"]["categories"], image, MODELS
        )
        results.append({
            "uid": uid,
            "dataset": failed["dataset"],
            "instruction": instructions[0],
            "models": MODELS,
            "verdict": judged["verdict"],
            "grounding": judged["grounding"],
            "fail_reasons": judged.get("fail_reasons", []),
            "model_votes": judged["model_votes"],
        })
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        temp = OUT_DIR / "results.jsonl.tmp"
        temp.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in results),
                        encoding="utf-8")
        temp.replace(OUT_DIR / "results.jsonl")
        print(json.dumps({"completed": len(results), "total": 4, "uid": uid,
                          "verdict": judged["verdict"]}, ensure_ascii=False), flush=True)

    summary = {
        "total": len(results),
        "models": MODELS,
        "verdicts": {verdict: sum(row["verdict"] == verdict for row in results)
                     for verdict in sorted({row["verdict"] for row in results})},
        "production_modified": False,
    }
    (OUT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
