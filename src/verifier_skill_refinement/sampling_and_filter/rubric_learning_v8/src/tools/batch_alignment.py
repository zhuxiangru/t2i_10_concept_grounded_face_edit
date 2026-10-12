"""Batch alignment tools execution.

Runs multiple alignment/registration methods in parallel and selects the best one.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np


def run_alignment_tools(
    src_path: str | Path,
    tgt_path: str | Path,
    task_type: str = 'auto',
    yunet_model_path: str | Path | None = None
) -> dict[str, Any]:
    """Run multiple alignment tools in parallel and select the best method.

    Args:
        src_path: Path to source image
        tgt_path: Path to target image
        task_type: One of 'auto', 'zoom', 'similarity', 'non_zoom'
                   - 'zoom': zoom/crop tasks (SIFT zoom, YuNet zoom)
                   - 'similarity': rotation/tilt tasks (SIFT similarity)
                   - 'non_zoom': no alignment needed (returns identity)
                   - 'auto': try multiple methods and pick best
        yunet_model_path: Optional path to YuNet model for face-based alignment.
                          If None, searches default locations.

    Returns:
        Dictionary with results from each alignment tool, plus 'best_method' key
        indicating which method had highest confidence.

        Format:
        {
            'aligned_sift_zoom': {
                'status': 'success' | 'estimated' | 'unavailable' | 'error',
                'registration': {...},  # Full registration dict
                'aligned_src': np.ndarray,  # Warped source image (BGR, uint8)
                'aligned_tgt': np.ndarray,  # Target image (BGR, uint8)
                'confidence': float,
                'reason': str  # if status != 'success'
            },
            ...
            'best_method': 'aligned_sift_zoom' | None
        }
    """
    from src.tools.zoom_registration import estimate_zoom_registration
    from src.tools.similarity_registration import estimate_similarity_registration
    from src.tools.face_landmark_registration import estimate_face_landmark_registration
    from src.tools.aligned_blend_50 import create_aligned_blend_50
    import cv2

    src_path = Path(src_path)
    tgt_path = Path(tgt_path)

    # Select tools based on task type
    tools = []
    if task_type == 'zoom':
        tools = [
            ('aligned_sift_zoom', lambda: estimate_zoom_registration(src_path, tgt_path)),
            ('aligned_yunet_zoom', lambda: estimate_face_landmark_registration(src_path, tgt_path, mode='zoom', model_path=yunet_model_path)),
        ]
    elif task_type == 'similarity':
        tools = [
            ('aligned_sift_similarity', lambda: estimate_similarity_registration(src_path, tgt_path)),
            ('aligned_yunet_similarity', lambda: estimate_face_landmark_registration(src_path, tgt_path, mode='similarity', model_path=yunet_model_path)),
        ]
    elif task_type == 'non_zoom':
        # No alignment needed - return identity
        return {
            'best_method': None,
            'note': 'No alignment needed for non-zoom tasks'
        }
    else:  # auto
        tools = [
            ('aligned_sift_zoom', lambda: estimate_zoom_registration(src_path, tgt_path)),
            ('aligned_yunet_zoom', lambda: estimate_face_landmark_registration(src_path, tgt_path, mode='zoom', model_path=yunet_model_path)),
            ('aligned_sift_similarity', lambda: estimate_similarity_registration(src_path, tgt_path)),
        ]

    results = {}

    # Run all registration tools in parallel
    with ThreadPoolExecutor(max_workers=len(tools)) as executor:
        futures = {
            executor.submit(tool_func): tool_name
            for tool_name, tool_func in tools
        }

        for future in as_completed(futures):
            tool_name = futures[future]
            try:
                registration = future.result()

                # Check if registration succeeded
                status = registration.get('status', 'error')
                if status == 'estimated':
                    # Try to create aligned images
                    try:
                        # Read images
                        src_bgr = cv2.imread(str(src_path))
                        tgt_bgr = cv2.imread(str(tgt_path))

                        if src_bgr is None or tgt_bgr is None:
                            results[tool_name] = {
                                'status': 'error',
                                'reason': 'Failed to read images',
                            }
                            continue

                        # Warp source to target using registration
                        matrix = np.array(registration['transform']['matrix_source_to_target'], dtype=np.float64)
                        height, width = tgt_bgr.shape[:2]
                        aligned_src = cv2.warpAffine(
                            src_bgr, matrix, (width, height),
                            flags=cv2.INTER_LINEAR,
                            borderMode=cv2.BORDER_CONSTANT
                        )

                        # Calculate confidence from inlier ratio
                        matching = registration.get('matching', {})
                        inliers = matching.get('inlier_count', 0)
                        total = matching.get('match_count', 1)
                        confidence = min(0.99, inliers / max(1, total))

                        results[tool_name] = {
                            'status': 'success',
                            'registration': registration,
                            'aligned_src': aligned_src,
                            'aligned_tgt': tgt_bgr,
                            'confidence': confidence,
                        }
                    except Exception as e:
                        results[tool_name] = {
                            'status': 'error',
                            'registration': registration,
                            'reason': f'Failed to create aligned images: {e}',
                        }
                else:
                    # Registration failed or unavailable
                    results[tool_name] = {
                        'status': status,
                        'registration': registration,
                        'reason': registration.get('reason', 'Registration failed'),
                    }

            except Exception as e:
                results[tool_name] = {
                    'status': 'error',
                    'reason': str(e),
                }

    # Select best method based on confidence
    successful = {
        k: v for k, v in results.items()
        if v.get('status') == 'success'
    }

    if successful:
        best_method = max(
            successful.keys(),
            key=lambda k: successful[k].get('confidence', 0)
        )
        results['best_method'] = best_method
    else:
        results['best_method'] = None

    return results


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 3:
        print("Usage: python -m rubric_learning_v7.tools.batch_alignment SRC TGT [task_type]")
        sys.exit(1)

    src = sys.argv[1]
    tgt = sys.argv[2]
    task_type = sys.argv[3] if len(sys.argv) > 3 else 'auto'

    results = run_alignment_tools(src, tgt, task_type)

    print(f"\n=== Alignment Results ===")
    print(f"Best method: {results.get('best_method')}")
    print(f"\nTool results:")
    for name, result in results.items():
        if name == 'best_method':
            continue
        print(f"  {name}: {result.get('status')} (conf={result.get('confidence', 'N/A')})")
