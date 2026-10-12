from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from rubric_learning_v7.tools.similarity_registration import estimate_similarity_registration
from rubric_learning_v7.tools.zoom_registration import _estimate_zoom, estimate_zoom_registration, main


@pytest.fixture
def textured_image(tmp_path):
    rng = np.random.default_rng(85)
    image = rng.integers(0, 256, (480, 640, 3), dtype=np.uint8)
    image = cv2.GaussianBlur(image, (5, 5), 0.9)
    for index in range(70):
        x, y = rng.integers([8, 8], [610, 450])
        color = tuple(int(v) for v in rng.integers(0, 256, 3))
        cv2.circle(image, (int(x), int(y)), int(rng.integers(3, 13)), color, 2)
    path = tmp_path / "source.png"
    assert cv2.imwrite(str(path), image)
    return path, image


@pytest.mark.parametrize("estimate", [estimate_zoom_registration, estimate_similarity_registration])
def test_recovers_known_crop_despite_local_edit(textured_image, tmp_path, estimate):
    source_path, source = textured_image
    target = cv2.resize(source[70:390, 120:440], (480, 480))
    target[120:190, 210:290] = (0, 0, 240)
    target_path = tmp_path / "target.png"
    assert cv2.imwrite(str(target_path), target)
    result = estimate(source_path, target_path)
    assert result["status"] == "estimated", result["reason"]
    assert result["review_status"] == "pending"
    np.testing.assert_allclose(result["source_region"]["bounds_xyxy"], [120, 70, 440, 390], atol=1.5)
    assert result["transform"]["pixel_scale"] == pytest.approx(1.5, abs=0.008)
    assert abs(result["transform"]["rotation_degrees_ccw"]) < 0.2
    assert result["matching"]["inlier_count"] >= 10
    assert "score" not in result and "quality_score" not in result
    json.dumps(result, allow_nan=False)


def test_similarity_recovers_rotation_and_reports_polygon(textured_image, tmp_path):
    source_path, source = textured_image
    expected = cv2.getRotationMatrix2D((320, 240), 18, 0.9)
    expected[:, 2] += [13, -7]
    target = cv2.warpAffine(source, expected, (640, 480))
    target_path = tmp_path / "rotated.png"
    assert cv2.imwrite(str(target_path), target)
    result = estimate_similarity_registration(source_path, target_path)
    assert result["status"] == "estimated", result["reason"]
    np.testing.assert_allclose(result["transform"]["matrix_source_to_target"], expected, atol=0.6)
    assert result["transform"]["rotation_degrees_ccw"] == pytest.approx(18, abs=0.2)
    polygon = np.array(result["source_region"]["polygon_xy"])
    # Inverting a rotated canvas gives a rotated footprint, not its bounding box.
    assert abs(polygon[1, 1] - polygon[0, 1]) > 20
    target_corners = polygon @ expected[:, :2].T + expected[:, 2]
    np.testing.assert_allclose(target_corners, [[0, 0], [640, 0], [640, 480], [0, 480]], atol=1)
    assert 0 < result["valid_overlap"]["target_area_fraction"] < 1


def test_zoom_ransac_rejects_outlier_matches():
    rng = np.random.default_rng(65)
    source = rng.uniform(0, 600, (120, 2))
    target = source * 1.8 + [-200, 35] + rng.normal(0, 0.1, source.shape)
    target[:45] = rng.uniform(-100, 1000, (45, 2))
    matrix = _estimate_zoom(source, target, 2, 3000, 16)
    np.testing.assert_allclose(matrix, [[1.8, 0, -200], [0, 1.8, 35]], atol=0.1)


@pytest.mark.parametrize("estimate", [estimate_zoom_registration, estimate_similarity_registration])
def test_no_features_returns_unavailable_not_identity(tmp_path, estimate):
    path = tmp_path / "blank.png"
    assert cv2.imwrite(str(path), np.zeros((96, 96, 3), np.uint8))
    result = estimate(path, path)
    assert result["status"] == "unavailable"
    assert result["reason_code"] == "insufficient_matches"
    assert result["transform"] is None and result["source_region"] is None
    assert result["matching"]["inlier_count"] is None


@pytest.mark.parametrize("estimate", [estimate_zoom_registration, estimate_similarity_registration])
def test_input_failure_has_no_transform(tmp_path, estimate):
    result = estimate(tmp_path / "missing.png", tmp_path / "other.png")
    assert result["status"] == "error"
    assert result["reason_code"] == "image_read_failed"
    assert result["transform"] is None


@pytest.mark.parametrize("kwargs", [{"reprojection_threshold_px": float("nan")}, {"max_iterations": 0}, {"seed": -1}])
def test_invalid_arguments_are_json_serializable_errors(kwargs):
    result = estimate_zoom_registration("missing.png", "missing.png", **kwargs)
    assert result["status"] == "error" and result["reason_code"] == "invalid_parameters"
    json.dumps(result, allow_nan=False)


def test_registration_cli_emits_error_json_and_nonzero_status(tmp_path, capsys):
    assert main([str(tmp_path / "missing.png"), str(tmp_path / "other.png")]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["tool"] == "zoom_registration" and result["status"] == "error"
