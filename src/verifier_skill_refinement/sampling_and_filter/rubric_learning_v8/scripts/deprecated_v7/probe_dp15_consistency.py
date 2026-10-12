"""Probe whether DP15 can actually rank candidate images.

DP15 is the sole ranking key in `candidate_selector`: other dimensions gate a
candidate as correct, then DP15 picks the least-intrusive edit among the
correct ones.  That only works if DP15 spreads a group of 10 candidates across
distinct scores.  This script measures whether it does, WITHOUT needing human
preference labels and WITHOUT running the full DP1-15 pipeline.

It calls only `judge_full_image_minimal_edit` (1 MLLM call per candidate
instead of ~40), so a full 29-group sweep is ~290 calls rather than ~11,600.

Reported metrics:
  * explicit-score presence rate -- how often the model returns
    `minimal_edit_score` at all.  Before the SOP was fixed the field was never
    requested, so the aggregator fell back to only {10,9,8,6,4}.
  * score distribution -- how many of the 10 levels are actually used.
  * per-group distinct scores / top-1 tie rate -- the number that decides
    whether ranking is possible.  min-of-DP ties in ~90% of simulated groups;
    if DP15 does too, selection degenerates to "always pick gen1".
  * repeat variance (--repeats N) -- rescoring the same pair N times to
    separate real quality differences from sampling noise.

Usage:
    python -m rubric_learning_v7.scripts.probe_dp15_consistency \
        rubric_learning_v7/data/candidate_groups_all.jsonl \
        --output rubric_learning_v7/rounds/dp15_probe.jsonl --limit 2 --repeats 3
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rubric_learning_v7.orchestrator.aggregator import _dp15_score
from rubric_learning_v7.tools.mllm_crop_judge import judge_full_image_minimal_edit
from rubric_learning_v7.validators.candidate_group_validator import load_candidate_groups

WRITE_LOCK = threading.Lock()


def _write_row(output: Path, row: dict) -> None:
    with WRITE_LOCK:
        with open(output, "a") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _probe_one(group: dict, candidate: dict, repeat: int, output: Path, engine: str | None) -> dict:
    row = {
        "group_id": group["group_id"],
        "candidate_id": candidate["candidate_id"],
        "repeat": repeat,
    }
    try:
        verdict = judge_full_image_minimal_edit(
            src_path=group["src_path"],
            tgt_path=candidate["tgt_path"],
            instruction=group["instruction"],
            engine=engine,
        )
        row["verdict"] = verdict.get("verdict")
        row["certainty"] = verdict.get("certainty")
        row["severity_hint"] = verdict.get("severity_hint")
        row["heatmap_concentration"] = verdict.get("heatmap_concentration")
        row["fixed_structures_stable"] = verdict.get("fixed_structures_stable")
        # Distinguish "model returned a score" from "aggregator inferred one".
        row["explicit_score"] = verdict.get("minimal_edit_score")
        row["effective_score"] = _dp15_score(verdict)
    except Exception as exc:  # noqa: BLE001 - probe records failures as data
        row["error"] = f"{type(exc).__name__}: {exc}"

    _write_row(output, row)
    return row


def _load_done(output: Path) -> set:
    done = set()
    if not output.exists():
        return done
    for line in open(output):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "error" not in row:
            done.add((row.get("group_id"), row.get("candidate_id"), row.get("repeat")))
    return done


def report(rows: list[dict]) -> None:
    ok = [r for r in rows if "error" not in r]
    errored = [r for r in rows if "error" in r]

    print()
    print("=" * 68)
    print(f"probed rows: {len(rows)}  ok: {len(ok)}  errored: {len(errored)}")
    if errored:
        kinds = Counter(r["error"].split(":")[0] for r in errored)
        print(f"  error kinds: {dict(kinds)}")
    if not ok:
        print("no successful rows -- cannot assess DP15 as a ranking key")
        return

    explicit = [r for r in ok if isinstance(r.get("explicit_score"), int)]
    print()
    print(f"explicit minimal_edit_score present: {len(explicit)}/{len(ok)} "
          f"= {100 * len(explicit) / len(ok):.1f}%")
    if len(explicit) < len(ok):
        print("  WARNING: missing scores fall back to {10,9,8,6,4} in the "
              "aggregator, which collapses the ranking key")

    dist = Counter(r["effective_score"] for r in ok)
    print()
    print("effective score distribution (levels used: "
          f"{len(dist)}/10):")
    for score in sorted(dist, reverse=True):
        bar = "#" * dist[score]
        print(f"  {score:5}: {dist[score]:4d}  {bar}")

    print()
    print("verdict distribution:", dict(Counter(r.get("verdict") for r in ok)))

    # Per-group ranking power, using repeat 0 only so each candidate counts once.
    first = {}
    for r in ok:
        if r.get("repeat") == 0:
            first[(r["group_id"], r["candidate_id"])] = r["effective_score"]

    by_group: dict[str, list[float]] = {}
    for (gid, _cid), score in first.items():
        by_group.setdefault(gid, []).append(score)

    full_groups = {g: s for g, s in by_group.items() if len(s) >= 2}
    if full_groups:
        print()
        print(f"per-group ranking power (n={len(full_groups)} groups, repeat 0):")
        tied = 0
        distincts = []
        topsizes = []
        for gid, scores in sorted(full_groups.items()):
            best = max(scores)
            topn = sum(1 for s in scores if s == best)
            distincts.append(len(set(scores)))
            topsizes.append(topn)
            if topn > 1:
                tied += 1
            print(f"  {gid:32s} n={len(scores):2d} distinct={len(set(scores)):2d} "
                  f"best={best:4} tied_at_best={topn}")
        print()
        print(f"  mean distinct scores per group: {statistics.fmean(distincts):.2f}")
        print(f"  groups with a TIE at the top:   {tied}/{len(full_groups)} "
              f"= {100 * tied / len(full_groups):.1f}%")
        print(f"  mean tied-at-best set size:     {statistics.fmean(topsizes):.2f}")
        print("  (a high tie rate means DP15 cannot rank and selection falls "
              "through to candidate_id, i.e. always gen1)")

    # Repeat variance: same pair scored more than once.
    repeats: dict[tuple, list[float]] = {}
    for r in ok:
        repeats.setdefault((r["group_id"], r["candidate_id"]), []).append(r["effective_score"])
    multi = {k: v for k, v in repeats.items() if len(v) >= 2}
    if multi:
        spreads = [max(v) - min(v) for v in multi.values()]
        stdevs = [statistics.pstdev(v) for v in multi.values()]
        print()
        print(f"repeat variance (n={len(multi)} pairs scored >=2 times):")
        print(f"  mean max-min spread: {statistics.fmean(spreads):.2f}")
        print(f"  mean stdev:          {statistics.fmean(stdevs):.2f}")
        print(f"  identical every time: {sum(1 for s in spreads if s == 0)}/{len(multi)}")
        print("  (spread must be small relative to between-candidate differences, "
              "otherwise ranking is measuring noise)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=None,
                        help="probe only the first N groups (pilot before full sweep)")
    parser.add_argument("--repeats", type=int, default=1,
                        help="score each pair this many times to measure noise")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--engine", default=None)
    parser.add_argument("--report-only", action="store_true",
                        help="re-report from an existing output file, no MLLM calls")
    args = parser.parse_args(argv)

    if args.report_only:
        rows = [json.loads(l) for l in open(args.output) if l.strip()]
        report(rows)
        return 0

    groups = load_candidate_groups(args.manifest)
    if args.limit is not None:
        groups = groups[: args.limit]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    done = _load_done(args.output)

    jobs = []
    for group in groups:
        for candidate in group["candidates"]:
            for repeat in range(args.repeats):
                key = (group["group_id"], candidate["candidate_id"], repeat)
                if key in done:
                    continue
                jobs.append((group, candidate, repeat))

    total = len(jobs)
    print(f"DP15 probe: {len(groups)} group(s), {total} call(s) pending "
          f"({len(done)} already done), workers={args.workers}", flush=True)
    if total == 0:
        rows = [json.loads(l) for l in open(args.output) if l.strip()]
        report(rows)
        return 0

    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(_probe_one, g, c, r, args.output, args.engine): (g, c, r)
            for g, c, r in jobs
        }
        for future in as_completed(futures):
            g, c, r = futures[future]
            completed += 1
            row = future.result()
            status = row.get("error") or (
                f"score={row.get('effective_score')} "
                f"(explicit={row.get('explicit_score')}) {row.get('verdict')}"
            )
            print(f"[{completed}/{total}] {g['group_id']}/{c['candidate_id']}"
                  f"#{r} -> {status}", flush=True)

    rows = [json.loads(l) for l in open(args.output) if l.strip()]
    report(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())