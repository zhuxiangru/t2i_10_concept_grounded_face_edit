"""Shared image input, SIFT matching and geometric result serialization.

Public tools choose their own transform estimator. This module does not render
images, invoke a judge, interpret edit instructions, or calculate quality scores.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Callable

import cv2
import numpy as np


Estimator = Callable[[np.ndarray, np.ndarray, float, int, int], np.ndarray | None]
MIN_PIXEL_SCALE = 0.2
MAX_PIXEL_SCALE = 10.0


def _match_features(source: np.ndarray, target: np.ndarray) -> tuple:
    sift = cv2.SIFT_create(nfeatures=8000, contrastThreshold=0.02)
    source_keys, source_desc = sift.detectAndCompute(source, None)
    target_keys, target_desc = sift.detectAndCompute(target, None)
    counts = {
        "source_keypoints": len(source_keys),
        "target_keypoints": len(target_keys),
        "ratio_filtered_matches": 0,
        "unique_matches": 0,
    }
    empty = np.empty((0, 2), dtype=np.float64)
    if source_desc is None or target_desc is None or min(len(source_desc), len(target_desc)) < 2:
        return empty, empty.copy(), [], counts

    matcher = cv2.BFMatcher(cv2.NORM_L2)
    forward = matcher.knnMatch(source_desc, target_desc, k=2)
    backward = matcher.knnMatch(target_desc, source_desc, k=2)
    reverse = {
        pair[0].queryIdx: pair[0].trainIdx
        for pair in backward
        if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance
    }
    good = [
        pair[0] for pair in forward
        if len(pair) == 2
        and pair[0].distance < 0.75 * pair[1].distance
        and reverse.get(pair[0].trainIdx) == pair[0].queryIdx
    ]
    counts["ratio_filtered_matches"] = len(good)
    source_points, target_points, distances = [], [], []
    seen = set()
    for match in good:
        a = source_keys[match.queryIdx].pt
        b = target_keys[match.trainIdx].pt
        # SIFT can assign multiple orientations to one location. Count each
        # repeated source/target point pair once, as in the reviewed prototype.
        key = tuple(np.round(np.r_[a, b] * 2).astype(int))
        if key in seen:
            continue
        seen.add(key)
        source_points.append(a)
        target_points.append(b)
        distances.append(float(match.distance))
    counts["unique_matches"] = len(source_points)
    return (
        np.asarray(source_points, dtype=np.float64).reshape(-1, 2),
        np.asarray(target_points, dtype=np.float64).reshape(-1, 2),
        distances,
        counts,
    )


def _bounds(points: np.ndarray) -> list[float]:
    return np.r_[points.min(axis=0), points.max(axis=0)].tolist()


def _geometry(matrix: np.ndarray, source_size: list, target_size: list) -> dict:
    sw, sh = source_size
    tw, th = target_size
    target_corners = np.array([[0, 0], [tw, 0], [tw, th], [0, th]], dtype=np.float64)
    inverse = cv2.invertAffineTransform(matrix)
    source_polygon = target_corners @ inverse[:, :2].T + inverse[:, 2]
    source_corners = np.float32([[0, 0], [sw, 0], [sw, sh], [0, sh]])
    area, intersection = cv2.intersectConvexConvex(source_polygon.astype(np.float32), source_corners)
    if intersection is None or area <= 0:
        source_overlap = np.empty((0, 2), dtype=np.float64)
        target_overlap = source_overlap.copy()
        coverage = 0.0
    else:
        source_overlap = intersection.reshape(-1, 2).astype(np.float64)
        target_overlap = source_overlap @ matrix[:, :2].T + matrix[:, 2]
        target_area = abs(float(cv2.contourArea(target_overlap.astype(np.float32))))
        coverage = float(np.clip(target_area / (tw * th), 0, 1))
    scale = float(np.hypot(matrix[0, 0], matrix[1, 0]))
    return {
        "transform": {
            "matrix_source_to_target": matrix.tolist(),
            "matrix_target_to_source": inverse.tolist(),
            "pixel_scale": scale,
            "rotation_degrees_ccw": float(-np.degrees(np.arctan2(matrix[1, 0], matrix[0, 0]))),
            "translation_xy": matrix[:, 2].tolist(),
        },
        "source_region": {
            "polygon_xy": source_polygon.tolist(),
            "bounds_xyxy": _bounds(source_polygon),
        },
        "valid_overlap": {
            "source_polygon_xy": source_overlap.tolist(),
            "target_polygon_xy": target_overlap.tolist(),
            "target_area_fraction": coverage,
        },
    }


def run_registration(
    src_path: str | Path,
    tgt_path: str | Path,
    *,
    tool_name: str,
    model: str,
    estimator: Estimator,
    reprojection_threshold_px: float,
    max_iterations: int,
    seed: int,
) -> dict:
    """Run the common read/match/serialize steps for one explicit model."""
    result = {
        "schema_version": 1,
        "tool": tool_name,
        "model": model,
        "status": "error",
        "reason_code": None,
        "reason": "",
        "src_path": str(src_path),
        "tgt_path": str(tgt_path),
        "source_size": None,
        "target_size": None,
        "parameters": None,
        "transform": None,
        "source_region": None,
        "valid_overlap": None,
        "matching": None,
        "correspondences": [],
        "review_status": None,
    }

    def stop(status: str, code: str, message: str) -> dict:
        result.update(status=status, reason_code=code, reason=message)
        return result

    if (
        isinstance(reprojection_threshold_px, (bool, str))
        or not isinstance(reprojection_threshold_px, (int, float))
        or not np.isfinite(reprojection_threshold_px)
        or reprojection_threshold_px <= 0
        or type(max_iterations) is not int or max_iterations < 1
        or type(seed) is not int or not 0 <= seed < 2**31
    ):
        return stop("error", "invalid_parameters", "Require a positive finite pixel tolerance, positive integer iterations, and a seed in [0, 2**31).")
    result["parameters"] = {
        "sift_max_features": 8000,
        "sift_contrast_threshold": 0.02,
        "descriptor_ratio_threshold": 0.75,
        "reprojection_threshold_target_px": float(reprojection_threshold_px),
        "max_iterations": max_iterations,
        "seed": seed,
        "pixel_scale_search_bounds": [MIN_PIXEL_SCALE, MAX_PIXEL_SCALE],
    }
    try:
        source_path = Path(src_path).expanduser().resolve()
        target_path = Path(tgt_path).expanduser().resolve()
        result.update(src_path=str(source_path), tgt_path=str(target_path))
        images = []
        for path, size_key in [(source_path, "source_size"), (target_path, "target_size")]:
            if not path.is_file():
                return stop("error", "image_read_failed", f"Image file does not exist: {path}")
            # Decode as the reviewed prototype did; coordinates refer to these
            # decoded pixels. Do not resize the inputs before feature matching.
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                return stop("error", "image_read_failed", f"Cannot decode image: {path}")
            result[size_key] = [int(image.shape[1]), int(image.shape[0])]
            images.append(image)
        if not hasattr(cv2, "SIFT_create"):
            return stop("error", "sift_unavailable", "This OpenCV installation does not provide SIFT_create.")
        a, b, distances, counts = _match_features(*images)
        result["matching"] = {
            **counts, "inlier_count": None, "inlier_ratio": None,
            "median_inlier_residual_target_px": None,
            "inlier_source_bounds_xyxy": None, "inlier_target_bounds_xyxy": None,
        }
        result["correspondences"] = [
            {"source_xy": x.tolist(), "target_xy": y.tolist(),
             "descriptor_distance": distance, "is_inlier": None, "residual_target_px": None}
            for x, y, distance in zip(a, b, distances)
        ]
        if len(a) < 3:
            return stop("unavailable", "insufficient_matches", "Fewer than three distinct matched point pairs; no transform estimated.")
        matrix = estimator(a, b, float(reprojection_threshold_px), max_iterations, seed)
        if matrix is None:
            return stop("unavailable", "no_supported_model", "No supported transform for this tool's model.")
        matrix = np.asarray(matrix, dtype=np.float64)
        if matrix.shape != (2, 3) or not np.isfinite(matrix).all():
            return stop("error", "invalid_estimator_result", "Estimator returned an invalid transform.")
        scale = float(np.hypot(matrix[0, 0], matrix[1, 0]))
        if not MIN_PIXEL_SCALE < scale < MAX_PIXEL_SCALE:
            return stop("unavailable", "scale_out_of_search_bounds", "Estimated pixel scale is outside the current search bounds.")
        errors = np.linalg.norm(a @ matrix[:, :2].T + matrix[:, 2] - b, axis=1)
        mask = errors < reprojection_threshold_px
        for match, error, is_inlier in zip(result["correspondences"], errors, mask):
            match.update(residual_target_px=float(error), is_inlier=bool(is_inlier))
        result["matching"].update(inlier_count=int(mask.sum()), inlier_ratio=float(mask.mean()))
        if mask.sum() < 3:
            return stop("unavailable", "insufficient_inliers", "Fewer than three matches support the estimated transform.")
        geometry = _geometry(matrix, result["source_size"], result["target_size"])
        if geometry["valid_overlap"]["target_area_fraction"] <= 0:
            return stop("unavailable", "no_valid_overlap", "Estimated transform has no source/target overlap.")
        result.update(geometry)
        result["matching"].update(
            median_inlier_residual_target_px=float(np.median(errors[mask])),
            inlier_source_bounds_xyxy=_bounds(a[mask]),
            inlier_target_bounds_xyxy=_bounds(b[mask]),
        )
        result["review_status"] = "pending"
        return stop("estimated", "supported_hypothesis", "A geometric hypothesis was estimated; its applicability across protected regions remains for the caller to review.")
    except (OSError, ValueError, TypeError, cv2.error) as error:
        return stop("error", "registration_error", str(error))


def registration_cli(estimate: Callable, description: str, argv: list[str] | None = None) -> int:
    """Each public module exposes its own CLI; results go to stdout only."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("src_path", help="Source image path")
    parser.add_argument("tgt_path", help="Candidate image path")
    parser.add_argument("--reprojection-threshold-px", type=float, default=5.0)
    parser.add_argument("--max-iterations", type=int, default=6000)
    parser.add_argument("--seed", type=int, default=20260913)
    args = parser.parse_args(argv)
    result = estimate(**vars(args))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return {"estimated": 0, "unavailable": 2, "error": 1}[result["status"]]
