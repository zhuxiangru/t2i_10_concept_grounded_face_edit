# encoding=utf-8
"""
Unify GPT-Image-Edit-1.5M and Pico-Banana-400K into a single JSONL.

Usage:
    python unify_datasets.py \
        --gie_dir data/input/source_dataset/UCSC-VLAA_GPT-Image-Edit-1.5M_gpt-image-edit-training/training_json \
        --pico_dir data/input/source_dataset/apple_pico-banana-text \
        --output data/input/unified_instructions.jsonl

Output schema per line:
{
  "uid":             str,
  "source_dataset":  "gpt-image-edit-1.5m" | "pico-banana-400k",
  "source_subset":   str,
  "instruction":     str,
  "edit_type":       str | null,
  "summarized_text": str | null,
  "src_image_ref":   str | null,
  "tgt_image_ref":   str | null,
  "is_multi_turn":   bool,
  "turn_index":      int | null,
  "previous_turns":  list[str] | null,
  "raw":             dict
}
"""

import json
import hashlib
import argparse
from pathlib import Path


def stable_uid(source, payload):
    h = hashlib.md5(f"{source}:{payload}".encode()).hexdigest()[:16]
    return f"{source}_{h}"


def extract_instruction_from_conversations(conversations):
    for conv in conversations:
        if conv.get("from") == "human":
            text = conv.get("value", "")
            text = text.replace("<image>\n", "").replace("<image>", "").strip()
            return text
    return ""


GIE_FILES = {
    "hqedit_gpt_edit.json":       "hqedit/edit",
    "hqedit_gpt_generate.json":   "hqedit/generate",
    "omniedit_gpt.json":          "omniedit/original",
    "omniedit_gpt_rewrite.json":  "omniedit/rewrite",
    "complexedit_gpt.json":       "omniedit/complex",
    "ultraedit_gpt.json":         "ultraedit",
}


def process_gie(gie_dir, fout):
    total = 0
    for fname, subset in GIE_FILES.items():
        fpath = Path(gie_dir) / fname
        if not fpath.exists():
            print(f"[WARN] skip missing: {fpath}")
            continue

        print(f"[INFO] loading {fname} ...")
        with open(fpath, encoding="utf-8") as f:
            data = json.load(f)

        count = 0
        for idx, rec in enumerate(data):
            instruction = extract_instruction_from_conversations(
                rec.get("conversations", [])
            )
            if not instruction:
                continue

            images = rec.get("image", [])
            src_ref = images[0] if len(images) > 0 else None
            tgt_ref = images[1] if len(images) > 1 else None

            uid = stable_uid("gie", f"{subset}:{idx}:{instruction[:80]}")

            unified = {
                "uid": uid,
                "source_dataset": "gpt-image-edit-1.5m",
                "source_subset": subset,
                "instruction": instruction,
                "edit_type": None,
                "summarized_text": None,
                "src_image_ref": src_ref,
                "tgt_image_ref": tgt_ref,
                "is_multi_turn": False,
                "turn_index": None,
                "previous_turns": None,
                "raw": rec,
            }
            fout.write(json.dumps(unified, ensure_ascii=False) + "\n")
            count += 1

        print(f"  -> {subset}: {count} records")
        total += count

    return total


PICO_SINGLE_FILES = {
    "sft.jsonl":        "pico/sft",
    "preference.jsonl": "pico/preference",
}


def process_pico_single(pico_dir, fout):
    total = 0
    for fname, subset in PICO_SINGLE_FILES.items():
        fpath = Path(pico_dir) / fname
        if not fpath.exists():
            print(f"[WARN] skip missing: {fpath}")
            continue

        print(f"[INFO] loading {fname} ...")
        count = 0
        with open(fpath, encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)

                instruction = rec.get("text", "")
                if not instruction:
                    continue

                uid = stable_uid("pico", f"{subset}:{idx}:{instruction[:80]}")

                unified = {
                    "uid": uid,
                    "source_dataset": "pico-banana-400k",
                    "source_subset": subset,
                    "instruction": instruction,
                    "edit_type": rec.get("edit_type"),
                    "summarized_text": rec.get("summarized_text"),
                    "src_image_ref": rec.get("open_image_input_url"),
                    "tgt_image_ref": rec.get("output_image"),
                    "is_multi_turn": False,
                    "turn_index": None,
                    "previous_turns": None,
                    "raw": rec,
                }
                fout.write(json.dumps(unified, ensure_ascii=False) + "\n")
                count += 1

        print(f"  -> {subset}: {count} records")
        total += count

    return total


def process_pico_multiturn(pico_dir, fout):
    fpath = Path(pico_dir) / "multi-turn.jsonl"
    if not fpath.exists():
        print(f"[WARN] skip missing: {fpath}")
        return 0

    print(f"[INFO] loading multi-turn.jsonl ...")
    total = 0
    with open(fpath, encoding="utf-8") as f:
        for seq_idx, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)

            turns = rec.get("metadata_edit_turn_prompts", [])
            if not turns:
                continue

            files = rec.get("files", [])
            src_url = None
            for fi in files:
                if fi.get("id") == "original_input_image":
                    src_url = fi.get("url")
                    break

            for turn_idx, instruction in enumerate(turns):
                if not instruction:
                    continue

                uid = stable_uid(
                    "pico",
                    f"multi-turn:{seq_idx}:{turn_idx}:{instruction[:80]}"
                )

                previous = turns[:turn_idx] if turn_idx > 0 else None

                unified = {
                    "uid": uid,
                    "source_dataset": "pico-banana-400k",
                    "source_subset": "pico/multi-turn",
                    "instruction": instruction,
                    "edit_type": None,
                    "summarized_text": None,
                    "src_image_ref": src_url,
                    "tgt_image_ref": None,
                    "is_multi_turn": True,
                    "turn_index": turn_idx,
                    "previous_turns": previous,
                    "raw": rec,
                }
                fout.write(json.dumps(unified, ensure_ascii=False) + "\n")
                total += 1

    print(f"  -> pico/multi-turn: {total} records (expanded per turn)")
    return total


def main():
    parser = argparse.ArgumentParser(description="Unify editing datasets")
    parser.add_argument(
        "--gie_dir",
        default="data/input/source_dataset/UCSC-VLAA_GPT-Image-Edit-1.5M_gpt-image-edit-training/training_json",
    )
    parser.add_argument(
        "--pico_dir",
        default="data/input/source_dataset/apple_pico-banana-text",
    )
    parser.add_argument(
        "--output",
        default="data/input/unified_instructions.jsonl",
    )
    args = parser.parse_args()

    print(f"[INFO] output -> {args.output}")
    with open(args.output, "w", encoding="utf-8") as fout:
        n_gie = process_gie(args.gie_dir, fout)
        n_pico_single = process_pico_single(args.pico_dir, fout)
        n_pico_mt = process_pico_multiturn(args.pico_dir, fout)

    total = n_gie + n_pico_single + n_pico_mt
    print(f"\n[DONE] total unified records: {total}")
    print(f"  GPT-Image-Edit: {n_gie}")
    print(f"  Pico-Banana single-turn: {n_pico_single}")
    print(f"  Pico-Banana multi-turn: {n_pico_mt}")


if __name__ == "__main__":
    main()
