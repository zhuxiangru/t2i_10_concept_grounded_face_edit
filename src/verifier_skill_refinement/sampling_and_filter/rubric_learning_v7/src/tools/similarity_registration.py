"""Independent SIFT + OpenCV RANSAC tool allowing rotation, scale and translation.

Python: estimate_similarity_registration(src_path, tgt_path)
CLI: python -m rubric_learning_v7.tools.similarity_registration SOURCE TARGET

Use this model when rotation is part of the intended coordinate comparison.
It does not judge whether the rotation or other edits were authorized.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ._registration_common import registration_cli, run_registration


def _estimate_similarity(a, b, threshold, max_iterations, seed) -> np.ndarray | None:
    cv2.setRNGSeed(seed)
    matrix, _ = cv2.estimateAffinePartial2D(
        a, b,
        method=cv2.RANSAC,
        ransacReprojThreshold=threshold,
        maxIters=max_iterations,
        confidence=0.999,
        refineIters=20,
    )
    return matrix


def estimate_similarity_registration(
    src_path: str | Path,
    tgt_path: str | Path,
    *,
    reprojection_threshold_px: float = 5.0,
    max_iterations: int = 6000,
    seed: int = 20260913,
) -> dict:
    """Estimate one uniform scale, rotation and translation using OpenCV.

    Positive rotation_degrees_ccw matches cv2.getRotationMatrix2D's convention.
    A rotated source footprint is a polygon; its bounds alone are not a crop.
    """
    return run_registration(
        src_path, tgt_path,
        tool_name="similarity_registration",
        model="uniform_scale_rotation_translation",
        estimator=_estimate_similarity,
        reprojection_threshold_px=reprojection_threshold_px,
        max_iterations=max_iterations,
        seed=seed,
    )


def main(argv: list[str] | None = None) -> int:
    return registration_cli(estimate_similarity_registration, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
