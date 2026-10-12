"""Turn pairwise annotation results into v7 preference labels.

For each group, candidates are ordered by a Copeland-style score
``wins + 0.5 * ties - all_bad``.  The annotator's explicit ``final_winner`` is
forced to rank 1 (important when the highest score is tied); the remaining
candidates follow the aggregate order.  Groups explicitly marked
``final_winner=all_bad`` are excluded from the preference labels.  The raw
pairwise file remains the audit trail.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from rubric_learning_v7.validators.candidate_group_validator import (
    load_candidate_groups,
    validate_candidate_group,
)


def _load_raw(path: Path) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("groups"), dict):
        return raw["groups"]
    if isinstance(raw, dict):
        return raw
    raise ValueError("raw annotation file must be an object with a groups field")


def _pairs(group):
    candidates = [str(c["candidate_id"]) for c in group.get("candidates") or []]
    return [(a, b, "|".join(sorted((a, b))))
            for i, a in enumerate(candidates) for b in candidates[i + 1:]]


def analyse(groups: list[dict], raw: dict, allow_incomplete: bool = False) -> tuple[list[dict], dict]:
    output, stats = [], {"groups": len(groups), "complete": 0, "incomplete": 0, "unresolved": 0, "excluded_all_bad": 0, "invalid": 0}
    for group in groups:
        gid = group["group_id"]
        record = raw.get(gid) or {}
        answers = record.get("pairs") or {}
        ids = {str(c["candidate_id"]) for c in group.get("candidates") or []}
        tally = {cid: {"wins": 0, "losses": 0, "ties": 0, "all_bad": 0} for cid in ids}
        missing = []
        for a, b, key in _pairs(group):
            value = answers.get(key)
            if value is None:
                missing.append(key)
                continue
            if value == "tie":
                tally[a]["ties"] += 1
                tally[b]["ties"] += 1
            elif value == "all_bad":
                tally[a]["all_bad"] += 1
                tally[b]["all_bad"] += 1
            elif value in ids:
                other = b if value == a else a
                tally[value]["wins"] += 1
                tally[other]["losses"] += 1
            else:
                raise ValueError(f"group {gid!r}: invalid winner {value!r} for pair {key!r}")
        if missing:
            stats["incomplete"] += 1
            if not allow_incomplete:
                continue
        else:
            stats["complete"] += 1
        ranked = []
        for cid, score in tally.items():
            ranked.append({"id": cid, **score, "score": score["wins"] + 0.5 * score["ties"] - score["all_bad"]})
        ranked.sort(key=lambda x: (-x["score"], -x["wins"], x["losses"], x["id"]))
        winner = record.get("final_winner")
        if winner == "all_bad":
            stats["excluded_all_bad"] += 1
            continue
        if winner is not None:
            winner = str(winner)
            if winner not in ids:
                raise ValueError(f"group {gid!r}: final_winner {winner!r} is not a candidate")
        elif ranked and (len(ranked) == 1 or ranked[0]["score"] > ranked[1]["score"]):
            winner = ranked[0]["id"]
        else:
            stats["unresolved"] += 1
            continue
        ranked = [next(x for x in ranked if x["id"] == winner)] + [x for x in ranked if x["id"] != winner]
        labels = dict(group)
        labels["candidates"] = []
        by_id = {str(c["candidate_id"]): c for c in group["candidates"]}
        for rank, item in enumerate(ranked, 1):
            c = dict(by_id[item["id"]])
            c["preference_rank"] = rank
            c["is_winner"] = rank == 1
            labels["candidates"].append(c)
        labels["annotation"] = {
            "method": "pairwise_copeland",
            "winner": winner,
            "missing_pairs": missing,
            "scores": {x["id"]: {k: x[k] for k in ("wins", "losses", "ties", "all_bad", "score")} for x in ranked},
        }
        output.append(labels)
    return output, stats


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args(argv)
    groups = load_candidate_groups(args.manifest)
    for group in groups:
        errors = validate_candidate_group(group, require_labels=False, check_paths=False)
        if errors:
            parser.error("invalid manifest:\n" + "\n".join(errors[:20]))
    try:
        labels, stats = analyse(groups, _load_raw(args.annotations), args.allow_incomplete)
    except ValueError as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in labels:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({**stats, "written": len(labels), "exported_at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
