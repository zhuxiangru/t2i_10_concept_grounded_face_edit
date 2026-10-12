"""Measure subject composition changes without pixel registration.

This tool is intentionally separate from feature-point registration.  It detects
the requested subject independently in the source and target images, then
reports normalized bounding-box measurements and target/source ratios.  It does
not decide whether a zoom or crop was authorized, and it never emits a quality
score.

The default ``face`` subject uses OpenCV's bundled frontal-face Haar cascade.
``person`` uses OpenCV's HOG people detector.  Both detectors are evidence
preparation only; callers must review the selected subject when more than one
detection is present.

Python:
    measure_composition_scale(source.png, target.png)

CLI:
    python -m rubric_learning_v7.tools.composition_scale SOURCE TARGET
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ._visualization_common import read_bgr


SCHEMA_VERSION = 1
_FACE_CASCADE = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
_EYE_CASCADE = cv2.data.haarcascades + "haarcascade_eye.xml"
_SMILE_CASCADE = cv2.data.haarcascades + "haarcascade_smile.xml"

# Upgrade note: the bundled cascades are deliberately dependency-free, but
# they can be weak on occluded, profile, or highly stylized faces.  If the
# support facts below remain unstable on representative samples, consider
# adding an explicit YuNet or MediaPipe backend.  Keep the current JSON schema
# and make the backend selectable; do not silently download or switch models.


def _xywh_to_record(box: tuple[int, int, int, int], width: int, height: int,
                    *, detector: str, weight: float | None = None) -> dict[str, Any]:
    x, y, w, h = (int(v) for v in box)
    x2, y2 = x + w, y + h
    record: dict[str, Any] = {
        "bbox_xyxy": [x, y, x2, y2],
        "bbox_normalized_xyxy": [x / width, y / height, x2 / width, y2 / height],
        "width_fraction": w / width,
        "height_fraction": h / height,
        "area_fraction": (w * h) / (width * height),
        "center_normalized_xy": [(x + w / 2) / width, (y + h / 2) / height],
        "touches_frame": {
            "left": x <= 0,
            "top": y <= 0,
            "right": x2 >= width,
            "bottom": y2 >= height,
        },
        "detector": detector,
    }
    if weight is not None:
        record["detector_weight"] = float(weight)
    return record


def _dedupe_boxes(boxes: list[tuple[int, int, int, int]], iou_threshold: float = 0.5) -> list[tuple[int, int, int, int]]:
    """Remove duplicate overlapping detector boxes, largest first."""
    ordered = sorted(boxes, key=lambda b: b[2] * b[3], reverse=True)
    kept: list[tuple[int, int, int, int]] = []
    for candidate in ordered:
        x, y, w, h = candidate
        ca = float(w * h)
        duplicate = False
        for ox, oy, ow, oh in kept:
            ix = max(0, min(x + w, ox + ow) - max(x, ox))
            iy = max(0, min(y + h, oy + oh) - max(y, oy))
            inter = ix * iy
            union = ca + ow * oh - inter
            if union > 0 and inter / union >= iou_threshold:
                duplicate = True
                break
        if not duplicate:
            kept.append(candidate)
    return kept


def _detect_faces(image: np.ndarray, *, scale_factor: float, min_neighbors: int,
                  min_size_px: int) -> list[dict[str, Any]]:
    cascade = cv2.CascadeClassifier(_FACE_CASCADE)
    if cascade.empty():
        raise RuntimeError(f"Cannot load OpenCV face cascade: {_FACE_CASCADE}")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    boxes = cascade.detectMultiScale(
        gray,
        scaleFactor=scale_factor,
        minNeighbors=min_neighbors,
        minSize=(min_size_px, min_size_px),
    )
    height, width = image.shape[:2]
    unique = _dedupe_boxes([tuple(int(v) for v in box) for box in boxes])
    haar_records = [_xywh_to_record(box, width, height, detector="opencv_haar_face") for box in unique]

    # A frontal-face cascade can mistake a hat or another high-contrast object
    # for a face.  When a pair of eyes is available, use it as an independent
    # support signal and discard low-skin-support Haar boxes.  If eye detection
    # is unavailable (small, profile or monochrome faces), retain the Haar
    # hypotheses and expose the ambiguity through review_status.
    eye_records = _detect_eye_pair_faces(image, min_size_px=max(10, min_size_px // 2))
    if eye_records:
        ycrcb = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
        supported = []
        for record in haar_records:
            x1, y1, x2, y2 = record["bbox_xyxy"]
            patch = ycrcb[y1:y2, x1:x2]
            if patch.size:
                skin = ((patch[:, :, 0] >= 30) & (patch[:, :, 1] >= 125)
                        & (patch[:, :, 1] <= 200) & (patch[:, :, 2] >= 70)
                        & (patch[:, :, 2] <= 150))
                record["skin_support_fraction"] = float(skin.mean())
                if record["skin_support_fraction"] >= 0.12:
                    supported.append(record)
        records = _merge_face_records(eye_records, supported)
    else:
        records = haar_records

    # Keep these facts on every returned face hypothesis.  They are useful for
    # review and for future filtering, but they are deliberately not turned
    # into an automatic pass/fail decision: a hat, mask, profile pose, or
    # stylized rendering can hide an otherwise valid feature.  If this support
    # remains unreliable on real samples, consider a selectable YuNet or
    # MediaPipe backend rather than adding more brittle cascade thresholds.
    for record in records:
        try:
            record["feature_support"] = _face_support(image, record)
        except (cv2.error, ValueError, TypeError, RuntimeError) as error:
            # Geometry can still be useful when this optional support pass
            # fails, but the failure remains explicit for the reviewer.
            record["feature_support"] = {
                "status": "error",
                "reason": str(error),
            }
    return records


def _detect_eye_pair_faces(image: np.ndarray, *, min_size_px: int) -> list[dict[str, Any]]:
    cascade = cv2.CascadeClassifier(_EYE_CASCADE)
    if cascade.empty():
        return []
    gray = cv2.equalizeHist(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
    boxes = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5,
                                     minSize=(min_size_px, min_size_px))
    eyes = [tuple(int(v) for v in box) for box in boxes]
    height, width = image.shape[:2]
    candidates: list[dict[str, Any]] = []
    for index, first in enumerate(eyes):
        x, y, w, h = first
        cx, cy = x + w / 2, y + h / 2
        for second in eyes[index + 1:]:
            ox, oy, ow, oh = second
            ocx, ocy = ox + ow / 2, oy + oh / 2
            dx, dy = abs(ocx - cx), abs(ocy - cy)
            distance = float(np.hypot(dx, dy))
            size_ratio = max(w, ow) / max(1.0, min(w, ow))
            if (dx < 20 or dy > max(25.0, 0.55 * dx)
                    or distance > 0.35 * min(width, height)
                    or not 0.4 <= size_ratio <= 2.5):
                continue
            left = max(0, int(round(min(cx, ocx) - 0.9 * dx)))
            right = min(width, int(round(max(cx, ocx) + 0.9 * dx)))
            top = max(0, int(round(min(cy, ocy) - 1.1 * dx)))
            bottom = min(height, int(round(max(cy, ocy) + 1.3 * dx)))
            if right - left < min_size_px or bottom - top < min_size_px:
                continue
            if (right - left) > 0.5 * width or (bottom - top) > 0.5 * height:
                continue
            record = _xywh_to_record((left, top, right - left, bottom - top), width, height,
                                     detector="opencv_eye_pair_face")
            record["support_eye_boxes_xyxy"] = [[x, y, x + w, y + h], [ox, oy, ox + ow, oy + oh]]
            record["support_eye_distance_px"] = distance
            candidates.append(record)
    candidates.sort(key=lambda item: item["area_fraction"], reverse=True)
    return _merge_face_records(candidates, [])


def _merge_face_records(primary: list[dict[str, Any]], secondary: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge records while preferring independent eye-pair support."""
    records = list(primary)
    for candidate in secondary:
        cx = (candidate["bbox_xyxy"][0] + candidate["bbox_xyxy"][2]) / 2
        cy = (candidate["bbox_xyxy"][1] + candidate["bbox_xyxy"][3]) / 2
        cw = candidate["bbox_xyxy"][2] - candidate["bbox_xyxy"][0]
        ch = candidate["bbox_xyxy"][3] - candidate["bbox_xyxy"][1]
        overlaps = False
        for existing in records:
            ex1, ey1, ex2, ey2 = existing["bbox_xyxy"]
            ix = max(0, min(candidate["bbox_xyxy"][2], ex2) - max(candidate["bbox_xyxy"][0], ex1))
            iy = max(0, min(candidate["bbox_xyxy"][3], ey2) - max(candidate["bbox_xyxy"][1], ey1))
            inter = ix * iy
            union = cw * ch + (ex2 - ex1) * (ey2 - ey1) - inter
            if union and inter / union >= 0.3:
                overlaps = True
                break
        if not overlaps:
            records.append(candidate)
    records.sort(key=lambda item: item["area_fraction"], reverse=True)
    return records


def _face_support(image: np.ndarray, record: dict[str, Any]) -> dict[str, Any]:
    """Collect independent face-support facts without making a quality verdict.

    Missing nose/eye/mouth evidence can be caused by occlusion, pose, or image
    style.  The fields therefore remain observations and hints, not mandatory
    gates.  A future YuNet/MediaPipe backend can populate the same fields with
    stronger landmarks.
    """
    height, width = image.shape[:2]
    x1, y1, x2, y2 = (int(v) for v in record["bbox_xyxy"])
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(width, x2), min(height, y2)
    crop = image[y1:y2, x1:x2]
    if crop.size == 0:
        return {"status": "unavailable", "reason": "empty_face_crop"}
    ch, cw = crop.shape[:2]
    gray = cv2.equalizeHist(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY))

    eye_boxes = record.get("support_eye_boxes_xyxy", [])
    if not eye_boxes:
        eye_cascade = cv2.CascadeClassifier(_EYE_CASCADE)
        detected = eye_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5,
            minSize=(max(8, cw // 10), max(8, ch // 10)),
        ) if not eye_cascade.empty() else ()
        eye_boxes = [[int(x1 + bx), int(y1 + by), int(x1 + bx + bw), int(y1 + by + bh)]
                     for bx, by, bw, bh in detected
                     if by + bh <= int(ch * 0.7)]
    mouth_cascade = cv2.CascadeClassifier(_SMILE_CASCADE)
    mouth_boxes = ()
    if not mouth_cascade.empty():
        lower_y = int(ch * 0.4)
        lower = gray[lower_y:]
        detected = mouth_cascade.detectMultiScale(
            lower, scaleFactor=1.1, minNeighbors=30,
            minSize=(max(10, cw // 6), max(8, ch // 12)),
        )
        mouth_boxes = [
            [int(x1 + bx), int(y1 + lower_y + by), int(x1 + bx + bw),
             int(y1 + lower_y + by + bh)]
            for bx, by, bw, bh in detected
            if 0.15 * cw <= bw <= 0.9 * cw and by >= 0
        ]

    ycrcb = cv2.cvtColor(crop, cv2.COLOR_BGR2YCrCb)
    skin = ((ycrcb[:, :, 0] >= 30) & (ycrcb[:, :, 1] >= 125)
            & (ycrcb[:, :, 1] <= 200) & (ycrcb[:, :, 2] >= 70)
            & (ycrcb[:, :, 2] <= 150))
    top_fraction = float(skin[:max(1, int(ch * 0.35))].mean())
    bottom_fraction = float(skin[int(ch * 0.55):].mean())
    edges = cv2.Canny(gray, 40, 120) > 0
    ring = max(1, min(cw, ch) // 12)
    boundary = np.zeros_like(edges)
    boundary[:ring] = True
    boundary[-ring:] = True
    boundary[:, :ring] = True
    boundary[:, -ring:] = True
    return {
        "status": "observed",
        "eyes": {
            "detected": bool(len(eye_boxes) >= 2 or record.get("detector") == "opencv_eye_pair_face"),
            "count": len(eye_boxes),
            "method": "opencv_eye_pair_or_eye_cascade",
            "boxes_xyxy": eye_boxes,
        },
        "nose": {
            "detected": None,
            "available": False,
            "method": "no_bundled_nose_detector",
        },
        "mouth": {
            "detected": bool(mouth_boxes),
            "count": len(mouth_boxes),
            "method": "opencv_smile_cascade",
            "boxes_xyxy": mouth_boxes,
        },
        "face_edge": {
            "available": True,
            "edge_fraction": float(edges.mean()),
            "boundary_edge_fraction": float(edges[boundary].mean()) if boundary.any() else 0.0,
        },
        "skin_region": {
            "available": True,
            "fraction": float(skin.mean()),
            "top_fraction": top_fraction,
            "bottom_fraction": bottom_fraction,
        },
        "occlusion_hints": {
            "top_possible": bool(top_fraction < 0.12 and bottom_fraction > 0.25),
            "reason": "top face region has less skin support than lower region" if top_fraction < 0.12 and bottom_fraction > 0.25 else "",
        },
    }


def _detect_people(image: np.ndarray, *, win_stride: int, scale: float,
                   score_threshold: float) -> list[dict[str, Any]]:
    hog = cv2.HOGDescriptor()
    hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
    boxes, weights = hog.detectMultiScale(
        image,
        winStride=(win_stride, win_stride),
        padding=(8, 8),
        scale=scale,
    )
    height, width = image.shape[:2]
    records = []
    for box, weight in zip(boxes, weights):
        score = float(weight)
        if score >= score_threshold:
            records.append(_xywh_to_record(tuple(int(v) for v in box), width, height,
                                            detector="opencv_hog_person", weight=score))
    records.sort(key=lambda item: item["area_fraction"], reverse=True)
    return records


def _compare_boxes(source: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """Return measurements only; no thresholded quality interpretation."""
    return {
        "width_ratio_target_over_source": target["width_fraction"] / max(source["width_fraction"], 1e-12),
        "height_ratio_target_over_source": target["height_fraction"] / max(source["height_fraction"], 1e-12),
        "area_ratio_target_over_source": target["area_fraction"] / max(source["area_fraction"], 1e-12),
        "center_delta_normalized_xy": [
            target["center_normalized_xy"][0] - source["center_normalized_xy"][0],
            target["center_normalized_xy"][1] - source["center_normalized_xy"][1],
        ],
        "source_touches_frame": source["touches_frame"],
        "target_touches_frame": target["touches_frame"],
    }


def _detect(image: np.ndarray, subject: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    if subject == "face":
        return _detect_faces(image, **params)
    if subject == "person":
        return _detect_people(image, **params)
    raise ValueError("subject must be 'face' or 'person'")


def measure_composition_scale(
    src_path: str | Path,
    tgt_path: str | Path,
    *,
    subject: str = "face",
    scale_factor: float = 1.1,
    min_neighbors: int = 5,
    min_size_px: int = 30,
    win_stride: int = 8,
    person_scale: float = 1.05,
    person_score_threshold: float = 0.0,
) -> dict[str, Any]:
    """Measure independently detected subject size and position in two images.

    ``status=estimated`` means both images contain at least one detection and a
    provisional primary detection was selected.  When multiple detections are
    present, the largest box is reported as ``primary`` and
    ``review_status=needs_subject_binding``; this is not an automatic identity
    match.  ``measurements`` are geometric facts, not quality scores.
    """
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "tool": "composition_scale",
        "subject": subject,
        "status": "error",
        "reason_code": None,
        "reason": "",
        "src_path": str(src_path),
        "tgt_path": str(tgt_path),
        "source_size": None,
        "target_size": None,
        "parameters": None,
        "source_detections": [],
        "target_detections": [],
        "primary_source": None,
        "primary_target": None,
        "measurements": None,
        "review_status": None,
    }

    def stop(status: str, code: str, message: str) -> dict[str, Any]:
        result.update(status=status, reason_code=code, reason=message)
        return result

    if subject not in {"face", "person"}:
        return stop("error", "invalid_subject", "subject must be 'face' or 'person'")
    if not isinstance(scale_factor, (int, float)) or isinstance(scale_factor, bool) or not np.isfinite(scale_factor) or scale_factor <= 1:
        return stop("error", "invalid_parameters", "scale_factor must be finite and greater than 1")
    if type(min_neighbors) is not int or min_neighbors < 0 or type(min_size_px) is not int or min_size_px < 1:
        return stop("error", "invalid_parameters", "min_neighbors must be non-negative and min_size_px positive integers")
    if type(win_stride) is not int or win_stride < 1 or not isinstance(person_scale, (int, float)) or person_scale <= 1:
        return stop("error", "invalid_parameters", "win_stride must be positive and person_scale greater than 1")

    try:
        source = read_bgr(src_path)
        target = read_bgr(tgt_path)
        result["src_path"] = str(Path(src_path).expanduser().resolve())
        result["tgt_path"] = str(Path(tgt_path).expanduser().resolve())
        result["source_size"] = [int(source.shape[1]), int(source.shape[0])]
        result["target_size"] = [int(target.shape[1]), int(target.shape[0])]
        if subject == "face":
            params = {"scale_factor": float(scale_factor), "min_neighbors": min_neighbors, "min_size_px": min_size_px}
        else:
            params = {"win_stride": win_stride, "scale": float(person_scale), "score_threshold": float(person_score_threshold)}
        result["parameters"] = params
        source_detections = _detect(source, subject, params)
        target_detections = _detect(target, subject, params)
        result["source_detections"] = source_detections
        result["target_detections"] = target_detections
        if not source_detections or not target_detections:
            return stop("unavailable", "subject_not_detected", "A usable subject detection is missing from the source or target image.")
        source_primary = source_detections[0]
        target_primary = target_detections[0]
        result["primary_source"] = source_primary
        result["primary_target"] = target_primary
        result["measurements"] = _compare_boxes(source_primary, target_primary)
        if len(source_detections) > 1 or len(target_detections) > 1:
            result["review_status"] = "needs_subject_binding"
            return stop("estimated", "provisional_primary_detection", "Measurements use the largest detection; subject identity needs review.")
        result["review_status"] = "pending"
        return stop("estimated", "one_subject_detection_each", "Both images contain one provisional subject detection; review semantic correspondence.")
    except (OSError, ValueError, TypeError, RuntimeError, cv2.error) as error:
        return stop("error", "composition_measurement_error", str(error))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src_path", help="Source image path")
    parser.add_argument("tgt_path", help="Candidate image path")
    parser.add_argument("--subject", choices=["face", "person"], default="face")
    parser.add_argument("--scale-factor", type=float, default=1.1)
    parser.add_argument("--min-neighbors", type=int, default=5)
    parser.add_argument("--min-size-px", type=int, default=30)
    parser.add_argument("--win-stride", type=int, default=8)
    parser.add_argument("--person-scale", type=float, default=1.05)
    parser.add_argument("--person-score-threshold", type=float, default=0.0)
    args = parser.parse_args(argv)
    result = measure_composition_scale(**vars(args))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return {"estimated": 0, "unavailable": 2, "error": 1}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
