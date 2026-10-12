# encoding=utf-8
"""规则表 + 判定逻辑。

判定分三态（对应下游三个去处）：
  bypass : 「没有筛选」—— 规则判不了，不是判不过。留着给 08 补数据用
  pass   : 「筛选通过」—— keep（带 pico 预标注）或 pending（待 04 LLM 二判）
  fail   : 「筛选不通过」

主筛是 human-centric 关键词。**长度不参与判定** —— 实测 SEED 的短指令
2,800/2,800 全部命中人物关键词（它每轮 prompt 就是 "Add a hat." 这种一句话原子
操作），任何词数下限都会把这个纯人脸数据集整个砍光；而 Inter-Edit 的短指令是因为
它带 bbox+mask、空间定位不写在文字里，其中的物体编辑关键词规则本来就能正确砍掉。
"""

import re

from . import schema_adapter

# ════════════════════════════════════════════════════════════════════════════
# Pico Edit Type 映射（从 01_filter 复制）
# ════════════════════════════════════════════════════════════════════════════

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

# Human-centric 关键词正则（从 01_filter 复制）
HUMAN_RGX = re.compile(
    r"\b("
    r"person|people|man|men|woman|women|boy|girl|child|kid|baby|infant|toddler|"
    r"teenager|teen|adult|elderly|senior|guy|lady|figure|model|portrait|"
    r"individual|subject|gentleman"
    r"|her|his|him|she|he|hers|himself|herself"
    r"|face|eye|eyes|eyelash|eyelashes|nose|mouth|lip|lips|cheek|cheeks|cheekbone|cheekbones|"
    r"chin|jaw|eyebrow|eyebrows|brow|forehead|dimple|dimples|earlobe|philtrum|"
    r"skin|smile|frown|hair|beard|mustache|moustache|teeth|tooth|"
    r"ear|ears|neck|hand|hands|arm|arms|leg|legs|foot|feet|finger|fingers|nail|nails|"
    r"shoulder|shoulders|chest|torso|waist|hip|hips|thigh|thighs|knee|knees|elbow|wrist|ankle"
    r"|expression|smiling|frowning|surprised|shocked|happy|sad|angry|"
    r"laughing|crying|wink|winking|stern|serious"
    r"|pose|posing|stand|standing|sit|sitting|lying|kneeling|"
    r"walking|running|jumping|dancing|gesture|wave|waving|point|pointing|"
    r"salute|saluting|crouch|crouching|lean|leaning|bend|bending"
    r"|slim|slimmer|thin|thinner|skinny|skinnier|"
    r"muscular|muscle|buff|athletic|tall|taller|short|shorter|"
    r"weight|fat|obese|fit|chubby|plump"
    r"|makeup|lipstick|eyeshadow|blush|mascara|eyeliner|foundation|"
    r"concealer|bronzer|contour|highlighter|primer|rouge|kohl|tinted|lipgloss|lip-gloss|"
    r"complexion|wrinkle|wrinkles|tattoo|piercing|"
    r"pore|pores|blemish|blemishes|freckle|freckles|pimple|acne|scar|scars|"
    r"smoothing|smooth|whitening|whiten|tan|tanned|tanning|"
    r"facelift|botox|rejuvenate|rejuvenated|moisturize|glow|glowing|radiant"
    r"|hairstyle|haircut|haircolor|bangs|ponytail|fringe|highlights|"
    r"perm|curls|curly|wavy|straightened|braid|braids|bun|mohawk|"
    r"dreadlocks|afro|bald|wig|ombre|balayage|pigtails|topknot"
    r"|bearded|sideburns|stubble|goatee|shaven|clean-shaven|shave|shaved|shaving"
    r"|young|younger|old|older|aged|youthful"
    r"|doctor|nurse|chef|soldier|knight|warrior|samurai|ninja|geisha|"
    r"viking|pirate|cowboy|queen|king|prince|princess|"
    r"police|officer|firefighter|athlete|dancer|monk|priest|"
    r"wizard|witch|fairy|angel"
    r"|couple|crowd|group|family|friends|siblings"
    r"|shirt|dress|outfit|clothes|clothing|jacket|coat|suit|skirt|"
    r"pants|jeans|trousers|shorts|sweater|hoodie|"
    r"blouse|vest|cardigan|leggings|"
    r"kimono|hanfu|sari|kilt|hijab|veil|tuxedo|gown|robe|uniform|costume|jersey|"
    r"tshirt|t-shirt|kurta|lederhosen"
    r"|hat|cap|helmet|fedora|beanie|turban|kippah"
    r"|glasses|sunglasses"
    r"|earring|earrings|necklace|jewelry|jewellery|scarf|tie|bowtie|"
    r"ring|rings|bracelet|bracelets|belt|mask"
    r"|shoe|shoes|boots|sneakers|heels|sandals|slippers"
    r"|gloves|backpack|handbag|purse|watch"
    r")\b",
    re.IGNORECASE,
)


# ════════════════════════════════════════════════════════════════════════════
# 判定
# ════════════════════════════════════════════════════════════════════════════

BYPASS = "bypass"
KEEP = "keep"
PENDING = "pending"
DROP = "drop"


def hits_human_keyword(instructions):
    """任一指令命中人物关键词即算命中（parallel / 序列级记录有多条）。"""
    return any(HUMAN_RGX.search(text) for text in instructions)


def classify(rec):
    """对一条 Schema v3 记录做判定。

    Returns:
        (verdict, reason, prefilled_pair)
          verdict: 'bypass' | 'keep' | 'pending' | 'drop'
          prefilled_pair: (category, operation_type) 或 None
    """
    # ---- 「没有筛选」三条短路，顺序即优先级 ----
    if schema_adapter.is_source_pool(rec):
        return BYPASS, "source_pool_empty_instruction", None

    if not schema_adapter.has_input_image(rec):
        return BYPASS, "no_src_image", None

    instructions = schema_adapter.get_instructions(rec)
    if not instructions:
        # train_dev 却没有指令：这条记录本身不完整，不是「判不过」
        return BYPASS, "empty_instruction", None

    if any(schema_adapter.has_cjk(text) for text in instructions):
        return BYPASS, "cjk_not_filterable", None

    # ---- pico 路径：信任数据源自带的 edit_type ----
    # 只对 pico 生效：interedit/imgedit 也有 source_edit_type，但那是
    # 'Add'/'Remove'/'Local'/'action' 这类粗操作标签，套不进这张表。
    subset = rec.get("source_subset") or ""
    edit_type = schema_adapter.get_source_edit_type(rec)
    if subset.startswith("pico/") and edit_type:
        if edit_type in PICO_KEEP:
            return KEEP, "pico_keep:{0}".format(edit_type), PICO_KEEP[edit_type]
        if edit_type in PICO_DROP:
            return DROP, "pico_drop:{0}".format(edit_type), None
        # PICO_NEUTRAL 和未知 edit_type 都退回关键词判断
        bucket = "pico_neutral" if edit_type in PICO_NEUTRAL else "pico_unknown_et"
        if hits_human_keyword(instructions):
            return PENDING, "{0}_kw_hit:{1}".format(bucket, edit_type), None
        return DROP, "{0}_no_kw:{1}".format(bucket, edit_type), None

    # ---- 其余（含 pico/multi-turn，它没有 edit_type）：纯关键词 ----
    if hits_human_keyword(instructions):
        return PENDING, "{0}_kw_hit".format(subset), None
    return DROP, "{0}_no_kw".format(subset), None
