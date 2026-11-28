"""Generation-only preservation prompts shared by 01 and 03.

No image inspection or extra model call is needed. Only complete, unambiguous
single-edit instructions receive a specialized profile; everything else uses
the generic preservation prompt. Dataset instructions remain untouched.
"""

import json
import logging
import os
import re
from pathlib import Path


PROMPT_VERSION = "preserve_v1"

PRESERVATION_PROMPT = """Complete the requested edit on the supplied source image. Use the source image as the reference for everything that should be preserved.

Preserve all content and attributes unrelated to the requested edit:
- Keep the original colors, skin tones, white balance, color temperature, brightness, exposure, saturation, and contrast in unaffected areas. Do not spread the target color into unrelated areas or apply an unrequested global color adjustment.
- Keep the original lighting direction, highlights, and shadows in unaffected areas.
- Keep the original skin texture, hair strands, fabric texture, background details, sharpness, depth of field, grain, and noise wherever they are unrelated to the edit. Do not add unrequested beautification, skin smoothing, sharpening, denoising, or style changes.
- Keep unrelated identity features, facial features, expression, pose, clothing, accessories, objects, text, and background content. Keep the original framing, viewpoint, positions, proportions, and geometry unless the requested edit requires changing them.
- Within the edited object or region, preserve attributes that the instruction does not ask to change.

These preservation rules apply only to unrelated content and attributes: do not use them to prevent or weaken any explicitly requested change, including changes to skin tone, texture, age, expression, shape, lighting, or style. Allow only the local deformation, occlusion changes, reconstruction of newly exposed areas, shadow adjustments, and boundary blending necessary to complete the edit. Keep these consequential changes confined to the directly affected areas; they do not authorize unrelated changes elsewhere."""

PROFILE_CONSTRAINTS = {
    "hair_color": (
        "Change the hair color while retaining its hairstyle, length, volume, outline, "
        "strand structure, and lighting pattern. Hair brightness may change as needed "
        "to achieve the requested color, while preserving highlight and shadow detail. "
        "Keep the original skin tones and the colors, brightness, and textures of "
        "clothing and background. Do not tint them to match the new hair color."
    ),
    "clothing_color": (
        "Change only the color of the specified garment. Retain its cut, fit, folds, "
        "fabric texture, patterns, and printed content. Preserve the person's original "
        "skin tones, body shape, pose, other garments, and background. Keep the "
        "garment's lighting pattern, allowing the brightness needed for its new color."
    ),
    "smile": (
        "Create the requested smile with the necessary coordinated changes around "
        "the mouth, cheeks, and eyes. Retain the person's identity, age, skin tone, "
        "and skin texture, apart from local expression-related folds. Keep the "
        "head pose, hairstyle, clothing, background, and scene lighting unchanged."
    ),
    "remove_eyewear": (
        "Remove the specified eyewear and its associated local shadows or reflections. "
        "Reconstruct only the facial areas it covered, consistently with the visible "
        "face and original lighting. Preserve visible eye and facial features, "
        "expression, skin tone, and texture outside the affected areas."
    ),
}

# Intentionally use full matches and a small vocabulary. A keyword appearing in
# a preservation clause ("keep her pink hair") must not select an edit profile.
# Composite edits, negations, and longer/ambiguous instructions fall back safely.
_COLOR_EN = (
    r"(?:(?:light|dark|bright|pale|pastel|hot|deep) )?"
    r"(?:pink|red|blue|green|purple|violet|orange|yellow|black|white|gray|grey|"
    r"brown|blond|blonde|golden|silver|auburn|platinum|teal|turquoise)"
)
_COLOR_ZH = r"(?:浅|深|亮|淡)?(?:粉红|粉|红|蓝|绿|紫|橙|黄|黑|白|灰|棕|褐|金|银)(?:色)?"
_OWNER_EN = r"(?:(?:the|this) (?:person|subject|man|woman|boy|girl|child)'s|his|her|their|the)"
_OWNER_ZH = r"(?:(?:这个人|人物|此人|男人|女人|男孩|女孩|他|她)(?:的)?)?"
_GARMENT_EN = r"(?:shirt|t-shirt|dress|jacket|coat|sweater|hoodie|skirt|pants|trousers)"
_GARMENT_ZH = r"(?:上衣|衬衫|t恤|连衣裙|裙子|夹克|外套|毛衣|卫衣|裤子)"

_PROFILE_PATTERNS = {
    "hair_color": (
        rf"(?:change|turn|recolor|recolour|dye|color|colour|make) {_OWNER_EN} hair(?: colou?r)? (?:to|into|in) {_COLOR_EN}",
        rf"(?:dye|color|colour|make) {_OWNER_EN} hair {_COLOR_EN}",
        rf"change the colou?r of {_OWNER_EN} hair to {_COLOR_EN}",
        rf"(?:将|把)?{_OWNER_ZH}(?:头发|发色)(?:修改为|改为|改成|改成了|变成|染成|染为|调整为){_COLOR_ZH}",
    ),
    "clothing_color": (
        rf"(?:change|turn|recolor|recolour|color|colour|make) {_OWNER_EN} {_GARMENT_EN}(?: colou?r)? (?:to|into|in) {_COLOR_EN}",
        rf"(?:color|colour|make) {_OWNER_EN} {_GARMENT_EN} {_COLOR_EN}",
        rf"(?:将|把)?{_OWNER_ZH}{_GARMENT_ZH}(?:的颜色|颜色)?(?:修改为|改为|改成|变成|染成|调整为){_COLOR_ZH}",
    ),
    "smile": (
        r"make (?:(?:the|this) (?:person|subject|man|woman|boy|girl|child)|him|her|them) smile",
        r"(?:让|使)(?:这个人|人物|此人|男人|女人|男孩|女孩|他|她)(?:微笑|露出微笑)",
    ),
    "remove_eyewear": (
        rf"(?:remove|take off) {_OWNER_EN} (?:glasses|eyeglasses|sunglasses)",
        rf"(?:去掉|移除|摘掉|摘下){_OWNER_ZH}(?:眼镜|墨镜|太阳镜)",
    ),
}


def select_prompt_profile(instruction: str) -> str:
    """Recognize only a complete simple edit, otherwise return generic."""
    text = " ".join(instruction.casefold().replace("’", "'").split()).strip()
    text = text.rstrip(".!。！")
    for profile, patterns in _PROFILE_PATTERNS.items():
        if any(re.fullmatch(pattern, text) for pattern in patterns):
            return profile
    return "generic"


def build_generation_prompt(instruction: str) -> str:
    """Wrap the original instruction without rewriting or truncating it."""
    if not isinstance(instruction, str) or not instruction.strip():
        raise ValueError("A non-empty edit instruction is required")
    profile = select_prompt_profile(instruction)
    parts = ["REQUESTED EDIT:\n" + instruction, "PRESERVATION REQUIREMENTS:\n" + PRESERVATION_PROMPT]
    if profile != "generic":
        parts.append("TASK-SPECIFIC REQUIREMENTS:\n" + PROFILE_CONSTRAINTS[profile])
    return "\n\n".join(parts)


def build_generation_metadata(instruction: str) -> dict:
    """Describe the base prompt supplied to the image client, before retry hints."""
    return {
        "generation_prompt": build_generation_prompt(instruction),
        "generation_prompt_version": PROMPT_VERSION,
        "generation_prompt_profile": select_prompt_profile(instruction),
    }


def write_generation_metadata(image_path, metadata: dict) -> None:
    """Persist provenance beside a newly generated PNG, including across restarts.

    Call before publishing the PNG so a newly visible image has its metadata.
    Cached images must never be passed here with a newly built prompt.
    """
    path = Path(image_path).with_suffix(".prompt.json")
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp_path, path)


def read_generation_metadata(image_path) -> dict:
    """Old images without provenance remain unlabelled, even after a rerun."""
    path = Path(image_path).with_suffix(".prompt.json")
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        keys = ("generation_prompt", "generation_prompt_version", "generation_prompt_profile")
        if not isinstance(data, dict) or not all(isinstance(data.get(k), str) and data[k] for k in keys):
            raise ValueError("Incomplete generation prompt metadata")
        metadata = {k: data[k] for k in keys}
        if isinstance(data.get("generation_model"), str) and data["generation_model"]:
            metadata["generation_model"] = data["generation_model"]
        return metadata
    except (OSError, ValueError) as exc:
        logging.getLogger(__name__).warning("Cannot read prompt metadata %s: %s", path, exc)
        return {}
