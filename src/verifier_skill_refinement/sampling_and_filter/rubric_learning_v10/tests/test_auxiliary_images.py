"""Six image algorithms, output files, reuse and CLI behavior."""
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator
from src.orchestrator.tools.blend import create_blend, main as blend_cli
from src.orchestrator.tools.canny_black import create_canny_black
from src.orchestrator.tools.canny_overlay import create_canny_overlay
from src.orchestrator.tools.chroma_change import create_chroma_change
from src.orchestrator.tools.difference_heatmap import create_difference_heatmap
from src.orchestrator.tools.lightness_change import create_lightness_change


def _save(path, image):
    assert cv2.imwrite(str(path), image)
    return path


def test_identical_pair_has_zero_difference_and_shared_edges(tmp_path):
    source = np.full((80, 100, 3), 40, np.uint8)
    source[20:60, 25:75] = 210
    path = _save(tmp_path / "source.png", source)
    np.testing.assert_array_equal(create_blend(path, path), source)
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


@pytest.mark.parametrize("create", [create_blend, create_difference_heatmap, create_lightness_change,
                                     create_chroma_change, create_canny_black, create_canny_overlay])
def test_raw_views_use_source_grid_without_registration(tmp_path, create):
    sp = _save(tmp_path / "source.png", np.full((32, 48, 3), 40, np.uint8))
    tp = _save(tmp_path / "target.png", np.full((64, 96, 3), 100, np.uint8))
    image = create(sp, tp)
    assert image.shape == (32, 48, 3) and image.dtype == np.uint8


def test_visual_cli_protects_input_and_emits_png(tmp_path):
    sp = _save(tmp_path / "source.png", np.full((12, 16, 3), 20, np.uint8))
    tp = _save(tmp_path / "target.png", np.full((12, 16, 3), 100, np.uint8))
    before = sp.read_bytes()
    assert blend_cli([str(sp), str(tp), str(sp), "--overwrite"]) == 1
    assert sp.read_bytes() == before
    output = tmp_path / "blend.png"
    assert blend_cli([str(sp), str(tp), str(output)]) == 0
    assert output.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    np.testing.assert_array_equal(cv2.imread(str(output)), 60)


EXPECTED_VIEWS = [
    "chroma_change", "overlay_brightness", "canny_overlay",
    "overlay_color", "diff_heatmap", "canny_black",
]


@pytest.fixture
def images(tmp_path):
    source = tmp_path / "source.png"
    target = tmp_path / "target.png"
    assert cv2.imwrite(str(source), np.full((64, 96, 3), (20, 90, 200), dtype=np.uint8))
    assert cv2.imwrite(str(target), np.full((80, 120, 3), (35, 110, 170), dtype=np.uint8))
    return source, target


@pytest.mark.parametrize("image_format,extension", [("jpeg", ".jpg"), ("png", ".png")])
def test_generates_six_real_auxiliary_files(images, tmp_path, image_format, extension):
    source, target = images
    output = tmp_path / "auxiliary"
    paths = AuxiliaryImageGenerator(str(source), str(target), output, image_format).generate_six_auxiliary_images()
    assert [Path(path).stem for path in paths] == EXPECTED_VIEWS
    assert all(Path(path).suffix == extension for path in paths)
    assert all(cv2.imread(path).shape == (64, 96, 3) for path in paths)


def test_existing_six_files_are_reused(images, tmp_path, monkeypatch):
    source, target = images
    generator = AuxiliaryImageGenerator(str(source), str(target), tmp_path / "auxiliary")
    paths = generator.generate_six_auxiliary_images()
    original = [(Path(path).stat().st_mtime_ns, Path(path).read_bytes()) for path in paths]
    tool = Mock(side_effect=AssertionError("existing images should not be regenerated"))
    monkeypatch.setattr(AuxiliaryImageGenerator, "_generate_auxiliary_image", tool)
    assert generator.generate_six_auxiliary_images() == paths
    assert original == [(Path(path).stat().st_mtime_ns, Path(path).read_bytes()) for path in paths]
    tool.assert_not_called()


def test_generation_failure_does_not_return_incomplete_paths(images, tmp_path, monkeypatch):
    source, target = images
    monkeypatch.setattr(AuxiliaryImageGenerator, "_generate_auxiliary_image", Mock(side_effect=RuntimeError("tool failed")))
    generator = AuxiliaryImageGenerator(str(source), str(target), tmp_path / "auxiliary")
    with pytest.raises(RuntimeError, match="tool failed"):
        generator.generate_six_auxiliary_images()
