#!/usr/bin/env python3
# encoding=utf-8
"""审计七个人物类别里有没有混进非人的编辑内容。

non_human 编辑最终会被丢弃，不用查。要查的是：
  face / hair / body / clothing / accessory / person / other_human
这七个类别里，有多少条其实是光照、场景、物体、动物的编辑被误标进来。

方法：对每个 (part, aspect) 定义「本该出现的词」和「不该出现的词」，
用指令文本里的词去反查标注是否合理，抽样打印供人工核对。

Usage:
    python3 audit_human_parts.py                    # 全量统计 + 抽样
    python3 audit_human_parts.py --part face        # 只看某个 part
    python3 audit_human_parts.py --samples 8
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HUMAN_PARTS = ("face", "hair", "body", "clothing", "accessory", "person", "other_human")

# 每个 aspect 的「本该命中」词表。指令里一个都不含 -> 可疑。
EXPECT = {
    ("face", "makeup"): r"\b(makeup|make-up|lipstick|lip gloss|eyeshadow|eye shadow|blush|"
                        r"mascara|eyeliner|foundation|contour|highlighter|rouge|cosmetic)\b",
    ("face", "skin"): r"\b(skin|complexion|freckle|freckles|blemish|acne|pimple|wrinkle|"
                      r"wrinkles|pore|pores|smooth|smoothing|whiten|tan|tanned|sweat|"
                      r"scar|mole|birthmark|texture)\b",
    ("face", "expression"): r"\b(expression|smile|smiling|smiles|frown|frowning|grin|grinning|"
                            r"laugh|laughing|cry|crying|angry|anger|sad|happy|surprised|"
                            r"shocked|wink|scowl|pout|mouth|eyes closed|open mouth|"
                            r"cheerful|serious|stern)\b",
    ("face", "features"): r"\b(nose|lip|lips|eyebrow|eyebrows|brow|jaw|jawline|chin|cheek|"
                          r"cheekbone|teeth|tooth|eye shape|eyes|ear|ears|dimple)\b",
    ("hair", "head_hair"): r"\b(hair|hairstyle|haircut|bangs|ponytail|braid|braids|bun|curl|"
                           r"curls|curly|wavy|straight|bob|afro|dreadlocks|bald|blonde|"
                           r"brunette|highlights|fringe|wig)\b",
    ("hair", "facial_hair"): r"\b(beard|bearded|moustache|mustache|stubble|goatee|sideburns|"
                             r"shave|shaven|shaved|shaving|facial hair|whiskers)\b",
    ("body", "pose_gesture"): r"\b(pose|posing|posture|stand|standing|sit|sitting|lean|leaning|"
                              r"turn|turns|turning|tilt|tilts|raise|raises|raising|lower|"
                              r"lowers|lift|lifts|bend|bending|crouch|kneel|walk|walking|"
                              r"run|running|jump|wave|waving|point|pointing|gesture|reach|"
                              r"reaching|hold|holds|holding|arms?|hands?|head)\b",
    ("body", "limbs"): r"\b(arm|arms|hand|hands|leg|legs|foot|feet|finger|fingers|"
                       r"nail|nails|wrist|elbow|knee|shoulder|shoulders|thumb)\b",
    ("body", "shape"): r"\b(slim|slimmer|thin|thinner|fat|fatter|obese|muscular|muscle|"
                       r"muscles|buff|athletic|weight|chubby|plump|tall|taller|short|"
                       r"shorter|body shape|figure|physique|waist|belly)\b",
}

# 不该出现的主体 —— 命中说明编辑对象可能不是人。
NON_HUMAN_SUBJECT = re.compile(
    r"\b(lighting|illuminat\w*|brightness|brighten\w*|exposure|contrast|saturation|"
    r"background|backdrop|scene|sky|cloud|clouds|weather|sunset|sunrise|"
    r"wall|floor|ceiling|room|building|street|road|"
    r"dog|cat|bird|horse|animal|puppy|kitten|bee|butterfly|"
    r"statue|mannequin|doll|robot|toy|figurine|"
    r"filter|blur|grain|vignette|color grading|colour grading)\b",
    re.I,
)


def source_group(subset):
    s = (subset or "").split("/")[0]
    if s in ("hqedit", "omniedit", "ultraedit", "pico"):
        return "gpt_pico"
    if s == "imgedit":
        return "imgedit"
    if s == "interedit":
        return "interedit"
    return "other"


def main():
    here = Path(__file__).resolve().parent
    outputs = here.parent / "outputs"

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labeled", default=str(outputs / "llm_labeled.jsonl"))
    ap.add_argument("--unique", default=str(outputs / "unique_instructions.jsonl"))
    ap.add_argument("--part", default="", help="只看某个 part")
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--output", default="")
    args = ap.parse_args()

    inst2subset = {}
    with open(args.unique, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("instruction"):
                inst2subset[r["instruction"]] = r.get("source_subset")

    # (part, aspect) -> 计数
    total = Counter()
    no_expect_word = Counter()        # 指令不含该 aspect 应有的词
    has_nonhuman_word = Counter()     # 指令含非人主体词
    both = Counter()                  # 两者都命中 —— 最可疑
    by_group = defaultdict(Counter)   # (part,aspect) -> {group: 可疑数}
    samples = defaultdict(list)

    # 只有 non_human 编辑、七类里一个都没有的指令数（这种整条都该丢）
    no_human_edit = 0

    for line in open(args.labeled, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        if rec.get("_error"):
            continue
        label = rec.get("label") or {}
        if not label.get("is_human_centric"):
            continue
        edits = label.get("edits") or []
        inst = rec.get("instruction", "")
        group = source_group(inst2subset.get(inst))

        human_edits = [e for e in edits if e.get("part") in HUMAN_PARTS]
        if not human_edits:
            no_human_edit += 1
            continue

        nonhuman_hit = bool(NON_HUMAN_SUBJECT.search(inst))

        for e in human_edits:
            part = e.get("part")
            aspect = e.get("aspect")
            if args.part and part != args.part:
                continue
            key = (part, aspect)
            total[key] += 1

            pat = EXPECT.get(key)
            missing = bool(pat) and not re.search(pat, inst, re.I)

            if missing:
                no_expect_word[key] += 1
            if nonhuman_hit:
                has_nonhuman_word[key] += 1
            if missing and nonhuman_hit:
                both[key] += 1
                by_group[key][group] += 1
                if len(samples[key]) < args.samples:
                    samples[key].append((group, inst, edits))

    W = 96
    lines = []

    def emit(s=""):
        lines.append(s)
        print(s)

    emit("=" * W)
    emit("七个人物类别的标注可疑度（分母 = 该类别的编辑条数）")
    emit("=" * W)
    emit("  缺词  = 指令里找不到该 aspect 本该出现的词（无词表的 aspect 显示 -）")
    emit("  非人  = 指令里出现了光照/场景/物体/动物/雕像等非人主体词")
    emit("  两者  = 同时命中，最可能是误标")
    emit("")
    emit("{0:<26}{1:>10}{2:>12}{3:>12}{4:>12}   {5}".format(
        "part / aspect", "编辑数", "缺词", "非人", "两者都中", "两者占比"))
    emit("-" * W)

    for key in sorted(total, key=lambda k: -both[k]):
        part, aspect = key
        n = total[key]
        miss = no_expect_word[key] if (part, aspect) in EXPECT else None
        miss_s = "{0:,}".format(miss) if miss is not None else "-"
        emit("{0:<26}{1:>10,}{2:>12}{3:>12,}{4:>12,}   {5:>6.1f}%".format(
            "{0} / {1}".format(part, aspect), n, miss_s,
            has_nonhuman_word[key], both[key],
            100 * both[key] / n if n else 0))

    emit("")
    emit("整条只有 non_human 编辑（七类里一个都没有）：{0:,} 条".format(no_human_edit))

    emit("")
    emit("=" * W)
    emit("最可疑样例（缺词 + 含非人主体词）")
    emit("=" * W)
    for key in sorted(samples, key=lambda k: -both[k])[:8]:
        part, aspect = key
        emit("\n【{0} / {1}】可疑 {2:,} / {3:,} 条　来源：{4}".format(
            part, aspect, both[key], total[key],
            "  ".join("{0}={1:,}".format(g, c) for g, c in by_group[key].most_common())))
        for group, inst, edits in samples[key]:
            tags = ", ".join("{0}/{1}".format(e.get("part"), e.get("aspect")) for e in edits)
            emit("  [{0}] {1}".format(group, inst[:100]))
            emit("      -> {0}".format(tags[:110]))

    if args.output:
        Path(args.output).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n已另存 -> {0}".format(args.output))


if __name__ == "__main__":
    main()
