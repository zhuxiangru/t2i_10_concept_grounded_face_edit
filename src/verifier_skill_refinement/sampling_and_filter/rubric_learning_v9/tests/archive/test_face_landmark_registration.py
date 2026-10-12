from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from rubric_learning_v7.tools.face_landmark_registration import (
    LANDMARK_NAMES,
    _detect_yunet,
    _estimate_landmark_zoom,
    estimate_face_landmark_registration,
)


def _save(path, image):
    assert cv2.imwrite(str(path), image)
    return path


def _record(points, width=500, height=500):
    points = np.asarray(points, dtype=float)
    x1, y1 = points.min(axis=0) - 25
    x2, y2 = points.max(axis=0) + 25
    return {
        "bbox_xyxy": [int(x1), int(y1), int(x2), int(y2)],
        "bbox_normalized_xyxy": [x1 / width, y1 / height, x2 / width, y2 / height],
        "width_fraction": (x2 - x1) / width,
        "height_fraction": (y2 - y1) / height,
        "area_fraction": ((x2 - x1) * (y2 - y1)) / (width * height),
        "center_normalized_xy": [((x1 + x2) / 2) / width, ((y1 + y2) / 2) / height],
        "touches_frame": {"left": False, "top": False, "right": False, "bottom": False},
        "detector": "opencv_yunet",
        "detection_score": 0.99,
        "landmark_names": list(LANDMARK_NAMES),
        "landmarks_xy": points.tolist(),
        "landmarks_normalized_xy": (points / [width, height]).tolist(),
    }


def test_missing_model_is_unavailable_without_transform(tmp_path):
    source = _save(tmp_path / "source.png", np.zeros((500, 500, 3), np.uint8))
    target = _save(tmp_path / "target.png", np.zeros((500, 500, 3), np.uint8))
    result = estimate_face_landmark_registration(source, target, model_path=tmp_path / "missing.onnx")
    assert result["status"] == "unavailable"
    assert result["reason_code"] == "model_not_found"
    assert result["transform"] is None
    json.dumps(result, allow_nan=False)


def test_yunet_landmarks_estimate_zoom_without_quality_score(monkeypatch, tmp_path):
    source = _save(tmp_path / "source.png", np.zeros((500, 500, 3), np.uint8))
    target = _save(tmp_path / "target.png", np.zeros((500, 500, 3), np.uint8))
    model = tmp_path / "model.onnx"
    model.write_bytes(b"test-placeholder")
    points = np.array([[180, 180], [260, 180], [220, 220], [195, 255], [245, 255]], dtype=float)
    transformed = points * 1.4 + [35, 25]
    # The detector is called once for each image; return source then target.
    calls = iter([[_record(points)], [_record(transformed)]])
    monkeypatch.setattr(
        "rubric_learning_v7.tools.face_landmark_registration._detect_yunet",
        lambda image, **kwargs: next(calls),
    )
    result = estimate_face_landmark_registration(source, target, model_path=model, mode="zoom")
    assert result["status"] == "estimated", result["reason"]
    assert result["model"] == "face_landmark_uniform_scale_translation"
    assert result["transform"]["pixel_scale"] == pytest.approx(1.4, abs=0.02)
    assert result["matching"]["inlier_count"] == 5
    assert "score" not in result and "quality_score" not in result


def test_yunet_landmarks_estimate_similarity_with_rotation(monkeypatch, tmp_path):
    source = _save(tmp_path / "source.png", np.zeros((500, 500, 3), np.uint8))
    target = _save(tmp_path / "target.png", np.zeros((500, 500, 3), np.uint8))
    model = tmp_path / "model.onnx"
    model.write_bytes(b"test-placeholder")
    points = np.array([[180, 180], [260, 180], [220, 220], [195, 255], [245, 255]], dtype=float)
    expected = cv2.getRotationMatrix2D((220, 220), 12, 1.25)
    expected[:, 2] += [80, 35]
    transformed = points @ expected[:, :2].T + expected[:, 2]
    calls = iter([[_record(points)], [_record(transformed)]])
    monkeypatch.setattr(
        "rubric_learning_v7.tools.face_landmark_registration._detect_yunet",
        lambda image, **kwargs: next(calls),
    )
    result = estimate_face_landmark_registration(source, target, model_path=model, mode="similarity")
    assert result["status"] == "estimated", result["reason"]
    assert result["model"] == "face_landmark_uniform_scale_rotation_translation"
    assert result["transform"]["pixel_scale"] == pytest.approx(1.25, abs=0.03)
    assert result["matching"]["inlier_count"] >= 3


def test_landmark_zoom_does_not_apply_sift_35_pixel_pair_limit():
    source = np.array([[20, 20], [30, 20], [25, 25], [22, 30], [28, 30]], dtype=float)
    target = source * 1.5 + [10, 12]
    matrix, mask = _estimate_landmark_zoom(source, target, threshold=1.0, max_iterations=1)
    assert matrix is not None and mask is not None and mask.sum() == 5
    assert matrix[0, 0] == pytest.approx(1.5, abs=1e-6)


def test_yunet_row_parsing_keeps_landmarks_before_confidence(monkeypatch, tmp_path):
    model = tmp_path / "model.onnx"
    model.write_bytes(b"test-placeholder")

    class FakeDetector:
        def detect(self, image):
            row = np.array([[10, 12, 40, 50, 20, 25, 40, 25, 30, 36,
                             22, 48, 38, 48, 0.97]], dtype=np.float32)
            return 1, row

    monkeypatch.setattr(
        "rubric_learning_v7.tools.face_landmark_registration._create_detector",
        lambda *args, **kwargs: FakeDetector(),
    )
    records = _detect_yunet(
        np.zeros((100, 120, 3), np.uint8), model_path=model,
        score_threshold=0.9, nms_threshold=0.3, top_k=5000,
    )
    assert records[0]["detection_score"] == pytest.approx(0.97)
    assert records[0]["landmarks_xy"] == [[20, 25], [40, 25], [30, 36], [22, 48], [38, 48]]
