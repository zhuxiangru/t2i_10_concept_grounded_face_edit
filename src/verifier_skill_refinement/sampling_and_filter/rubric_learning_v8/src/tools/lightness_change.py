"""Independent signed Lab lightness-change image: warm=lighter, cool=darker."""
from pathlib import Path

import numpy as np

from ._visualization_common import image_tool_cli, lab_differences


def create_lightness_change(src_path: str | Path, tgt_path: str | Path) -> np.ndarray:
    """Return BGR uint8 using the original +/-25 Lab-L display saturation."""
    delta_l, _, _ = lab_differences(src_path, tgt_path)
    strength = np.clip(np.abs(delta_l) / 25.0, 0, 1)
    image = np.zeros((*delta_l.shape, 3), dtype=np.float32)
    lighter = delta_l >= 0
    image[lighter] = strength[lighter, None] * np.array([25, 80, 255])
    image[~lighter] = strength[~lighter, None] * np.array([255, 100, 25])
    return image.astype(np.uint8)


def main(argv=None) -> int:
    return image_tool_cli(create_lightness_change, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
