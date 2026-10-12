"""Simple task type classifier for alignment tool selection.

Classifies tasks into:
- 'zoom': zoom/crop tasks (e.g., zoom in, close-up)
- 'similarity': rotation/tilt tasks (e.g., turn head, rotate)
- 'non_zoom': no alignment needed (e.g., color changes, style changes)
- 'auto': let alignment tools decide
"""

import re
from typing import Optional


def classify_task_type(
    src_path: str,
    tgt_path: str,
    instruction: str,
    op: str
) -> str:
    """Classify task type for alignment tool selection.

    Args:
        src_path: Source image path
        tgt_path: Target image path
        instruction: Edit instruction text
        op: Operation type

    Returns:
        One of: 'zoom', 'similarity', 'non_zoom', 'auto'
    """
    instruction_lower = instruction.lower()

    # Zoom/crop patterns
    zoom_patterns = [
        r'\bzoom\b',
        r'\bclose[- ]?up\b',
        r'\bcrop\b',
        r'\benlarge\b',
        r'\bmagnify\b',
    ]

    # Rotation/similarity patterns
    rotation_patterns = [
        r'\brotate\b',
        r'\bturn\b',
        r'\btilt\b',
        r'\bangle\b',
        r'\borientation\b',
    ]

    # Non-alignment patterns (pure appearance changes)
    non_alignment_patterns = [
        r'\bcolor\b',
        r'\bstyle\b',
        r'\btexture\b',
        r'\bbrightness\b',
        r'\bcontrast\b',
        r'\bsmile\b',
        r'\bexpression\b',
        r'\bage\b',
        r'\bgender\b',
    ]

    # Check patterns
    for pattern in zoom_patterns:
        if re.search(pattern, instruction_lower):
            return 'zoom'

    for pattern in rotation_patterns:
        if re.search(pattern, instruction_lower):
            return 'similarity'

    for pattern in non_alignment_patterns:
        if re.search(pattern, instruction_lower):
            return 'non_zoom'

    # Check op types
    if op in ['zoom_in', 'zoom_out', 'crop']:
        return 'zoom'
    elif op in ['rotate', 'tilt', 'turn']:
        return 'similarity'
    elif op in ['identity_swap', 'age_gender', 'stylize_preserve_id',
                'edit_face_attribute', 'clothing_edit', 'accessory_edit']:
        return 'non_zoom'

    # Default: let alignment tools decide
    return 'auto'
