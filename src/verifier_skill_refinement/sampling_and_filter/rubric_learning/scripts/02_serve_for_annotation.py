"""02_serve_for_annotation.py — Launch the annotation HTTP server for a round.

Reads:
  rounds/round<N>/sample.jsonl              the uids picked by 01_sample_for_round
  rounds/round<N>/judge_round<N>.jsonl      (optional) judge under this round's
                                            rubric, to show the model's verdict
                                            inline while the human labels
  rounds/round<N-1>/judge_results.jsonl     (fallback) prior round's judge,
                                            used for borderline display

Writes:
  rounds/round<N>/index.json                converted index that annotate.html
                                            consumes (list of {uid, op,
                                            src_path, tgt_path, instruction,
                                            judge?})

Then starts the review_server (sampling_and_filter/src/review_server.py)
pointing at that index.

Usage:
  python 02_serve_for_annotation.py --round 1 --port 8765 \\
      --html ../review/annotate.html \\
      --allow /home/featurize/work/t2i_10_concept_grounded_face_edit
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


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


def aspect_info(src_path, tgt_path):
    """Return {src_w, src_h, tgt_w, tgt_h, src_ratio, tgt_ratio, diff_pct}.
    Returns None if PIL fails or paths missing.
    """
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(src_path) as im:
            sw, sh = im.size
        with Image.open(tgt_path) as im:
            tw, th = im.size
    except Exception:
        return None
    if sh == 0 or th == 0:
        return None
    sr = sw / sh
    tr = tw / th
    return {
        "src_w": sw, "src_h": sh,
        "tgt_w": tw, "tgt_h": th,
        "src_ratio": round(sr, 4),
        "tgt_ratio": round(tr, 4),
        "diff_pct": round(abs(sr - tr) / sr * 100, 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--html",
                    help="path to annotate.html (default: "
                         "<repo>/sampling_and_filter/review/annotate.html)")
    ap.add_argument("--allow", action="append",
                    help="allowed root prefix(es) for /img?p=...; pass "
                         "multiple --allow to add more roots. Defaults to "
                         "the project root inferred from sample.jsonl paths.")
    ap.add_argument("--judge_results",
                    help="path to judge_round<N>.jsonl to embed alongside "
                         "each entry (default: rounds/round<N>/judge_round<N>.jsonl, "
                         "fallback: rounds/round<N-1>/judge_results.jsonl)")
    ap.add_argument("--judge_label",
                    help="label to put on entry.judge.round (default: round<N>)")
    ap.add_argument("--no_serve", action="store_true",
                    help="just write index.json and exit")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent.parent          # rubric_learning/
    repo_root = here.parent.parent                          # repo root
    round_dir = here / "rounds" / f"round{args.round}"
    sample_path = round_dir / "sample.jsonl"
    if not sample_path.exists():
        raise SystemExit(f"missing {sample_path}; run 01_sample_for_round first")

    sample = load_jsonl(str(sample_path))

    # judge results (optional, just for inline display)
    if args.judge_results:
        judge_path = Path(args.judge_results)
    else:
        judge_path = round_dir / f"judge_round{args.round}.jsonl"
        if not judge_path.exists() and args.round > 0:
            judge_path = here / "rounds" / f"round{args.round - 1}" / "judge_results.jsonl"
    judge_by_uid = {}
    if judge_path.exists():
        for r in load_jsonl(str(judge_path)):
            uid = r.get("uid")
            if uid and r.get("status") == "ok":
                judge_by_uid[uid] = r
    judge_label = args.judge_label or f"round{args.round}"

    entries = []
    for r in sample:
        uid = r.get("uid")
        if not uid:
            continue
        e = {
            "uid":           uid,
            "op":            r.get("op"),
            "src_path":      r.get("src_path"),
            "tgt_path":      r.get("tgt_path"),
            "instruction":   r.get("instruction"),
            "source_subset": r.get("source_subset"),
            "edit_type":     r.get("edit_type"),
        }
        ai = aspect_info(e["src_path"], e["tgt_path"])
        if ai:
            e["aspect"] = ai
        j = judge_by_uid.get(uid)
        if j:
            e["judge"] = {
                "model":    j.get("model", ""),
                "round":    judge_label,
                "scores":   j.get("scores"),
                "weighted": j.get("weighted"),
                "verdict":  j.get("verdict"),
                "reason":   j.get("reason"),
                "hard_rule_fired":     j.get("hard_rule_fired", ""),
                "aspect_diff_pct":     j.get("aspect_diff_pct"),
            }
        entries.append(e)

    index_path = round_dir / "index.json"
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=0)
    print(f"wrote {index_path} ({len(entries)} entries, "
          f"{sum(1 for e in entries if 'judge' in e)} with judge)")

    if args.no_serve:
        return 0

    html_path = Path(args.html) if args.html \
        else repo_root / "sampling_and_filter" / "review" / "annotate.html"
    if not html_path.exists():
        raise SystemExit(f"missing html {html_path}; pass --html")

    if args.allow:
        allow = list(args.allow)
    else:
        # infer from src/tgt paths in the sample
        prefixes = set()
        for e in entries:
            for k in ("src_path", "tgt_path"):
                p = e.get(k)
                if p and p.startswith("/"):
                    parts = p.strip("/").split("/")
                    if parts:
                        prefixes.add("/" + parts[0])
        allow = sorted(prefixes) or [str(repo_root)]
        print("inferred --allow:", allow)

    server_script = repo_root / "sampling_and_filter" / "src" / "review_server.py"
    cmd = [
        sys.executable, str(server_script),
        "--port", str(args.port),
        "--bind", args.bind,
        "--index", str(index_path),
        "--html", str(html_path),
    ]
    for a in allow:
        cmd += ["--allow", a]
    print("$ " + " ".join(cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
