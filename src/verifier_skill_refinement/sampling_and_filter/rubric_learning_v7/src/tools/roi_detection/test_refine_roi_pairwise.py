"""
Test suite for ROI Pairwise Refinement Tool

Tests:
1. expand_bbox - boundary expansion
2. crop_bbox - boundary-safe cropping
3. is_roi_valid_for_matching - validity checks
4. refine_roi_global_alignment - global transform
5. refine_roi_template_matching - template matching
6. refine_roi_pairwise - integration

Author: Generated based on TOOL_ROI_REFINEMENT_DESIGN.md
Date: 2026-09-14
"""

import pytest
import numpy as np
import cv2
from pathlib import Path
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.tools.roi_detection.refine_roi_pairwise import (
    expand_bbox,
    crop_bbox,
    is_roi_valid_for_matching,
    get_confidence_threshold,
    refine_roi_global_alignment,
    refine_roi_template_matching,
    refine_roi_pairwise,
)


def test_expand_bbox_basic():
    """Test basic bbox expansion"""
    bbox = [100, 100, 200, 200]  # 100x100 square
    expanded = expand_bbox(bbox, factor=1.5)

    # Center should remain the same
    cx_orig = (bbox[0] + bbox[2]) / 2
    cy_orig = (bbox[1] + bbox[3]) / 2
    cx_exp = (expanded[0] + expanded[2]) / 2
    cy_exp = (expanded[1] + expanded[3]) / 2

    assert abs(cx_orig - cx_exp) < 1
    assert abs(cy_orig - cy_exp) < 1

    # Width/height should be 1.5x (factor=1.5 is used as-is when explicitly set)
    w_exp = expanded[2] - expanded[0]
    h_exp = expanded[3] - expanded[1]
    assert w_exp == 150  # 100 * 1.5
    assert h_exp == 150


def test_expand_bbox_with_boundaries():
    """Test bbox expansion with image boundary clipping"""
    bbox = [10, 10, 60, 60]  # Near top-left corner
    img_shape = (100, 100, 3)

    expanded = expand_bbox(bbox, factor=2.0, img_shape=img_shape)

    # Should be clipped to [0, 0, ...]
    assert expanded[0] >= 0
    assert expanded[1] >= 0
    assert expanded[2] <= 100
    assert expanded[3] <= 100


def test_expand_bbox_large_roi():
    """Test that large ROI uses smaller factor"""
    bbox = [100, 100, 500, 500]  # 400x400 (large)
    expanded = expand_bbox(bbox, factor=1.5)

    # Should use factor=1.3 for large ROI
    w_exp = expanded[2] - expanded[0]
    h_exp = expanded[3] - expanded[1]

    # 400 * 1.3 = 520, but capped at max_size=400
    assert w_exp == 400
    assert h_exp == 400


def test_crop_bbox_basic():
    """Test basic bbox cropping"""
    img = np.zeros((500, 500, 3), dtype=np.uint8)
    img[100:200, 100:200] = 255  # White square

    bbox = [100, 100, 200, 200]
    crop = crop_bbox(img, bbox)

    assert crop.shape == (100, 100, 3)
    assert np.all(crop == 255)


def test_crop_bbox_boundary():
    """Test bbox cropping with out-of-bounds bbox"""
    img = np.zeros((100, 100, 3), dtype=np.uint8)

    # Bbox extends beyond image
    bbox = [80, 80, 120, 120]
    crop = crop_bbox(img, bbox)

    # Should be clipped to [80, 80, 100, 100]
    assert crop.shape == (20, 20, 3)


def test_is_roi_valid_for_matching_valid():
    """Test valid ROI"""
    crop = np.random.randint(0, 255, (50, 50, 3), dtype=np.uint8)
    is_valid, reason = is_roi_valid_for_matching(crop)
    assert is_valid
    assert reason == "valid"


def test_is_roi_valid_for_matching_too_small():
    """Test ROI too small"""
    crop = np.zeros((10, 10, 3), dtype=np.uint8)
    is_valid, reason = is_roi_valid_for_matching(crop, min_size=20)
    assert not is_valid
    assert reason == "roi_too_small"


def test_is_roi_valid_for_matching_uniform():
    """Test uniform color ROI"""
    crop = np.ones((50, 50, 3), dtype=np.uint8) * 128
    is_valid, reason = is_roi_valid_for_matching(crop, std_threshold=5.0, check_uniformity=True)
    assert not is_valid
    assert reason == "roi_uniform_color"


def test_is_roi_valid_for_matching_empty():
    """Test empty ROI"""
    crop = np.array([])
    is_valid, reason = is_roi_valid_for_matching(crop)
    assert not is_valid
    assert reason == "roi_empty"


def test_get_confidence_threshold():
    """Test confidence threshold selection"""
    assert get_confidence_threshold('global_alignment') == 0.85
    assert get_confidence_threshold('template_matching', 'DP4_objects') == 0.65
    assert get_confidence_threshold('template_matching', 'DP5_person') == 0.75
    assert get_confidence_threshold('unknown') == 0.7


def test_refine_roi_global_alignment_affine():
    """Test global alignment with 2x3 affine matrix"""
    src_bbox = [100, 100, 200, 200]
    tgt_bbox = [100, 100, 200, 200]

    # Right shift 20, down shift 10
    transform = np.array([[1, 0, 20], [0, 1, 10]], dtype=np.float32)

    refined = refine_roi_global_alignment(src_bbox, tgt_bbox, transform)

    assert refined['status'] == 'success'
    assert refined['method'] == 'global_alignment'
    assert refined['refined_tgt_bbox'] == [120, 110, 220, 210]
    assert abs(refined['offset'][0] - 20) < 0.1
    assert abs(refined['offset'][1] - 10) < 0.1
    assert refined['confidence'] == 0.9


def test_refine_roi_global_alignment_perspective():
    """Test global alignment with 3x3 perspective matrix"""
    src_bbox = [100, 100, 200, 200]
    tgt_bbox = [100, 100, 200, 200]

    # Identity + translation (simplified perspective)
    transform = np.array([
        [1, 0, 15],
        [0, 1, 5],
        [0, 0, 1]
    ], dtype=np.float32)

    refined = refine_roi_global_alignment(src_bbox, tgt_bbox, transform)

    assert refined['status'] == 'success'
    assert refined['refined_tgt_bbox'][0] == 115  # x1 + 15
    assert refined['refined_tgt_bbox'][1] == 105  # y1 + 5


def test_refine_roi_template_matching_simple():
    """Test template matching with simple pattern"""
    # Create src image with a pattern (gradient + noise for features)
    np.random.seed(42)
    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    pattern = np.zeros((100, 100, 3), dtype=np.uint8)
    # Add gradient
    for i in range(100):
        pattern[i, :] = int(50 + i * 2)
    # Add noise for features
    noise = np.random.randint(-20, 20, (100, 100, 3)).astype(np.int16)
    pattern = np.clip(pattern.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    src_img[100:200, 100:200] = pattern

    # Create tgt image with same pattern shifted right
    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img[100:200, 120:220] = pattern  # Shifted right by 20

    src_bbox = [100, 100, 200, 200]
    tgt_bbox = [100, 100, 200, 200]  # MLLM doesn't know shift

    refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)

    assert refined['status'] == 'success'
    assert refined['method'] == 'template_matching'
    # Should find the match at [120, 100, 220, 200]
    assert abs(refined['refined_tgt_bbox'][0] - 120) < 5
    assert abs(refined['refined_tgt_bbox'][1] - 100) < 5
    assert refined['confidence'] > 0.8


def test_refine_roi_template_matching_complex_pattern():
    """Test template matching with random pattern"""
    # Create pattern with features
    np.random.seed(42)
    pattern = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)

    # Place pattern in src
    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    src_img[100:200, 100:200] = pattern

    # Place same pattern in tgt (shifted)
    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img[95:195, 115:215] = pattern  # Shift: right +15, up -5

    src_bbox = [100, 100, 200, 200]
    tgt_bbox = [100, 100, 200, 200]

    refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)

    assert refined['status'] == 'success'
    # Should find close to [115, 95, 215, 195]
    assert abs(refined['refined_tgt_bbox'][0] - 115) < 5
    assert abs(refined['refined_tgt_bbox'][1] - 95) < 5
    assert refined['confidence'] > 0.8


def test_refine_roi_template_matching_no_match():
    """Test template matching with no good match"""
    # Completely different images
    src_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)
    tgt_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)

    src_bbox = [100, 100, 200, 200]
    tgt_bbox = [100, 100, 200, 200]

    refined = refine_roi_template_matching(src_bbox, tgt_bbox, src_img, tgt_img)

    # Should still return result but with low confidence
    assert refined['status'] == 'success'
    assert refined['confidence'] < 0.5  # Low match score


def test_refine_roi_pairwise_with_global_alignment():
    """Test integration with global alignment"""
    # Create simple test images
    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    src_img[100:200, 100:200] = 255

    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img[100:200, 120:220] = 255  # Shifted right 20

    # ROI list
    rois = [
        {'src_bbox': [100, 100, 200, 200], 'tgt_bbox': [100, 100, 200, 200]},
    ]

    # Global alignment result (right shift 20)
    global_alignment = {
        'best_method': 'aligned_sift_zoom',
        'aligned_sift_zoom': {
            'registration': {
                'transform_matrix': np.array([[1, 0, 20], [0, 1, 0]], dtype=np.float32),
            },
            'confidence': 0.95,
        }
    }

    results = refine_roi_pairwise(rois, src_img, tgt_img, global_alignment)

    assert 'roi_0' in results
    assert results['roi_0']['status'] == 'success'
    assert results['roi_0']['method'] == 'global_alignment'
    assert results['roi_0']['refined_tgt_bbox'] == [120, 100, 220, 200]


def test_refine_roi_pairwise_fallback_to_template():
    """Test fallback to template matching when global alignment unavailable"""
    # Create pattern with features
    np.random.seed(42)
    pattern = np.random.randint(50, 200, (100, 100, 3), dtype=np.uint8)

    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    src_img[100:200, 100:200] = pattern

    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img[100:200, 115:215] = pattern

    rois = [
        {'src_bbox': [100, 100, 200, 200], 'tgt_bbox': [100, 100, 200, 200]},
    ]

    # No global alignment
    results = refine_roi_pairwise(rois, src_img, tgt_img, global_alignment=None)

    assert 'roi_0' in results
    assert results['roi_0']['method'] == 'template_matching'
    assert abs(results['roi_0']['refined_tgt_bbox'][0] - 115) < 5


def test_refine_roi_pairwise_low_confidence_fallback():
    """Test fallback to original bbox when confidence is low"""
    # Completely different images -> low confidence
    src_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)
    tgt_img = np.random.randint(0, 255, (500, 500, 3), dtype=np.uint8)

    rois = [
        {'src_bbox': [100, 100, 200, 200], 'tgt_bbox': [100, 100, 200, 200]},
    ]

    results = refine_roi_pairwise(rois, src_img, tgt_img)

    assert 'roi_0' in results
    # Should fallback due to low confidence
    assert results['roi_0']['method'] == 'fallback_to_original'
    assert results['roi_0']['refined_tgt_bbox'] == [100, 100, 200, 200]


def test_refine_roi_pairwise_multiple_rois():
    """Test batch processing of multiple ROIs"""
    # Create patterns with features
    np.random.seed(42)
    pattern1 = np.random.randint(150, 255, (50, 50, 3), dtype=np.uint8)
    pattern2 = np.random.randint(50, 150, (100, 100, 3), dtype=np.uint8)

    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    src_img[50:100, 50:100] = pattern1
    src_img[300:400, 300:400] = pattern2

    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img[50:100, 60:110] = pattern1  # ROI 0: right +10
    tgt_img[300:400, 310:410] = pattern2  # ROI 1: right +10

    rois = [
        {'src_bbox': [50, 50, 100, 100], 'tgt_bbox': [50, 50, 100, 100]},
        {'src_bbox': [300, 300, 400, 400], 'tgt_bbox': [300, 300, 400, 400]},
    ]

    results = refine_roi_pairwise(rois, src_img, tgt_img)

    assert 'roi_0' in results
    assert 'roi_1' in results

    # Both should be refined
    assert abs(results['roi_0']['refined_tgt_bbox'][0] - 60) < 5
    assert abs(results['roi_1']['refined_tgt_bbox'][0] - 310) < 5


def test_refine_roi_pairwise_error_handling():
    """Test error handling for invalid inputs"""
    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)

    # Invalid bbox (out of bounds)
    rois = [
        {'src_bbox': [1000, 1000, 1100, 1100], 'tgt_bbox': [1000, 1000, 1100, 1100]},
    ]

    results = refine_roi_pairwise(rois, src_img, tgt_img)

    assert 'roi_0' in results
    # Should handle error gracefully
    assert results['roi_0']['status'] in ['error', 'low_confidence']


def test_refine_roi_pairwise_offset_too_large():
    """Test rejection of unreasonable offsets from global alignment"""
    # Create pattern with features
    np.random.seed(42)
    pattern = np.random.randint(50, 200, (100, 100, 3), dtype=np.uint8)

    src_img = np.zeros((500, 500, 3), dtype=np.uint8)
    src_img[100:200, 100:200] = pattern

    tgt_img = np.zeros((500, 500, 3), dtype=np.uint8)
    tgt_img[100:200, 110:210] = pattern  # Actually only +10

    rois = [
        {'src_bbox': [100, 100, 200, 200], 'tgt_bbox': [100, 100, 200, 200]},
    ]

    # Global alignment suggests huge offset (unreasonable)
    global_alignment = {
        'best_method': 'aligned_sift_zoom',
        'aligned_sift_zoom': {
            'registration': {
                'transform_matrix': np.array([[1, 0, 150], [0, 1, 0]], dtype=np.float32),
            },
            'confidence': 0.95,
        }
    }

    results = refine_roi_pairwise(rois, src_img, tgt_img, global_alignment)

    # Should reject global alignment (offset > 100) and use template matching
    assert results['roi_0']['method'] == 'template_matching'
    assert abs(results['roi_0']['refined_tgt_bbox'][0] - 110) < 5


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
