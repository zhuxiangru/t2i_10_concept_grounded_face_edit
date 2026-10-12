"""Batch visualization tools execution.

Runs multiple visualization methods in parallel on aligned images.

可视化工具使用场景说明
======================

┌───────────────────────────┬────────────────────────┬─────────────────────┬──────────────────────────┐
│         工具类型          │        主要用途        │    适用检查类型     │           示例           │
├───────────────────────────┼────────────────────────┼─────────────────────┼──────────────────────────┤
│ overlay_color             │ 检测位置偏移、构图变化 │ P类检查（preserve） │ 检查"背景是否保持不变"   │
│ (50% src/tgt叠加)         │                        │                     │                          │
├───────────────────────────┼────────────────────────┼─────────────────────┼──────────────────────────┤
│ overlay_brightness        │ 检测明暗变化           │ E类和P类都可能用到  │ 检查"光照是否自然"       │
│ chroma_change             │ 检测色调、饱和度变化   │                     │ 检查"肤色是否保持自然"   │
├───────────────────────────┼────────────────────────┼─────────────────────┼──────────────────────────┤
│ diff_heatmap              │ 快速定位变化区域       │ 所有类型            │ 全局变化检测             │
│ (差异热力图)              │                        │                     │                          │
├───────────────────────────┼────────────────────────┼─────────────────────┼──────────────────────────┤
│ canny_overlay             │ 检测结构和边缘变化     │ E类和P类            │ 检查"边缘是否扭曲"       │
│ canny_black               │                        │                     │                          │
├───────────────────────────┼────────────────────────┼─────────────────────┼──────────────────────────┤
│ sift_keypoints_overlay    │ 检测细微的几何变化     │ P类检查             │ 检查"非目标区域是否保持" │
└───────────────────────────┴────────────────────────┴─────────────────────┴──────────────────────────┘

智能选择策略
============

根据检查项描述中的关键词，自动决定需要哪些可视化工具：

- 位置、对齐、构图、背景 → overlay_color, sift_keypoints_overlay
- 颜色、肤色、色调、亮度、饱和度 → overlay_brightness, chroma_change
- 边缘、形状、结构、边界 → canny_overlay, canny_black
- 所有检查 → diff_heatmap（开销小，总是生成）

参考实现见 decide_visualization_tools() 函数。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import cv2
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

        # 6. canny_black (Canny edges on black background)
        try:
            from src.tools.canny_black import create_canny_black
            tools.append(('canny_black', lambda: _run_canny_black(src_tmp, tgt_tmp)))
        except ImportError:
            pass

        # 7. chroma_change (color saturation change heatmap)
        try:
            from src.tools.chroma_change import create_chroma_change
            tools.append(('chroma_change', lambda: _run_chroma_change(src_tmp, tgt_tmp)))
        except ImportError:
            pass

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


MAX_SIFT_MATCHES_DRAWN = 80  # cap the lines so the picture stays readable


def _run_sift_keypoints(src_bgr: np.ndarray, tgt_bgr: np.ndarray):
    """Draw matched SIFT points as connecting lines between source and target.

    Matching (descriptors + BFMatcher) is size-agnostic, but the picture is
    drawn on a shared grid: cv2.drawMatches places both images side by side and
    draws lines between corresponding points, and cv2.addWeighted further down
    requires identical shapes. So the target is first resized onto the source
    grid, matching the convention of the other six views.

    Args:
        src_bgr: Source image (BGR, uint8)
        tgt_bgr: Target image (BGR, uint8)

    Returns:
        dict with 'status', 'image' (RGB), 'summary'
    """
    from src.tools._visualization_common import read_pair_on_source_grid

    # Put both images on the same grid BEFORE anything else. cv2.imread-free:
    # we already hold the arrays, so reuse the shared resize rule directly.
    src_bgr, tgt_bgr = _resize_pair_to_source_grid(src_bgr, tgt_bgr)

    src_gray = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2GRAY)
    tgt_gray = cv2.cvtColor(tgt_bgr, cv2.COLOR_BGR2GRAY)

    sift = cv2.SIFT_create()

    # detect AND compute descriptors; matching needs the descriptors
    kp_src, des_src = sift.detectAndCompute(src_gray, None)
    kp_tgt, des_tgt = sift.detectAndCompute(tgt_gray, None)

    if des_src is None or des_tgt is None or len(kp_src) == 0 or len(kp_tgt) == 0:
        return {
            'status': 'error',
            'reason': 'Not enough SIFT features to match '
                      f'(src: {len(kp_src)}, tgt: {len(kp_tgt)})',
        }

    # k-nearest-neighbour match, then Lowe's ratio test to drop ambiguous pairs
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    knn = matcher.knnMatch(des_src, des_tgt, k=2)

    good = []
    for pair in knn:
        if len(pair) < 2:
            continue
        m, n = pair
        if m.distance < 0.75 * n.distance:
            good.append(m)

    if not good:
        return {
            'status': 'error',
            'reason': f'No reliable SIFT matches after ratio test '
                      f'(src: {len(kp_src)}, tgt: {len(kp_tgt)})',
        }

    good = sorted(good, key=lambda m: m.distance)
    drawn = good[:MAX_SIFT_MATCHES_DRAWN]

    # drawMatches wants one BGR/one colour image pair; colours are explicit so
    # source points read green and target points read red, as before.
    canvas = cv2.drawMatches(
        src_bgr, kp_src, tgt_bgr, kp_tgt, drawn, None,
        matchColor=(0, 255, 0),       # green lines = matched pairs (BGR)
        singlePointColor=(255, 0, 0),  # unmatched points
        flags=cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS,
    )

    inlier_ratio = len(good) / max(1, min(len(kp_src), len(kp_tgt)))

    return {
        'status': 'success',
        'image': canvas[..., ::-1],  # BGR -> RGB
        'summary': (
            f'SIFT matching: {len(good)} matched pairs '
            f'(src {len(kp_src)} kpts / tgt {len(kp_tgt)} kpts, '
            f'ratio {inlier_ratio:.2f}), showing best {len(drawn)}'
        ),
    }


def _resize_pair_to_source_grid(src_bgr: np.ndarray, tgt_bgr: np.ndarray):
    """Resize target onto the source's grid. Mirrors read_pair_on_source_grid."""
    height, width = src_bgr.shape[:2]
    if tgt_bgr.shape[:2] != (height, width):
        tgt_bgr = cv2.resize(tgt_bgr, (width, height), interpolation=cv2.INTER_LINEAR)
    return src_bgr, tgt_bgr


def _run_canny_black(src_path, tgt_path):
    """Run canny_black tool."""
    from src.tools.canny_black import create_canny_black
    image_bgr = create_canny_black(src_path, tgt_path)
    image_rgb = image_bgr[..., ::-1]
    return {
        'status': 'success',
        'image': image_rgb,
        'summary': 'Canny edges on black (red=src only, cyan=tgt only, white=shared)',
    }


def _run_chroma_change(src_path, tgt_path):
    """Run chroma_change tool."""
    from src.tools.chroma_change import create_chroma_change
    image_bgr = create_chroma_change(src_path, tgt_path)
    image_rgb = image_bgr[..., ::-1]
    return {
        'status': 'success',
        'image': image_rgb,
        'summary': 'Color saturation change heatmap (INFERNO colormap)',
    }


def run_visualization_tools_metadata(
    aligned_src: np.ndarray,
    aligned_tgt: np.ndarray
) -> dict[str, Any]:
    """Run visualization tools but only return metadata (no images).

    This is used by judge_one() to avoid storing numpy arrays in tool_results.
    The metadata is serializable to JSONL.

    Args:
        aligned_src: Aligned source image (BGR, uint8)
        aligned_tgt: Aligned target image (BGR, uint8)

    Returns:
        Dictionary with metadata only (no image arrays).

        Format:
        {
            'overlay_color': {
                'status': 'success' | 'error',
                'summary': str,
                'reason': str  # if status != 'success'
            },
            ...
        }
    """
    # Run full visualization
    full_results = run_visualization_tools(aligned_src, aligned_tgt)

    # Strip out image arrays, keep only metadata
    metadata_results = {}
    for tool_name, result in full_results.items():
        metadata_results[tool_name] = {
            'status': result.get('status'),
            'summary': result.get('summary'),
        }
        if result.get('status') != 'success':
            metadata_results[tool_name]['reason'] = result.get('reason', 'unknown')

    return metadata_results


def run_visualization_tools_with_images(
    src_path: str,
    tgt_path: str,
    task_type: str = 'auto'
) -> dict[str, str]:
    """Generate visualization images and return them as base64 strings.

    This is used by the report generators to embed images in HTML.

    Args:
        src_path: Path to source image
        tgt_path: Path to target image
        task_type: Alignment task type ('auto', 'zoom', 'similarity', 'non_zoom').
                   Pass the task_type recorded during judgment so the report
                   reproduces the exact same alignment the judge saw.

    Returns:
        Dict mapping visualization names to base64 PNG strings

        Format:
        {
            'overlay_color': 'iVBORw0KGgoAAAANSUhEUg...',
            'overlay_brightness': 'iVBORw0KGgoAAAANSUhEUg...',
            ...
        }
    """
    import cv2

    # Load images
    src_bgr = cv2.imread(src_path)
    tgt_bgr = cv2.imread(tgt_path)

    if src_bgr is None or tgt_bgr is None:
        print(f"Warning: Failed to load images: {src_path}, {tgt_path}")
        return {}

    aligned_src, aligned_tgt = _resolve_aligned_pair(
        src_path, tgt_path, src_bgr, tgt_bgr, task_type
    )

    # Run visualization tools
    viz_results = run_visualization_tools(aligned_src, aligned_tgt)

    # Convert numpy arrays to base64
    base64_results = {}
    for tool_name, result in viz_results.items():
        if isinstance(result, dict) and result.get('status') == 'success':
            img_array = result.get('image')
            if img_array is not None:
                try:
                    base64_results[tool_name] = _numpy_to_base64(img_array)
                except Exception as e:
                    print(f"Warning: Failed to convert {tool_name} to base64: {e}")

    return base64_results


def _resolve_aligned_pair(src_path, tgt_path, src_bgr, tgt_bgr, task_type='auto'):
    """Return the (aligned_src, aligned_tgt) BGR pair for a task type.

    Falls back to the originals when alignment is unnecessary or fails.
    """
    from src.tools.batch_alignment import run_alignment_tools

    try:
        alignment_results = run_alignment_tools(src_path, tgt_path, task_type=task_type)
    except Exception as e:
        print(f"Warning: alignment failed ({e}); using original images")
        return src_bgr, tgt_bgr

    best_method = alignment_results.get('best_method')
    if best_method and best_method in alignment_results:
        best_result = alignment_results[best_method]
        if best_result.get('status') == 'success':
            return best_result['aligned_src'], best_result['aligned_tgt']

    return src_bgr, tgt_bgr


def run_visualization_tools_full(
    aligned_src: np.ndarray,
    aligned_tgt: np.ndarray
) -> dict[str, Any]:
    """Run visualization tools and return image arrays, for feeding an MLLM.

    Unlike run_visualization_tools_metadata(), this keeps the 'image' field so
    judge_atomic_checks_batch() can hand the pictures to the judge. The caller
    is responsible for serializing only lightweight metadata to disk.

    Args:
        aligned_src: Aligned source image (BGR, uint8)
        aligned_tgt: Aligned target image (BGR, uint8)

    Returns:
        Same shape as run_visualization_tools(): each entry has
        'status', 'image' (np.ndarray, RGB), 'summary'.
    """
    return run_visualization_tools(aligned_src, aligned_tgt)


def _numpy_to_base64(img_array: np.ndarray) -> str:
    """Convert numpy array (RGB uint8) to base64 PNG string."""
    from PIL import Image
    from io import BytesIO
    import base64

    # Convert to PIL Image
    if img_array.ndim == 3 and img_array.shape[2] == 3:
        pil_img = Image.fromarray(img_array, 'RGB')
    elif img_array.ndim == 2:
        pil_img = Image.fromarray(img_array, 'L')
    else:
        raise ValueError(f"Unsupported image shape: {img_array.shape}")

    # Convert to PNG bytes
    buffer = BytesIO()
    pil_img.save(buffer, format='PNG')

    # Encode as base64
    return base64.b64encode(buffer.getvalue()).decode('utf-8')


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
