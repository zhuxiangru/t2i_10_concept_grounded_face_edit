"""
ROI Pairwise Refinement Tool

Refines ROI bounding boxes between src and tgt images using:
1. Global alignment (fast, uses Phase B.1 results)
2. Template matching (fallback, robust for local changes)
3. Original bbox (fallback for low confidence)

Author: Generated based on TOOL_ROI_REFINEMENT_DESIGN.md
Date: 2026-09-14
"""

import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Union, List, Dict, Any


def expand_bbox(
    bbox: List[int],
    factor: float = 1.5,
    img_shape: Optional[tuple] = None,
    max_size: int = 400
) -> List[int]:
    """
    Expand bbox for defining search region.

    Args:
        bbox: [x1, y1, x2, y2]
        factor: Expansion factor (dynamically adjusted based on size)
        img_shape: Optional (H, W) for boundary clipping
        max_size: Maximum dimension for expanded bbox

    Returns:
        Expanded bbox [x1, y1, x2, y2]
    """
    x1, y1, x2, y2 = bbox
    w, h = x2 - x1, y2 - y1

    # Dynamic factor: larger expansion for small ROIs
    # Only override if factor was not explicitly set
    if factor == 1.5:  # Default value
        if w < 100 or h < 100:
            factor = 2.0
        elif w > 300 or h > 300:
            factor = 1.3

    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    new_w = min(w * factor, max_size)
    new_h = min(h * factor, max_size)

    x1_new = int(cx - new_w / 2)
    y1_new = int(cy - new_h / 2)
    x2_new = int(cx + new_w / 2)
    y2_new = int(cy + new_h / 2)

    # Clip to image boundaries
    if img_shape is not None:
        img_h, img_w = img_shape[:2]
        x1_new = max(0, x1_new)
        y1_new = max(0, y1_new)
        x2_new = min(img_w, x2_new)
        y2_new = min(img_h, y2_new)

    return [x1_new, y1_new, x2_new, y2_new]


def crop_bbox(img: np.ndarray, bbox: List[int]) -> np.ndarray:
    """
    Crop bbox with boundary checking.

    Args:
        img: Image array
        bbox: [x1, y1, x2, y2]

    Returns:
        Cropped image region
    """
    h, w = img.shape[:2]
    x1, y1, x2, y2 = bbox

    # Clip to image boundaries
    x1 = max(0, min(x1, w))
    y1 = max(0, min(y1, h))
    x2 = max(0, min(x2, w))
    y2 = max(0, min(y2, h))

    return img[y1:y2, x1:x2]


def is_roi_valid_for_matching(
    crop: np.ndarray,
    min_size: int = 20,
    std_threshold: float = 5.0,
    check_uniformity: bool = True
) -> tuple[bool, str]:
    """
    Check if ROI is valid for template matching.

    Args:
        crop: Cropped ROI image
        min_size: Minimum dimension
        std_threshold: Minimum std dev (to detect uniform color)
        check_uniformity: Whether to check for uniform color (can disable for simple patterns)

    Returns:
        (is_valid, reason)
    """
    if crop.size == 0:
        return False, "roi_empty"

    h, w = crop.shape[:2]

    # Check size
    if h < min_size or w < min_size:
        return False, "roi_too_small"

    # Check if uniform color (only if enabled)
    if check_uniformity:
        if len(crop.shape) == 3:
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        else:
            gray = crop

        if np.std(gray) < std_threshold:
            return False, "roi_uniform_color"

    return True, "valid"


def get_confidence_threshold(method: str, dp_category: Optional[str] = None) -> float:
    """
    Get confidence threshold based on method and DP category.

    Args:
        method: 'global_alignment' | 'template_matching'
        dp_category: Optional DP category

    Returns:
        Confidence threshold [0, 1]
    """
    if method == 'global_alignment':
        return 0.85  # Higher requirement for global alignment
    elif method == 'template_matching':
        if dp_category in ['DP4_objects', 'DP6_background']:
            return 0.65  # Rigid objects can be lower
        else:
            return 0.75  # Non-rigid (face, body) requires higher
    return 0.7


def refine_roi_global_alignment(
    src_bbox: List[int],
    tgt_bbox: List[int],
    transform_matrix: np.ndarray
) -> Dict[str, Any]:
    """
    Refine ROI using global alignment (Strategy 1).

    Args:
        src_bbox: Source bbox [x1, y1, x2, y2]
        tgt_bbox: Target bbox from MLLM [x1, y1, x2, y2]
        transform_matrix: Transformation matrix (2x3 affine or 3x3 perspective)

    Returns:
        Refinement result dict
    """
    # Define 4 corners of src_bbox
    corners = np.array([
        [src_bbox[0], src_bbox[1]],  # top-left
        [src_bbox[2], src_bbox[1]],  # top-right
        [src_bbox[2], src_bbox[3]],  # bottom-right
        [src_bbox[0], src_bbox[3]],  # bottom-left
    ], dtype=np.float32)

    # Apply transformation based on matrix shape
    if transform_matrix.shape == (2, 3):
        # Affine transformation (2x3)
        corners_transformed = cv2.transform(
            corners.reshape(-1, 1, 2),
            transform_matrix
        ).reshape(-1, 2)
    elif transform_matrix.shape == (3, 3):
        # Perspective transformation (3x3)
        corners_transformed = cv2.perspectiveTransform(
            corners.reshape(-1, 1, 2),
            transform_matrix
        ).reshape(-1, 2)
    else:
        raise ValueError(f"Unsupported transform matrix shape: {transform_matrix.shape}")

    # Compute bounding box of transformed corners
    x_min, y_min = corners_transformed.min(axis=0)
    x_max, y_max = corners_transformed.max(axis=0)

    refined_tgt_bbox = [int(x_min), int(y_min), int(x_max), int(y_max)]
    offset = [x_min - tgt_bbox[0], y_min - tgt_bbox[1]]

    return {
        'status': 'success',
        'method': 'global_alignment',
        'refined_tgt_bbox': refined_tgt_bbox,
        'offset': offset,
        'confidence': 0.9,
    }


def refine_roi_template_matching(
    src_bbox: List[int],
    tgt_bbox: List[int],
    src_img: np.ndarray,
    tgt_img: np.ndarray
) -> Dict[str, Any]:
    """
    Refine ROI using template matching (Strategy 2).

    Args:
        src_bbox: Source bbox [x1, y1, x2, y2]
        tgt_bbox: Target bbox from MLLM [x1, y1, x2, y2]
        src_img: Source image
        tgt_img: Target image

    Returns:
        Refinement result dict
    """
    # 1. Crop src ROI (template)
    src_crop = crop_bbox(src_img, src_bbox)

    # Validate src crop (don't check uniformity - simple patterns are valid for matching)
    is_valid, reason = is_roi_valid_for_matching(src_crop, check_uniformity=False)
    if not is_valid:
        raise ValueError(f"Invalid src ROI: {reason}")

    h, w = src_crop.shape[:2]

    # 2. Define search region (expanded tgt_bbox)
    search_bbox = expand_bbox(tgt_bbox, factor=1.5, img_shape=tgt_img.shape)
    search_region = crop_bbox(tgt_img, search_bbox)

    # Validate search region (don't check uniformity)
    is_valid, reason = is_roi_valid_for_matching(search_region, min_size=w, std_threshold=1.0, check_uniformity=False)
    if not is_valid:
        raise ValueError(f"Invalid search region: {reason}")

    # 3. Convert to grayscale
    if len(src_crop.shape) == 3:
        src_crop_gray = cv2.cvtColor(src_crop, cv2.COLOR_BGR2GRAY)
        search_region_gray = cv2.cvtColor(search_region, cv2.COLOR_BGR2GRAY)
    else:
        src_crop_gray = src_crop
        search_region_gray = search_region

    # 4. Template matching
    result = cv2.matchTemplate(search_region_gray, src_crop_gray, cv2.TM_CCOEFF_NORMED)
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

    # 5. Convert back to full image coordinates
    refined_x1 = search_bbox[0] + max_loc[0]
    refined_y1 = search_bbox[1] + max_loc[1]
    refined_x2 = refined_x1 + w
    refined_y2 = refined_y1 + h

    return {
        'status': 'success',
        'method': 'template_matching',
        'refined_tgt_bbox': [refined_x1, refined_y1, refined_x2, refined_y2],
        'offset': [refined_x1 - tgt_bbox[0], refined_y1 - tgt_bbox[1]],
        'confidence': float(max_val),
    }


def refine_roi_pairwise(
    rois: List[Dict[str, Any]],
    src_img: Union[str, Path, np.ndarray],
    tgt_img: Union[str, Path, np.ndarray],
    global_alignment: Optional[Dict[str, Any]] = None
) -> Dict[str, Dict[str, Any]]:
    """
    Batch refine all ROI src/tgt correspondences.

    Args:
        rois: List of ROI dicts from Phase A
            [
                {'src_bbox': [x1,y1,x2,y2], 'tgt_bbox': [x1,y1,x2,y2], ...},
                ...
            ]
        src_img: Source image (path or array)
        tgt_img: Target image (path or array)
        global_alignment: Optional, global alignment results from Phase B.1
            {
                'best_method': 'aligned_sift_zoom',
                'aligned_sift_zoom': {
                    'registration': {
                        'transform_matrix': np.array([[...], [...]]),
                        ...
                    },
                    'confidence': 0.95,
                },
            }

    Returns:
        {
            'roi_0': {
                'status': 'success' | 'low_confidence' | 'error',
                'method': 'global_alignment' | 'template_matching' | 'fallback_to_original',
                'refined_src_bbox': [x1,y1,x2,y2],
                'refined_tgt_bbox': [x1,y1,x2,y2],
                'offset': [dx, dy],
                'confidence': 0.0-1.0,
            },
            ...
        }
    """
    # Load images if paths
    if isinstance(src_img, (str, Path)):
        src_img = cv2.imread(str(src_img))
    if isinstance(tgt_img, (str, Path)):
        tgt_img = cv2.imread(str(tgt_img))

    if src_img is None or tgt_img is None:
        raise ValueError("Failed to load images")

    results = {}

    for i, roi in enumerate(rois):
        try:
            # Extract bboxes (support both dict and object with attributes)
            src_bbox = roi.src_bbox if hasattr(roi, 'src_bbox') else roi['src_bbox']
            tgt_bbox = roi.tgt_bbox if hasattr(roi, 'tgt_bbox') else roi['tgt_bbox']
            dp_category = roi.get('dp_category') if isinstance(roi, dict) else getattr(roi, 'dp_category', None)

            refined = None

            # === Strategy 1: Try global alignment ===
            if global_alignment and global_alignment.get('best_method'):
                best_method_name = global_alignment['best_method']
                best_result = global_alignment.get(best_method_name, {})

                # Extract transform matrix from registration
                registration = best_result.get('registration', {})
                transform = registration.get('transform_matrix')

                if transform is not None:
                    try:
                        refined = refine_roi_global_alignment(src_bbox, tgt_bbox, transform)

                        # Check if offset is reasonable (< 100 pixels)
                        offset = refined['offset']
                        if abs(offset[0]) > 100 or abs(offset[1]) > 100:
                            # Offset too large, don't trust it
                            refined = None
                    except Exception as e:
                        # Global alignment failed, will try template matching
                        refined = None

            # === Strategy 2: Template matching ===
            if refined is None:
                try:
                    refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)
                except Exception as e:
                    # Template matching failed
                    refined = None

            # === Strategy 3: Check confidence ===
            if refined and refined.get('confidence', 0) > get_confidence_threshold(refined['method'], dp_category):
                # Confidence sufficient, use refined result
                refined['refined_src_bbox'] = src_bbox  # src always unchanged
                results[f'roi_{i}'] = refined
            else:
                # Low confidence or failed, fallback to original bbox
                results[f'roi_{i}'] = {
                    'status': 'low_confidence',
                    'method': 'fallback_to_original',
                    'refined_src_bbox': src_bbox,
                    'refined_tgt_bbox': tgt_bbox,
                    'offset': [0, 0],
                    'confidence': refined.get('confidence', 0.0) if refined else 0.0,
                }

        except Exception as e:
            # Exception, fallback to original bbox
            # Safely extract bboxes even if error occurred during extraction
            try:
                src_bbox = roi.src_bbox if hasattr(roi, 'src_bbox') else roi.get('src_bbox', [0, 0, 0, 0])
                tgt_bbox = roi.tgt_bbox if hasattr(roi, 'tgt_bbox') else roi.get('tgt_bbox', [0, 0, 0, 0])
            except:
                src_bbox = [0, 0, 0, 0]
                tgt_bbox = [0, 0, 0, 0]

            results[f'roi_{i}'] = {
                'status': 'error',
                'reason': str(e),
                'method': 'fallback_to_original',
                'refined_src_bbox': src_bbox,
                'refined_tgt_bbox': tgt_bbox,
                'offset': [0, 0],
                'confidence': 0.0,
            }

    return results
