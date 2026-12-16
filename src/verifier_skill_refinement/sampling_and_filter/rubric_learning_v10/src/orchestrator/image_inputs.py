"""Shared image roles, validation and prompt descriptions for optional auxiliary views."""
from pathlib import Path
from typing import Mapping, Sequence

AUXILIARY_DESCRIPTIONS = {
    "chroma_change": "Lab a/b chroma-change magnitude; INFERNO colors show magnitude, not hue direction.",
    "overlay_brightness": "target minus source Lab lightness; warm means lighter and cool means darker.",
    "canny_overlay": "source edges are red, target edges cyan, and coincident edges white.",
    "overlay_color": "equal-weight source/target blend on the smaller input image grid.",
    "diff_heatmap": "mean absolute pixel difference, with colors normalized separately for this image pair.",
    "canny_black": "edges on black; source-only edges are red, target-only edges cyan, and shared edges white.",
}


def normalize_auxiliary_tools(tools: Sequence[str] | None) -> list[str]:
    """None selects all; an empty sequence selects none; use canonical image order."""
    if tools is None:
        return list(AUXILIARY_DESCRIPTIONS)
    if isinstance(tools, (str, bytes)):
        raise ValueError("auxiliary_tools must be a sequence of tool names, not a string")
    tools = list(tools)
    if any(not isinstance(tool, str) or tool not in AUXILIARY_DESCRIPTIONS for tool in tools):
        raise ValueError(f"auxiliary_tools must use these names: {list(AUXILIARY_DESCRIPTIONS)}")
    if len(set(tools)) != len(tools):
        raise ValueError("auxiliary_tools must not contain duplicates")
    return [tool for tool in AUXILIARY_DESCRIPTIONS if tool in tools]


def validate_image_paths(image_paths: Mapping[str, str]) -> list[str]:
    """Require both originals and accept any subset of known auxiliary roles."""
    if not isinstance(image_paths, Mapping):
        raise ValueError("image_paths must be a role-to-path mapping")
    roles = set(image_paths)
    if not {"source", "target"} <= roles or roles - {"source", "target", *AUXILIARY_DESCRIPTIONS}:
        raise ValueError("image_paths requires source/target and only known auxiliary roles")
    tools = normalize_auxiliary_tools([role for role in image_paths if role not in ("source", "target")])
    ordered_paths = []
    for role in ["source", "target", *tools]:
        path = Path(image_paths[role])
        if not path.is_file():
            raise FileNotFoundError(f"missing {role} image: {path}")
        if role in AUXILIARY_DESCRIPTIONS and (path.stem != role or path.suffix.lower() not in (".jpg", ".png")):
            raise ValueError(f"{role} requires {role}.jpg or {role}.png: {path}")
        ordered_paths.append(str(path))
    return ordered_paths


def adapt_image_prompt(template: str, image_paths: Sequence[str] | None) -> str:
    """Keep the default prompt; describe only supplied views for reduced inputs."""
    if image_paths is None:
        return template
    tools = normalize_auxiliary_tools([Path(path).stem for path in image_paths[2:]])
    if tools == list(AUXILIARY_DESCRIPTIONS):
        return template
    start = template.index("Every request includes six auxiliary views:")
    end = template.index("For questions about skin tone", start)
    guide = ["Input image order and roles (only the following images are supplied):",
             "1. source: the complete original source image.",
             "2. target: the complete edited target image."]
    guide.extend(f"{i}. {tool}: {AUXILIARY_DESCRIPTIONS[tool]}" for i, tool in enumerate(tools, 3))
    guide.append("Use only the supplied views. Judge visible differences in the original images.")
    if tools:
        guide.append("Auxiliary views only support comparison. Never deduct based only on a tool signal; heatmap colors can exaggerate small differences and are not original colors or defect scores.")
        if "chroma_change" in tools:
            guide.append("A black chroma-change image is valid, including for grayscale inputs; it does not establish unchanged brightness, shape or edit success.")
    else:
        guide.append("No auxiliary images are supplied. Assess all requirements directly from source and target.")
    template = template[:start] + "\n".join(guide) + "\n\n" + template[end:]
    template = template.replace("the auxiliary evidence to the original images", "any supplied auxiliary evidence to the original images")
    template = template.replace("- Inspect chroma_change and overlay_brightness in the relevant region and state\n  whether they show a change, its location and extent, or why it is inconclusive.",
                                "- Inspect any supplied chroma/lightness views as support; if absent, compare the originals directly.")
    template = template.replace("- Inspect chroma_change and overlay_brightness in the relevant region and assess\n  whether they show a change, its location and extent, or why it is inconclusive.",
                                "- Inspect any supplied chroma/lightness views as support; if absent, compare the originals directly.")
    return template
