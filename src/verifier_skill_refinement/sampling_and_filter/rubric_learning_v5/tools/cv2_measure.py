"""cv2 measurement layer: SSIM / color_dist / ORB feature matching.

These functions return objective numbers; DECISION about whether a change is
a "preserve violation" or "generation noise" belongs to the MLLM judge layer
(v5 semantic layer), NOT here.

Numbers reported:
  - ssim: structural similarity in [-1, 1], 1 = identical, lower = more diff
  - color_dist: mean per-channel absolute diff in RGB space, normalized to [0, 1]
  - orb_match_ratio: fraction of ORB keypoints matched (spatial alignment)

Baseline normalization:
  Full-image src vs tgt SSIM / color_dist forms a baseline. Local crops are
  compared against baseline via `excess_ssim = crop_ssim - baseline_ssim`
  (usually <= 0 since crops vary more). `excess_color` similar. This helps
  distinguish "local change beyond global regen noise" from "global tone shift
  that touches everything equally".
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple, Optional

import numpy as np
from PIL import Image

# skimage.metrics.structural_similarity is the canonical SSIM
try:
    from skimage.metrics import structural_similarity as _ssim
except ImportError:  # pragma: no cover
    _ssim = None

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None

from .image_utils import read_image_np, get_image_size


def _to_gray(img: np.ndarray) -> np.ndarray:
    """RGB (H,W,3) uint8 -> grayscale (H,W) uint8."""
    if img.ndim == 2:
        return img
    return (0.299 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.114 * img[:, :, 2]).astype(np.uint8)


def _resize_to_match(a: np.ndarray, b: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Resize both to the smaller of the two dimensions (to avoid upscaling artifacts)."""
    if a.shape[:2] == b.shape[:2]:
        return a, b
    if cv2 is None:
        raise RuntimeError("cv2 not available; cannot resize mismatched images")
    h = min(a.shape[0], b.shape[0])
    w = min(a.shape[1], b.shape[1])
    if a.shape[:2] != (h, w):
        a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)
    if b.shape[:2] != (h, w):
        b = cv2.resize(b, (w, h), interpolation=cv2.INTER_AREA)
    return a, b


def compute_ssim(src: Image.Image | np.ndarray | str | Path,
                 tgt: Image.Image | np.ndarray | str | Path) -> float:
    """SSIM between src and tgt. Returns float in [-1, 1] (typically [0, 1]).

    Accepts PIL image, np.ndarray, or file path (str/Path). If sizes differ,
    both are downsampled to the smaller size.
    """
    if _ssim is None:
        raise RuntimeError("skimage not available")
    a = _to_np(src)
    b = _to_np(tgt)
    a, b = _resize_to_match(a, b)
    a_gray = _to_gray(a)
    b_gray = _to_gray(b)
    return float(_ssim(a_gray, b_gray, data_range=255))


def compute_color_dist(src: Image.Image | np.ndarray | str | Path,
                       tgt: Image.Image | np.ndarray | str | Path) -> float:
    """Mean per-channel absolute diff in RGB, normalized to [0, 1].

    0 = identical color distribution, 1 = maximum RGB divergence.
    """
    a = _to_np(src).astype(np.float32) / 255.0
    b = _to_np(tgt).astype(np.float32) / 255.0
    a, b = _resize_to_match(a, b)
    return float(np.abs(a - b).mean())


def _to_np(x) -> np.ndarray:
    if isinstance(x, np.ndarray):
        return x
    if isinstance(x, Image.Image):
        return np.array(x.convert("RGB"))
    if isinstance(x, (str, Path)):
        return read_image_np(x)
    raise TypeError(f"unsupported image type: {type(x)}")


def compute_orb_match_ratio(src: Image.Image | np.ndarray | str | Path,
                            tgt: Image.Image | np.ndarray | str | Path,
                            max_features: int = 500) -> Dict[str, float | int]:
    """ORB keypoint matching between src and tgt.

    Useful for detecting spatial shifts (person moved, object relocated).
    Returns:
      - num_src_kps, num_tgt_kps: keypoints detected
      - num_matches: good matches
      - match_ratio: num_matches / min(num_src_kps, num_tgt_kps)
    """
    if cv2 is None:
        raise RuntimeError("cv2 not available")
    a = _to_gray(_to_np(src))
    b = _to_gray(_to_np(tgt))
    orb = cv2.ORB_create(nfeatures=max_features)
    kp_a, des_a = orb.detectAndCompute(a, None)
    kp_b, des_b = orb.detectAndCompute(b, None)
    if des_a is None or des_b is None or len(kp_a) == 0 or len(kp_b) == 0:
        return {"num_src_kps": len(kp_a) if kp_a else 0,
                "num_tgt_kps": len(kp_b) if kp_b else 0,
                "num_matches": 0, "match_ratio": 0.0}
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des_a, des_b)
    ratio = len(matches) / max(1, min(len(kp_a), len(kp_b)))
    return {
        "num_src_kps": len(kp_a),
        "num_tgt_kps": len(kp_b),
        "num_matches": len(matches),
        "match_ratio": float(ratio),
    }


def compute_baseline_stats(src_path: str | Path, tgt_path: str | Path) -> Dict[str, float]:
    """Full-image src vs tgt baseline. Used to normalize local crop diffs.

    Downsamples both to 512 max-dim before computing (SSIM sensitive to resolution;
    consistency > accuracy for baseline).
    """
    src = read_image_np(src_path)
    tgt = read_image_np(tgt_path)
    src, tgt = _resize_to_match(src, tgt)
    # optional: downsample for speed + consistency
    h, w = src.shape[:2]
    if max(h, w) > 512 and cv2 is not None:
        scale = 512 / max(h, w)
        new_hw = (int(w * scale), int(h * scale))
        src = cv2.resize(src, new_hw, interpolation=cv2.INTER_AREA)
        tgt = cv2.resize(tgt, new_hw, interpolation=cv2.INTER_AREA)
    return {
        "baseline_ssim": compute_ssim(src, tgt),
        "baseline_color_dist": compute_color_dist(src, tgt),
    }


def measure_pair(src_img: Image.Image | np.ndarray | str | Path,
                 tgt_img: Image.Image | np.ndarray | str | Path,
                 baseline: Optional[Dict[str, float]] = None,
                 include_orb: bool = False) -> Dict[str, float | int]:
    """Complete measurement for a src/tgt pair. Returns dict with:

    - ssim, color_dist: raw
    - excess_ssim, excess_color: if baseline provided (crop_val - baseline_val)
    - orb_*: if include_orb=True
    """
    result = {
        "ssim": compute_ssim(src_img, tgt_img),
        "color_dist": compute_color_dist(src_img, tgt_img),
    }
    if baseline:
        result["excess_ssim"] = result["ssim"] - baseline["baseline_ssim"]
        result["excess_color"] = result["color_dist"] - baseline["baseline_color_dist"]
    if include_orb:
        result.update(compute_orb_match_ratio(src_img, tgt_img))
    return result


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3:
        src, tgt = sys.argv[1], sys.argv[2]
        baseline = compute_baseline_stats(src, tgt)
        print(f"baseline: {baseline}")
        stats = measure_pair(src, tgt, baseline, include_orb=True)
        print(f"pair stats: {stats}")
    else:
        # unit smoke: identity + noise
        import numpy as np
        rng = np.random.default_rng(42)
        a = (rng.integers(0, 256, size=(100, 100, 3), dtype=np.uint8))
        b = a.copy()
        assert compute_ssim(a, b) > 0.99, "identical should have SSIM ~1"
        assert compute_color_dist(a, b) < 0.001
        b_noisy = np.clip(a.astype(np.int32) + rng.integers(-30, 31, a.shape), 0, 255).astype(np.uint8)
        s = compute_ssim(a, b_noisy)
        c = compute_color_dist(a, b_noisy)
        print(f"noise SSIM: {s:.3f}, color_dist: {c:.3f}")
        assert s < 0.99, "noisy should have lower SSIM"
        assert c > 0.02, "noisy should have positive color dist"
        print("cv2_measure smoke OK")
