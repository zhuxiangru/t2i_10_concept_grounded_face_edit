"""Batch signal computation tools execution.

Runs multiple objective signal/metric tools in parallel on aligned images.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Optional

import numpy as np


def run_signal_tools(
    aligned_src: np.ndarray,
    aligned_tgt: np.ndarray,
    rois: Optional[dict] = None
) -> dict[str, Any]:
    """Run multiple signal computation tools in parallel.

    Args:
        aligned_src: Aligned source image (BGR, uint8)
        aligned_tgt: Aligned target image (BGR, uint8)
        rois: Optional ROI regions to compute metrics within

    Returns:
        Dictionary with results from each signal tool.

        Format:
        {
            'similarity_color_rgb': {
                'status': 'success' | 'error',
                'value': float,
                'interpretation': str,
                'reason': str  # if status != 'success'
            },
            'similarity_color_lab': {...},
            'similarity_brightness': {...},
            'similarity_ssim': {...},
            'similarity_lpips': {...},
            'face_distance_cosine': {...},
            'face_distance_euclidean': {...},
            'histogram_correlation': {...}
        }
    """
    import cv2

    # Define signal tools
    tools = [
        ('similarity_color_rgb', lambda: _compute_color_rgb(aligned_src, aligned_tgt, rois)),
        ('similarity_color_lab', lambda: _compute_color_lab(aligned_src, aligned_tgt, rois)),
        ('similarity_brightness', lambda: _compute_brightness(aligned_src, aligned_tgt, rois)),
        ('similarity_ssim', lambda: _compute_ssim(aligned_src, aligned_tgt, rois)),
        ('similarity_lpips', lambda: _compute_lpips(aligned_src, aligned_tgt, rois)),
        ('face_distance_cosine', lambda: _compute_face_distance_cosine(aligned_src, aligned_tgt)),
        ('face_distance_euclidean', lambda: _compute_face_distance_euclidean(aligned_src, aligned_tgt)),
        ('histogram_correlation', lambda: _compute_histogram_correlation(aligned_src, aligned_tgt, rois)),
    ]

    results = {}

    # Run all signal tools in parallel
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


def _compute_color_rgb(src: np.ndarray, tgt: np.ndarray, rois: Optional[dict]) -> dict:
    """Compute RGB color similarity."""
    import cv2

    # Convert to RGB
    src_rgb = cv2.cvtColor(src, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    tgt_rgb = cv2.cvtColor(tgt, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0

    # Compute mean absolute difference
    diff = np.abs(src_rgb - tgt_rgb).mean()
    similarity = 1.0 - diff

    interpretation = f"RGB color similarity {similarity:.2%}"
    if similarity > 0.95:
        interpretation += ", very similar"
    elif similarity > 0.85:
        interpretation += ", similar with slight changes"
    elif similarity > 0.70:
        interpretation += ", moderate changes"
    else:
        interpretation += ", significant changes"

    return {
        'status': 'success',
        'value': float(similarity),
        'interpretation': interpretation,
    }


def _compute_color_lab(src: np.ndarray, tgt: np.ndarray, rois: Optional[dict]) -> dict:
    """Compute LAB color similarity."""
    import cv2

    src_lab = cv2.cvtColor(src, cv2.COLOR_BGR2LAB).astype(np.float32)
    tgt_lab = cv2.cvtColor(tgt, cv2.COLOR_BGR2LAB).astype(np.float32)

    # Normalize LAB ranges: L [0,100], a/b [-128,127]
    src_lab[..., 0] = src_lab[..., 0] / 2.55  # L to [0,100]
    tgt_lab[..., 0] = tgt_lab[..., 0] / 2.55

    # Compute Delta E (CIE76)
    delta_e = np.sqrt(np.sum((src_lab - tgt_lab) ** 2, axis=-1)).mean()
    # Typical perceptible difference: ~2.3, typical acceptable: ~5-10
    similarity = max(0.0, 1.0 - delta_e / 50.0)  # Scale to [0,1]

    return {
        'status': 'success',
        'value': float(similarity),
        'interpretation': f"LAB color similarity {similarity:.2%}, Delta E = {delta_e:.1f}",
    }


def _compute_brightness(src: np.ndarray, tgt: np.ndarray, rois: Optional[dict]) -> dict:
    """Compute brightness similarity."""
    import cv2

    src_gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    tgt_gray = cv2.cvtColor(tgt, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0

    diff = np.abs(src_gray - tgt_gray).mean()
    similarity = 1.0 - diff

    return {
        'status': 'success',
        'value': float(similarity),
        'interpretation': f"Brightness similarity {similarity:.2%}",
    }


def _compute_ssim(src: np.ndarray, tgt: np.ndarray, rois: Optional[dict]) -> dict:
    """Compute SSIM (Structural Similarity Index)."""
    try:
        from skimage.metrics import structural_similarity as ssim
        import cv2

        src_gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
        tgt_gray = cv2.cvtColor(tgt, cv2.COLOR_BGR2GRAY)

        score = ssim(src_gray, tgt_gray, data_range=255)

        return {
            'status': 'success',
            'value': float(score),
            'interpretation': f"SSIM {score:.3f} (structural similarity)",
        }
    except ImportError:
        return {
            'status': 'unavailable',
            'reason': 'skimage not available',
        }


def _compute_lpips(src: np.ndarray, tgt: np.ndarray, rois: Optional[dict]) -> dict:
    """Compute LPIPS (Learned Perceptual Image Patch Similarity)."""
    try:
        import torch
        from PIL import Image
        import tempfile
        import cv2
        from pathlib import Path

        # Try to use similarity_metrics if available
        from src.tools.similarity_metrics import compute_similarity_metrics

        # Convert to PIL
        src_rgb = cv2.cvtColor(src, cv2.COLOR_BGR2RGB)
        tgt_rgb = cv2.cvtColor(tgt, cv2.COLOR_BGR2RGB)
        src_pil = Image.fromarray(src_rgb)
        tgt_pil = Image.fromarray(tgt_rgb)

        metrics = compute_similarity_metrics(src_pil, tgt_pil)
        lpips_val = metrics.get('lpips', None)

        if lpips_val is not None:
            # LPIPS: lower is more similar, typically [0, 1]
            similarity = max(0.0, 1.0 - lpips_val)
            return {
                'status': 'success',
                'value': float(similarity),
                'interpretation': f"LPIPS similarity {similarity:.3f} (perceptual distance {lpips_val:.3f})",
            }
        else:
            return {
                'status': 'unavailable',
                'reason': 'LPIPS not available in similarity_metrics',
            }
    except Exception as e:
        return {
            'status': 'unavailable',
            'reason': f'LPIPS computation failed: {e}',
        }


def _compute_face_distance_cosine(src: np.ndarray, tgt: np.ndarray) -> dict:
    """Compute cosine distance between face embeddings."""
    try:
        from PIL import Image
        import cv2
        from src.tools.similarity_metrics import compute_similarity_metrics

        src_rgb = cv2.cvtColor(src, cv2.COLOR_BGR2RGB)
        tgt_rgb = cv2.cvtColor(tgt, cv2.COLOR_BGR2RGB)
        src_pil = Image.fromarray(src_rgb)
        tgt_pil = Image.fromarray(tgt_rgb)

        metrics = compute_similarity_metrics(src_pil, tgt_pil)
        face_cos = metrics.get('face_cosine', None)

        if face_cos is not None:
            interpretation = f"Face cosine distance {face_cos:.3f}"
            if face_cos < 0.3:
                interpretation += ", same person"
            elif face_cos < 0.6:
                interpretation += ", possibly same person"
            else:
                interpretation += ", different person"

            return {
                'status': 'success',
                'value': float(face_cos),
                'interpretation': interpretation,
            }
        else:
            return {
                'status': 'unavailable',
                'reason': 'Face embedding unavailable',
            }
    except Exception as e:
        return {
            'status': 'unavailable',
            'reason': f'Face distance computation failed: {e}',
        }


def _compute_face_distance_euclidean(src: np.ndarray, tgt: np.ndarray) -> dict:
    """Compute Euclidean distance between face embeddings."""
    try:
        from PIL import Image
        import cv2
        from src.tools.similarity_metrics import compute_similarity_metrics

        src_rgb = cv2.cvtColor(src, cv2.COLOR_BGR2RGB)
        tgt_rgb = cv2.cvtColor(tgt, cv2.COLOR_BGR2RGB)
        src_pil = Image.fromarray(src_rgb)
        tgt_pil = Image.fromarray(tgt_rgb)

        metrics = compute_similarity_metrics(src_pil, tgt_pil)
        face_l2 = metrics.get('face_l2', None)

        if face_l2 is not None:
            return {
                'status': 'success',
                'value': float(face_l2),
                'interpretation': f"Face L2 distance {face_l2:.2f}",
            }
        else:
            return {
                'status': 'unavailable',
                'reason': 'Face embedding unavailable',
            }
    except Exception as e:
        return {
            'status': 'unavailable',
            'reason': f'Face distance computation failed: {e}',
        }


def _compute_histogram_correlation(src: np.ndarray, tgt: np.ndarray, rois: Optional[dict]) -> dict:
    """Compute histogram correlation."""
    import cv2

    # Compute histograms for each channel
    correlations = []
    for i in range(3):
        hist_src = cv2.calcHist([src], [i], None, [256], [0, 256])
        hist_tgt = cv2.calcHist([tgt], [i], None, [256], [0, 256])

        # Normalize
        hist_src = hist_src / (hist_src.sum() + 1e-8)
        hist_tgt = hist_tgt / (hist_tgt.sum() + 1e-8)

        # Correlation
        corr = cv2.compareHist(hist_src, hist_tgt, cv2.HISTCMP_CORREL)
        correlations.append(corr)

    avg_corr = np.mean(correlations)

    return {
        'status': 'success',
        'value': float(avg_corr),
        'interpretation': f"Histogram correlation {avg_corr:.3f} (color distribution similarity)",
    }


if __name__ == '__main__':
    import sys
    import cv2

    if len(sys.argv) < 3:
        print("Usage: python -m rubric_learning_v7.tools.batch_signals ALIGNED_SRC ALIGNED_TGT")
        sys.exit(1)

    src = cv2.imread(sys.argv[1])
    tgt = cv2.imread(sys.argv[2])

    if src is None or tgt is None:
        print("Failed to read images")
        sys.exit(1)

    results = run_signal_tools(src, tgt)

    print(f"\n=== Signal Results ===")
    for name, result in results.items():
        status = result.get('status')
        if status == 'success':
            print(f"  {name}: {result.get('value'):.3f} - {result.get('interpretation')}")
        else:
            print(f"  {name}: {status} - {result.get('reason', 'N/A')}")
