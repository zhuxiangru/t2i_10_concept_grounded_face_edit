"""Independent source/candidate Canny edges on black: red/cyan, shared edges white."""
from pathlib import Path

import numpy as np

from ._visualization_common import edge_masks, image_tool_cli, paint_edges, read_pair_on_smaller_grid


def create_canny_black(src_path: str | Path, tgt_path: str | Path) -> np.ndarray:
    """Return BGR uint8, using Canny thresholds 40 and 120."""
    source, target = read_pair_on_smaller_grid(src_path, tgt_path)
    return paint_edges(np.zeros_like(source), *edge_masks(source, target))


def main(argv=None) -> int:
    return image_tool_cli(create_canny_black, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
