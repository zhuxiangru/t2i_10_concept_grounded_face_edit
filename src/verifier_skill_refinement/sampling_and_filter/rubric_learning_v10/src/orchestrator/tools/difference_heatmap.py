"""Independent pixel-difference heatmap, preserving the original HOT palette."""
from pathlib import Path

import cv2
import numpy as np

from ._visualization_common import image_tool_cli, read_pair_on_smaller_grid


def create_difference_heatmap(src_path: str | Path, tgt_path: str | Path) -> np.ndarray:
    """Return BGR uint8; normalize mean absolute channel difference per pair."""
    source, target = read_pair_on_smaller_grid(src_path, tgt_path)
    difference = cv2.absdiff(source, target).astype(np.float32).mean(axis=2)
    peak = difference.max()
    normalized = (difference / peak * 255).astype(np.uint8) if peak > 0 else np.zeros_like(difference, dtype=np.uint8)
    return cv2.applyColorMap(normalized, cv2.COLORMAP_HOT)


def main(argv=None) -> int:
    return image_tool_cli(create_difference_heatmap, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
