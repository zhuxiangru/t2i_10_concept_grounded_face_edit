"""01_sample_for_round.py — pick K images for the next annotation round.

Sampling strategy:
  - For round 1+: prefer "borderline" cases under the previous round's rubric
    (judge weighted close to threshold) and "disagreement" cases (Claude
    pass but uncertain reasons). For round 0, just sample uniformly.
  - Always stratify by op so each op gets at least floor(K/12) images.

Reads:
  rounds/round<N-1>/judge_results.jsonl  to find borderline / disagreement
  rounds/round<N-1>/annotations.json     to AVOID re-labeling same uids

Writes:
  rounds/round<N>/sample.jsonl           list of {uid, op, src_path,
                                          tgt_path, instruction} for review

Usage:
  python 01_sample_for_round.py --round 1 --k 100
"""

import argparse
import json
import os
import random
from pathlib import Path
from collections import defaultdict


# Default location of generation outputs and pool
PROJECT_ROOT = "/home/featurize/work/t2i_10_concept_grounded_face_edit"
OUTPUTS_DIR  = "outputs"
GEN_SUBPATH  = "attempts/generator/gpt-image-2/round0/png"


def load_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--k", type=int, default=120,
                    help="total images to sample")
    ap.add_argument("--root", default=OUTPUTS_DIR)
    ap.add_argument("--prev_round", type=int,
                    help="prior round to mine borderlines from "
                         "(default: round-1, 0 = no priors)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--threshold", type=float, default=0.70,
                    help="for borderline detection: |weighted - threshold| "
                         "below this band counts as borderline")
    ap.add_argument("--borderline_band", type=float, default=0.10)
    args = ap.parse_args()

    here = Path(__file__).resolve().parent.parent
    out_round = here / "rounds" / f"round{args.round}"
    out_round.mkdir(parents=True, exist_ok=True)

    rng = random.Random(args.seed)
    prev_round = args.prev_round
    if prev_round is None:
        prev_round = args.round - 1

    # 1. Find ops to draw from
    root = Path(args.root)
    ops = sorted([d.name for d in root.iterdir()
                  if d.is_dir() and (d / "all.jsonl").exists()])
    per_op = max(1, args.k // len(ops))

    # 2. Already-labeled uids across all prior rounds (don't re-pick them)
    labeled = set()
    for r in range(prev_round + 1):
        ann_path = here / "rounds" / f"round{r}" / "annotations.json"
        if not ann_path.exists():
            continue
        try:
            arr = json.loads(ann_path.read_text(encoding="utf-8"))
            for h in arr:
                if h.get("manual_verdict") in ("pass", "fail"):
                    labeled.add(h["uid"])
        except Exception:
            pass

    # 3. Borderline / "Claude pass but low score" priorities, per op
    priority_uids_per_op = defaultdict(set)
    if prev_round >= 0:
        prev_dir = here / "rounds" / f"round{prev_round}"
        prev_judges_path = prev_dir / "judge_results.jsonl"
        if not prev_judges_path.exists():
            # round 1+ uses judge_round<N>.jsonl naming
            alt = prev_dir / f"judge_round{prev_round}.jsonl"
            if alt.exists():
                prev_judges_path = alt
        prev_judges = load_jsonl(str(prev_judges_path))
        for j in prev_judges:
            if j.get("status") != "ok":
                continue
            uid = j.get("uid")
            if not uid or uid in labeled:
                continue
            w = j.get("weighted")
            if w is None:
                continue
            if abs(w - args.threshold) <= args.borderline_band:
                # need to know op; we'll resolve later from all.jsonl
                priority_uids_per_op["__pending__"].add(uid)

    # 4. For each op, pick `per_op` uids
    sample = []
    for op in ops:
        png_dir = root / op / GEN_SUBPATH
        if not png_dir.exists():
            continue
        avail_uids = set(p.stem for p in png_dir.glob("*.png"))
        avail_uids -= labeled
        if not avail_uids:
            continue
        # records for this op (so we can attach instruction + src_path)
        rec_by_uid = {}
        with open(root / op / "all.jsonl", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                u = r.get("uid")
                if u in avail_uids:
                    rec_by_uid[u] = r

        # priority list: any uid in __pending__ that belongs to this op
        prio = [u for u in priority_uids_per_op.get("__pending__", set())
                if u in rec_by_uid]
        rng.shuffle(prio)

        rest = list(rec_by_uid.keys() - set(prio))
        rng.shuffle(rest)

        chosen = (prio + rest)[:per_op]
        for u in chosen:
            r = rec_by_uid[u].copy()
            sp = r.get("src_path")
            if sp and not sp.startswith("/"):
                r["src_path"] = os.path.join(PROJECT_ROOT, sp)
            r["op"] = op
            tgt = str(png_dir / (u + ".png"))
            if not tgt.startswith("/"):
                tgt = os.path.join(PROJECT_ROOT, "sampling_and_filter", tgt)
            r["tgt_path"] = tgt
            sample.append(r)

    out_path = out_round / "sample.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for r in sample:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {out_path} with {len(sample)} entries "
          f"(prev_labeled={len(labeled)})")


if __name__ == "__main__":
    main()
