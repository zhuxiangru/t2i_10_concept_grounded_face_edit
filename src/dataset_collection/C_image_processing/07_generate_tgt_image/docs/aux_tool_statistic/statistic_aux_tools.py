#!/usr/bin/env python3
"""Count explicit mentions of the six 07/04 auxiliary views in scored answers.

Run from any directory:
    python docs/aux_tool_statistic/statistic_aux_tools.py

The script reads outputs/04_loop_generate_until_pass/**/*.jsonl and writes
docs/aux_tool_statistic/aux_tool_mention_distribution.csv. It does not modify
the source result files.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = SCRIPT_DIR.parents[1] / "outputs" / "04_loop_generate_until_pass"
DEFAULT_OUTPUT = SCRIPT_DIR / "aux_tool_mention_distribution.csv"

OBJECT_KEY_PATTERNS = {
    key: re.compile(rb'"' + key.encode("ascii") + rb'"\s*:\s*\{')
    for key in ("classify_info", "select_edited_image_info")
}
ANSWER_FIELD = re.compile(
    rb'"(visual_observation|reasoning)"\s*:\s*("(?:\\.|[^"\\])*")'
)
CATEGORY_PAIR = re.compile(
    rb'"category"\s*:\s*("(?:\\.|[^"\\])*").*?'
    rb'"subcategory"\s*:\s*("(?:\\.|[^"\\])*")'
)

# Match wording that identifies the auxiliary view itself. Ordinary mentions
# of image color or brightness are not counted as tool mentions.
TOOL_PATTERNS = {
    "chroma_change": re.compile(
        r"\bchroma(?:[- ]change)?(?:[- ](?:view|map|signal|overlay|image))\b"
        r"|\bchroma[- ]change\b|\bchroma and lightness views?\b",
        re.IGNORECASE,
    ),
    "overlay_brightness": re.compile(
        r"\b(?:brightness|lightness)(?:[- ]change)?[- ]"
        r"(?:view|map|signal|overlay|image)\b"
        r"|\bbrightness overlay\b|\blightness overlay\b",
        re.IGNORECASE,
    ),
    "canny_overlay": re.compile(
        r"\bcanny(?:[- ]edge)?[- ]overlay\b|\bedge overlay\b|\bcanny overlay\b",
        re.IGNORECASE,
    ),
    "overlay_color": re.compile(
        r"\b(?:color|colour)(?:[- ]change)?[- ]overlay\b"
        r"|\boverlay[- ](?:color|colour)\b",
        re.IGNORECASE,
    ),
    "diff_heatmap": re.compile(
        r"\b(?:diff|difference)[- ]heatmap\b|\bheatmap\b|\bdifference map\b",
        re.IGNORECASE,
    ),
    "canny_black": re.compile(
        r"\bcanny(?:[- ]edge)?[- ](?:on[- ])?black\b"
        r"|\bedges? on black\b|\bblack[- ]background edge(?:s)?\b",
        re.IGNORECASE,
    ),
}


def object_end(data: bytes, start: int) -> int:
    """Return the byte offset just after a JSON object beginning at start."""
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(data)):
        char = data[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == 92:  # backslash
                escaped = True
            elif char == 34:  # quote
                in_string = False
        elif char == 34:
            in_string = True
        elif char == 123:  # {
            depth += 1
        elif char == 125:  # }
            depth -= 1
            if depth == 0:
                return index + 1
    return start


def category_labels(line: bytes) -> set[tuple[str, str]]:
    match = OBJECT_KEY_PATTERNS["classify_info"].search(line)
    if not match:
        return {("(未标注)", "(未标注)")}
    start = line.find(b"{", match.start())
    end = object_end(line, start)
    if end <= start:
        return {("(未标注)", "(未标注)")}
    labels = {
        (json.loads(pair.group(1)), json.loads(pair.group(2)))
        for pair in CATEGORY_PAIR.finditer(line[start:end])
    }
    return labels or {("(未标注)", "(未标注)")}


def count_results(root: Path) -> tuple[dict, int, int, dict[str, int]]:
    counts = defaultdict(
        lambda: {"n": 0, **{tool: 0 for tool in TOOL_PATTERNS}}
    )
    records_with_answers = 0
    answer_count = 0
    unique_answer_tool_mentions = {tool: 0 for tool in TOOL_PATTERNS}

    for path in sorted(root.rglob("hc_labeled.jsonl")):
        with path.open("rb") as source:
            for line in source:
                match = OBJECT_KEY_PATTERNS["select_edited_image_info"].search(line)
                if not match:
                    continue
                start = line.find(b"{", match.start())
                end = object_end(line, start)
                if end <= start:
                    continue
                selection = line[start:end]
                if b'"results"' not in selection:
                    continue

                labels = category_labels(line)
                current: dict[str, str] = {}
                found_answer = False
                for answer_field in ANSWER_FIELD.finditer(selection):
                    key = answer_field.group(1).decode("ascii")
                    value = json.loads(answer_field.group(2))
                    current[key] = value
                    if key != "reasoning":
                        continue

                    text = (
                        str(current.get("visual_observation") or "")
                        + "\n"
                        + str(value or "")
                    )
                    hits = [
                        tool
                        for tool, pattern in TOOL_PATTERNS.items()
                        if pattern.search(text)
                    ]
                    for tool in hits:
                        unique_answer_tool_mentions[tool] += 1
                    for label in labels:
                        counts[label]["n"] += 1
                        for tool in hits:
                            counts[label][tool] += 1
                    answer_count += 1
                    found_answer = True
                    current = {}

                records_with_answers += int(found_answer)

    return counts, records_with_answers, answer_count, unique_answer_tool_mentions


def write_csv(counts: dict, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    tools = list(TOOL_PATTERNS)
    with output.open("w", newline="", encoding="utf-8-sig") as destination:
        writer = csv.writer(destination)
        writer.writerow(
            ["category", "subcategory", "N_question_answers"]
            + [column for tool in tools for column in (tool + "_count", tool + "_proportion")]
        )
        for (category, subcategory), values in sorted(counts.items()):
            n = values["n"]
            writer.writerow(
                [category, subcategory, n]
                + [
                    item
                    for tool in tools
                    for item in (values[tool], values[tool] / n if n else 0)
                ]
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    counts, records, answers, unique_mentions = count_results(args.root)
    write_csv(counts, args.output)
    print(f"records_with_answers={records}")
    print(f"question_answer_units={answers}")
    print(f"category_subcategory_pairs={len(counts)}")
    print(f"csv={args.output}")
    print(f"group_answer_units_including_multi_label_repeats={sum(values['n'] for values in counts.values())}")
    for tool in TOOL_PATTERNS:
        mentions = unique_mentions[tool]
        print(f"{tool}={mentions} ({mentions / answers:.4%})")


if __name__ == "__main__":
    main()
