"""Independent source/candidate Canny edges over the source image at 28% brightness."""
from pathlib import Path

import numpy as np

from ._visualization_common import edge_masks, image_tool_cli, paint_edges, read_pair_on_smaller_grid


def create_canny_overlay(src_path: str | Path, tgt_path: str | Path) -> np.ndarray:
    """Return BGR uint8; source edges red, target cyan, coincident edges white."""
    source, target = read_pair_on_smaller_grid(src_path, tgt_path)
    return paint_edges((source * 0.28).astype(np.uint8), *edge_masks(source, target))


def main(argv=None) -> int:
    return image_tool_cli(create_canny_overlay, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
