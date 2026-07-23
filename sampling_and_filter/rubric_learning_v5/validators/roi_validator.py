"""Validator for Phase A (ROI Detector) MLLM output.

Expected schema:
  {
    "rois": [
      {
        "label": "<clear semantic name>",
        "hypothesis": "<natural language change description>",
        "dp_category": "DP1_execution" | "DP3_scope" | "DP4_preserve"
                       | "DP7_world_knowledge" | "DP8_stylize" | ...,
        "bbox": [x_min, y_min, x_max, y_max]   # 4 ints in [0, 1000]
      },
      ...
    ]
  }

Signature matches call_mllm_refine's post_verification_func:
  (json_obj, **kwargs) -> (success: bool, result: any, error_msg: str)
"""
from __future__ import annotations
from typing import Any, Tuple, List

VALID_DP_CATEGORIES = {
    "DP1_execution",       # target region change (instruction executed?)
    "DP2_position",        # position anchor
    "DP3_scope",           # scope violation (改到不该改的 instance)
    "DP4_preserve",        # preserve violation (未提及区变化)
    "DP5_body_skin",       # body/skin tone
    "DP6_spatial",         # spatial ratio / subject scale
    "DP7_world_knowledge", # anatomical / physical common sense
    "DP8_stylize",         # stylize boundary
    "DP9_local_texture",   # local texture
    "DP10_perspective",    # perspective geometry
    "DP13_aspect",         # aspect ratio
}


def _validate_bbox_1000(bbox: Any) -> Tuple[bool, str]:
    if not isinstance(bbox, list) or len(bbox) != 4:
        return False, f"bbox must be list of 4 ints, got {bbox!r}"
    for v in bbox:
        if not isinstance(v, int):
            return False, f"bbox value {v!r} must be int (not float/str)"
        if v < 0 or v > 1000:
            return False, f"bbox value {v} out of [0, 1000]"
    x_min, y_min, x_max, y_max = bbox
    if x_min >= x_max:
        return False, f"bbox x_min ({x_min}) >= x_max ({x_max})"
    if y_min >= y_max:
        return False, f"bbox y_min ({y_min}) >= y_max ({y_max})"
    if (x_max - x_min) < 20 or (y_max - y_min) < 20:
        return False, f"bbox too small ({x_max - x_min}x{y_max - y_min}, min 20x20)"
    return True, ""


def validate_rois(json_obj: Any, **kwargs) -> Tuple[bool, Any, str]:
    """Validate ROI detector output. Returns (success, result, error_msg)."""
    if not isinstance(json_obj, dict):
        return False, None, f"output must be JSON object, got {type(json_obj).__name__}"

    rois = json_obj.get("rois")
    if rois is None:
        return False, None, "missing top-level 'rois' key"
    if not isinstance(rois, list):
        return False, None, f"'rois' must be list, got {type(rois).__name__}"
    if len(rois) == 0:
        return False, None, "'rois' is empty; must have at least 1 ROI (if no change, return one ROI with dp_category='no_change')"
    if len(rois) > 30:
        return False, None, f"'rois' has {len(rois)} entries (too many, cap 30)"

    validated: List[dict] = []
    for i, roi in enumerate(rois):
        prefix = f"rois[{i}]"
        if not isinstance(roi, dict):
            return False, None, f"{prefix} must be dict"
        for field in ("label", "hypothesis", "dp_category", "bbox"):
            if field not in roi:
                return False, None, f"{prefix} missing field '{field}'"
        if not isinstance(roi["label"], str) or not roi["label"].strip():
            return False, None, f"{prefix}.label must be non-empty string"
        if not isinstance(roi["hypothesis"], str) or not roi["hypothesis"].strip():
            return False, None, f"{prefix}.hypothesis must be non-empty string"
        if roi["dp_category"] not in VALID_DP_CATEGORIES and roi["dp_category"] != "no_change":
            return False, None, (f"{prefix}.dp_category '{roi['dp_category']}' invalid; "
                                 f"must be one of {sorted(VALID_DP_CATEGORIES)} or 'no_change'")
        ok, err = _validate_bbox_1000(roi["bbox"])
        if not ok:
            return False, None, f"{prefix}.bbox: {err}"
        validated.append(roi)

    return True, validated, ""


if __name__ == "__main__":
    # smoke tests
    ok, res, err = validate_rois({
        "rois": [
            {"label": "left eye", "hypothesis": "color darker",
             "dp_category": "DP4_preserve", "bbox": [280, 400, 350, 440]}
        ]
    })
    assert ok, err
    assert len(res) == 1

    ok, res, err = validate_rois({"rois": []})
    assert not ok

    ok, res, err = validate_rois({
        "rois": [{"label": "x", "hypothesis": "y", "dp_category": "bogus", "bbox": [0, 0, 100, 100]}]
    })
    assert not ok, "bad dp_category should fail"

    ok, res, err = validate_rois({
        "rois": [{"label": "x", "hypothesis": "y", "dp_category": "DP4_preserve", "bbox": [0.1, 0, 100, 100]}]
    })
    assert not ok, "float bbox value should fail"

    ok, res, err = validate_rois({
        "rois": [{"label": "x", "hypothesis": "y", "dp_category": "DP4_preserve", "bbox": [500, 500, 505, 505]}]
    })
    assert not ok, "tiny bbox should fail"

    print("roi_validator smoke OK")
