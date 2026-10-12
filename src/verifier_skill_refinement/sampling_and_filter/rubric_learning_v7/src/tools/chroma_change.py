"""Independent Lab a/b change magnitude image; it does not encode hue direction."""
from pathlib import Path

import cv2
import numpy as np

from ._visualization_common import image_tool_cli, lab_differences


def create_chroma_change(src_path: str | Path, tgt_path: str | Path) -> np.ndarray:
    """Return BGR uint8 using the original magnitude/30 INFERNO mapping."""
    _, delta_chroma, _ = lab_differences(src_path, tgt_path)
    magnitude = np.clip(delta_chroma / 30.0 * 255.0, 0, 255).astype(np.uint8)
    image = cv2.applyColorMap(magnitude, cv2.COLORMAP_INFERNO)
    image[magnitude == 0] = 0
    return image


def main(argv=None) -> int:
    return image_tool_cli(create_chroma_change, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
