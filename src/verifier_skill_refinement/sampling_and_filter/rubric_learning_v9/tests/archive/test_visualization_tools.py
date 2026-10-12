from __future__ import annotations

import copy

import cv2
import numpy as np
import pytest

from rubric_learning_v7.tools.aligned_blend_50 import create_aligned_blend_50
from rubric_learning_v7.tools.blend_50 import create_blend_50, main as blend_cli
from rubric_learning_v7.tools.canny_black import create_canny_black
from rubric_learning_v7.tools.canny_overlay import create_canny_overlay
from rubric_learning_v7.tools.chroma_change import create_chroma_change
from rubric_learning_v7.tools.difference_heatmap import create_difference_heatmap
from rubric_learning_v7.tools.lightness_change import create_lightness_change


def _save(path, image):
    assert cv2.imwrite(str(path), image)
    return path


def test_identical_pair_has_zero_difference_and_shared_edges(tmp_path):
    source = np.full((80, 100, 3), 40, np.uint8)
    source[20:60, 25:75] = 210
    path = _save(tmp_path / "source.png", source)
    np.testing.assert_array_equal(create_blend_50(path, path), source)
    for create in [create_difference_heatmap, create_lightness_change, create_chroma_change]:
        assert not create(path, path).any()
    edges = create_canny_black(path, path)
    colors = set(map(tuple, edges.reshape(-1, 3)))
    assert colors == {(0, 0, 0), (255, 255, 255)}
    overlay = create_canny_overlay(path, path)
    np.testing.assert_array_equal(overlay[0, 0], [11, 11, 11])
    np.testing.assert_array_equal(overlay[edges[:, :, 0] > 0], 255)


def test_lightness_sign_and_color_change(tmp_path):
    source = _save(tmp_path / "source.png", np.full((20, 30, 3), 100, np.uint8))
    brighter = _save(tmp_path / "brighter.png", np.full((20, 30, 3), 160, np.uint8))
    darker = _save(tmp_path / "darker.png", np.full((20, 30, 3), 40, np.uint8))
    red = _save(tmp_path / "red.png", np.full((20, 30, 3), [0, 0, 255], np.uint8))
    light = create_lightness_change(source, brighter)[0, 0]
    dark = create_lightness_change(source, darker)[0, 0]
    assert light[2] > light[0] and dark[0] > dark[2]
    assert create_chroma_change(source, red).any()


def test_distinct_edges_keep_source_target_colors(tmp_path):
    source = np.zeros((80, 100, 3), np.uint8)
    target = source.copy()
    source[20:60, 10:30] = 255
    target[20:60, 60:80] = 255
    sp = _save(tmp_path / "source.png", source)
    tp = _save(tmp_path / "target.png", target)
    colors = set(map(tuple, create_canny_black(sp, tp).reshape(-1, 3)))
    assert (0, 0, 220) in colors and (200, 220, 0) in colors
    assert (255, 255, 255) not in colors


@pytest.mark.parametrize("create", [create_blend_50, create_difference_heatmap, create_lightness_change,
                                     create_chroma_change, create_canny_black, create_canny_overlay])
def test_raw_views_use_source_grid_without_registration(tmp_path, create):
    sp = _save(tmp_path / "source.png", np.full((32, 48, 3), 40, np.uint8))
    tp = _save(tmp_path / "target.png", np.full((64, 96, 3), 100, np.uint8))
    image = create(sp, tp)
    assert image.shape == (32, 48, 3) and image.dtype == np.uint8


@pytest.fixture
def registered_pair(tmp_path):
    source = np.full((16, 16, 3), [20, 80, 120], np.uint8)
    target = np.full((24, 24, 3), [100, 140, 200], np.uint8)
    sp = _save(tmp_path / "source.png", source)
    tp = _save(tmp_path / "target.png", target)
    registration = {
        "schema_version": 1, "status": "estimated", "model": "uniform_scale_translation",
        "src_path": str(sp), "tgt_path": str(tp), "source_size": [16, 16], "target_size": [24, 24],
        "transform": {"matrix_source_to_target": [[1, 0, 4], [0, 1, 2]]},
    }
    return sp, tp, registration


def test_aligned_blend_uses_transform_and_leaves_nonoverlap_undimmed(registered_pair):
    sp, tp, registration = registered_pair
    image = create_aligned_blend_50(sp, tp, registration=registration)
    assert image.shape == (24, 24, 3)
    np.testing.assert_array_equal(image[8, 8], [60, 110, 160])
    np.testing.assert_array_equal(image[0, 0], [100, 140, 200])
    np.testing.assert_array_equal(image[23, 23], [100, 140, 200])


@pytest.mark.parametrize("change", ["wrong_pair", "wrong_size", "unavailable", "shear", "unexpected_rotation"])
def test_aligned_blend_rejects_incompatible_registration(registered_pair, change):
    sp, tp, original = registered_pair
    r = copy.deepcopy(original)
    if change == "wrong_pair":
        r["src_path"] = str(tp)
    elif change == "wrong_size":
        r["source_size"] = [15, 16]
    elif change == "unavailable":
        r["status"] = "unavailable"
    elif change == "shear":
        r["transform"]["matrix_source_to_target"] = [[1, 0.2, 0], [0, 1, 0]]
    else:
        r["transform"]["matrix_source_to_target"] = [[0, 1, 0], [-1, 0, 16]]
    with pytest.raises(ValueError):
        create_aligned_blend_50(sp, tp, registration=r)


def test_aligned_blend_accepts_explicit_similarity_rotation(registered_pair):
    sp, tp, r = registered_pair
    r["model"] = "uniform_scale_rotation_translation"
    r["transform"]["matrix_source_to_target"] = [[0, 1, 0], [-1, 0, 16]]
    image = create_aligned_blend_50(sp, tp, registration=r)
    np.testing.assert_array_equal(image[8, 8], [60, 110, 160])


@pytest.mark.parametrize("model", [
    "face_landmark_uniform_scale_translation",
    "face_landmark_uniform_scale_rotation_translation",
])
def test_aligned_blend_accepts_face_landmark_registration_models(registered_pair, model):
    sp, tp, r = registered_pair
    r["model"] = model
    image = create_aligned_blend_50(sp, tp, registration=r)
    assert image.shape == (24, 24, 3)


def test_visual_cli_protects_input_and_emits_png(tmp_path, capsys):
    sp = _save(tmp_path / "source.png", np.full((12, 16, 3), 20, np.uint8))
    tp = _save(tmp_path / "target.png", np.full((12, 16, 3), 100, np.uint8))
    before = sp.read_bytes()
    assert blend_cli([str(sp), str(tp), str(sp), "--overwrite"]) == 1
    assert sp.read_bytes() == before
    output = tmp_path / "blend.png"
    assert blend_cli([str(sp), str(tp), str(output)]) == 0
    assert output.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    np.testing.assert_array_equal(cv2.imread(str(output)), 60)
