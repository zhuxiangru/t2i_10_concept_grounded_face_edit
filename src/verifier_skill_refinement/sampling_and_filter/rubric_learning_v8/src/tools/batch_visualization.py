"""Batch visualization tools execution.

Runs multiple visualization methods in parallel on aligned images.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import numpy as np


def run_visualization_tools(
    aligned_src: np.ndarray,
    aligned_tgt: np.ndarray
) -> dict[str, Any]:
    """Run multiple visualization tools in parallel.

    Args:
        aligned_src: Aligned source image (BGR, uint8)
        aligned_tgt: Aligned target image (BGR, uint8)

    Returns:
        Dictionary with results from each visualization tool.

        Format:
        {
            'overlay_color': {
                'status': 'success' | 'error',
                'image': np.ndarray,  # RGB uint8
                'summary': str,
                'reason': str  # if status != 'success'
            },
            'canny_overlay': {...},
            'diff_heatmap': {...},
            'overlay_brightness': {...},
            'sift_keypoints_overlay': {...}
        }
    """
    import cv2
    import tempfile
    from pathlib import Path

    # Create temporary files for aligned images
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        src_tmp = tmpdir / "aligned_src.png"
        tgt_tmp = tmpdir / "aligned_tgt.png"

        cv2.imwrite(str(src_tmp), aligned_src)
        cv2.imwrite(str(tgt_tmp), aligned_tgt)

        # Define visualization tools
        tools = []

        # 1. overlay_color (50% blend)
        try:
            from src.tools.blend_50 import create_blend_50
            tools.append(('overlay_color', lambda: _run_blend_50(src_tmp, tgt_tmp)))
        except ImportError:
            pass

        # 2. canny_overlay
        try:
            from src.tools.canny_overlay import create_canny_overlay
            tools.append(('canny_overlay', lambda: _run_canny_overlay(src_tmp, tgt_tmp)))
        except ImportError:
            pass

        # 3. diff_heatmap
        try:
            from src.tools.difference_heatmap import create_difference_heatmap
            tools.append(('diff_heatmap', lambda: _run_diff_heatmap(src_tmp, tgt_tmp)))
        except ImportError:
            pass

        # 4. overlay_brightness (lightness change)
        try:
            from src.tools.lightness_change import create_lightness_change
            tools.append(('overlay_brightness', lambda: _run_lightness_change(src_tmp, tgt_tmp)))
        except ImportError:
            pass

        # 5. sift_keypoints_overlay - create manually
        tools.append(('sift_keypoints_overlay', lambda: _run_sift_keypoints(aligned_src, aligned_tgt)))

        results = {}

        # Run all visualization tools in parallel
        with ThreadPoolExecutor(max_workers=len(tools)) as executor:
            futures = {
                executor.submit(tool_func): tool_name
                for tool_name, tool_func in tools
            }

            for future in as_completed(futures):
                tool_name = futures[future]
                try:
                    result = future.result()
                    results[tool_name] = result
                except Exception as e:
                    results[tool_name] = {
                        'status': 'error',
                        'reason': str(e),
                    }

    return results


def _run_blend_50(src_path, tgt_path):
    """Run blend_50 tool."""
    from src.tools.blend_50 import create_blend_50
    image_bgr = create_blend_50(src_path, tgt_path)
    image_rgb = image_bgr[..., ::-1]  # BGR to RGB
    return {
        'status': 'success',
        'image': image_rgb,
        'summary': 'Color overlay showing aligned source and target (50% blend)',
    }


def _run_canny_overlay(src_path, tgt_path):
    """Run canny_overlay tool."""
    from src.tools.canny_overlay import create_canny_overlay
    image_bgr = create_canny_overlay(src_path, tgt_path)
    image_rgb = image_bgr[..., ::-1]
    return {
        'status': 'success',
        'image': image_rgb,
        'summary': 'Edge overlay showing structure alignment (Canny edges)',
    }


def _run_diff_heatmap(src_path, tgt_path):
    """Run difference_heatmap tool."""
    from src.tools.difference_heatmap import create_difference_heatmap
    image_bgr = create_difference_heatmap(src_path, tgt_path)
    image_rgb = image_bgr[..., ::-1]
    return {
        'status': 'success',
        'image': image_rgb,
        'summary': 'Heatmap showing pixel-level differences (hot colors = more change)',
    }


def _run_lightness_change(src_path, tgt_path):
    """Run lightness_change tool."""
    from src.tools.lightness_change import create_lightness_change
    image_bgr = create_lightness_change(src_path, tgt_path)
    image_rgb = image_bgr[..., ::-1]
    return {
        'status': 'success',
        'image': image_rgb,
        'summary': 'Lightness change map (brighter/darker regions)',
    }


def _run_sift_keypoints(src_bgr: np.ndarray, tgt_bgr: np.ndarray):
    """Create SIFT keypoint overlay manually."""
    import cv2

    # Convert to grayscale
    src_gray = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2GRAY)
    tgt_gray = cv2.cvtColor(tgt_bgr, cv2.COLOR_BGR2GRAY)

    # Detect SIFT keypoints
    sift = cv2.SIFT_create()
    kp_src = sift.detect(src_gray, None)
    kp_tgt = sift.detect(tgt_gray, None)

    # Draw keypoints on images
    img_kp_src = cv2.drawKeypoints(src_bgr, kp_src, None, color=(0, 255, 0), flags=cv2.DRAW_MATCHES_FLAGS_DRAW_RICH_KEYPOINTS)
    img_kp_tgt = cv2.drawKeypoints(tgt_bgr, kp_tgt, None, color=(255, 0, 0), flags=cv2.DRAW_MATCHES_FLAGS_DRAW_RICH_KEYPOINTS)

    # Blend the two
    overlay = cv2.addWeighted(img_kp_src, 0.5, img_kp_tgt, 0.5, 0)
    overlay_rgb = overlay[..., ::-1]

    return {
        'status': 'success',
        'image': overlay_rgb,
        'summary': f'SIFT keypoints overlay (src: {len(kp_src)} kpts, tgt: {len(kp_tgt)} kpts)',
    }


if __name__ == '__main__':
    import sys
    import cv2

    if len(sys.argv) < 3:
        print("Usage: python -m src.tools.batch_visualization ALIGNED_SRC ALIGNED_TGT")
        sys.exit(1)

    src = cv2.imread(sys.argv[1])
    tgt = cv2.imread(sys.argv[2])

    if src is None or tgt is None:
        print("Failed to read images")
        sys.exit(1)

    results = run_visualization_tools(src, tgt)

    print(f"\n=== Visualization Results ===")
    for name, result in results.items():
        print(f"  {name}: {result.get('status')}")
        if result.get('status') == 'success':
            print(f"    {result.get('summary')}")
