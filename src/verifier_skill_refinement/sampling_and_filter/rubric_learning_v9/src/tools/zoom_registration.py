"""Independent SIFT + RANSAC tool for uniform zoom and translation only.

Python: estimate_zoom_registration(src_path, tgt_path)
CLI: python -m src.tools.zoom_registration SOURCE TARGET

Returns geometry and matching evidence, with no rendering or quality scoring.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ._registration_common import (
    MAX_PIXEL_SCALE,
    MIN_PIXEL_SCALE,
    registration_cli,
    run_registration,
)


def _least_squares(a: np.ndarray, b: np.ndarray) -> tuple[float, np.ndarray] | None:
    aa = a - a.mean(axis=0)
    bb = b - b.mean(axis=0)
    denominator = float(np.sum(aa * aa))
    if denominator < 1e-8:
        return None
    scale = float(np.sum(aa * bb) / denominator)
    return scale, b.mean(axis=0) - scale * a.mean(axis=0)


def _estimate_zoom(a, b, threshold, max_iterations, seed) -> np.ndarray | None:
    rng = np.random.default_rng(seed)
    best = None
    best_key = (-1, float("-inf"))
    for _ in range(max_iterations):
        indices = rng.choice(len(a), 2, replace=False)
        if np.linalg.norm(a[indices[0]] - a[indices[1]]) < 35:
            continue
        candidate = _least_squares(a[indices], b[indices])
        if candidate is None:
            continue
        scale, translation = candidate
        if not MIN_PIXEL_SCALE < scale < MAX_PIXEL_SCALE:
            continue
        errors = np.linalg.norm(scale * a + translation - b, axis=1)
        mask = errors < threshold
        if mask.sum() < 3:
            continue
        key = (int(mask.sum()), -float(np.median(errors[mask])))
        if key > best_key:
            best_key = key
            best = scale, translation, mask
    if best is None:
        return None
    scale, translation, mask = best
    for _ in range(10):
        candidate = _least_squares(a[mask], b[mask])
        if candidate is None:
            break
        next_scale, next_translation = candidate
        if not MIN_PIXEL_SCALE < next_scale < MAX_PIXEL_SCALE:
            break
        errors = np.linalg.norm(next_scale * a + next_translation - b, axis=1)
        next_mask = errors < threshold
        if next_mask.sum() < 3:
            break
        scale, translation = next_scale, next_translation
        if np.array_equal(mask, next_mask):
            break
        mask = next_mask
    return np.array([[scale, 0.0, translation[0]], [0.0, scale, translation[1]]])


def estimate_zoom_registration(
    src_path: str | Path,
    tgt_path: str | Path,
    *,
    reprojection_threshold_px: float = 5.0,
    max_iterations: int = 6000,
    seed: int = 20260913,
) -> dict:
    """Estimate x'=s*x+tx, y'=s*y+ty in decoded image pixel coordinates.

    Does not allow rotation or fall back to another registration model. An
    estimated transform is a hypothesis pending review, not a quality verdict.
    """
    return run_registration(
        src_path, tgt_path,
        tool_name="zoom_registration",
        model="uniform_scale_translation",
        estimator=_estimate_zoom,
        reprojection_threshold_px=reprojection_threshold_px,
        max_iterations=max_iterations,
        seed=seed,
    )


def main(argv: list[str] | None = None) -> int:
    return registration_cli(estimate_zoom_registration, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
