#!/usr/bin/env python3
"""Compute agreement between v3 judge output and human annotations.

Phase 3 of the blinded-judgment pipeline. Pure code — no LLM/agent
involvement. Reads judge output (from a blinded window that never saw
human labels) and annotations.json (with human labels), joins them by
uid, and reports:

- overall agreement rate
- confusion matrix (TP/TN/FP/FN)
- per-op agreement breakdown
- border-case stats (min score in 5-6 band)
- divergence list (uid, human_verdict, judge_verdict, min_scores)

Why this is a separate script:
- The main "judgment" agent must never see human_verdict; this analysis
  script is where the two ever meet.
- Being pure code avoids agent-context leakage that would let a future
  agent window inadvertently anchor to human labels.

Usage
-----
    python3 10_compute_agreement.py \\
        rounds/round2/judge_agentloop_v3.jsonl \\
        rounds/round2/annotations.json \\
        --divergences-out rounds/round2/divergences_v3.jsonl \\
        --corrections rounds/round1/human_label_corrections_v3.json

Outputs:
- stdout: markdown-style summary
- (optional) --divergences-out: one row per mismatch, with fields for
  downstream HTML-review generation
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def load_judge(judge_path: Path) -> dict[str, dict]:
    out = {}
    with judge_path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            out[r["uid"]] = r
    return out


def load_annotations(anns_path: Path) -> dict[str, dict]:
    with anns_path.open() as f:
        anns = json.load(f)
    return {a["uid"]: a for a in anns}


def load_corrections(corr_path: Path | None) -> dict[str, str]:
    """Optional: apply human_label_corrections_v3.json overrides."""
    if corr_path is None or not corr_path.exists():
        return {}
    with corr_path.open() as f:
        data = json.load(f)
    return data.get("corrections", {})


def is_border(r: dict) -> bool:
    """True if either min score falls in the 5-6 border band."""
    m = r.get("min_modify_score")
    p = r.get("min_preserve_score")
    if m is None or p is None:
        return False
    return 5 <= min(m, p) <= 6


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("judge_jsonl", type=Path, help="v3 judge output JSONL")
    p.add_argument("annotations", type=Path, help="annotations.json with human labels")
    p.add_argument("--corrections", type=Path, default=None,
                   help="optional human_label_corrections_v3.json to apply")
    p.add_argument("--divergences-out", type=Path, default=None,
                   help="optional path to write divergences JSONL for HTML review")
    args = p.parse_args(argv)

    if not args.judge_jsonl.exists():
        print(f"error: {args.judge_jsonl} does not exist", file=sys.stderr)
        return 1
    if not args.annotations.exists():
        print(f"error: {args.annotations} does not exist", file=sys.stderr)
        return 1

    judge = load_judge(args.judge_jsonl)
    anns = load_annotations(args.annotations)
    corrections = load_corrections(args.corrections)

    # Confusion counters
    tp = tn = fp = fn = 0
    n_total = 0
    n_skip = 0
    n_missing_from_judge = 0
    per_op_matched: dict[str, int] = defaultdict(int)
    per_op_total: dict[str, int] = defaultdict(int)
    divergences = []
    border_stats = {"matched": 0, "diverged": 0}

    for uid, a in anns.items():
        op = a.get("op", "?")
        # Prefer correction if present; else original human_verdict
        human = corrections.get(uid, a.get("manual_verdict"))
        if human not in ("pass", "fail"):
            n_skip += 1
            continue
        r = judge.get(uid)
        if r is None:
            n_missing_from_judge += 1
            continue
        my = r.get("verdict_by_min_target")
        n_total += 1
        per_op_total[op] += 1
        border = is_border(r)
        if my == human:
            per_op_matched[op] += 1
            if border:
                border_stats["matched"] += 1
            if my == "pass":
                tp += 1
            else:
                tn += 1
        else:
            if border:
                border_stats["diverged"] += 1
            if my == "pass" and human == "fail":
                fp += 1
                div_type = "false-pass"
            elif my == "fail" and human == "pass":
                fn += 1
                div_type = "false-fail"
            else:
                div_type = "other"
            divergences.append({
                "uid": uid,
                "op": op,
                "human_verdict": human,
                "judge_verdict": my,
                "min_modify_score": r.get("min_modify_score"),
                "min_preserve_score": r.get("min_preserve_score"),
                "divergence_type": div_type,
                "is_border": border,
                "human_correction_applied": uid in corrections,
                "instruction": a.get("instruction", ""),
                "manual_note": a.get("manual_note", ""),
                "manual_causes": a.get("manual_causes", []),
                "modify_targets": r.get("modify_targets", []),
                "preserve_targets": r.get("preserve_targets", []),
                "notes": r.get("notes", ""),
            })

    matched = tp + tn
    agreement = 100 * matched / n_total if n_total else 0.0

    print("# Agreement Report")
    print()
    print(f"- Judge output: `{args.judge_jsonl}` ({len(judge)} records)")
    print(f"- Annotations: `{args.annotations}` ({len(anns)} records)")
    if corrections:
        print(f"- Corrections applied: `{args.corrections}` ({len(corrections)} overrides)")
    print()
    print("## Overall")
    print()
    print(f"| Metric | Value |")
    print(f"|---|---|")
    print(f"| Total judged | {n_total} |")
    print(f"| Matched (agreement) | {matched} / {n_total} = **{agreement:.1f}%** |")
    print(f"| Skipped (human label != pass/fail) | {n_skip} |")
    print(f"| Missing from judge output | {n_missing_from_judge} |")
    print()
    print(f"## Confusion Matrix")
    print()
    print(f"| | human=pass | human=fail |")
    print(f"|---|---:|---:|")
    print(f"| **judge=pass** | TP {tp} | FP {fp} |")
    print(f"| **judge=fail** | FN {fn} | TN {tn} |")
    print()

    print(f"## Per-op agreement")
    print()
    print(f"| Op | Matched / Total | Agreement |")
    print(f"|---|---:|---:|")
    for op in sorted(per_op_total):
        m, t = per_op_matched[op], per_op_total[op]
        rate = 100 * m / t if t else 0.0
        print(f"| {op} | {m}/{t} | {rate:.1f}% |")
    print()

    print(f"## Border case (min ∈ [5, 6]) breakdown")
    print()
    n_border = border_stats["matched"] + border_stats["diverged"]
    if n_border:
        print(f"- Border samples: {n_border}")
        print(f"- Matched at border: {border_stats['matched']} ({100*border_stats['matched']/n_border:.1f}%)")
        print(f"- Diverged at border: {border_stats['diverged']} ({100*border_stats['diverged']/n_border:.1f}%)")
        print()
        print("Interpretation: border cases are where min score sits on the pass/fail threshold; "
              "high border-diverge rate suggests calibration around the 5-mark is fragile.")
    else:
        print("- No border samples in this batch.")
    print()

    print(f"## Divergences ({len(divergences)} total)")
    print()
    print(f"| # | uid | op | human | judge | min_m | min_p | border | type |")
    print(f"|---|---|---|---|---|---:|---:|---|---|")
    for i, d in enumerate(divergences, 1):
        b = "✓" if d["is_border"] else ""
        c = " (label corrected)" if d["human_correction_applied"] else ""
        print(f"| {i} | `{d['uid']}` | {d['op']} | {d['human_verdict']}{c} | "
              f"{d['judge_verdict']} | {d['min_modify_score']} | {d['min_preserve_score']} | "
              f"{b} | {d['divergence_type']} |")
    print()

    if args.divergences_out:
        args.divergences_out.parent.mkdir(parents=True, exist_ok=True)
        with args.divergences_out.open("w") as f:
            for d in divergences:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
        print(f"Wrote {len(divergences)} divergences to `{args.divergences_out}` "
              f"(for downstream HTML review)")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
