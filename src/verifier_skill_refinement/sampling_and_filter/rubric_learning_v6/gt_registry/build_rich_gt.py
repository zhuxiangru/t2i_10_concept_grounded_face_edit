import json
from pathlib import Path

HERE = Path(__file__).parent
SF = HERE.parent.parent

GT_PATH = HERE / "gt_authoritative.json"
ANN_PATH = SF / "rubric_learning_archive/rounds/round2/annotations_updated.json"
TRAIN96_PATH = SF / "rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl"
TEST264_PATH = SF / "rubric_learning_archive/rounds/round2/blinded_input_v4_10_test264.jsonl"
HIST_DIR = HERE / "history"
OUT_PATH = HERE / "gt_rich.json"


def load_gt():
    raw = json.loads(GT_PATH.read_text())
    return raw["gt"]


def load_annotations():
    data = json.loads(ANN_PATH.read_text())
    return {r["uid"]: r for r in data}


def load_input_files():
    """Load instruction/op from all input files. First match wins (train96 before test264)."""
    data = {}
    for src in [TRAIN96_PATH, TEST264_PATH]:
        if not src.exists():
            continue
        for line in src.open():
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r["uid"] not in data:
                data[r["uid"]] = {
                    "op": r.get("op", ""),
                    "instruction": r.get("instruction", ""),
                }
    return data


def load_history():
    changes_by_uid = {}
    for f in sorted(HIST_DIR.glob("*.json")):
        raw = json.loads(f.read_text())
        ts = raw.get("timestamp", "")
        reason = raw.get("reason", raw.get("note", ""))
        for c in raw.get("changes", []):
            uid = c.get("uid", "")
            if uid:
                changes_by_uid.setdefault(uid, []).append({
                    "timestamp": ts,
                    "old": c.get("old", ""),
                    "new": c.get("new", ""),
                    "reason": reason,
                })
        for uid, note in raw.get("not_changed", {}).items():
            changes_by_uid.setdefault(uid, []).append({
                "timestamp": ts,
                "old": None,
                "new": None,
                "reason": "reviewed but not changed: " + str(note),
            })
    return changes_by_uid


def main():
    gt = load_gt()
    ann = load_annotations()
    inputs = load_input_files()
    history = load_history()

    rich = {}
    for uid, verdict in gt.items():
        entry = {
            "verdict": verdict,
            "manual_causes": [],
            "manual_note": "",
            "flip_reason": "",
            "original_verdict": "",
            "op": "",
            "instruction": "",
            "annotation_source": "",
            "gt_changes": history.get(uid, []),
        }
        if uid in ann:
            r = ann[uid]
            entry["manual_causes"] = r.get("manual_causes") or []
            entry["manual_note"] = r.get("manual_note") or ""
            entry["flip_reason"] = r.get("_flip_reason") or ""
            entry["original_verdict"] = r.get("_manual_verdict_original") or ""
            entry["op"] = r.get("op", "")
            entry["instruction"] = r.get("instruction", "")
            entry["annotation_source"] = "annotations_updated"
        else:
            entry["annotation_source"] = "gt_only"
            t = inputs.get(uid, {})
            entry["op"] = t.get("op", "")
            entry["instruction"] = t.get("instruction", "")
        rich[uid] = entry

    with_inst = sum(1 for v in rich.values() if v["instruction"])
    no_inst = sum(1 for v in rich.values() if not v["instruction"])
    gt_only = sum(1 for v in rich.values() if v["annotation_source"] == "gt_only")
    with_causes = sum(1 for v in rich.values() if v["manual_causes"])
    with_note = sum(1 for v in rich.values() if v["manual_note"])

    output = {
        "_meta": {
            "created": "2026-08-18",
            "description": "Extended GT: verdict + annotation detail + instruction/op for all entries",
            "total": len(rich),
            "with_instruction": with_inst,
            "without_instruction": no_inst,
            "with_manual_causes": with_causes,
            "with_manual_note": with_note,
            "gt_only": gt_only,
        },
        "gt": rich,
    }

    OUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2))
    print(f"gt_rich.json: {len(rich)} entries")
    print(f"  with instruction:    {with_inst}")
    print(f"  without instruction: {no_inst}")
    print(f"  with manual_causes:  {with_causes}")
    print(f"  with manual_note:    {with_note}")
    print(f"  gt_only:             {gt_only}")


if __name__ == "__main__":
    main()
