"""Detect if an image is stylized/illustration/cartoon (vs realistic photo).

Used in v4.10 P3 as Haar-cascade escape hatch:
  Haar cascade is trained on realistic frontal faces; it fails on
  stylized/illustration images (misses small stylized heads, false-triggers
  on dark texture). When src is stylized, skip Haar and fall back to
  ORB/SIFT or visual judgment.

In v5, stylize_detect is used similarly but for MLLM prompting:
  - If src is stylized, prompt should acknowledge (avoid expecting realistic
    Haar landmarks)
  - Detector may need to specify "cartoon eye at bbox X" vs "photo eye at bbox Y"

Signals (any triggers is_stylized=True):
  1. HSV saturation mean > 0.6 (cartoon/illustration high saturation)
  2. Laplacian variance < 100 (low detail, flat color regions)
  3. Optional: op prefix stylize_* (external hint, not computed here)
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict

import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None

from .image_utils import read_image_np


def is_stylized(image_path: str | Path,
                sat_threshold: float = 0.6,
                lap_var_threshold: float = 100.0) -> Dict[str, float | bool | str]:
    """Detect if image is stylized. Returns dict with signals + verdict.

    Signals:
      - hsv_sat_mean: mean saturation in HSV space, normalized [0, 1]
      - lap_variance: Laplacian variance (edge/detail measure)
      - is_stylized: True if any signal triggers
      - reason: human-readable why triggered (or "not_stylized")
    """
    if cv2 is None:
        raise RuntimeError("cv2 not available for stylize_detect")

    img = read_image_np(image_path)  # RGB
    bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

    # signal 1: HSV saturation
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    sat_mean = float(hsv[:, :, 1].mean()) / 255.0

    # signal 2: Laplacian variance (low = flat/cartoon)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    lap = cv2.Laplacian(gray, cv2.CV_64F)
    lap_var = float(lap.var())

    reasons = []
    if sat_mean > sat_threshold:
        reasons.append(f"high_saturation ({sat_mean:.2f} > {sat_threshold})")
    if lap_var < lap_var_threshold:
        reasons.append(f"low_detail ({lap_var:.1f} < {lap_var_threshold})")

    return {
        "hsv_sat_mean": sat_mean,
        "lap_variance": lap_var,
        "is_stylized": bool(reasons),
        "reason": "; ".join(reasons) if reasons else "not_stylized",
    }


def stylized_by_op(op: str) -> bool:
    """Op-based hint: stylize_* ops always treat src as stylized."""
    return op.startswith("stylize_")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python3 -m tools.stylize_detect <image_path>")
        sys.exit(0)
    result = is_stylized(sys.argv[1])
    print(result)
