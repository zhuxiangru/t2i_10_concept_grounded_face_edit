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


# P6.12: upscale small crops so Judge (MLLM) can see fine details.
# - trigger: short-side < UPSCALE_MIN_SHORT_SIDE
# - target short-side: UPSCALE_TARGET_SHORT_SIDE
# - cap long-side at: UPSCALE_MAX_LONG_SIDE (avoid extreme aspect blowup)
UPSCALE_MIN_SHORT_SIDE = 256
UPSCALE_TARGET_SHORT_SIDE = 512
UPSCALE_MAX_LONG_SIDE = 1200


def _maybe_upscale(img: Image.Image) -> Image.Image:
    w, h = img.size
    short = min(w, h)
    long_ = max(w, h)
    if short >= UPSCALE_MIN_SHORT_SIDE:
        return img
    scale_short = UPSCALE_TARGET_SHORT_SIDE / max(short, 1)
    scale_long_cap = UPSCALE_MAX_LONG_SIDE / max(long_, 1)
    scale = min(scale_short, scale_long_cap)
    if scale <= 1.0:
        return img
    new_w = int(round(w * scale))
    new_h = int(round(h * scale))
    return img.resize((new_w, new_h), Image.LANCZOS)


def crop_by_bbox_1000(
    image_path: str | Path,
    bbox_1000: BBox1000,
    pad_ratio: float = 0.30,
    min_half_pixels: int = 10,
    upscale_small: bool = True,
) -> Image.Image:
    """Crop image by bbox_1000 with adaptive padding.

    Args:
      image_path: path to source image
      bbox_1000: [x_min, y_min, x_max, y_max] in [0, 1000] integer
      pad_ratio: fraction of ROI size to pad on each side (default 30%)
      min_half_pixels: minimum half-width/height in pixels (protects tiny ROIs)
      upscale_small: if True (default), crops with short-side < UPSCALE_MIN_SHORT_SIDE
                     are upscaled to UPSCALE_TARGET_SHORT_SIDE via LANCZOS.
                     Set False for pure cv2 measurement to avoid resampling artifacts.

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
    crop = img.crop(tuple(bbox_padded))
    if upscale_small:
        crop = _maybe_upscale(crop)
    return crop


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
