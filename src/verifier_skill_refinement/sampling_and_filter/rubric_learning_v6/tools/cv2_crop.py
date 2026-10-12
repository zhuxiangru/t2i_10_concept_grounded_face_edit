"""bbox_1000 → cropped PIL image, with optional relative padding.

Cropping strategy:
1. Convert bbox_1000 to pixel coords for the specific image.
2. Optionally expand by pad_ratio of the ROI's own width/height (independent
   x/y — small ROIs get small pads, large ROIs get large pads).
3. Save temporary crop file to disk for MLLM upload, or return PIL image
   in-memory for direct measurement.
"""
from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Optional

from PIL import Image

from .image_utils import (
    BBox1000, BBoxPixel,
    read_image, get_image_size, bbox_1000_to_pixel, expand_bbox_pixel,
    validate_bbox_1000,
)


def crop_by_bbox_1000(
    image_path: str | Path,
    bbox_1000: BBox1000,
    pad_ratio: float = 0.30,
    min_half_pixels: int = 10,
) -> Image.Image:
    """Crop image by bbox_1000 with adaptive padding.

    Args:
      image_path: path to source image
      bbox_1000: [x_min, y_min, x_max, y_max] in [0, 1000] integer
      pad_ratio: fraction of ROI size to pad on each side (default 30%)
      min_half_pixels: minimum half-width/height in pixels (protects tiny ROIs)

    Returns:
      Cropped PIL Image (RGB)
    """
    ok, err = validate_bbox_1000(bbox_1000)
    if not ok:
        raise ValueError(f"crop_by_bbox_1000: {err}")

    w, h = get_image_size(image_path)
    bbox_px = bbox_1000_to_pixel(bbox_1000, w, h)
    bbox_padded = expand_bbox_pixel(bbox_px, w, h, pad_ratio, min_half_pixels)

    img = read_image(image_path)
    return img.crop(tuple(bbox_padded))

# v5 P6.26 (2026-08-03): align_crop_scale 已删 — A2抗噪证有害-4.3(等比缩tgt→丢细节→漏检FN)。
# 删前备份见 snapshots/p6_26_before_del_resize_auth_20260803/tools/cv2_crop.py


def save_crop_temp(
    image_path: str | Path,
    bbox_1000: BBox1000,
    pad_ratio: float = 0.30,
    fmt: str = "PNG",
) -> str:
    """Crop and save to a temp file. Returns temp file path (str).

    Caller is responsible for cleanup. Use for uploading to MLLM which needs
    a file path.
    """
    crop = crop_by_bbox_1000(image_path, bbox_1000, pad_ratio)
    suffix = f".{fmt.lower()}"
    fd, tmp_path = tempfile.mkstemp(suffix=suffix, prefix="v5_crop_")
    import os
    os.close(fd)
    crop.save(tmp_path, format=fmt)
    return tmp_path


def crop_pair_by_bbox_1000(
    src_path: str | Path,
    tgt_path: str | Path,
    bbox_1000: BBox1000,
    pad_ratio: float = 0.30,
) -> tuple[Image.Image, Image.Image]:
    """Crop the SAME bbox_1000 from both src and tgt (returns in-memory PIL).

    Since bbox_1000 is normalized, this gives semantically aligned crops even
    if src/tgt have different pixel dimensions.
    """
    src_crop = crop_by_bbox_1000(src_path, bbox_1000, pad_ratio)
    tgt_crop = crop_by_bbox_1000(tgt_path, bbox_1000, pad_ratio)
    return src_crop, tgt_crop


def save_crop_pair_temp(
    src_path: str | Path,
    tgt_path: str | Path,
    bbox_1000: BBox1000,
    pad_ratio: float = 0.30,
    fmt: str = "PNG",
) -> tuple[str, str]:
    """Crop pair + save both to temp. Returns (src_temp_path, tgt_temp_path)."""
    return (
        save_crop_temp(src_path, bbox_1000, pad_ratio, fmt),
        save_crop_temp(tgt_path, bbox_1000, pad_ratio, fmt),
    )


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python3 cv2_crop.py <image_path> [x_min y_min x_max y_max]")
        print("Runs a quick smoke test if only image_path is given.")
        sys.exit(0)

    img_path = sys.argv[1]
    if len(sys.argv) >= 6:
        bbox = [int(x) for x in sys.argv[2:6]]
    else:
        bbox = [250, 250, 500, 500]

    print(f"cropping {img_path} bbox_1000={bbox}")
    crop = crop_by_bbox_1000(img_path, bbox)
    print(f"cropped size (with pad): {crop.size}")

    tmp = save_crop_temp(img_path, bbox)
    print(f"saved to {tmp}")

    import os
    os.remove(tmp)
    print("cv2_crop smoke OK")
