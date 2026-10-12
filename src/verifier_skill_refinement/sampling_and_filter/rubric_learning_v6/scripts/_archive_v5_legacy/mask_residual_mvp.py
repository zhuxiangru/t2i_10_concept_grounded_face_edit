"""MVP: mask allowed regions -> compute residual similarity.

For each wrong18 case:
  1. Read src/tgt (as they were fed to Detector).
  2. Collect all DP1_execution + authorized ROI bboxes (in [0,1000]) →
     union → dilate by pad_ratio → mask both images to black.
  3. Compute residual similarity:
       - SSIM (grayscale, resized 512)
       - pHash Hamming (mean of blocks)
  4. Compare against GT tier — is there separation between GT pass vs GT fail?

Zero API calls. ~1 min total.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.mask_residual_mvp
"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageDraw
from skimage.metrics import structural_similarity as ssim

V5 = Path(__file__).parent.parent
BASE = V5 / "rounds/round3/v5_wrong18.jsonl"
GT_TIER = V5.parent / "rubric_learning_archive/rounds/round3/quality_tier_wrong18.json"
OUT_HTML = V5 / "rounds/round3/mask_residual_review.html"

MASK_PAD_RATIO = 0.15   # expand each bbox by 15% on all sides
RESIZE = 512


def _load_gt_tier():
    return {r["uid"]: r["tier"] for r in json.load(GT_TIER.open())}


def _bbox_1000_to_pixels(bbox, w, h, pad_ratio=MASK_PAD_RATIO):
    x0 = int(bbox[0] / 1000 * w)
    y0 = int(bbox[1] / 1000 * h)
    x1 = int(bbox[2] / 1000 * w)
    y1 = int(bbox[3] / 1000 * h)
    dx = int((x1 - x0) * pad_ratio)
    dy = int((y1 - y0) * pad_ratio)
    return (max(0, x0 - dx), max(0, y0 - dy),
            min(w, x1 + dx), min(h, y1 + dy))


def _authorized_bboxes(case):
    """Collect bboxes of DP1_execution + authorized ROIs from per_roi_verdicts."""
    bboxes = []
    verdicts_by_idx = {}
    for pr in case.get("per_roi_verdicts", []):
        v = pr.get("verdict") or {}
        if isinstance(v, dict):
            verdicts_by_idx[pr.get("roi_idx")] = v.get("verdict")

    for i, roi in enumerate(case.get("rois", [])):
        dp = roi.get("dp_category")
        vv = verdicts_by_idx.get(i)
        # Mask: DP1 execution ROIs (always target), and any ROI Judge deemed
        # authorized (the edit or a byproduct).
        if dp == "DP1_execution" or vv == "authorized":
            bb = roi.get("bbox")
            if bb and len(bb) == 4:
                bboxes.append(bb)
    return bboxes


def _apply_mask(img: Image.Image, bboxes_1000: List[List[int]]) -> Image.Image:
    """Draw black rectangles over all bbox regions."""
    img = img.convert("RGB").copy()
    w, h = img.size
    drw = ImageDraw.Draw(img)
    for bb in bboxes_1000:
        x0, y0, x1, y1 = _bbox_1000_to_pixels(bb, w, h)
        if x1 > x0 and y1 > y0:
            drw.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
    return img


def _phash(img: Image.Image, hash_size: int = 8) -> np.ndarray:
    """Perceptual hash via DCT.  Returns hash_size**2 bits as np.bool_ array."""
    from scipy.fftpack import dct  # lazy import
    img = img.convert("L").resize((32, 32), Image.LANCZOS)
    a = np.asarray(img, dtype=np.float32)
    d = dct(dct(a, axis=0, norm="ortho"), axis=1, norm="ortho")
    low = d[:hash_size, :hash_size]
    med = np.median(low)
    return (low > med).flatten()


def _phash_hamming(a: np.ndarray, b: np.ndarray) -> int:
    return int(np.count_nonzero(a != b))


def _ssim_gray(img_a: Image.Image, img_b: Image.Image) -> float:
    a = np.asarray(img_a.convert("L").resize((RESIZE, RESIZE), Image.LANCZOS),
                   dtype=np.float32)
    b = np.asarray(img_b.convert("L").resize((RESIZE, RESIZE), Image.LANCZOS),
                   dtype=np.float32)
    return float(ssim(a, b, data_range=255.0))


def _mask_ratio(bboxes_1000: List[List[int]], w: int, h: int) -> float:
    """Fraction of pixels covered by union of masks (approx via numpy grid)."""
    if not bboxes_1000:
        return 0.0
    mask = np.zeros((h, w), dtype=bool)
    for bb in bboxes_1000:
        x0, y0, x1, y1 = _bbox_1000_to_pixels(bb, w, h)
        mask[y0:y1, x0:x1] = True
    return float(mask.sum()) / (w * h)


def _thumb_uri(img: Image.Image, max_side: int = 320) -> str:
    w, h = img.size
    scale = min(max_side / max(w, h), 1.0)
    if scale < 1.0:
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=75)
    return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"


def process_case(case):
    src = Image.open(case["src_path"]).convert("RGB")
    tgt = Image.open(case["tgt_path"]).convert("RGB")
    # align sizes (rare mismatch)
    if src.size != tgt.size:
        tgt = tgt.resize(src.size, Image.LANCZOS)

    bboxes = _authorized_bboxes(case)
    src_m = _apply_mask(src, bboxes)
    tgt_m = _apply_mask(tgt, bboxes)

    # baseline: identical (src vs src masked) — reference for "no change"
    ssim_res = _ssim_gray(src_m, tgt_m)
    ssim_base = _ssim_gray(src, tgt)   # residual = baseline of unmasked

    ph_res = _phash_hamming(_phash(src_m), _phash(tgt_m))
    ph_base = _phash_hamming(_phash(src), _phash(tgt))

    mratio = _mask_ratio(bboxes, *src.size)

    return {
        "n_bbox": len(bboxes),
        "mask_ratio": mratio,
        "ssim_residual": ssim_res,
        "ssim_baseline": ssim_base,
        "ssim_delta": ssim_res - ssim_base,
        "phash_residual": ph_res,
        "phash_baseline": ph_base,
        "phash_delta": ph_res - ph_base,
        "src_masked_uri": _thumb_uri(src_m),
        "tgt_masked_uri": _thumb_uri(tgt_m),
    }


def main():
    rows = [json.loads(x) for x in BASE.open() if x.strip()]
    gt_tier = _load_gt_tier()

    results = []
    for r in rows:
        uid = r["uid"]
        m = process_case(r)
        m["uid"] = uid
        m["op"] = r["op"]
        m["gt_tier"] = gt_tier.get(uid, "?")
        m["gt_pass"] = m["gt_tier"] in ("clean_pass", "border_pass")
        m["instruction"] = r["instruction"]
        results.append(m)
        print(f"{uid[:20]:<22} op={r['op']:<24}  "
              f"n_bb={m['n_bbox']:<3} mask={m['mask_ratio']*100:5.1f}%  "
              f"ssim_res={m['ssim_residual']:.3f} (base={m['ssim_baseline']:.3f})  "
              f"ph_res={m['phash_residual']:<3} (base={m['phash_baseline']}) "
              f" gt={m['gt_tier']}")

    # Group stats
    def group(pred):
        vals = [r for r in results if pred(r)]
        if not vals:
            return "n=0"
        s = [r["ssim_residual"] for r in vals]
        p = [r["phash_residual"] for r in vals]
        return (f"n={len(vals)}  "
                f"ssim_res mean={np.mean(s):.3f} min={np.min(s):.3f}  "
                f"phash_res mean={np.mean(p):.1f}")

    print()
    print(f"GT pass    : {group(lambda r: r['gt_pass'])}")
    print(f"GT fail    : {group(lambda r: not r['gt_pass'])}")
    print(f"stylize    : {group(lambda r: 'stylize' in r['op'])}")

    # HTML
    parts = []
    for r in sorted(results, key=lambda x: (not x["gt_pass"], x["op"])):
        badge = ("<span style='background:#8f8'>PASS</span>" if r["gt_pass"]
                 else "<span style='background:#f88;color:#fff'>FAIL</span>")
        parts.append(f"""
        <section>
          <h3>{r['uid']} · op={r['op']} · GT {r['gt_tier']} {badge}</h3>
          <p><b>Instruction:</b> {r['instruction']}</p>
          <p>n_bbox_masked={r['n_bbox']} · mask_ratio={r['mask_ratio']*100:.1f}%<br>
             SSIM residual={r['ssim_residual']:.3f} (baseline={r['ssim_baseline']:.3f}, Δ={r['ssim_delta']:+.3f})<br>
             pHash residual={r['phash_residual']} (baseline={r['phash_baseline']}, Δ={r['phash_delta']:+d})</p>
          <div style='display:flex;gap:12px;'>
            <div><b>src masked</b><br><img src='{r['src_masked_uri']}' style='max-width:100%;border:1px solid #999'></div>
            <div><b>tgt masked</b><br><img src='{r['tgt_masked_uri']}' style='max-width:100%;border:1px solid #999'></div>
          </div>
        </section>""")
    body = "\n".join(parts)
    OUT_HTML.write_text(f"""<!DOCTYPE html><html><head><meta charset='utf-8'>
<title>Mask+residual MVP</title>
<style>
body{{font-family:-apple-system;font-size:13px;padding:20px;max-width:1400px;margin:auto}}
h1{{border-bottom:2px solid #444}}
section{{border:1px solid #ccc;border-radius:4px;padding:12px;margin:16px 0}}
h3 span{{padding:2px 6px;border-radius:3px}}
</style></head><body>
<h1>Mask allowed → residual similarity MVP</h1>
<p>Mask = union(DP1_execution ROI bboxes ∪ ROI whose Judge said 'authorized'),
padded 15%. Residual similarity = SSIM/pHash on masked images.</p>
{body}
</body></html>""")
    print(f"\nHTML → {OUT_HTML} ({OUT_HTML.stat().st_size//1024} KB)")


if __name__ == "__main__":
    main()
