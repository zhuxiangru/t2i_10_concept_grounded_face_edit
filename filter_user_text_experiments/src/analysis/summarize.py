# encoding=utf-8
"""Quick distribution analysis on a scored JSONL file.

Usage:
    python -m src.analysis.summarize data/scored_all_for_review.jsonl
"""

import json
import sys
from collections import Counter, defaultdict


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "data/scored_all_for_review.jsonl"
    rows = [json.loads(l) for l in open(path) if l.strip()]
    n = len(rows)
    print(f"\n[FILE] {path}  ({n} records)\n")

    # by subset
    by_subset = defaultdict(list)
    for r in rows:
        by_subset[r.get("source_subset", "?")].append(r)

    print("=" * 80)
    print(f"{'SUBSET':<28} {'N':>4}  {'mean':>5} {'null':>5} {'err':>4} "
          f"{'>=3':>4} {'>=4':>4} {'NE':>4} {'FC':>4} {'IR':>4} {'NIJ':>4}")
    print("=" * 80)

    overall_scores = []
    for sub, lst in sorted(by_subset.items()):
        scores = []
        nulls = 0
        errs = 0
        ne = fc = ir = nij = 0
        for r in lst:
            s = r.get("llm_score") or {}
            if "_error" in s:
                errs += 1
                continue
            sc = s.get("overall_score")
            if sc is None:
                nulls += 1
            else:
                scores.append(sc)
                overall_scores.append(sc)
            cats = s.get("categories") or {}
            ne += int(bool(cats.get("named_entity")))
            fc += int(bool(cats.get("factual_concept")))
            ir += int(bool(cats.get("implicit_reasoning")))
            nij += int(bool(s.get("needs_image_to_judge")))

        n_sub = len(lst)
        mean = sum(scores) / len(scores) if scores else 0
        ge3 = sum(1 for x in scores if x >= 3)
        ge4 = sum(1 for x in scores if x >= 4)
        print(f"{sub:<28} {n_sub:>4}  {mean:>5.2f} {nulls:>5} {errs:>4} "
              f"{ge3:>4} {ge4:>4} {ne:>4} {fc:>4} {ir:>4} {nij:>4}")

    # global histogram
    print("\n" + "=" * 80)
    print("Score histogram (all subsets, ignoring nulls/errors):")
    print("=" * 80)
    hist = Counter(overall_scores)
    total = len(overall_scores)
    for s in range(6):
        c = hist.get(s, 0)
        bar = "█" * int(60 * c / max(total, 1))
        print(f"  {s}: {c:>4}  {bar}")
    print(f"\n  mean = {sum(overall_scores)/total:.2f}, n = {total}")

    # examples
    def show(label, filt, limit=3):
        print("\n" + "=" * 80)
        print(label)
        print("=" * 80)
        shown = 0
        for r in rows:
            s = r.get("llm_score") or {}
            if filt(r, s) and shown < limit:
                shown += 1
                sc = s.get("overall_score")
                print(f"  [{r['source_subset']:<22}] score={sc}  {r['instruction'][:140]}")

    show(
        "Examples: score = 5",
        lambda r, s: s.get("overall_score") == 5
    )
    show(
        "Examples: score = 0",
        lambda r, s: s.get("overall_score") == 0
    )
    show(
        "Examples: needs_image_to_judge",
        lambda r, s: s.get("needs_image_to_judge") is True
    )
    show(
        "Examples: errors",
        lambda r, s: "_error" in s
    )
    print()


if __name__ == "__main__":
    main()
