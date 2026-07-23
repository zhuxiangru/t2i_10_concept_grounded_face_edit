# encoding=utf-8
"""Compare two scored JSONL files (v1 vs v2 prompt) on the same UIDs.

Usage:
    python -m src.analysis.compare data/scored_all_v1.jsonl data/v2/scored_all.jsonl
"""

import json
import sys
from collections import Counter, defaultdict


def load(path):
    out = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            out[rec["uid"]] = rec
    return out


def score_of(rec):
    s = rec.get("llm_score") or {}
    if "_error" in s:
        return "ERR"
    return s.get("overall_score")  # int or None


def cats_of(rec):
    s = rec.get("llm_score") or {}
    return s.get("categories") or {}


def nij_of(rec):
    s = rec.get("llm_score") or {}
    return bool(s.get("needs_image_to_judge"))


def main():
    v1_path = sys.argv[1]
    v2_path = sys.argv[2]
    a = load(v1_path)
    b = load(v2_path)

    common = set(a) & set(b)
    print(f"\n[V1] {v1_path}  n={len(a)}")
    print(f"[V2] {v2_path}  n={len(b)}")
    print(f"[COMMON] {len(common)}\n")

    # Aggregate counters
    null_v1 = sum(1 for u in common if score_of(a[u]) is None)
    null_v2 = sum(1 for u in common if score_of(b[u]) is None)
    err_v1 = sum(1 for u in common if score_of(a[u]) == "ERR")
    err_v2 = sum(1 for u in common if score_of(b[u]) == "ERR")

    nij_v1 = sum(1 for u in common if nij_of(a[u]))
    nij_v2 = sum(1 for u in common if nij_of(b[u]))

    nij_to_score_count = sum(
        1 for u in common
        if nij_of(a[u]) and not nij_of(b[u])
    )
    score_to_nij_count = sum(
        1 for u in common
        if not nij_of(a[u]) and nij_of(b[u])
    )

    def mean_score(d):
        nums = [score_of(d[u]) for u in common
                if isinstance(score_of(d[u]), int)]
        return sum(nums) / len(nums) if nums else 0

    print("=" * 70)
    print(f"{'metric':<32}  {'v1':>10}  {'v2':>10}  {'Δ':>8}")
    print("=" * 70)
    rows = [
        ("nulls (needs_image=true)",      null_v1, null_v2),
        ("errors",                         err_v1, err_v2),
        ("needs_image_to_judge=true",     nij_v1, nij_v2),
        ("mean overall_score (numeric)",
            f"{mean_score(a):.2f}", f"{mean_score(b):.2f}"),
    ]
    for label, x, y in rows:
        try:
            delta = float(y) - float(x)
            ds = f"{delta:+.2f}"
        except (TypeError, ValueError):
            ds = ""
        print(f"{label:<32}  {x!s:>10}  {y!s:>10}  {ds:>8}")

    print("\n" + "=" * 70)
    print(f"NIJ flag transitions on common UIDs:")
    print(f"  v1=TRUE  -> v2=FALSE  (recovered):  {nij_to_score_count}")
    print(f"  v1=FALSE -> v2=TRUE   (newly null):   {score_to_nij_count}")

    # Score distribution v1 vs v2
    print("\n" + "=" * 70)
    print(f"{'score':<8}  {'v1 cnt':>8}  {'v2 cnt':>8}  {'Δ':>6}")
    print("=" * 70)
    h1 = Counter(score_of(a[u]) for u in common)
    h2 = Counter(score_of(b[u]) for u in common)
    keys = sorted([k for k in set(h1) | set(h2) if isinstance(k, int)])
    for k in keys + [None, "ERR"]:
        c1, c2 = h1.get(k, 0), h2.get(k, 0)
        d = c2 - c1
        ds = f"{d:+d}" if d else ""
        print(f"{str(k):<8}  {c1:>8}  {c2:>8}  {ds:>6}")

    # Per-subset NIJ recovery
    by_sub = defaultdict(lambda: [0, 0, 0])  # [n, v1_nij, v2_nij]
    for u in common:
        sub = a[u].get("source_subset", "?")
        by_sub[sub][0] += 1
        by_sub[sub][1] += int(nij_of(a[u]))
        by_sub[sub][2] += int(nij_of(b[u]))
    print("\n" + "=" * 70)
    print(f"Per-subset NIJ rate (v1 -> v2):")
    print("=" * 70)
    print(f"{'subset':<25}  {'n':>4}  {'v1 NIJ':>7}  {'v2 NIJ':>7}  {'Δ':>5}")
    for sub, (n, v1n, v2n) in sorted(by_sub.items()):
        d = v2n - v1n
        print(f"{sub:<25}  {n:>4}  {v1n:>7}  {v2n:>7}  {d:>+5d}")

    # Show some recoveries
    print("\n" + "=" * 70)
    print("Examples of recovered records (v1 NIJ=true → v2 NIJ=false):")
    print("=" * 70)
    shown = 0
    for u in common:
        if nij_of(a[u]) and not nij_of(b[u]) and shown < 6:
            shown += 1
            v2sc = score_of(b[u])
            print(f"  [{a[u]['source_subset']:<22}] v1=null v2={v2sc}")
            print(f"    > {a[u]['instruction'][:160]}")

    # Show some new NIJs (potentially over-strict prompt)
    print("\n" + "=" * 70)
    print("Examples of NEW NIJ flags (v1 NIJ=false → v2 NIJ=true):")
    print("=" * 70)
    shown = 0
    for u in common:
        if not nij_of(a[u]) and nij_of(b[u]) and shown < 4:
            shown += 1
            print(f"  [{a[u]['source_subset']:<22}]")
            print(f"    > {a[u]['instruction'][:160]}")
    if shown == 0:
        print("  (none)")


if __name__ == "__main__":
    main()
