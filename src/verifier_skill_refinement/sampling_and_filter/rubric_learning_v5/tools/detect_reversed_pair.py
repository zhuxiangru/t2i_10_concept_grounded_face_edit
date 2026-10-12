#!/usr/bin/env python3
"""Detect reversed src/tgt pairs in the dataset.

Motivating case (2026-07-13): pico_9916483a3c4066eb has a 1980s realistic photo
as "src" and a Simpsons-style cartoon as "tgt", with instruction implying
photo→cartoon transformation. But user observed the reverse is more plausible
(instruction actually maps tgt→src), suggesting the pair is labeled backwards
in the dataset.

Approach (LLM-based):
  Give the model src + tgt + instruction, ask which image is more plausibly
  the pre-edit source. Flag cases where model says "tgt is more plausible
  source" as reversed-pair candidates.

Signal strength varies by op:
  - stylize_*:      strong signal (style transfer is directional)
  - accessory/clothing_edit:  medium (add vs remove)
  - age_gender/identity_swap: weaker (bidirectional plausibility)

Usage
-----
Single-shot test:
    python3 18_detect_reversed_pair.py --uid pico_9916483a3c4066eb

Batch scan (train + test):
    python3 18_detect_reversed_pair.py \\
        --blinded rounds/round2/blinded_input_v4_8_train96.jsonl \\
        --out rounds/round2/reversed_pair_candidates.jsonl

Design notes:
  - Pure code + subagent invocation. No annotations.json read (blinded).
  - Subagent uses Read (multimodal) to see src / tgt / instruction.
  - Output: {uid, op, verdict: "normal|reversed|uncertain", confidence, reason}
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MIRROR = Path("/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit")
GIE_SUBSETS = ("omniedit_complex", "omniedit_original", "omniedit_rewrite",
               "hqedit_generate", "ultraedit")


def resolve_paths(uid: str, op: str, source_subset: str = ""):
    """Return (src_abs, tgt_abs) or (None, None) if unresolved."""
    if uid.startswith("pico_"):
        src = MIRROR / f"pico_image_download/outputs/oi_all/images/{uid}.jpg"
    else:
        sub = source_subset.replace("/", "_") if source_subset else ""
        candidates = ([sub] if sub else []) + list(GIE_SUBSETS)
        src = None
        for s in candidates:
            p = MIRROR / f"nonpico_image_download/outputs/oi_nonpico/{s}/{uid}.jpg"
            if p.exists():
                src = p
                break
    tgt = MIRROR / f"sampling_and_filter/outputs/{op}/attempts/generator/gpt-image-2/round0/png/{uid}.png"
    return src, tgt


SUBAGENT_PROMPT_TEMPLATE = """你是数据集清洗审查员. 判断一个 image-edit 样本的 src / tgt 对是否**反转**了.

背景: 数据集里每条 sample 应该是 src (原图, 未编辑) + tgt (按指令编辑后). 但有些
sample 的两张图**顺序反了** — 标为 src 的其实是编辑后, tgt 才是原图. 这类样本
如果参与训练/评估会污染模型.

任务: 看两张图 + 指令, 判断哪张更像 pre-edit source.

指令: "{instruction}"
op: {op}

src (标为原图): {src_path}
tgt (标为编辑后): {tgt_path}

用 Read tool 打开两张图后, 回答以下 4 问:

1. **视觉复杂度**: 哪张更简单/更抽象? (stylize 中通常 stylize 后更 abstract)
2. **指令方向**: 把 "指令" 应用到 src, 产出的东西更像 tgt, 还是反过来 (应用到 tgt 更像 src)?
3. **风格连贯性**: src 里的元素 (光影/纹理/材质) 是自然照片还是明显生成 artifacts?
4. **常识合理性**: pre-edit 是 src 还是 tgt 更符合 "先有原图后有编辑" 的常识?

综合判断:
- **normal**: src 是原图, tgt 是编辑后 (顺序正确, 数据 OK)
- **reversed**: tgt 才是原图, src 是编辑后 (顺序反了, 应从数据集移除)
- **uncertain**: 两者都可能, 无法定夺 (标记后人工再看)

输出 JSON:
{{
  "verdict": "normal|reversed|uncertain",
  "confidence": <float 0-1>,
  "reason": "1 句话为什么",
  "evidence": {{
    "complexity_direction": "src_simpler|tgt_simpler|equal",
    "instruction_direction_ok": true|false,
    "src_looks_generated": true|false,
    "tgt_looks_generated": true|false
  }}
}}
"""


def build_subagent_prompt(uid: str, op: str, instruction: str, src: Path, tgt: Path) -> str:
    return SUBAGENT_PROMPT_TEMPLATE.format(
        instruction=instruction, op=op,
        src_path=str(src), tgt_path=str(tgt),
    )


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--uid", help="Single UID smoke test")
    p.add_argument("--op", help="op for single UID (required if --uid)")
    p.add_argument("--instruction", help="instruction (required if --uid)")
    p.add_argument("--source-subset", default="", help="source_subset for gie UIDs")
    p.add_argument("--blinded", type=Path, help="blinded input JSONL for batch")
    p.add_argument("--out", type=Path, help="output JSONL for batch")
    p.add_argument("--dry-run", action="store_true",
                   help="just print subagent prompts, don't dispatch")
    args = p.parse_args(argv)

    if args.uid:
        # Single-shot: print the prompt for main agent to dispatch subagent
        if not (args.op and args.instruction):
            print("--uid mode requires --op and --instruction", file=sys.stderr)
            return 1
        src, tgt = resolve_paths(args.uid, args.op, args.source_subset)
        if not src or not tgt or not src.exists() or not tgt.exists():
            print(f"ERROR: image paths not resolvable for {args.uid}", file=sys.stderr)
            print(f"  src: {src} (exists={src.exists() if src else False})", file=sys.stderr)
            print(f"  tgt: {tgt} (exists={tgt.exists() if tgt else False})", file=sys.stderr)
            return 1
        prompt = build_subagent_prompt(args.uid, args.op, args.instruction, src, tgt)
        print(prompt)
        return 0

    if args.blinded and args.out:
        # Batch mode: emit prompt-per-sample, main agent should read them and
        # dispatch subagents in parallel
        blinded = [json.loads(l) for l in args.blinded.read_text().splitlines() if l.strip()]
        prompts = []
        for b in blinded:
            src, tgt = resolve_paths(b["uid"], b["op"], b.get("source_subset", ""))
            if not (src and tgt and src.exists() and tgt.exists()):
                prompts.append({"uid": b["uid"], "op": b["op"], "error": "image path not resolvable"})
                continue
            prompts.append({
                "uid": b["uid"], "op": b["op"], "instruction": b["instruction"],
                "src": str(src), "tgt": str(tgt),
                "prompt": build_subagent_prompt(b["uid"], b["op"], b["instruction"], src, tgt),
            })
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in prompts) + "\n")
        print(f"wrote {len(prompts)} subagent prompts to {args.out}")
        print("Main agent: dispatch each prompt via Agent tool (general-purpose subagent),")
        print("  parse JSON output, append verdict to a companion file.")
        return 0

    p.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
