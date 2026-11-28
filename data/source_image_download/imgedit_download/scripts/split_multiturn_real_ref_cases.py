#!/usr/bin/env python3
"""Split selected multi-turn real-image cases around an intermediate match.

The three supported subsets contain real images that can occur in the middle
of a multi-turn sequence.  Such a row represents two usable directions:

    real_image -> sequence_initial   (the prefix instruction slice)
    real_image -> sequence_final     (the suffix instruction slice)

The instruction strings stay in their original order.  Reverse wording for
the first direction is handled by the later reverse-instruction stage; this
script only constructs the image pair and selects the correct slice.

The input B05 records are never modified.  Output records retain the full
original record under ``multiturn_source`` and add explicit split metadata.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path


SUBSETS = ("content_memory", "content_understanding", "version_backtracking")


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def as_list(value):
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


def matched_state_index(row):
    """Return the sequence state index represented by real_image_ref.

    State 0 is src/origin_0.  Each turn output advances the state by one;
    a later turn input is therefore state ``turn_index``.  A matching output
    at turn ``t`` is state ``t + 1``.
    """
    local = row["local_images"]
    real = row["real_image_ref"]
    if real == local.get("src_image_ref"):
        return 0
    for turn in local.get("turns", []):
        index = int(turn["turn_index"])
        if real in as_list(turn.get("input_images")):
            return index
        if real in as_list(turn.get("output_images")):
            return index + 1
    raise ValueError(f"real_image_ref is not present in turns: {row['uid']}")


def sequence_endpoints(row):
    local = row["local_images"]
    initial = local.get("src_image_ref")
    final = local.get("final_image_ref")
    if not final:
        targets = as_list(local.get("tgt_image_ref"))
        final = targets[-1] if targets else None
    if not initial or not final:
        raise ValueError(f"Missing sequence endpoint: {row['uid']}")
    return initial, final


def make_split(row, direction, candidate, instructions, state_index):
    result = deepcopy(row)
    original_uid = row["uid"]
    result["uid"] = original_uid + "__" + direction
    result["multiturn_parent_uid"] = original_uid
    result["multiturn_direction"] = direction
    result["multiturn_match_state_index"] = state_index
    result["multiturn_candidate_ref"] = candidate
    result["multiturn_instruction_slice"] = list(instructions)
    result["multiturn_source"] = deepcopy(row)
    # C05/C06 consume a normal two-image pair.  Keep the full source record
    # above so provenance and the original turn structure remain available.
    result["local_images"] = {
        "src_image_ref": row["real_image_ref"],
        "tgt_image_ref": [candidate],
        "input_images": [row["real_image_ref"]],
        "output_images": [candidate],
        "turns": [{"turn_index": 0, "input_images": [row["real_image_ref"]],
                   "output_images": [candidate]}],
        "intermediate_images": [candidate],
        "final_image_ref": candidate,
    }
    result["instructions"] = list(instructions)
    return result


def split_row(row):
    if "multiturn_source" in row:
        raise ValueError(f"Refusing to split an already split record: {row['uid']}")
    matches = row.get("provenance_match", {}).get("matches", [])
    if not isinstance(row.get("real_image_ref"), str) or len({m["sha256"] for m in matches}) > 1:
        raise ValueError(f"Manual review required for multiple or unresolved real images: {row['uid']}")
    initial, final = sequence_endpoints(row)
    state = matched_state_index(row)
    instructions = list(row.get("instructions", []))
    if state == 0:
        return [make_split(row, "to_final", final, instructions, state)]
    if state >= len(instructions):
        raise ValueError(f"Matched state has no suffix instructions: {row['uid']}")
    return [
        make_split(row, "to_initial", initial, instructions[:state], state),
        make_split(row, "to_final", final, instructions[state:], state),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, required=True,
                        help="B05 imgedit directory containing subset/hc_labeled.jsonl")
    parser.add_argument("--output-root", type=Path, required=True,
                        help="new directory for split records")
    args = parser.parse_args()
    if args.input_root.resolve() == args.output_root.resolve():
        parser.error("output-root must differ from input-root; original B05 must be preserved")
    report = {"subsets": {}, "rule": "state 0 stays one forward case; intermediate state splits to_initial/to_final"}
    for subset in SUBSETS:
        source = args.input_root / subset / "hc_labeled.jsonl"
        rows = list(read_jsonl(source))
        output = []
        states = {"initial": 0, "intermediate": 0}
        for row in rows:
            state = matched_state_index(row)
            states["initial" if state == 0 else "intermediate"] += 1
            output.extend(split_row(row))
        write_jsonl(args.output_root / subset / "hc_labeled.jsonl", output)
        report["subsets"][subset] = {"input_cases": len(rows), "output_cases": len(output),
                                      "matched_positions": states,
                                      "to_initial": sum(r["multiturn_direction"] == "to_initial" for r in output),
                                      "to_final": sum(r["multiturn_direction"] == "to_final" for r in output)}
        print(subset, report["subsets"][subset], flush=True)
    args.output_root.mkdir(parents=True, exist_ok=True)
    (args.output_root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
