"""Build an annotation page from saved, current-format atomic questions.

--questions is a JSON object mapping group_id to {"atomic_questions": [...]}.
Generate/review Q from instruction and source first; this builder only validates
and displays those definitions for all candidates. It never assigns gate or E/P flags
or converts historical checklist fields. No model is called.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image

from data.candidate_group_validator import load_candidate_groups, validate_candidate_group
TEMPLATE = Path(__file__).with_name("atomic_question_annotate.html")
QUESTION_SET_VERSION = "atomic-questions-v10"


def build_annotation(manifest: Path, questions_path: Path, output: Path,
                     group_ids: list[str] | None = None) -> dict:
    """Package saved questions for annotation without requiring generated ID syntax."""
    manifest, questions_path, output = Path(manifest), Path(questions_path), Path(output)
    if output.resolve() in {manifest.resolve(), questions_path.resolve(), TEMPLATE.resolve()}:
        raise ValueError("output must not overwrite the manifest, questions, or template")
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    definitions = json.loads(questions_path.read_text(encoding="utf-8"))
    if not isinstance(definitions, dict):
        raise ValueError("questions must map group_id to an atomic_questions response")

    group_map = {}
    for group in load_candidate_groups(manifest):
        errors = validate_candidate_group(group)
        if errors:
            raise ValueError("\n".join(errors))
        gid = group["group_id"]
        if gid in group_map:
            raise ValueError(f"duplicate group_id: {gid}")
        group_map[gid] = group
    wanted = list(group_map) if group_ids is None else group_ids
    if not wanted or len(set(wanted)) != len(wanted):
        raise ValueError("select at least one group; duplicate --group is not allowed")

    groups, questions_by_group = [], {}
    for gid in wanted:
        if gid not in group_map:
            raise ValueError(f"group not found: {gid}")
        definition = definitions.get(gid)
        questions = definition.get("atomic_questions") if isinstance(definition, dict) else None
        if not isinstance(questions, list) or not questions:
            raise ValueError(f"group {gid!r}: atomic_questions must be a non-empty list")
        seen_ids, saved_questions = set(), []
        for index, question in enumerate(questions):
            if not isinstance(question, dict):
                raise ValueError(f"group {gid!r}: question[{index}] must be an object")
            question_index = question.get("question_index")
            if type(question_index) is not int:
                raise ValueError(f"group {gid!r}: question[{index}] needs an integer question_index")
            if question_index in seen_ids:
                raise ValueError(f"group {gid!r}: duplicate question_index {question_index!r}")
            seen_ids.add(question_index)
            question_subject = question.get("question_subject")
            if not isinstance(question_subject, str) or not question_subject.strip():
                raise ValueError(f"group {gid!r}: question[{index}] needs a question_subject")
            description = question.get("description")
            if not isinstance(description, str) or not description.strip():
                raise ValueError(f"group {gid!r}: question[{index}] needs a description")
            cep = question.get("cep_usage")
            cep_fields = ("correctness", "edit_visual_quality", "preserve_quality")
            if not isinstance(cep, dict) or set(cep) != set(cep_fields) or any(
                not isinstance(cep[field], bool) for field in cep_fields
            ):
                raise ValueError(f"group {gid!r}: question[{index}] needs three boolean cep_usage flags")
            saved_questions.append({
                "question_index": question_index, "question_subject": question_subject, "description": description,
                "cep_usage": cep,
            })
        questions_by_group[gid] = saved_questions
        original = group_map[gid]
        # Copy image identities/instruction only, excluding model scores and
        # any old embedded question definitions from the candidate manifest.
        group = {k: original[k] for k in ("group_id", "split", "source_uid", "src_path", "instruction")}
        group["candidates"] = [{k: c[k] for k in ("candidate_id", "tgt_path")}
                               for c in original["candidates"]]
        for record, path_key, size_key in [(group, "src_path", "source_size")] + [
            (candidate, "tgt_path", "target_size") for candidate in group["candidates"]
        ]:
            path = Path(record[path_key]).expanduser()
            if not path.is_absolute():
                path = manifest.resolve().parent / path
            record[path_key] = str(path.resolve())
            with Image.open(path) as image:
                image.load()
                record[size_key] = list(image.size)
        groups.append(group)

    payload = {"groups": groups, "questions_by_group": questions_by_group,
               "version": 3, "question_set_version": QUESTION_SET_VERSION}
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    payload["dataset_signature"] = hashlib.sha256(canonical.encode()).hexdigest()[:20]
    data = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__ATOMIC_DATA__") != 1:
        raise ValueError("template must contain exactly one __ATOMIC_DATA__ marker")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        handle.write(template.replace("__ATOMIC_DATA__", data))
    return payload


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True,
                        help='JSON mapping group_id to {"atomic_questions": [...]}')
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--group", action="append", dest="groups")
    args = parser.parse_args(argv)
    try:
        payload = build_annotation(args.manifest, args.questions, args.output, args.groups)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"groups: {len(payload['groups'])}; wrote: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
