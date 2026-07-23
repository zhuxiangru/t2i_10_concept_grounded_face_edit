# encoding=utf-8
"""Stage ① — Rule-based pre-filter.

Reads `data/input/unified_instructions.jsonl` and produces three output files:

  data/output/01_rule_filter/hc_keep.jsonl     — pico edit_types that are guaranteed human-centric
                           (Section 3.1 of FILTERING_PLAN.md). category is
                           pre-filled; downstream LLM only needs to fill
                           person_scope + demographics.
  data/output/01_rule_filter/hc_pending.jsonl  — records that need LLM second-pass:
                             - pico Section 3.3 neutral edit_types
                             - non-pico subsets that match HUMAN_RGX
  data/hc_drop.jsonl     — records discarded outright (logged for audit)

Usage:
    python -m src.core.hc_rule_filter
"""

import argparse
import json
import logging
import re
from collections import Counter
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# ─────────────────── pico edit_type maps ───────────────────
#
# PICO_KEEP value = (category, operation_type)
#   - category:        14-class subject taxonomy (matches hc_filter prompt)
#   - operation_type:  12-class action taxonomy  (matches hc_filter prompt v3)
# Both are written to the kept record so downstream sampling/filtering can
# treat hc_keep records and hc_mini_labeled records uniformly. See
# FILTERING_PLAN.md §5.3 for the operation_type definitions.
#
# stylize_symbolic = symbolic flatten (sticker / LEGO / Funko / Simpson /
#                                      line-art) — preserves no identity detail
# stylize_preserve_id = artistic redraw, identity still recognizable
#                       (anime / Pixar / Caricature(keep id) / Western comic)

PICO_KEEP = {
    "Pose tweak (minor plausible change)":                                    ("pose_gesture",     "pose_action"),
    "Funko-Pop–style toy figure of the person":                          ("identity_persona", "stylize_symbolic"),
    "Clothing edit (change color/outfit)":                                    ("clothing",         "clothing_edit"),
    "Add/Remove/Replace Accessories (glasses, hats, jewelry, masks)":         ("accessories",      "accessory_edit"),
    "LEGO-minifigure rendition of the person":                                ("identity_persona", "stylize_symbolic"),
    "Change age / gender":                                                    ("age_change",       "age_gender"),
    "Modify expressions (smile, frown, neutral)":                             ("expression",       "face_edit"),
    "Sticker-ify the person with bold outline and white border":              ("identity_persona", "stylize_symbolic"),
    "Simpsonize the person (yellow-skin cartoon style)":                      ("identity_persona", "stylize_symbolic"),
    "Line-art ink sketch of the person":                                      ("identity_persona", "stylize_symbolic"),
    "Convert person to Pixar/Disney-like 3D cartoon look":                    ("identity_persona", "stylize_preserve_id"),
    "Convert person to 2D anime/manga style (identity-preserving)":           ("identity_persona", "stylize_preserve_id"),
    "Convert person to Western comic cel-shaded style":                       ("identity_persona", "stylize_preserve_id"),
    "Caricature with mild feature exaggeration (keep identity)":              ("identity_persona", "stylize_preserve_id"),
}

PICO_DROP = {
    "Outpainting (extend canvas beyond boundaries)",
    "Add film grain or vintage filter",
    "Modern ↔ historical style/look",
    "Adjust global lighting (golden hour/fluorescent)",
    "Strong artistic style transfer (e.g., Van Gogh/anime/etc.)",
    "Apply seasonal transformation (summer ↔ winter)",
    "Change weather conditions (sunny/rainy/snowy)",
    "Add new (handwritten/printed/etc) text",
    "Replace text in signs/posters/billboards",
    "Translate written text into other languages",
    "Change font style or color of visible text if there is text",
    "Change overall color tone (warm ↔ cool)",
    "Add new scene context/background",
    "Change the size/shape/orientation of an object",
    "Zoom in",
}

PICO_NEUTRAL = {
    "Add a new object to the scene",
    "Remove an existing object",
    "Change an object's attribute (e.g., color/material)",
    "Replace one object category with another",
    "Photo to cartoon/sketch/comic",
    "Relocate an object (change its position/spatial relation)",
}

# ─────────────────── keyword regex (non-pico subsets) ───────────────────
#
# Recall-first whitelist. Misses are permanent data loss; false hits only
# cost an extra LLM filter call. So: when in doubt, INCLUDE the word.
#
# Coverage map (HUMAN_RGX → 14 categories in hc_filter_prompt.py):
#   • PERSON / PRONOUN          → all categories (top-level mention)
#   • FACE_PART / BODY_PART     → facial_feature, skin_beauty, body_shape
#   • EXPRESSION                → expression
#   • POSE                      → pose_gesture
#   • SHAPE_DESC                → body_shape
#   • APPEARANCE / SKIN         → makeup, skin_beauty, hair
#   • HAIR_STYLE                → hair
#   • FACIAL_HAIR               → facial_hair
#   • AGE                       → age_change
#   • PERSONA_OCCUPATION        → identity_persona
#   • MULTI_PERSON              → multi_person
#   • WEAR / ACCESSORY          → accessories, clothing

HUMAN_RGX = re.compile(
    r"\b("
    # ── PERSON ──────────────────────────────────────────────
    r"person|people|man|men|woman|women|boy|girl|child|kid|baby|infant|toddler|"
    r"teenager|teen|adult|elderly|senior|guy|lady|figure|model|portrait|"
    r"individual|subject|gentleman"
    # ── PRONOUN ─────────────────────────────────────────────
    r"|her|his|him|she|he|hers|himself|herself"
    # ── FACE / BODY PARTS ───────────────────────────────────
    r"|face|eye|eyes|eyelash|eyelashes|nose|mouth|lip|lips|cheek|cheeks|cheekbone|cheekbones|"
    r"chin|jaw|eyebrow|eyebrows|brow|forehead|dimple|dimples|earlobe|philtrum|"
    r"skin|smile|frown|hair|beard|mustache|moustache|teeth|tooth|"
    r"ear|ears|neck|hand|hands|arm|arms|leg|legs|foot|feet|finger|fingers|nail|nails|"
    r"shoulder|shoulders|chest|torso|waist|hip|hips|thigh|thighs|knee|knees|elbow|wrist|ankle"
    # ── EXPRESSION ──────────────────────────────────────────
    r"|expression|smiling|frowning|surprised|shocked|happy|sad|angry|"
    r"laughing|crying|wink|winking|stern|serious"
    # ── POSE / GESTURE ──────────────────────────────────────
    r"|pose|posing|stand|standing|sit|sitting|lying|kneeling|"
    r"walking|running|jumping|dancing|gesture|wave|waving|point|pointing|"
    r"salute|saluting|crouch|crouching|lean|leaning|bend|bending"
    # ── BODY SHAPE ──────────────────────────────────────────
    r"|slim|slimmer|thin|thinner|skinny|skinnier|"
    r"muscular|muscle|buff|athletic|tall|taller|short|shorter|"
    r"weight|fat|obese|fit|chubby|plump"
    # ── APPEARANCE / SKIN / MAKEUP ──────────────────────────
    r"|makeup|lipstick|eyeshadow|blush|mascara|eyeliner|foundation|"
    r"concealer|bronzer|contour|highlighter|primer|rouge|kohl|tinted|lipgloss|lip-gloss|"
    r"complexion|wrinkle|wrinkles|tattoo|piercing|"
    r"pore|pores|blemish|blemishes|freckle|freckles|pimple|acne|scar|scars|"
    r"smoothing|smooth|whitening|whiten|tan|tanned|tanning|"
    r"facelift|botox|rejuvenate|rejuvenated|moisturize|glow|glowing|radiant"
    # ── HAIR STYLE ──────────────────────────────────────────
    r"|hairstyle|haircut|haircolor|bangs|ponytail|fringe|highlights|"
    r"perm|curls|curly|wavy|straightened|braid|braids|bun|mohawk|"
    r"dreadlocks|afro|bald|wig|ombre|balayage|pigtails|topknot"
    # ── FACIAL HAIR ─────────────────────────────────────────
    r"|bearded|sideburns|stubble|goatee|shaven|clean-shaven|shave|shaved|shaving"
    # ── AGE ─────────────────────────────────────────────────
    r"|young|younger|old|older|aged|youthful"
    # ── PERSONA / OCCUPATION ────────────────────────────────
    r"|doctor|nurse|chef|soldier|knight|warrior|samurai|ninja|geisha|"
    r"viking|pirate|cowboy|queen|king|prince|princess|"
    r"police|officer|firefighter|athlete|dancer|monk|priest|"
    r"wizard|witch|fairy|angel"
    # ── MULTI-PERSON ────────────────────────────────────────
    r"|couple|crowd|group|family|friends|siblings"
    # ── CLOTHING ────────────────────────────────────────────
    r"|shirt|dress|outfit|clothes|clothing|jacket|coat|suit|skirt|"
    r"pants|jeans|trousers|shorts|sweater|hoodie|"
    r"blouse|vest|cardigan|leggings|"
    r"kimono|hanfu|sari|kilt|hijab|veil|tuxedo|gown|robe|uniform|costume|jersey|"
    r"tshirt|t-shirt|kurta|lederhosen"
    # ── HEADWEAR ────────────────────────────────────────────
    r"|hat|cap|helmet|fedora|beanie|turban|kippah"
    # ── EYEWEAR ─────────────────────────────────────────────
    r"|glasses|sunglasses"
    # ── JEWELRY / ACCESSORY ─────────────────────────────────
    r"|earring|earrings|necklace|jewelry|jewellery|scarf|tie|bowtie|"
    r"ring|rings|bracelet|bracelets|belt|mask"
    # ── FOOTWEAR ────────────────────────────────────────────
    r"|shoe|shoes|boots|sneakers|heels|sandals|slippers"
    # ── HANDS / CARRIED ─────────────────────────────────────
    r"|gloves|backpack|handbag|purse|watch"
    r")\b",
    re.IGNORECASE,
)

# Subsets to skip entirely. (Currently empty — ultraedit kept in for the
# ~1,916 keyword hits despite low 1.9% density; per FILTERING_PLAN §4.3.)
SKIP_SUBSETS = set()


# ─────────────────── core ───────────────────

def classify(rec):
    """Return ('keep'|'pending'|'drop', reason, prefilled_pair).

    prefilled_pair is (category, operation_type) for keep records, else None.
    """
    sub = rec.get("source_subset", "")
    if sub in SKIP_SUBSETS:
        return "drop", "subset_skipped", None

    edit_type = rec.get("edit_type")

    # Pico path: trust edit_type
    if sub.startswith("pico/") and edit_type:
        if edit_type in PICO_KEEP:
            return "keep", f"pico_keep:{edit_type}", PICO_KEEP[edit_type]
        if edit_type in PICO_DROP:
            return "drop", f"pico_drop:{edit_type}", None
        if edit_type in PICO_NEUTRAL:
            # decide by keyword on the actual text
            if HUMAN_RGX.search(rec.get("instruction", "") or ""):
                return "pending", f"pico_neutral_kw_hit:{edit_type}", None
            return "drop", f"pico_neutral_no_kw:{edit_type}", None
        # Unknown edit_type: treat as neutral
        if HUMAN_RGX.search(rec.get("instruction", "") or ""):
            return "pending", f"pico_unknown_et_kw_hit:{edit_type}", None
        return "drop", f"pico_unknown_et_no_kw:{edit_type}", None

    # pico/multi-turn (no edit_type): pure keyword
    if sub == "pico/multi-turn":
        if HUMAN_RGX.search(rec.get("instruction", "") or ""):
            return "pending", "pico_mt_kw_hit", None
        return "drop", "pico_mt_no_kw", None

    # Non-pico subsets: keyword only
    if HUMAN_RGX.search(rec.get("instruction", "") or ""):
        return "pending", f"{sub}_kw_hit", None
    return "drop", f"{sub}_no_kw", None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",  default="data/input/unified_instructions.jsonl")
    parser.add_argument("--keep",   default="data/output/01_rule_filter/hc_keep.jsonl")
    parser.add_argument("--pending",default="data/output/01_rule_filter/hc_pending.jsonl")
    parser.add_argument("--drop",   default="data/output/01_rule_filter/hc_drop_summary.tsv",
                        help="aggregated drop counts (not per-record)")
    parser.add_argument("--limit",  type=int, default=0,
                        help="optional row limit for testing")
    args = parser.parse_args()

    Path(args.keep).parent.mkdir(parents=True, exist_ok=True)
    counters = Counter()
    drop_reasons = Counter()
    keep_cat = Counter()
    pending_subset = Counter()

    f_keep    = open(args.keep, "w", encoding="utf-8")
    f_pending = open(args.pending, "w", encoding="utf-8")

    n_in = 0
    with open(args.input, "r", encoding="utf-8") as fin:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            n_in += 1
            if args.limit and n_in > args.limit:
                break
            rec = json.loads(line)
            verdict, reason, pair = classify(rec)
            counters[verdict] += 1
            if verdict == "keep":
                cat, op = pair
                rec["hc_pre_category"] = cat
                rec["hc_pre_operation_type"] = op
                rec["hc_pre_reason"] = reason
                f_keep.write(json.dumps(rec, ensure_ascii=False) + "\n")
                keep_cat[cat] += 1
            elif verdict == "pending":
                rec["hc_pre_reason"] = reason
                f_pending.write(json.dumps(rec, ensure_ascii=False) + "\n")
                pending_subset[rec.get("source_subset", "?")] += 1
            else:
                drop_reasons[reason] += 1
            if n_in % 200000 == 0:
                log.info(f"processed {n_in}: {dict(counters)}")

    f_keep.close()
    f_pending.close()

    with open(args.drop, "w") as fd:
        fd.write("count\treason\n")
        for reason, n in drop_reasons.most_common():
            fd.write(f"{n}\t{reason}\n")

    log.info(f"\nDONE. total = {n_in}")
    for k, v in counters.most_common():
        log.info(f"  {k:<8}  {v:>10}  ({100*v/n_in:.1f}%)")
    log.info("\nkeep by category:")
    for cat, n in keep_cat.most_common():
        log.info(f"  {cat:<22}  {n:>8}")
    log.info("\npending by subset:")
    for sub, n in pending_subset.most_common():
        log.info(f"  {sub:<22}  {n:>8}")
    log.info(f"\noutputs: {args.keep}, {args.pending}, {args.drop}")


if __name__ == "__main__":
    main()
