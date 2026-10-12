"""Face-landmark registration using an explicitly supplied YuNet model.

This is a separate evidence path from SIFT/RANSAC registration.  YuNet
provides a face box and five ordered landmarks; those landmarks are used to
estimate either uniform scale plus translation (``mode=zoom``) or a uniform
similarity transform with rotation (``mode=similarity``).

The model is intentionally not downloaded by this module.  If the model is
missing, the result is ``status=unavailable`` and contains no transform.
Landmark geometry is still a hypothesis requiring review; it is not a quality
score and does not decide whether a requested zoom or rotation is authorized.

Python:
    estimate_face_landmark_registration(src.png, tgt.png, mode="zoom",
                                        model_path="face_detection_yunet.onnx")

CLI:
    python -m rubric_learning_v7.tools.face_landmark_registration SOURCE TARGET \
        --mode similarity --model-path face_detection_yunet.onnx
"""
from __future__ import annotations

import argparse
import json
from itertools import combinations
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ._registration_common import MAX_PIXEL_SCALE, MIN_PIXEL_SCALE, _geometry
from ._visualization_common import read_bgr


SCHEMA_VERSION = 1
LANDMARK_NAMES = ("right_eye", "left_eye", "nose", "right_mouth", "left_mouth")
DEFAULT_MODEL_PATH = Path(__file__).with_name("models") / "face_detection_yunet_2023mar.onnx"


def _empty_result(src_path: str | Path, tgt_path: str | Path, *, mode: str,
                  model_path: str | Path | None, parameters: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "face_landmark_registration",
        "model": (
            "face_landmark_uniform_scale_translation"
            if mode == "zoom" else "face_landmark_uniform_scale_rotation_translation"
        ),
        "backend": "opencv_yunet",
        "mode": mode,
        "model_path": str(Path(model_path).expanduser().resolve()) if model_path else str(DEFAULT_MODEL_PATH),
        "status": "error",
        "reason_code": None,
        "reason": "",
        "src_path": str(src_path),
        "tgt_path": str(tgt_path),
        "source_size": None,
        "target_size": None,
        "parameters": parameters,
        "transform": None,
        "source_region": None,
        "valid_overlap": None,
        "matching": None,
        "correspondences": [],
        "source_detections": [],
        "target_detections": [],
        "primary_source": None,
        "primary_target": None,
        "review_status": None,
    }


def _stop(result: dict[str, Any], status: str, code: str, message: str) -> dict[str, Any]:
    result.update(status=status, reason_code=code, reason=message)
    return result


def _create_detector(model_path: Path, image_size: tuple[int, int], *, score_threshold: float,
                     nms_threshold: float, top_k: int):
    if not model_path.is_file():
        return None
    detector = cv2.FaceDetectorYN.create(
        str(model_path), "", image_size, score_threshold, nms_threshold, top_k,
    )
    detector.setInputSize(image_size)
    return detector


def _detect_yunet(image: np.ndarray, *, model_path: Path, score_threshold: float,
                  nms_threshold: float, top_k: int) -> list[dict[str, Any]] | None:
    height, width = image.shape[:2]
    detector = _create_detector(model_path, (width, height), score_threshold=score_threshold,
                                nms_threshold=nms_threshold, top_k=top_k)
    if detector is None:
        return None
    _, faces = detector.detect(image)
    if faces is None:
        return []
    records: list[dict[str, Any]] = []
    for row in np.asarray(faces, dtype=np.float64):
        if row.shape[0] < 15 or not np.isfinite(row[:15]).all():
            continue
        # FaceDetectorYN returns [x, y, w, h, five landmark (x, y) pairs,
        # confidence].  Keep the order explicit because treating row[4] as a
        # confidence score shifts every landmark and can create a plausible
        # looking but geometrically false alignment.
        x, y, w, h = row[:4]
        confidence = row[14]
        x1, y1 = max(0, int(round(x))), max(0, int(round(y)))
        x2, y2 = min(width, int(round(x + w))), min(height, int(round(y + h)))
        if x2 <= x1 or y2 <= y1:
            continue
        landmarks = row[4:14].reshape(5, 2)
        record = {
            "bbox_xyxy": [x1, y1, x2, y2],
            "bbox_normalized_xyxy": [x1 / width, y1 / height, x2 / width, y2 / height],
            "width_fraction": (x2 - x1) / width,
            "height_fraction": (y2 - y1) / height,
            "area_fraction": ((x2 - x1) * (y2 - y1)) / (width * height),
            "center_normalized_xy": [((x1 + x2) / 2) / width, ((y1 + y2) / 2) / height],
            "touches_frame": {
                "left": x1 <= 0, "top": y1 <= 0,
                "right": x2 >= width, "bottom": y2 >= height,
            },
            "detector": "opencv_yunet",
            "detection_score": float(confidence),
            "landmark_names": list(LANDMARK_NAMES),
            "landmarks_xy": landmarks.tolist(),
            "landmarks_normalized_xy": (landmarks / np.array([width, height])).tolist(),
        }
        records.append(record)
    records.sort(key=lambda item: item["area_fraction"], reverse=True)
    return records


def _estimate_similarity(points_source: np.ndarray, points_target: np.ndarray, *, threshold: float,
                         max_iterations: int) -> tuple[np.ndarray | None, np.ndarray | None]:
    cv2.setRNGSeed(20260913)
    matrix, mask = cv2.estimateAffinePartial2D(
        points_source, points_target, method=cv2.RANSAC,
        ransacReprojThreshold=threshold, maxIters=max_iterations,
        confidence=0.999, refineIters=20,
    )
    return matrix, None if mask is None else mask.reshape(-1).astype(bool)


def _estimate_landmark_zoom(points_source: np.ndarray, points_target: np.ndarray, *, threshold: float,
                            max_iterations: int) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Robustly fit uniform scale and translation to a small landmark set.

    This keeps the face path independent from SIFT's pixel-distance heuristic:
    tiny faces may have landmark pairs closer than 35 pixels and can still
    provide a valid three-point transform.
    """
    del max_iterations  # The finite five-point set has at most ten hypotheses.
    best: tuple[np.ndarray, np.ndarray] | None = None
    best_key = (-1, float("-inf"))
    for first, second in combinations(range(len(points_source)), 2):
        source_pair = points_source[[first, second]]
        target_pair = points_target[[first, second]]
        centered_source = source_pair - source_pair.mean(axis=0)
        denominator = float(np.sum(centered_source * centered_source))
        if denominator < 1e-8:
            continue
        scale = float(np.sum(centered_source * (target_pair - target_pair.mean(axis=0))) / denominator)
        if not np.isfinite(scale) or not MIN_PIXEL_SCALE < scale < MAX_PIXEL_SCALE:
            continue
        translation = target_pair.mean(axis=0) - scale * source_pair.mean(axis=0)
        matrix = np.array([[scale, 0.0, translation[0]], [0.0, scale, translation[1]]], dtype=np.float64)
        errors = np.linalg.norm(points_source @ matrix[:, :2].T + matrix[:, 2] - points_target, axis=1)
        mask = errors < threshold
        key = (int(mask.sum()), -float(np.median(errors[mask])) if mask.any() else float("-inf"))
        if mask.sum() >= 3 and key > best_key:
            best_key = key
            best = matrix, mask
    if best is None:
        return None, None
    matrix, mask = best
    for _ in range(10):
        source_fit, target_fit = points_source[mask], points_target[mask]
        centered_source = source_fit - source_fit.mean(axis=0)
        denominator = float(np.sum(centered_source * centered_source))
        if denominator < 1e-8:
            break
        scale = float(np.sum(centered_source * (target_fit - target_fit.mean(axis=0))) / denominator)
        if not np.isfinite(scale) or not MIN_PIXEL_SCALE < scale < MAX_PIXEL_SCALE:
            break
        translation = target_fit.mean(axis=0) - scale * source_fit.mean(axis=0)
        next_matrix = np.array([[scale, 0.0, translation[0]], [0.0, scale, translation[1]]], dtype=np.float64)
        errors = np.linalg.norm(points_source @ next_matrix[:, :2].T + next_matrix[:, 2] - points_target, axis=1)
        next_mask = errors < threshold
        matrix = next_matrix
        if np.array_equal(mask, next_mask):
            break
        mask = next_mask
        if mask.sum() < 3:
            return None, None
    return matrix, mask


def estimate_face_landmark_registration(
    src_path: str | Path,
    tgt_path: str | Path,
    *,
    mode: str = "zoom",
    model_path: str | Path | None = None,
    score_threshold: float = 0.9,
    nms_threshold: float = 0.3,
    top_k: int = 5000,
    reprojection_threshold_px: float = 12.0,
    max_iterations: int = 2000,
) -> dict[str, Any]:
    """Estimate an explicit face-landmark transform for one image pair.

    ``mode=zoom`` rejects rotation.  ``mode=similarity`` permits rotation.
    Both modes use the same five YuNet landmarks and require at least three
    supported landmarks before returning a transform.
    """
    model = Path(model_path).expanduser() if model_path else DEFAULT_MODEL_PATH
    finite_number = lambda value: isinstance(value, (int, float)) and not isinstance(value, bool) and bool(np.isfinite(value))
    parameters = {
        "score_threshold": float(score_threshold) if finite_number(score_threshold) else score_threshold,
        "nms_threshold": float(nms_threshold) if finite_number(nms_threshold) else nms_threshold,
        "top_k": top_k,
        "reprojection_threshold_target_px": float(reprojection_threshold_px) if finite_number(reprojection_threshold_px) else reprojection_threshold_px,
        "max_iterations": max_iterations,
        "landmark_names": list(LANDMARK_NAMES),
    }
    result = _empty_result(src_path, tgt_path, mode=mode, model_path=model, parameters=parameters)
    if mode not in {"zoom", "similarity"}:
        return _stop(result, "error", "invalid_mode", "mode must be 'zoom' or 'similarity'")
    if not model.is_file():
        return _stop(result, "unavailable", "model_not_found", f"YuNet model does not exist: {model}")
    if (not finite_number(score_threshold) or not 0 <= score_threshold <= 1
            or not finite_number(nms_threshold) or not 0 <= nms_threshold <= 1
            or type(top_k) is not int or top_k < 1
            or not finite_number(reprojection_threshold_px) or reprojection_threshold_px <= 0
            or type(max_iterations) is not int or max_iterations < 1):
        return _stop(result, "error", "invalid_parameters", "Invalid YuNet or transform parameters")
    try:
        source = read_bgr(src_path)
        target = read_bgr(tgt_path)
        source_path = Path(src_path).expanduser().resolve()
        target_path = Path(tgt_path).expanduser().resolve()
        result.update(
            src_path=str(source_path), tgt_path=str(target_path),
            source_size=[int(source.shape[1]), int(source.shape[0])],
            target_size=[int(target.shape[1]), int(target.shape[0])],
        )
        source_detections = _detect_yunet(source, model_path=model, score_threshold=score_threshold,
                                          nms_threshold=nms_threshold, top_k=top_k)
        target_detections = _detect_yunet(target, model_path=model, score_threshold=score_threshold,
                                          nms_threshold=nms_threshold, top_k=top_k)
        if source_detections is None or target_detections is None:
            return _stop(result, "unavailable", "model_not_found", f"YuNet model does not exist: {model}")
        result["source_detections"] = source_detections
        result["target_detections"] = target_detections
        if not source_detections or not target_detections:
            return _stop(result, "unavailable", "face_not_detected", "A YuNet face detection is missing from the source or target image.")
        source_primary, target_primary = source_detections[0], target_detections[0]
        result["primary_source"], result["primary_target"] = source_primary, target_primary
        source_points = np.asarray(source_primary["landmarks_xy"], dtype=np.float64)
        target_points = np.asarray(target_primary["landmarks_xy"], dtype=np.float64)
        if source_points.shape != (5, 2) or target_points.shape != (5, 2):
            return _stop(result, "unavailable", "landmarks_missing", "YuNet did not return five usable landmarks for both faces.")
        if mode == "zoom":
            matrix, inlier_mask = _estimate_landmark_zoom(
                source_points, target_points, threshold=reprojection_threshold_px,
                max_iterations=max_iterations,
            )
            if matrix is None or inlier_mask is None:
                inlier_mask = np.zeros(5, dtype=bool)
        else:
            matrix, inlier_mask = _estimate_similarity(
                source_points, target_points, threshold=reprojection_threshold_px,
                max_iterations=max_iterations,
            )
            if matrix is None:
                inlier_mask = np.zeros(5, dtype=bool)
            else:
                errors = np.linalg.norm(source_points @ matrix[:, :2].T + matrix[:, 2] - target_points, axis=1)
                inlier_mask = errors < reprojection_threshold_px
        if matrix is None or int(inlier_mask.sum()) < 3:
            result["matching"] = {
                "landmark_count": 5,
                "inlier_count": int(inlier_mask.sum()),
                "inlier_ratio": float(inlier_mask.mean()),
            }
            return _stop(result, "unavailable", "insufficient_landmark_inliers", "Fewer than three landmarks support the transform.")
        matrix = np.asarray(matrix, dtype=np.float64)
        scale = float(np.hypot(matrix[0, 0], matrix[1, 0]))
        if not MIN_PIXEL_SCALE < scale < MAX_PIXEL_SCALE:
            return _stop(result, "unavailable", "scale_out_of_search_bounds", "Estimated pixel scale is outside the current search bounds.")
        errors = np.linalg.norm(source_points @ matrix[:, :2].T + matrix[:, 2] - target_points, axis=1)
        result["correspondences"] = [
            {
                "landmark": name,
                "source_xy": source_points[i].tolist(),
                "target_xy": target_points[i].tolist(),
                "is_inlier": bool(inlier_mask[i]),
                "residual_target_px": float(errors[i]),
            }
            for i, name in enumerate(LANDMARK_NAMES)
        ]
        result["matching"] = {
            "landmark_count": 5,
            "inlier_count": int(inlier_mask.sum()),
            "inlier_ratio": float(inlier_mask.mean()),
            "median_inlier_residual_target_px": float(np.median(errors[inlier_mask])),
            "inlier_source_bounds_xyxy": np.r_[source_points[inlier_mask].min(axis=0), source_points[inlier_mask].max(axis=0)].tolist(),
            "inlier_target_bounds_xyxy": np.r_[target_points[inlier_mask].min(axis=0), target_points[inlier_mask].max(axis=0)].tolist(),
        }
        geometry = _geometry(matrix, result["source_size"], result["target_size"])
        if geometry["valid_overlap"]["target_area_fraction"] <= 0:
            return _stop(result, "unavailable", "no_valid_overlap", "Estimated transform has no source/target overlap.")
        result.update(geometry)
        result["review_status"] = "needs_subject_binding" if len(source_detections) > 1 or len(target_detections) > 1 else "pending"
        return _stop(result, "estimated", "supported_landmark_hypothesis", "A face-landmark transform was estimated; review semantic correspondence and protected regions.")
    except (OSError, ValueError, TypeError, RuntimeError, cv2.error) as error:
        return _stop(result, "error", "face_landmark_registration_error", str(error))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src_path", help="Source image path")
    parser.add_argument("tgt_path", help="Candidate image path")
    parser.add_argument("--mode", choices=["zoom", "similarity"], default="zoom")
    parser.add_argument("--model-path", default=None)
    parser.add_argument("--score-threshold", type=float, default=0.9)
    parser.add_argument("--nms-threshold", type=float, default=0.3)
    parser.add_argument("--top-k", type=int, default=5000)
    parser.add_argument("--reprojection-threshold-px", type=float, default=12.0)
    parser.add_argument("--max-iterations", type=int, default=2000)
    args = parser.parse_args(argv)
    result = estimate_face_landmark_registration(**vars(args))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return {"estimated": 0, "unavailable": 2, "error": 1}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
