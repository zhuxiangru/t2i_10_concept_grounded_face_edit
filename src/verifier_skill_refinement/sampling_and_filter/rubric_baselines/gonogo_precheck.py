"""go/no-go pre-check: do EditReward / EditScore already catch the micro-defects?

Reads a manifest of expert-labelled cases, scores each with both baselines via
their /score_batch APIs, and reports discrimination on the REVERSAL BAND (the
hard preservation-critical subset) vs the FULL set. The band numbers decide the
go/no-go; the full-set numbers are the "87% false-green-light" contrast.

Decision logic (see PAPER1_SCOPE_AND_GONOGO_PLAN.md §3):
  - We care most about MISS RATE on the band = fraction of truly-BAD edits the
    scorer wrongly lets through (FP-priority: admitting bad data is the fatal
    error for data selection).
  - AUROC is threshold-free, so it compares EditReward's uncalibrated relative
    score and EditScore's 0-25 score on equal footing.

Manifest format — JSONL, one case per line:
  {"id": "...", "instruction": "...",
   "source_image": "/abs/path/src.png", "edited_image": "/abs/path/edit.png",
   "gt": "good" | "bad",        # expert BLIND verdict; "bad" = has a defect
   "band": true | false}        # true = in the reversal band (hard case)
If "band" is missing, the case is treated as in-band (whole set = band).

Usage:
  python gonogo_precheck.py cases.jsonl \
      --editreward http://localhost:8101 --editscore http://localhost:8102 \
      --out gonogo_report.json
"""
import argparse
import base64
import json
import os
import sys
import urllib.request


def _to_payload_image(path_or_b64):
    """Eval runs on the mac but the scorer APIs live on the box, so a local image
    path won't resolve remotely. If it's a local file, read + base64-encode it
    (the box wrappers' _resolve decodes base64). Otherwise pass through (already
    base64, or a path that exists on the box)."""
    if os.path.exists(path_or_b64):
        with open(path_or_b64, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    return path_or_b64


def load_manifest(path):
    cases = []
    with open(path) as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            c = json.loads(line)
            for k in ("instruction", "source_image", "edited_image", "gt"):
                if k not in c:
                    raise ValueError(f"line {ln}: missing '{k}'")
            if c["gt"] not in ("good", "bad"):
                raise ValueError(f"line {ln}: gt must be 'good'/'bad', got {c['gt']!r}")
            c.setdefault("band", True)
            c.setdefault("id", f"case_{ln}")
            cases.append(c)
    return cases


def score_all(base_url, cases, chunk=16):
    """Return list of scores aligned with `cases` (None where the scorer errored)."""
    scores = [None] * len(cases)
    for i in range(0, len(cases), chunk):
        batch = cases[i:i + chunk]
        payload = {"items": [
            {"instruction": c["instruction"],
             "source_image": _to_payload_image(c["source_image"]),
             "edited_image": _to_payload_image(c["edited_image"])} for c in batch]}
        req = urllib.request.Request(
            base_url.rstrip("/") + "/score_batch",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            out = json.loads(resp.read())
        for j, s in enumerate(out["scores"]):
            scores[i + j] = s
        done = min(i + chunk, len(cases))
        print(f"  {base_url}: {done}/{len(cases)} scored", file=sys.stderr)
    return scores


def auroc(pos_scores, neg_scores):
    """AUROC that a random positive (good) scores higher than a random negative
    (bad). Ties count 0.5. Returns None if either group is empty."""
    if not pos_scores or not neg_scores:
        return None
    wins = 0.0
    for p in pos_scores:
        for n in neg_scores:
            wins += 1.0 if p > n else (0.5 if p == n else 0.0)
    return wins / (len(pos_scores) * len(neg_scores))


def analyze(name, scores, cases):
    """Report on a (name, scores, cases) slice."""
    good = [s for s, c in zip(scores, cases) if s is not None and c["gt"] == "good"]
    bad = [s for s, c in zip(scores, cases) if s is not None and c["gt"] == "bad"]
    dropped = sum(1 for s in scores if s is None)
    res = {"n_good": len(good), "n_bad": len(bad), "n_scored_none": dropped,
           "auroc_good_over_bad": auroc(good, bad)}
    # Threshold sweep: accept if score >= t. miss_rate = bad accepted / bad;
    # false_reject = good rejected / good. Sweep over observed score values.
    vals = sorted(set(good + bad))
    sweep = []
    for t in vals:
        bad_accepted = sum(1 for s in bad if s >= t)
        good_rejected = sum(1 for s in good if s < t)
        sweep.append({
            "threshold": t,
            "miss_rate": bad_accepted / len(bad) if bad else None,
            "false_reject_rate": good_rejected / len(good) if good else None,
        })
    res["sweep"] = sweep
    # Operating point: the strictest threshold (highest) that still accepts >=90%
    # of good edits, and its miss rate there (FP-priority read).
    op = None
    for row in sweep:
        if row["false_reject_rate"] is not None and row["false_reject_rate"] <= 0.10:
            if op is None or row["threshold"] > op["threshold"]:
                op = row
    res["op_at_90pct_good_kept"] = op
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("--editreward", default="http://localhost:8101")
    ap.add_argument("--editscore", default="http://localhost:8102")
    ap.add_argument("--out", default="gonogo_report.json")
    ap.add_argument("--chunk", type=int, default=16)
    args = ap.parse_args()

    cases = load_manifest(args.manifest)
    band = [c for c in cases]  # index-aligned helpers below
    print(f"loaded {len(cases)} cases "
          f"({sum(c['band'] for c in cases)} in band, "
          f"{sum(c['gt']=='bad' for c in cases)} bad)", file=sys.stderr)

    report = {"manifest": args.manifest, "n_cases": len(cases), "scorers": {}}
    all_scores = {}
    for name, url in (("EditReward", args.editreward), ("EditScore", args.editscore)):
        print(f"scoring with {name} @ {url} ...", file=sys.stderr)
        scores = score_all(url, cases, chunk=args.chunk)
        all_scores[name] = scores
        band_idx = [i for i, c in enumerate(cases) if c["band"]]
        report["scorers"][name] = {
            "url": url,
            "raw_scores": scores,
            "on_band": analyze(name, [scores[i] for i in band_idx],
                               [cases[i] for i in band_idx]),
            "on_full": analyze(name, scores, cases),
        }

    # Per-case records: metadata + every scorer's score in one place, so a
    # reversal-band definition can be applied OFFLINE later without re-scoring.
    report["cases"] = [
        {"id": c.get("id"), "gt": c["gt"], "band": c["band"],
         "op": c.get("op"), "manual_causes": c.get("manual_causes"),
         **{name: all_scores[name][i] for name in all_scores}}
        for i, c in enumerate(cases)
    ]

    with open(args.out, "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    # Console summary — the decision numbers.
    print("\n==================== GO / NO-GO SUMMARY ====================")
    print(f"{'scorer':<12} {'slice':<6} {'AUROC':>7} {'miss@90%good':>13}  n(good/bad)")
    for name in report["scorers"]:
        for slc in ("on_band", "on_full"):
            a = report["scorers"][name][slc]
            auc = a["auroc_good_over_bad"]
            op = a["op_at_90pct_good_kept"]
            miss = op["miss_rate"] if op else None
            auc_s = f"{auc:.3f}" if auc is not None else "  n/a"
            miss_s = f"{miss:.3f}" if miss is not None else "  n/a"
            print(f"{name:<12} {slc[3:]:<6} {auc_s:>7} {miss_s:>13}  "
                  f"{a['n_good']}/{a['n_bad']}")
    print("\nDecision: high AUROC + low miss on BAND -> baseline good enough (stop rubric).")
    print("          low AUROC / high miss on BAND -> rubric justified; this is the motivation number.")
    print(f"\nfull report -> {args.out}")


if __name__ == "__main__":
    main()
