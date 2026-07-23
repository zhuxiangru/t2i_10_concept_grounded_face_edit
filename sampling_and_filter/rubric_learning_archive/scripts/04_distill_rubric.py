"""04_distill_rubric.py — Generate the distill prompt for the next round.

This script does NOT call any LLM itself. It assembles the inputs (current
rubric + diff_report + agreement) into one prompt file ready to paste into
a fresh Claude code / Codex / Sonnet window. The distiller LLM should then
write the new rubric to rubrics/round<N+1>.md.

Why no automatic LLM call:
  - Distillation needs a fresh context (no prior conversation contamination).
  - We want the human to see and possibly edit the proposed rubric.
  - Different rounds may use different distiller models for comparison.

Usage:
  python 04_distill_rubric.py --round 0
  # writes rounds/round0/distill_prompt.md, ready to feed to the agent
"""

import argparse
import json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True,
                    help="round whose data is being distilled. The output is "
                         "the prompt to produce round<N+1>.md")
    ap.add_argument("--rubric", type=str, default=None,
                    help="path to the current rubric markdown. Defaults to "
                         "rubrics/round<round>.md")
    ap.add_argument("--target_round", type=int, default=None,
                    help="round number of the NEW rubric to be produced "
                         "(default: round+1)")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent.parent
    round_dir = here / "rounds" / f"round{args.round}"
    rubric_dir = here / "rubrics"
    target_round = args.target_round if args.target_round is not None else args.round + 1

    rubric_path = Path(args.rubric) if args.rubric \
        else rubric_dir / f"round{args.round}.md"
    cur_rubric = rubric_path.read_text(encoding="utf-8")
    diff       = (round_dir / "diff_report.md").read_text(encoding="utf-8")
    agree      = (round_dir / "agreement.json").read_text(encoding="utf-8")
    distill    = (here / "PROMPT_DISTILL.md").read_text(encoding="utf-8")

    out = (
        "# Distill Round " + str(target_round) + " Rubric\n\n"
        "## Instructions\n\n"
        "" + distill + "\n\n"
        "================================\n\n"
        "## Inputs\n\n"
        "### `current_rubric` (" + str(rubric_path) + ")\n\n"
        "" + cur_rubric + "\n\n"
        "### `agreement_metrics` (rounds/round" + str(args.round) + "/agreement.json)\n\n"
        "```json\n" + agree + "\n```\n\n"
        "### `diff_report` (rounds/round" + str(args.round) + "/diff_report.md)\n\n"
        "" + diff + "\n\n"
        "================================\n\n"
        "## Output\n\n"
        "Write the full new rubric below the line. It should be saved to\n"
        "`rubrics/round" + str(target_round) + ".md` and re-judged on the same image set\n"
        "(or a superset) to verify agreement improvement.\n\n"
        "----\n"
    )

    out_path = round_dir / "distill_prompt.md"
    out_path.write_text(out, encoding="utf-8")
    print("wrote", out_path)
    print("\nNext step: open a fresh Claude/Codex window, paste this file's contents,")
    print("and save the model's reply to:")
    print(f"  rubrics/round{target_round}.md")


if __name__ == "__main__":
    main()
