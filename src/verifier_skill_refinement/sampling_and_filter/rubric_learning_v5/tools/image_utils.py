"""Image I/O + bbox coordinate conversion.

All bbox in v5 follow the [0, 1000] normalized integer format:
  bbox = [x_min, y_min, x_max, y_max]
  0 = top/left edge, 1000 = right/bottom edge
  MUST satisfy: 0 <= x_min < x_max <= 1000, same for y
"""
from __future__ import annotations
from pathlib import Path
from typing import Tuple, List

import numpy as np
from PIL import Image


BBox1000 = List[int]  # [x_min, y_min, x_max, y_max], values in [0, 1000]
BBoxPixel = List[int]  # same shape, values in image pixel coords


def read_image(path: str | Path) -> Image.Image:
    """Load image as PIL Image (RGB). Raises FileNotFoundError if missing."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"image not found: {p}")
    return Image.open(p).convert("RGB")


def get_image_size(path: str | Path) -> Tuple[int, int]:
    """Return (width, height) in pixels."""
    with Image.open(path) as img:
        return img.size


def read_image_np(path: str | Path) -> np.ndarray:
    """Load image as numpy array (H, W, 3) uint8, RGB."""
    return np.array(read_image(path))


def validate_bbox_1000(bbox: BBox1000) -> Tuple[bool, str]:
    """Check bbox_1000 format. Returns (is_valid, error_msg)."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return False, f"bbox must be list of 4 ints, got {bbox!r}"
    for v in bbox:
        if not isinstance(v, int) or v < 0 or v > 1000:
            return False, f"bbox value {v!r} not int in [0, 1000]"
    x_min, y_min, x_max, y_max = bbox
    if x_min >= x_max:
        return False, f"x_min ({x_min}) >= x_max ({x_max})"
    if y_min >= y_max:
        return False, f"y_min ({y_min}) >= y_max ({y_max})"
    if (x_max - x_min) < 20 or (y_max - y_min) < 20:
        return False, f"bbox too small: {x_max - x_min}x{y_max - y_min}, min 20x20"
    return True, ""


def bbox_1000_to_pixel(bbox_1000: BBox1000, image_w: int, image_h: int) -> BBoxPixel:
    """Convert [0,1000] integer bbox to pixel coords for a specific image.

    Args:
      bbox_1000: [x_min, y_min, x_max, y_max] in [0, 1000]
      image_w, image_h: target image pixel dimensions

    Returns:
      [x_min, y_min, x_max, y_max] in pixel coords, clipped to image bounds
    """
    ok, err = validate_bbox_1000(bbox_1000)
    if not ok:
        raise ValueError(f"invalid bbox_1000: {err}")
    x_min, y_min, x_max, y_max = bbox_1000
    return [
        max(0, min(image_w, int(round(x_min / 1000.0 * image_w)))),
        max(0, min(image_h, int(round(y_min / 1000.0 * image_h)))),
        max(0, min(image_w, int(round(x_max / 1000.0 * image_w)))),
        max(0, min(image_h, int(round(y_max / 1000.0 * image_h)))),
    ]


def pixel_to_bbox_1000(bbox_pixel: BBoxPixel, image_w: int, image_h: int) -> BBox1000:
    """Convert pixel bbox back to [0, 1000] normalized integer bbox.

    Rounds to nearest int; may produce bbox that fails validate_bbox_1000
    if the source rectangle is smaller than ~2% of the image.
    """
    x_min, y_min, x_max, y_max = bbox_pixel
    return [
        max(0, min(1000, int(round(x_min / image_w * 1000)))),
        max(0, min(1000, int(round(y_min / image_h * 1000)))),
        max(0, min(1000, int(round(x_max / image_w * 1000)))),
        max(0, min(1000, int(round(y_max / image_h * 1000)))),
    ]


def expand_bbox_pixel(
    bbox: BBoxPixel,
    image_w: int,
    image_h: int,
    pad_ratio: float = 0.30,
    min_half_pixels: int = 10,
) -> BBoxPixel:
    """Expand pixel bbox by pad_ratio of its OWN size (independent x/y), clipped
    to image bounds. Ensures minimum half-size for degenerate landmarks.

    Args:
      bbox: [x_min, y_min, x_max, y_max] in pixels
      pad_ratio: fraction of bbox width/height added on EACH side
      min_half_pixels: minimum half-width/height in pixels (fallback for tiny bboxes)
    """
    x_min, y_min, x_max, y_max = bbox
    w = x_max - x_min
    h = y_max - y_min
    pad_x = max(int(round(w * pad_ratio)), min_half_pixels // 2)
    pad_y = max(int(round(h * pad_ratio)), min_half_pixels // 2)
    return [
        max(0, x_min - pad_x),
        max(0, y_min - pad_y),
        min(image_w, x_max + pad_x),
        min(image_h, y_max + pad_y),
    ]


if __name__ == "__main__":
    # smoke tests
    ok, e = validate_bbox_1000([100, 200, 300, 400])
    assert ok, e
    ok, e = validate_bbox_1000([500, 500, 500, 600])
    assert not ok, "should reject x_min == x_max"
    ok, e = validate_bbox_1000([100, 100, 110, 110])
    assert not ok, "should reject too-small bbox"
    ok, e = validate_bbox_1000([0.5, 200, 300, 400])
    assert not ok, "should reject float"
    ok, e = validate_bbox_1000([-1, 200, 300, 400])
    assert not ok, "should reject negative"

    px = bbox_1000_to_pixel([100, 200, 300, 400], 1024, 512)
    assert px == [102, 102, 307, 205], f"unexpected pixel bbox: {px}"

    back = pixel_to_bbox_1000([102, 102, 307, 205], 1024, 512)
    assert back == [100, 199, 300, 400] or back == [100, 200, 300, 400], f"round-trip: {back}"

    exp = expand_bbox_pixel([200, 200, 300, 300], 1024, 768, pad_ratio=0.3)
    assert exp == [170, 170, 330, 330], f"expand: {exp}"

    exp = expand_bbox_pixel([500, 500, 502, 502], 1024, 768, pad_ratio=0.3, min_half_pixels=10)
    assert exp[2] - exp[0] >= 10, "min_half fallback"

    print("image_utils smoke OK")
