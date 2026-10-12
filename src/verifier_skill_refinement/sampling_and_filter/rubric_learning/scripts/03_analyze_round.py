"""03_analyze_round.py — Compute agreement metrics + diff_report.md for one round.

Reads:
  rounds/round<N>/annotations.json     human labels
  rounds/round<N>/judge_results.jsonl  judge verdicts under rubrics/round<N-1>.md
                                       (or round<N>.md if rejudged)

Writes:
  rounds/round<N>/agreement.json
  rounds/round<N>/diff_report.md

Annotation format (one of):
  - judge_results.jsonl  : list of dicts with uid, scores, weighted, verdict, reason
  - annotations.json     : list of dicts with uid, op, instruction, manual_verdict,
                           manual_note, optional claude_judge field

Usage:
  python 03_analyze_round.py --round 0
  python 03_analyze_round.py --round 1 --judge_results rounds/round1/judge_round1.jsonl
"""

import argparse
import json
import os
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


def join_human_judge(human, judge_by_uid):
    out = []
    for h in human:
        if h.get("manual_verdict") == "skip":
            continue
        uid = h["uid"]
        # judge could be embedded under "claude_judge" or looked up
        emb = h.get("claude_judge")
        if emb and emb.get("verdict"):
            j = emb
        else:
            j = judge_by_uid.get(uid)
        if not j:
            continue
        if j.get("status") and j["status"] != "ok":
            continue
        out.append({
            "uid":             uid,
            "op":              h["op"],
            "instruction":     h["instruction"],
            "manual_verdict":  h["manual_verdict"],
            "manual_note":     h.get("manual_note", ""),
            "judge_verdict":   j.get("verdict"),
            "judge_weighted":  j.get("weighted"),
            "judge_scores":    j.get("scores", {}),
            "judge_reason":    j.get("reason", ""),
            "hard_rule_fired":     j.get("hard_rule_fired", ""),
            "hard_rule_checklist": j.get("hard_rule_checklist", ""),
        })
    return out


def confusion(joined):
    mat = {("pass","pass"): 0, ("pass","fail"): 0,
           ("fail","pass"): 0, ("fail","fail"): 0}
    for x in joined:
        mat[(x["judge_verdict"], x["manual_verdict"])] += 1
    return mat


def agreement_dict(joined, rubric_label):
    mat = confusion(joined)
    n = len(joined)
    agree = mat[("pass","pass")] + mat[("fail","fail")]
    out = {
        "rubric": rubric_label,
        "n": n,
        "agree": agree,
        "agreement_pct": round(100 * agree / max(n, 1), 1),
        "confusion": {
            "claude_pass_human_pass": mat[("pass","pass")],
            "claude_pass_human_fail": mat[("pass","fail")],
            "claude_fail_human_pass": mat[("fail","pass")],
            "claude_fail_human_fail": mat[("fail","fail")],
        },
        "claude_pass_rate": round(100 * sum(1 for x in joined if x["judge_verdict"]=="pass") / max(n, 1), 1),
        "human_pass_rate":  round(100 * sum(1 for x in joined if x["manual_verdict"]=="pass") / max(n, 1), 1),
        "per_op": {},
    }
    ops = sorted(set(x["op"] for x in joined))
    for op in ops:
        sub = [x for x in joined if x["op"] == op]
        a = sum(1 for x in sub if x["judge_verdict"] == x["manual_verdict"])
        out["per_op"][op] = {
            "n": len(sub),
            "agree": a,
            "claude_pass": sum(1 for x in sub if x["judge_verdict"]=="pass"),
            "human_pass":  sum(1 for x in sub if x["manual_verdict"]=="pass"),
        }
    return out


def fmt_case(x, mark):
    s = x["judge_scores"]
    note = ""
    if x.get("manual_note"):
        note = f"\n  *human note*: {x['manual_note']}"
    hr_fired = ""
    if x.get("hard_rule_fired"):
        hr_fired = f"\n- Claude fired hard rule: **{x['hard_rule_fired']}**"
    hr_check = ""
    if x.get("hard_rule_checklist"):
        cl = str(x["hard_rule_checklist"]).replace("\\n", "\n").strip()
        # indent each line
        cl_indented = "\n".join("    " + ln for ln in cl.splitlines() if ln.strip())
        hr_check = f"\n- Claude hard-rule self-check:\n{cl_indented}"
    return (
        f"### {mark}  [{x['op']}] `{x['uid']}`\n\n"
        f"**Instruction**: {x['instruction']}\n\n"
        f"- Claude verdict: **{x['judge_verdict']}**, weighted={x['judge_weighted']:.3f}\n"
        f"  - compliance={s.get('compliance',0):.2f}, realism={s.get('realism',0):.2f}, "
        f"preservation={s.get('preservation',0):.2f}, technical={s.get('technical',0):.2f}\n"
        f"- Claude reason: *{x['judge_reason']}*"
        + hr_fired + hr_check + "\n"
        f"- Human verdict: **{x['manual_verdict']}**" + note + "\n"
    )


def render_diff_report(joined, agreement, rubric_label):
    mat = agreement["confusion"]
    lines = [
        f"# Diff Report — {rubric_label}",
        "",
        f"Total annotated: **{agreement['n']}**  (skips excluded)",
        f"Agreement: **{agreement['agreement_pct']}%** ({agreement['agree']}/{agreement['n']})",
        f"Claude pass rate: {agreement['claude_pass_rate']}%   Human pass rate: {agreement['human_pass_rate']}%",
        "",
        "## Confusion matrix",
        "",
        "|              | Human=PASS | Human=FAIL |",
        "|---|---:|---:|",
        f'| Claude=PASS | {mat["claude_pass_human_pass"]} | {mat["claude_pass_human_fail"]} **(too lenient)** |',
        f'| Claude=FAIL | {mat["claude_fail_human_pass"]} **(too strict)** | {mat["claude_fail_human_fail"]} |',
        "",
        "## Per-op",
        "",
        "| op | n | Claude pass | Human pass | agree |",
        "|---|---:|---:|---:|---:|",
    ]
    for op, s in sorted(agreement["per_op"].items()):
        lines.append(f"| {op} | {s['n']} | {s['claude_pass']} | {s['human_pass']} | {s['agree']} |")

    disagree = [x for x in joined if x["judge_verdict"] != x["manual_verdict"]]
    too_lenient = [x for x in disagree if x["judge_verdict"]=="pass" and x["manual_verdict"]=="fail"]
    too_strict  = [x for x in disagree if x["judge_verdict"]=="fail" and x["manual_verdict"]=="pass"]

    lines += ["", "## Disagreement cases", ""]
    lines.append(f"### Claude=PASS, human=FAIL  ({len(too_lenient)} cases — Claude too lenient)")
    lines.append("")
    for x in too_lenient:
        lines.append(fmt_case(x, "🟢→🔴"))
    lines.append(f"### Claude=FAIL, human=PASS  ({len(too_strict)} cases — Claude too strict)")
    lines.append("")
    for x in too_strict:
        lines.append(fmt_case(x, "🔴→🟢"))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--annotations",
                    help="path to human annotations.json (default: rounds/round<N>/annotations.json)")
    ap.add_argument("--judge_results",
                    help="path to judge_results.jsonl (default: pull from "
                         "annotations.claude_judge if embedded, else "
                         "rounds/round<N>/judge_results.jsonl)")
    ap.add_argument("--rubric_label",
                    help="label for this rubric in the report (default: round<N>)")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent.parent
    round_dir = here / "rounds" / f"round{args.round}"
    round_dir.mkdir(parents=True, exist_ok=True)

    ann_path = Path(args.annotations) if args.annotations else round_dir / "annotations.json"
    if not ann_path.exists():
        raise SystemExit(f"missing {ann_path}")
    human = json.loads(ann_path.read_text(encoding="utf-8"))

    judge_path = Path(args.judge_results) if args.judge_results else round_dir / "judge_results.jsonl"
    judge_records = load_jsonl(str(judge_path))
    judge_by_uid = {r["uid"]: r for r in judge_records if r.get("uid")}

    joined = join_human_judge(human, judge_by_uid)
    if not joined:
        raise SystemExit("no records joined; check annotations and judge results")

    label = args.rubric_label or f"round{args.round}"
    a = agreement_dict(joined, label)

    (round_dir / "agreement.json").write_text(
        json.dumps(a, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved {round_dir / 'agreement.json'}")

    (round_dir / "diff_report.md").write_text(
        render_diff_report(joined, a, label), encoding="utf-8")
    print(f"saved {round_dir / 'diff_report.md'}")

    print(f"\nAgreement: {a['agreement_pct']}% ({a['agree']}/{a['n']})")
    print(f"Claude=PASS,human=FAIL: {a['confusion']['claude_pass_human_fail']}")
    print(f"Claude=FAIL,human=PASS: {a['confusion']['claude_fail_human_pass']}")


if __name__ == "__main__":
    main()
