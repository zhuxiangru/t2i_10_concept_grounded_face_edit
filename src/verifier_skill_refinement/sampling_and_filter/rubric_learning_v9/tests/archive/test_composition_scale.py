from __future__ import annotations

import cv2
import numpy as np
import pytest

from rubric_learning_v7.tools.composition_scale import (
    _FACE_CASCADE,
    _compare_boxes,
    _detect_faces,
    _face_support,
    _merge_face_records,
    main,
    measure_composition_scale,
)


def _save(path, image):
    assert cv2.imwrite(str(path), image)
    return path


def test_compare_boxes_returns_measurements_without_quality_verdict():
    source = {
        "width_fraction": 0.2,
        "height_fraction": 0.3,
        "area_fraction": 0.06,
        "center_normalized_xy": [0.4, 0.5],
        "touches_frame": {"left": False},
    }
    target = {
        "width_fraction": 0.4,
        "height_fraction": 0.6,
        "area_fraction": 0.24,
        "center_normalized_xy": [0.5, 0.45],
        "touches_frame": {"left": True},
    }
    result = _compare_boxes(source, target)
    assert result["width_ratio_target_over_source"] == 2.0
    assert result["height_ratio_target_over_source"] == 2.0
    assert result["area_ratio_target_over_source"] == 4.0
    assert result["center_delta_normalized_xy"] == pytest.approx([0.1, -0.05])
    assert "score" not in result and "pass" not in result


def test_blank_pair_is_unavailable_without_identity_fallback(tmp_path):
    source = _save(tmp_path / "source.png", np.zeros((100, 100, 3), np.uint8))
    target = _save(tmp_path / "target.png", np.zeros((100, 100, 3), np.uint8))
    result = measure_composition_scale(source, target)
    assert result["status"] == "unavailable"
    assert result["reason_code"] == "subject_not_detected"
    assert result["measurements"] is None
    assert result["primary_source"] is None


def test_invalid_subject_is_an_error(tmp_path):
    source = _save(tmp_path / "source.png", np.zeros((20, 20, 3), np.uint8))
    result = measure_composition_scale(source, source, subject="object")
    assert result["status"] == "error"
    assert result["reason_code"] == "invalid_subject"


def test_cli_returns_unavailable_exit_code_for_blank_pair(tmp_path, capsys):
    source = _save(tmp_path / "source.png", np.zeros((100, 100, 3), np.uint8))
    target = _save(tmp_path / "target.png", np.zeros((100, 100, 3), np.uint8))
    assert main([str(source), str(target)]) == 2
    assert '"status": "unavailable"' in capsys.readouterr().out


def test_eye_pair_support_is_preferred_over_overlapping_haar_box():
    eye = {"detector": "opencv_eye_pair_face", "bbox_xyxy": [100, 100, 300, 300], "area_fraction": 0.04}
    haar = {"detector": "opencv_haar_face", "bbox_xyxy": [110, 110, 290, 290], "area_fraction": 0.031}
    merged = _merge_face_records([eye], [haar])
    assert len(merged) == 1
    assert merged[0]["detector"] == "opencv_eye_pair_face"


def test_face_support_is_observational_and_has_explicit_unavailable_nose():
    image = np.zeros((80, 100, 3), np.uint8)
    support = _face_support(image, {"bbox_xyxy": [10, 20, 70, 75]})
    assert support["status"] == "observed"
    assert {"eyes", "nose", "mouth", "face_edge", "skin_region", "occlusion_hints"} <= set(support)
    assert support["nose"] == {
        "detected": None,
        "available": False,
        "method": "no_bundled_nose_detector",
    }
    # Absence of a feature is evidence for review, not a numeric quality score.
    assert "score" not in support


def test_face_support_empty_crop_is_explicitly_unavailable():
    image = np.zeros((40, 40, 3), np.uint8)
    support = _face_support(image, {"bbox_xyxy": [40, 40, 40, 40]})
    assert support == {"status": "unavailable", "reason": "empty_face_crop"}


def test_face_detection_attaches_support_to_each_returned_hypothesis(monkeypatch):
    class FakeCascade:
        def __init__(self, path):
            self.path = path

        def empty(self):
            return False

        def detectMultiScale(self, image, **kwargs):
            if self.path == _FACE_CASCADE:
                return np.array([[5, 5, 30, 30]], dtype=np.int32)
            return ()

    monkeypatch.setattr(cv2, "CascadeClassifier", FakeCascade)
    monkeypatch.setattr(
        "rubric_learning_v7.tools.composition_scale._detect_eye_pair_faces",
        lambda image, min_size_px: [],
    )
    monkeypatch.setattr(
        "rubric_learning_v7.tools.composition_scale._face_support",
        lambda image, record: {"status": "observed", "marker": "support"},
    )
    records = _detect_faces(np.zeros((80, 100, 3), np.uint8), scale_factor=1.1,
                            min_neighbors=5, min_size_px=10)
    assert records[0]["feature_support"] == {"status": "observed", "marker": "support"}


def test_face_support_failure_stays_explicit_without_discarding_geometry(monkeypatch):
    class FakeCascade:
        def __init__(self, path):
            self.path = path

        def empty(self):
            return False

        def detectMultiScale(self, image, **kwargs):
            return np.array([[5, 5, 30, 30]], dtype=np.int32) if self.path == _FACE_CASCADE else ()

    monkeypatch.setattr(cv2, "CascadeClassifier", FakeCascade)
    monkeypatch.setattr(
        "rubric_learning_v7.tools.composition_scale._detect_eye_pair_faces",
        lambda image, min_size_px: [],
    )
    def fail_support(image, record):
        raise cv2.error("optional support unavailable")
    monkeypatch.setattr("rubric_learning_v7.tools.composition_scale._face_support", fail_support)
    records = _detect_faces(np.zeros((80, 100, 3), np.uint8), scale_factor=1.1,
                            min_neighbors=5, min_size_px=10)
    assert records[0]["bbox_xyxy"] == [5, 5, 35, 35]
    assert records[0]["feature_support"]["status"] == "error"
