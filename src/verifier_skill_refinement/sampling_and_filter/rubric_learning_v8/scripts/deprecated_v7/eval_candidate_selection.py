"""Score v7 candidate selection against human preference labels.

Two metrics, because they fail differently:

  * top-1 accuracy -- did selection pick the human-preferred candidate?  This
    is the metric that matters, but on a 10-candidate group a random picker
    scores 10%, and with only 29 groups the 95% CI is roughly +-18pp.  Treat it
    as a sanity gate, not a benchmark.
  * pairwise accuracy -- over all ranked pairs within a group, how often does
    the DP15 order agree with the human order?  It uses every pair rather than
    just the winner, so it degrades gracefully and detects "ranks roughly right
    but misses the top" cases that top-1 reports as a flat zero.

Labels stay in a SEPARATE file (``--labels-manifest``) so the scored run cannot
see them.  ``build_candidate_manifest`` deliberately writes no labels; joining
them only at evaluation time keeps the selection run blind.

Rows are checked against the manifest: a group missing scored candidates, or a
scored row for a candidate that is not in the group, is an error rather than a
silently dropped row -- both would quietly change the denominator.

Usage:
    python -m rubric_learning_v7.scripts.eval_candidate_selection \
        rubric_learning_v7/data/candidate_groups_all.jsonl \
        --selection rubric_learning_v7/rounds/candidate_selection.jsonl \
        --labels-manifest rubric_learning_v7/data/candidate_labels.jsonl --json
"""
from __future__ import annotations

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rubric_learning_v7.orchestrator.candidate_selector import DEFAULT_GATE_SCORE
from rubric_learning_v7.validators.candidate_group_validator import load_candidate_groups


def _load_labels(path: Path) -> dict:
    """group_id -> {candidate_id: preference_rank} (rank 1 = best)."""
    labels: dict = {}
    for group in load_candidate_groups(path):
        ranks = {}
        for candidate in group.get("candidates") or []:
            rank = candidate.get("preference_rank")
            if isinstance(rank, int) and not isinstance(rank, bool):
                ranks[str(candidate["candidate_id"])] = rank
        if ranks:
            labels[group["group_id"]] = ranks
    return labels


def evaluate(groups: list, selections: dict, labels: dict, gate_score: int) -> dict:
    group_ids = {g["group_id"] for g in groups}

    stray = sorted(set(selections) - group_ids)
    if stray:
        raise ValueError(f"selection rows for unknown group id(s): {stray}")

    report = {
        "gate_score": gate_score,
        "groups_in_manifest": len(groups),
        "groups_with_selection": 0,
        "groups_with_labels": 0,
        "selected": 0,
        "no_qualified": 0,
        "top1_scored": 0,
        "top1_correct": 0,
        "pairs_scored": 0,
        "pairs_correct": 0,
        "per_group": [],
    }

    for group in groups:
        gid = group["group_id"]
        decision = selections.get(gid)
        if decision is None:
            continue
        report["groups_with_selection"] += 1

        known = {str(c["candidate_id"]) for c in group["candidates"]}
        ranked_ids = {str(item["candidate_id"]) for item in decision.get("ranked") or []}
        unknown = sorted(ranked_ids - known)
        if unknown:
            raise ValueError(f"group {gid!r}: ranked candidate(s) not in manifest: {unknown}")
        missing = sorted(known - ranked_ids)
        if missing:
            raise ValueError(f"group {gid!r}: no scored result for candidate(s): {missing}")

        selected = decision.get("selected_candidate_id")
        if selected is None:
            report["no_qualified"] += 1
        else:
            report["selected"] += 1

        ranks = labels.get(gid)
        entry = {
            "group_id": gid,
            "selected_candidate_id": selected,
            "n_qualified": len(decision.get("qualified_candidate_ids") or []),
        }

        if ranks:
            report["groups_with_labels"] += 1
            best_rank = min(ranks.values())
            gold = {cid for cid, r in ranks.items() if r == best_rank}
            entry["gold_candidate_ids"] = sorted(gold)

            report["top1_scored"] += 1
            correct = selected is not None and selected in gold
            entry["top1_correct"] = correct
            if correct:
                report["top1_correct"] += 1

            # Pairwise: only pairs the humans actually ordered (distinct ranks),
            # scored against the DP15-driven position in `ranked`.
            order = {
                str(item["candidate_id"]): index
                for index, item in enumerate(decision.get("ranked") or [])
            }
            pairs = correct_pairs = 0
            for a, b in combinations(sorted(ranks), 2):
                if ranks[a] == ranks[b] or a not in order or b not in order:
                    continue
                pairs += 1
                human_prefers_a = ranks[a] < ranks[b]
                model_prefers_a = order[a] < order[b]
                if human_prefers_a == model_prefers_a:
                    correct_pairs += 1
            entry["pairs"] = pairs
            entry["pairs_correct"] = correct_pairs
            report["pairs_scored"] += pairs
            report["pairs_correct"] += correct_pairs

        report["per_group"].append(entry)

    report["top1_accuracy"] = (
        report["top1_correct"] / report["top1_scored"] if report["top1_scored"] else None
    )
    report["pairwise_accuracy"] = (
        report["pairs_correct"] / report["pairs_scored"] if report["pairs_scored"] else None
    )
    return report


def _print(report: dict) -> None:
    print("=" * 68)
    print(f"groups in manifest:     {report['groups_in_manifest']}")
    print(f"groups with selection:  {report['groups_with_selection']}")
    print(f"  selected:             {report['selected']}")
    print(f"  no qualified:         {report['no_qualified']}")
    print(f"groups with labels:     {report['groups_with_labels']}")
    print()
    if report["top1_scored"]:
        acc = report["top1_accuracy"]
        print(f"top-1 accuracy:    {report['top1_correct']}/{report['top1_scored']} "
              f"= {100 * acc:.1f}%")
    else:
        print("top-1 accuracy:    n/a (no preference labels supplied)")
    if report["pairs_scored"]:
        acc = report["pairwise_accuracy"]
        print(f"pairwise accuracy: {report['pairs_correct']}/{report['pairs_scored']} "
              f"= {100 * acc:.1f}%")
    else:
        print("pairwise accuracy: n/a (no preference labels supplied)")
    if not report["groups_with_labels"]:
        print()
        print("No labels found.  Selection coverage above is still meaningful "
              "(how often a candidate passes the gate at all), but accuracy "
              "requires human preference ranks via --labels-manifest.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--labels-manifest", type=Path, default=None)
    parser.add_argument("--gate-score", type=int, default=DEFAULT_GATE_SCORE)
    parser.add_argument("--json", action="store_true",
                        help="print the full report as JSON")
    args = parser.parse_args(argv)

    groups = load_candidate_groups(args.manifest)
    selections = {
        row["group_id"]: row
        for row in load_candidate_groups(args.selection)
        if row.get("group_id")
    }
    labels = _load_labels(args.labels_manifest) if args.labels_manifest else {}

    if args.labels_manifest and not labels:
        print(f"warning: no preference_rank found in {args.labels_manifest}",
              file=sys.stderr)

    try:
        report = evaluate(groups, selections, labels, args.gate_score)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())