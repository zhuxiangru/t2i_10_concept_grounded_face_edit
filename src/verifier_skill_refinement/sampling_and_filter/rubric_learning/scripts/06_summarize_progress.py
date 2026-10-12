"""06_summarize_progress.py — Agreement curve across all completed rounds.

Walks rounds/round*/agreement.json and emits:
  - rubric_learning/PROGRESS.md   markdown table + per-op breakdown
  - stdout summary

Usage:
  python 06_summarize_progress.py
  python 06_summarize_progress.py --out PROGRESS.md
"""

import argparse
import json
import re
from pathlib import Path


def round_num(p):
    m = re.match(r"round(\d+)$", p.name)
    return int(m.group(1)) if m else -1


def load_agreements(rounds_dir):
    out = []
    for d in sorted(rounds_dir.iterdir(), key=round_num):
        if not d.is_dir() or round_num(d) < 0:
            continue
        ap = d / "agreement.json"
        if not ap.exists():
            continue
        try:
            a = json.loads(ap.read_text(encoding="utf-8"))
            a["_round"] = round_num(d)
            out.append(a)
        except json.JSONDecodeError:
            continue
    return out


def render_markdown(agreements):
    if not agreements:
        return "# Progress\n\nNo agreement.json files found.\n"

    lines = ["# Rubric-Learning Progress", ""]
    lines += [
        "## Overall agreement",
        "",
        "| round | rubric label | n | agree | agreement% | claude pass% | human pass% | claude=PASS,human=FAIL | claude=FAIL,human=PASS |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for a in agreements:
        c = a.get("confusion", {})
        lines.append(
            f"| {a['_round']} | {a.get('rubric','')} | {a['n']} | {a['agree']} | "
            f"{a['agreement_pct']}% | {a['claude_pass_rate']}% | {a['human_pass_rate']}% | "
            f"{c.get('claude_pass_human_fail', 0)} | {c.get('claude_fail_human_pass', 0)} |"
        )

    # per-op pivot: rows = ops, cols = rounds (agreement rate per cell)
    all_ops = set()
    for a in agreements:
        all_ops.update(a.get("per_op", {}).keys())
    ops = sorted(all_ops)
    if ops:
        lines += ["", "## Per-op agreement % per round", ""]
        header = "| op | " + " | ".join(f"r{a['_round']}" for a in agreements) + " |"
        sep = "|---|" + "|".join("---:" for _ in agreements) + "|"
        lines += [header, sep]
        for op in ops:
            cells = []
            for a in agreements:
                s = a.get("per_op", {}).get(op)
                if not s:
                    cells.append("-")
                    continue
                n = s["n"]
                agree = s["agree"]
                pct = round(100 * agree / max(n, 1), 1)
                cells.append(f"{pct}% ({agree}/{n})")
            lines.append(f"| {op} | " + " | ".join(cells) + " |")

    # delta vs round 0
    lines += ["", "## Delta vs round 0", ""]
    if len(agreements) > 1:
        base = agreements[0]["agreement_pct"]
        lines.append("| round | agreement% | Δ vs r0 |")
        lines.append("|---:|---:|---:|")
        for a in agreements:
            d = round(a["agreement_pct"] - base, 1)
            sign = "+" if d > 0 else ""
            lines.append(f"| {a['_round']} | {a['agreement_pct']}% | {sign}{d} pp |")
    else:
        lines.append("Only one round; come back after round 1 is judged.")

    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None,
                    help="path to write the markdown summary (default: "
                         "<rubric_learning>/PROGRESS.md)")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent.parent
    rounds_dir = here / "rounds"
    agreements = load_agreements(rounds_dir)

    md = render_markdown(agreements)
    out_path = Path(args.out) if args.out else here / "PROGRESS.md"
    out_path.write_text(md, encoding="utf-8")
    print(f"wrote {out_path}")

    # short stdout summary
    if agreements:
        for a in agreements:
            print(f"  round{a['_round']:>2} ({a.get('rubric','')}): "
                  f"{a['agreement_pct']}%  "
                  f"(claude pass {a['claude_pass_rate']}%, "
                  f"human pass {a['human_pass_rate']}%, n={a['n']})")
        if len(agreements) >= 2:
            best = max(agreements, key=lambda x: x["agreement_pct"])
            print(f"\nbest so far: round{best['_round']} = {best['agreement_pct']}%")


if __name__ == "__main__":
    main()
