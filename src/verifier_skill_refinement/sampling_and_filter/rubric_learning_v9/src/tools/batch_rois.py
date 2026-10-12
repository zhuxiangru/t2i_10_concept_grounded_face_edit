"""Batch ROI detection tools execution.

Runs multiple ROI detection tools in parallel on source and target images.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np


def run_roi_tools(
    src_path: str | Path,
    tgt_path: str | Path,
    yunet_model_path: str | Path | None = None
) -> dict[str, Any]:
    """Run multiple ROI detection tools in parallel.

    Args:
        src_path: Path to source image
        tgt_path: Path to target image
        yunet_model_path: Optional path to YuNet model. If None, will search in:
            1) models/face_detection_yunet_2023mar.onnx (relative to this file)
            2) $YUNET_MODEL_PATH environment variable
            3) /tmp/models/face_detection_yunet_2023mar.onnx

    Returns:
        Dictionary with results from each ROI tool.

        Format:
        {
            'roi_target_face_src': {
                'status': 'success' | 'unavailable' | 'error',
                'bbox': [x1, y1, x2, y2],  # pixel coordinates
                'landmarks': {...},
                'confidence': float,
                'reason': str  # if status != 'success'
            },
            'roi_target_face_tgt': {...},
            'roi_hat_src': {...},
            'roi_hat_tgt': {...},
            'roi_changed_region': {...},
            'roi_secondary_persons_src': {...},
            'roi_secondary_persons_tgt': {...}
        }
    """
    src_path = Path(src_path)
    tgt_path = Path(tgt_path)

    # Define ROI detection tasks
    tasks = [
        ('roi_target_face_src', lambda: _detect_target_face(src_path, yunet_model_path)),
        ('roi_target_face_tgt', lambda: _detect_target_face(tgt_path, yunet_model_path)),
        ('roi_hat_src', lambda: _detect_hat(src_path)),
        ('roi_hat_tgt', lambda: _detect_hat(tgt_path)),
        ('roi_changed_region', lambda: _detect_changed_region(src_path, tgt_path)),
        ('roi_secondary_persons_src', lambda: _detect_secondary_persons(src_path, yunet_model_path)),
        ('roi_secondary_persons_tgt', lambda: _detect_secondary_persons(tgt_path, yunet_model_path)),
    ]

    results = {}

    # Run all ROI detection tools in parallel
    with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
        futures = {
            executor.submit(task_func): task_name
            for task_name, task_func in tasks
        }

        for future in as_completed(futures):
            task_name = futures[future]
            try:
                result = future.result()
                results[task_name] = result
            except Exception as e:
                results[task_name] = {
                    'status': 'error',
                    'reason': str(e),
                }

    return results


def _detect_target_face(image_path: Path, model_path: str | Path | None = None) -> dict:
    """Detect the primary face in the image using YuNet.

    Args:
        image_path: Path to the image
        model_path: Optional path to YuNet model. If None, searches default locations.
    """
    try:
        import cv2
        import os

        # Resolve model path
        if model_path is None:
            model_filename = 'face_detection_yunet_2023mar.onnx'
            candidate_paths = [
                Path(__file__).parent / 'models' / model_filename,
                Path(os.getenv('YUNET_MODEL_PATH', '')) if os.getenv('YUNET_MODEL_PATH') else None,
                Path('/tmp/models') / model_filename,
            ]

            resolved_path = None
            for path in candidate_paths:
                if path and path.exists():
                    resolved_path = path
                    break

            if not resolved_path:
                return {
                    'status': 'unavailable',
                    'reason': f'YuNet model not found. Tried: {[str(p) for p in candidate_paths if p]}',
                }
            model_path = resolved_path
        else:
            model_path = Path(model_path)
            if not model_path.exists():
                return {
                    'status': 'unavailable',
                    'reason': f'YuNet model not found at: {model_path}',
                }

        detector = cv2.FaceDetectorYN.create(
            str(model_path),
            "",
            (0, 0),
            score_threshold=0.6,
            nms_threshold=0.3,
        )

        # Read image
        img = cv2.imread(str(image_path))
        if img is None:
            return {
                'status': 'error',
                'reason': 'Failed to read image',
            }

        h, w = img.shape[:2]
        detector.setInputSize((w, h))

        # Detect faces
        _, faces = detector.detect(img)

        if faces is None or len(faces) == 0:
            return {
                'status': 'unavailable',
                'reason': 'No face detected',
            }

        # Get the face with highest score
        face = faces[0]  # YuNet returns sorted by score
        x1, y1, w_box, h_box = face[:4].astype(int)
        x2, y2 = x1 + w_box, y1 + h_box
        confidence = float(face[14])  # Last element is confidence

        # Extract landmarks (5 points: right_eye, left_eye, nose, right_mouth, left_mouth)
        landmarks = {
            'right_eye': [float(face[4]), float(face[5])],
            'left_eye': [float(face[6]), float(face[7])],
            'nose': [float(face[8]), float(face[9])],
            'right_mouth': [float(face[10]), float(face[11])],
            'left_mouth': [float(face[12]), float(face[13])],
        }

        return {
            'status': 'success',
            'bbox': [int(x1), int(y1), int(x2), int(y2)],
            'landmarks': landmarks,
            'confidence': confidence,
        }

    except Exception as e:
        return {
            'status': 'error',
            'reason': f'Face detection failed: {e}',
        }


def _detect_hat(image_path: Path) -> dict:
    """Detect hat/headwear using MLLM (currently unavailable)."""
    # MLLM is currently down (503 error), return estimated result
    return {
        'status': 'estimated',
        'bbox': None,
        'confidence': 0.0,
        'reason': 'MLLM service unavailable, hat detection requires manual annotation',
    }


def _detect_changed_region(src_path: Path, tgt_path: Path) -> dict:
    """Detect regions with significant change between src and tgt.

    Returns bbox in tgt image coordinates (original tgt size).
    """
    try:
        import cv2

        # Read images
        src = cv2.imread(str(src_path))
        tgt = cv2.imread(str(tgt_path))

        if src is None or tgt is None:
            return {
                'status': 'error',
                'reason': 'Failed to read images',
            }

        # Save original tgt dimensions for coordinate scaling
        orig_tgt_h, orig_tgt_w = tgt.shape[:2]

        # Resize to same size if needed
        if src.shape != tgt.shape:
            h, w = min(src.shape[0], tgt.shape[0]), min(src.shape[1], tgt.shape[1])
            src = cv2.resize(src, (w, h))
            tgt_resized = cv2.resize(tgt, (w, h))
        else:
            tgt_resized = tgt
            h, w = tgt.shape[:2]

        # Compute absolute difference
        diff = cv2.absdiff(src, tgt_resized)
        diff_gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)

        # Threshold to find changed regions
        _, thresh = cv2.threshold(diff_gray, 30, 255, cv2.THRESH_BINARY)

        # Morphological operations to clean up
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel)

        # Find contours
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if not contours:
            return {
                'status': 'success',
                'bbox': None,
                'confidence': 0.0,
                'reason': 'No significant change detected',
            }

        # Find largest contour
        largest_contour = max(contours, key=cv2.contourArea)
        x, y, w_box, h_box = cv2.boundingRect(largest_contour)

        # Scale coordinates back to original tgt image size
        scale_x = orig_tgt_w / w
        scale_y = orig_tgt_h / h
        x1_orig = int(x * scale_x)
        y1_orig = int(y * scale_y)
        x2_orig = int((x + w_box) * scale_x)
        y2_orig = int((y + h_box) * scale_y)

        # Calculate confidence based on change magnitude
        change_ratio = cv2.contourArea(largest_contour) / (h * w)
        confidence = min(0.95, change_ratio * 10)  # Scale to reasonable confidence

        return {
            'status': 'success',
            'bbox': [x1_orig, y1_orig, x2_orig, y2_orig],
            'confidence': float(confidence),
        }

    except Exception as e:
        return {
            'status': 'error',
            'reason': f'Change detection failed: {e}',
        }


def _detect_secondary_persons(image_path: Path, model_path: str | Path | None = None) -> dict:
    """Detect secondary persons in the image (excluding main face).

    Args:
        image_path: Path to the image
        model_path: Optional path to YuNet model. If None, searches default locations.
    """
    try:
        import cv2
        import os

        # Resolve model path
        if model_path is None:
            model_filename = 'face_detection_yunet_2023mar.onnx'
            candidate_paths = [
                Path(__file__).parent / 'models' / model_filename,
                Path(os.getenv('YUNET_MODEL_PATH', '')) if os.getenv('YUNET_MODEL_PATH') else None,
                Path('/tmp/models') / model_filename,
            ]

            resolved_path = None
            for path in candidate_paths:
                if path and path.exists():
                    resolved_path = path
                    break

            if not resolved_path:
                return {
                    'status': 'unavailable',
                    'reason': f'YuNet model not found. Tried: {[str(p) for p in candidate_paths if p]}',
                }
            model_path = resolved_path
        else:
            model_path = Path(model_path)
            if not model_path.exists():
                return {
                    'status': 'unavailable',
                    'reason': f'YuNet model not found at: {model_path}',
                }

        detector = cv2.FaceDetectorYN.create(
            str(model_path),
            "",
            (0, 0),
            score_threshold=0.6,
            nms_threshold=0.3,
        )

        # Read image
        img = cv2.imread(str(image_path))
        if img is None:
            return {
                'status': 'error',
                'reason': 'Failed to read image',
            }

        h, w = img.shape[:2]
        detector.setInputSize((w, h))

        # Detect faces
        _, faces = detector.detect(img)

        if faces is None or len(faces) <= 1:
            return {
                'status': 'success',
                'bboxes': [],
                'count': 0,
                'reason': 'No secondary persons detected',
            }

        # Skip the primary face (first one), return others
        secondary_faces = []
        for face in faces[1:]:
            x1, y1, w_box, h_box = face[:4].astype(int)
            x2, y2 = x1 + w_box, y1 + h_box
            confidence = float(face[14])
            secondary_faces.append({
                'bbox': [int(x1), int(y1), int(x2), int(y2)],
                'confidence': confidence,
            })

        return {
            'status': 'success',
            'bboxes': secondary_faces,
            'count': len(secondary_faces),
        }

    except Exception as e:
        return {
            'status': 'error',
            'reason': f'Secondary person detection failed: {e}',
        }


if __name__ == '__main__':
    import sys

    if len(sys.argv) < 3:
        print("Usage: python -m rubric_learning_v7.tools.batch_rois SRC TGT")
        sys.exit(1)

    src = sys.argv[1]
    tgt = sys.argv[2]

    results = run_roi_tools(src, tgt)

    print(f"\n=== ROI Detection Results ===")
    for name, result in results.items():
        status = result.get('status')
        print(f"\n{name}:")
        print(f"  status: {status}")
        if status == 'success':
            bbox = result.get('bbox')
            if bbox:
                print(f"  bbox: {bbox}")
            if 'confidence' in result:
                print(f"  confidence: {result['confidence']:.2f}")
            if 'count' in result:
                print(f"  count: {result['count']}")
        else:
            print(f"  reason: {result.get('reason', 'N/A')}")
