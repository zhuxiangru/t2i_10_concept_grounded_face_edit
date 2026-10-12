"""Compute similarity metrics (SSIM, LPIPS) for ROI crop pairs.

Used in DP4_preserve Judge to detect texture/detail changes that MLLM might miss.
SSIM/LPIPS act as "suspicious" signals — final judgment still by MLLM.
"""
from __future__ import annotations

from typing import Dict, Optional, Tuple
import numpy as np
from PIL import Image

# SSIM from skimage. The RGB-channel kwarg was renamed: skimage < 0.19 uses
# multichannel=True, >= 0.19 uses channel_axis=2. Detect once at import.
try:
    import inspect as _inspect
    from skimage.metrics import structural_similarity as ssim
    SSIM_AVAILABLE = True
    _SSIM_USES_CHANNEL_AXIS = "channel_axis" in _inspect.signature(ssim).parameters
except ImportError:
    SSIM_AVAILABLE = False
    _SSIM_USES_CHANNEL_AXIS = False


def _ssim_rgb(src_arr, tgt_arr, **kwargs):
    """Call skimage SSIM with the right multichannel kwarg for the version."""
    if _SSIM_USES_CHANNEL_AXIS:
        return ssim(src_arr, tgt_arr, channel_axis=2, data_range=255, **kwargs)
    return ssim(src_arr, tgt_arr, multichannel=True, data_range=255, **kwargs)

# LPIPS (optional, needs torch + lpips package)
try:
    import torch
    import lpips
    LPIPS_AVAILABLE = True
    # Lazy init LPIPS model (expensive, ~100MB)
    _lpips_model = None
except ImportError:
    LPIPS_AVAILABLE = False
    _lpips_model = None


def _ensure_same_size(img1: Image.Image, img2: Image.Image) -> Tuple[Image.Image, Image.Image]:
    """Resize images to same size (use smaller dimension to avoid upscaling)."""
    w1, h1 = img1.size
    w2, h2 = img2.size

    # Use minimum dimensions
    target_w = min(w1, w2)
    target_h = min(h1, h2)

    # PIL version compatibility for resampling
    try:
        resample = Image.Resampling.LANCZOS  # Pillow >= 9.1.0
    except AttributeError:
        resample = Image.LANCZOS  # Pillow < 9.1.0

    if (w1, h1) != (target_w, target_h):
        img1 = img1.resize((target_w, target_h), resample)
    if (w2, h2) != (target_w, target_h):
        img2 = img2.resize((target_w, target_h), resample)

    return img1, img2


def compute_ssim(src_crop: Image.Image, tgt_crop: Image.Image) -> float:
    """Compute SSIM between two crops.

    Returns:
        SSIM score in [0, 1], where 1.0 = identical.

    Raises:
        RuntimeError: if skimage is unavailable.
        Exception: propagates any computation error (do NOT swallow — a silent
            sentinel masks real bugs across the whole batch).
    """
    if not SSIM_AVAILABLE:
        raise RuntimeError(
            "skimage.metrics.structural_similarity unavailable — "
            "install scikit-image (pip install scikit-image)"
        )

    src_crop, tgt_crop = _ensure_same_size(src_crop, tgt_crop)

    # Convert to numpy arrays
    src_arr = np.array(src_crop.convert('RGB'))
    tgt_arr = np.array(tgt_crop.convert('RGB'))

    # Adjust win_size for small images: SSIM default win_size=7 fails when a
    # crop dimension is < 7px. win_size must be odd and <= min dimension.
    h, w = src_arr.shape[:2]
    min_dim = min(h, w)

    if min_dim < 7:
        # Largest odd win_size that fits; below 3px SSIM is meaningless, so
        # fall back to a mean pixel-difference similarity.
        win_size = min_dim if min_dim % 2 == 1 else min_dim - 1
        if win_size < 3:
            diff = np.abs(src_arr.astype(float) - tgt_arr.astype(float)).mean()
            return float(1.0 - diff / 255.0)
        score = _ssim_rgb(src_arr, tgt_arr, win_size=win_size)
    else:
        score = _ssim_rgb(src_arr, tgt_arr)

    return float(score)


def compute_lpips(src_crop: Image.Image, tgt_crop: Image.Image) -> float:
    """Compute LPIPS (Learned Perceptual Image Patch Similarity) between two crops.

    Lower is better (0.0 = identical).

    Raises:
        RuntimeError: if torch/lpips is unavailable.
        Exception: propagates any computation error (do NOT swallow).
    """
    global _lpips_model

    if not LPIPS_AVAILABLE:
        raise RuntimeError(
            "lpips unavailable — install torch + lpips (pip install torch lpips)"
        )

    # Lazy init model
    if _lpips_model is None:
        _lpips_model = lpips.LPIPS(net='alex')  # 'alex' is faster than 'vgg'
        if torch.cuda.is_available():
            _lpips_model = _lpips_model.cuda()

    src_crop, tgt_crop = _ensure_same_size(src_crop, tgt_crop)

    # Convert to torch tensors [1, 3, H, W], normalized to [-1, 1]
    def pil_to_tensor(img: Image.Image) -> torch.Tensor:
        arr = np.array(img.convert('RGB')).astype(np.float32) / 255.0
        arr = arr * 2.0 - 1.0  # [0,1] → [-1,1]
        tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)  # [H,W,3] → [1,3,H,W]
        if torch.cuda.is_available():
            tensor = tensor.cuda()
        return tensor

    src_tensor = pil_to_tensor(src_crop)
    tgt_tensor = pil_to_tensor(tgt_crop)

    # Compute LPIPS
    with torch.no_grad():
        score = _lpips_model(src_tensor, tgt_tensor).item()

    return float(score)


def compute_similarity_metrics(
    src_crop: Image.Image,
    tgt_crop: Image.Image,
    tier: Optional[int] = None,
) -> Dict[str, float]:
    """Compute all available similarity metrics for a crop pair.

    Args:
        src_crop: source image crop
        tgt_crop: target image crop
        tier: ROI tier (1 or 2), used to determine suspicious thresholds

    Returns:
        Dict with keys:
            - ssim: float in [0,1], 1.0=identical, -1.0=unavailable
            - lpips: float in [0,∞), 0.0=identical, -1.0=unavailable
            - suspicious: bool, True if metrics suggest significant change
    """
    # SSIM is required. A computation error propagates (do NOT swallow — a
    # silent sentinel would mask a real bug across the whole batch).
    ssim_score = compute_ssim(src_crop, tgt_crop)

    # LPIPS is an OPTIONAL metric (needs torch). If the dependency is absent we
    # record None ("not computed"), distinct from a real computation error which
    # must propagate. This is an explicit availability gate, not error-swallowing.
    lpips_score = compute_lpips(src_crop, tgt_crop) if LPIPS_AVAILABLE else None

    # Determine suspicious flag based on thresholds
    # Tier 1 (strict): SSIM < 0.85 or LPIPS > 0.25
    # Tier 2 (loose): SSIM < 0.70 or LPIPS > 0.40
    if tier == 1:
        ssim_threshold = 0.85
        lpips_threshold = 0.25
    else:  # tier 2 or unknown
        ssim_threshold = 0.70
        lpips_threshold = 0.40

    suspicious = ssim_score < ssim_threshold
    if lpips_score is not None and lpips_score > lpips_threshold:
        suspicious = True

    return {
        'ssim': ssim_score,
        'lpips': lpips_score,
        'suspicious': suspicious,
    }


if __name__ == "__main__":
    # Smoke test
    import sys
    if len(sys.argv) < 3:
        print("Usage: python3 similarity_metrics.py <img1> <img2>")
        sys.exit(0)

    img1 = Image.open(sys.argv[1])
    img2 = Image.open(sys.argv[2])

    print(f"SSIM available: {SSIM_AVAILABLE}")
    print(f"LPIPS available: {LPIPS_AVAILABLE}")

    metrics = compute_similarity_metrics(img1, img2, tier=1)
    print(f"\nMetrics:")
    print(f"  SSIM: {metrics['ssim']:.4f}")
    print(f"  LPIPS: {metrics['lpips']:.4f}")
    print(f"  Suspicious: {metrics['suspicious']}")
