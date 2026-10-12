"""Build manifest_train96.jsonl for the go/no-go pre-check.

Joins three sources for the train96 set:
  - blinded_input_v4_10_train96.jsonl : authoritative 96-uid list + op/instruction/source_subset
  - annotations_updated.json          : GT (manual_verdict) + manual_causes
  - resolve_paths()                   : uid/op/source_subset -> local (src, tgt) image paths
                                        (same rule as rubric_learning_v5/scripts/test_roi_detect_smoke5b.py)

Drops verdict=='delete'. pass->good, fail->bad. Emits 92 valid cases.
Each line carries op + manual_causes so the reversal band can be sliced offline
later WITHOUT re-scoring. band defaults to True (whole set) for the first pass.

Run:
  python3 build_manifest_train96.py --out manifest_train96.jsonl
"""
import argparse
import json
import os
from pathlib import Path

# --- image path roots (mirror of test_roi_detect_smoke5b.py) ------------------
_MIRROR = ("/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/"
           "t2i_10_concept_grounded_face_edit")
PICO_SRC_ROOT = Path(f"{_MIRROR}/pico_image_download/outputs/oi_all/images")
GIE_SRC_ROOT = Path(f"{_MIRROR}/nonpico_image_download/outputs/oi_nonpico")
TGT_ROOT = Path(f"{_MIRROR}/sampling_and_filter/outputs")

_ARCH = ("/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/"
         "sampling_and_filter/rubric_learning_archive/rounds/round2")
BLINDED = f"{_ARCH}/blinded_input_v4_10_train96.jsonl"
ANNOTATIONS = f"{_ARCH}/annotations_updated.json"


def resolve_paths(uid, op, source_subset):
    """Return (src_path, tgt_path); raises FileNotFoundError if missing."""
    if uid.startswith("pico_"):
        src = PICO_SRC_ROOT / f"{uid}.jpg"
        if not src.exists():
            raise FileNotFoundError(f"src not found: {src}")
    else:
        candidates = []
        if source_subset:
            candidates.append(source_subset.replace("/", "_"))
            candidates.append(source_subset)
        candidates.extend(["omniedit_complex", "omniedit_original", "omniedit_rewrite", "omniedit"])
        src = None
        for cand in candidates:
            p = GIE_SRC_ROOT / cand / f"{uid}.jpg"
            if p.exists():
                src = p
                break
        if src is None:
            hits = list(GIE_SRC_ROOT.glob(f"*/{uid}.jpg"))
            if hits:
                src = hits[0]
            else:
                raise FileNotFoundError(f"src not found for {uid} (tried {candidates})")
    tgt = TGT_ROOT / op / "attempts/generator/gpt-image-2/round0/png" / f"{uid}.png"
    if not tgt.exists():
        raise FileNotFoundError(f"tgt not found: {tgt}")
    return str(src), str(tgt)


VERDICT_TO_GT = {"pass": "good", "fail": "bad"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="manifest_train96.jsonl")
    ap.add_argument("--blinded", default=BLINDED)
    ap.add_argument("--annotations", default=ANNOTATIONS)
    args = ap.parse_args()

    blinded = [json.loads(l) for l in open(args.blinded) if l.strip()]
    ann = {a["uid"]: a for a in json.load(open(args.annotations))}

    rows, skipped_delete, path_errors, missing_ann = [], 0, [], []
    for b in blinded:
        uid = b["uid"]
        a = ann.get(uid)
        if a is None:
            missing_ann.append(uid)
            continue
        verdict = a.get("manual_verdict")
        if verdict == "delete":
            skipped_delete += 1
            continue
        gt = VERDICT_TO_GT.get(verdict)
        if gt is None:
            missing_ann.append(f"{uid}(verdict={verdict})")
            continue
        try:
            src, tgt = resolve_paths(uid, b["op"], b.get("source_subset", ""))
        except FileNotFoundError as e:
            path_errors.append(f"{uid}: {e}")
            continue
        rows.append({
            "id": uid,
            "instruction": b["instruction"],
            "source_image": src,
            "edited_image": tgt,
            "gt": gt,
            "band": True,               # first pass: whole set; re-slice offline later
            "op": b["op"],
            "manual_causes": a.get("manual_causes", []),
        })

    with open(args.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    n_good = sum(r["gt"] == "good" for r in rows)
    n_bad = sum(r["gt"] == "bad" for r in rows)
    print(f"wrote {len(rows)} cases -> {args.out}  (good={n_good}, bad={n_bad})")
    print(f"skipped delete: {skipped_delete}")
    if path_errors:
        print(f"PATH ERRORS ({len(path_errors)}):")
        for e in path_errors:
            print("  ", e)
    if missing_ann:
        print(f"MISSING/UNKNOWN annotation ({len(missing_ann)}): {missing_ann}")


if __name__ == "__main__":
    main()
