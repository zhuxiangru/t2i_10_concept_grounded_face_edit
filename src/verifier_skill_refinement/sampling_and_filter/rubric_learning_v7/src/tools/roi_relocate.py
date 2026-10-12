"""ROI relocation for Tier 2 preserve ROIs.

For Tier 2 (allow_incidental) ROIs, the target image may have composition changes
(zoom, crop, perspective shift) that cause the same semantic region to appear at
a different position. This module uses MLLM to relocate the ROI in the target image.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from .llm_client.llm_client import call_mllm_refine


def relocate_tier2_rois(
    src_path: str | Path,
    tgt_path: str | Path,
    rois: List[Dict],
    instruction: str,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> List[Dict]:
    """Relocate Tier 2 ROIs in target image.

    For each Tier 2 ROI:
    - Keep original bbox as src_bbox
    - Use MLLM to find corresponding region in tgt → tgt_bbox

    For Tier 1 ROIs:
    - src_bbox = tgt_bbox = original bbox (direct mapping)

    Args:
        src_path: source image path
        tgt_path: target image path
        rois: list of ROI dicts from Detector (each has 'bbox', 'tier', 'label', etc.)
        instruction: edit instruction
        engine: optional model override
        interaction_logger: optional logger

    Returns:
        Updated ROI list with src_bbox and tgt_bbox fields
    """
    tier2_rois = [r for r in rois if r.get('tier') == 2 and r.get('dp_category') == 'DP4_preserve']

    if not tier2_rois:
        # No Tier 2 ROIs, just add src_bbox=tgt_bbox for all
        for r in rois:
            r['src_bbox'] = r['bbox']
            r['tgt_bbox'] = r['bbox']
        return rois

    # Batch relocate all Tier 2 ROIs in one MLLM call
    relocated = _batch_relocate_mllm(
        src_path=src_path,
        tgt_path=tgt_path,
        tier2_rois=tier2_rois,
        instruction=instruction,
        engine=engine,
        interaction_logger=interaction_logger,
    )

    # Update ROIs
    relocated_map = {r['label']: r for r in relocated}

    for roi in rois:
        orig_bbox = roi['bbox']

        if roi.get('tier') == 2 and roi.get('dp_category') == 'DP4_preserve':
            # Tier 2: use relocated bbox for tgt
            reloc = relocated_map.get(roi['label'])
            if reloc and reloc.get('tgt_bbox'):
                roi['src_bbox'] = orig_bbox
                roi['tgt_bbox'] = reloc['tgt_bbox']
                roi['relocation_confidence'] = reloc.get('confidence', 'medium')
                roi['relocation_notes'] = reloc.get('notes', '')
            else:
                # Relocation failed, fall back to direct mapping
                roi['src_bbox'] = orig_bbox
                roi['tgt_bbox'] = orig_bbox
                roi['relocation_confidence'] = 'fallback'
        else:
            # Tier 1 or non-DP4: direct mapping
            roi['src_bbox'] = orig_bbox
            roi['tgt_bbox'] = orig_bbox
            roi['relocation_confidence'] = 'direct_mapping'

    return rois


def _batch_relocate_mllm(
    src_path: str | Path,
    tgt_path: str | Path,
    tier2_rois: List[Dict],
    instruction: str,
    engine: Optional[str],
    interaction_logger,
) -> List[Dict]:
    """Use MLLM to relocate multiple Tier 2 ROIs in one call.

    Returns list of dicts with {label, tgt_bbox, confidence, notes}
    """
    # Build prompt
    roi_descriptions = []
    for i, roi in enumerate(tier2_rois):
        bbox = roi['bbox']
        label = roi.get('label', f'roi_{i}')
        hypothesis = roi.get('hypothesis', '')
        incidental = roi.get('incidental_reason', '')

        roi_descriptions.append(
            f"{i+1}. **{label}**\n"
            f"   - src_bbox: [{bbox[0]}, {bbox[1]}, {bbox[2]}, {bbox[3]}]\n"
            f"   - hypothesis: {hypothesis}\n"
            f"   - incidental_reason: {incidental}\n"
        )

    prompt = f"""# Task: Relocate Tier 2 Preserve ROIs in Target Image

You previously identified {len(tier2_rois)} Tier 2 preserve ROIs in the source image.
Now look at the edited (target) image and find where each ROI is located now.

**Edit instruction**: "{instruction}"

## ROIs to relocate (from source image):

{"".join(roi_descriptions)}

## Guidelines

**Tier 2 ROIs** may have position/scale changes due to:
- Composition adjustments (zoom, crop, padding)
- New objects added ON or NEAR the preserve region
- Perspective/viewpoint changes

Your task: For each ROI, find its **corresponding semantic region** in the target image.

**Search constraints**:
- Look within ±30% of original position (don't search too far)
- The region should still be recognizable (same semantic content)
- If new objects overlap the region, include them in tgt_bbox (Judge will handle it)
- If you can't find a clear match, return original bbox + flag "uncertain"

## Output Schema

Return JSON array (one entry per ROI, in same order):

```json
[
  {{
    "label": "snow terrain directly under humanoid",
    "tgt_bbox": [x_min, y_min, x_max, y_max],
    "confidence": "high" | "medium" | "low" | "uncertain",
    "notes": "shifted up by 50px, now includes humanoid figure"
  }},
  ...
]
```

**Image 1** = source, **Image 2** = target. Output the JSON array now.
"""

    try:
        result = call_mllm_refine(
            prompt=prompt,
            image_paths=[str(src_path), str(tgt_path)],
            post_verification_func=_validate_relocation,
            kwargs={},
            max_parse_retries=3,
            max_web_retries=5,
            engine=engine,
            interaction_logger=interaction_logger,
            logger_stage="v5_relocate_tier2",
        )
        return result
    except Exception as e:
        print(f"Relocation MLLM call failed: {e}")
        # Fallback: return original bboxes
        return [
            {
                'label': r['label'],
                'tgt_bbox': r['bbox'],
                'confidence': 'fallback',
                'notes': f'relocation_failed: {e}'
            }
            for r in tier2_rois
        ]


def _validate_relocation(json_obj=None, **kwargs):
    """Validate relocation output schema.

    call_mllm_refine 的三返回值约定: (success: bool, result, error_msg)。
    校验失败返回 (False, None, msg) 触发带 hint 重试，不 raise。
    """
    data = json_obj
    if not isinstance(data, list):
        return False, None, f"Expected list, got {type(data)}"

    for i, entry in enumerate(data):
        if not isinstance(entry, dict):
            return False, None, f"Entry {i} is not a dict"

        if 'label' not in entry:
            return False, None, f"Entry {i} missing 'label'"

        if 'tgt_bbox' not in entry:
            return False, None, f"Entry {i} missing 'tgt_bbox'"

        bbox = entry['tgt_bbox']
        if not isinstance(bbox, list) or len(bbox) != 4:
            return False, None, f"Entry {i} tgt_bbox must be [x1,y1,x2,y2], got {bbox}"

        # Check for None values first
        if any(x is None for x in bbox):
            return False, None, f"Entry {i} tgt_bbox contains None: {bbox}"

        if not all(isinstance(x, (int, float)) for x in bbox):
            return False, None, f"Entry {i} tgt_bbox must be numbers, got types: {[type(x).__name__ for x in bbox]}"

        # Check bbox validity (after ensuring no None)
        if bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
            return False, None, f"Entry {i} invalid bbox {bbox}: x1<x2, y1<y2 required"

        # Convert to int
        entry['tgt_bbox'] = [int(x) for x in bbox]

        if 'confidence' not in entry:
            entry['confidence'] = 'medium'

    return True, data, None
