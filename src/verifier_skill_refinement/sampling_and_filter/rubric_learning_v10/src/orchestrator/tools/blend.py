"""Equal-weight source/candidate overlay on the smaller input grid, without registration."""
from pathlib import Path

import cv2
import numpy as np

from ._visualization_common import image_tool_cli, read_pair_on_smaller_grid


def create_blend(src_path: str | Path, tgt_path: str | Path) -> np.ndarray:
    """Blend both images equally on the smaller input's dimensions; return BGR uint8."""
    source, target = read_pair_on_smaller_grid(src_path, tgt_path)
    return cv2.addWeighted(source, 0.5, target, 0.5, 0)


def main(argv=None) -> int:
    return image_tool_cli(create_blend, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
