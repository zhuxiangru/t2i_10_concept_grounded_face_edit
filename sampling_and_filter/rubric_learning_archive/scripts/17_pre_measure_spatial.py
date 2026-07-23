#!/usr/bin/env python3
"""Pre-compute spatial ground-truth measurements for a sample.

Runs face detection + basic geometry on src/tgt image pair and writes a JSON
that subagents can reference as ground truth for spatial claims (DP6 subject
position/scale, DP13 aspect).

Purpose: eliminate co-hallucination — two vision subagents estimating percentages
can agree on the same wrong number. This tool measures actual pixels.

Usage:
    python3 17_pre_measure_spatial.py --uid <uid> --src <path> --tgt <path> --out <json>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_img(path):
    """Return (cv2_img, width, height, aspect)."""
    try:
        import cv2
        img = cv2.imread(str(path))
        if img is None:
            return None, None, None, None
        h, w = img.shape[:2]
        return img, w, h, w / h
    except ImportError:
        # Fallback to PIL if cv2 missing
        from PIL import Image
        pi = Image.open(path)
        w, h = pi.size
        return None, w, h, w / h


def detect_faces_haar(cv_img):
    """Return list of face bboxes (x, y, w, h) via OpenCV Haar cascade."""
    if cv_img is None:
        return None  # cv2 not available
    import cv2
    gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(cascade_path)
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5,
                                     minSize=(30, 30))
    return [tuple(int(x) for x in bbox) for bbox in faces]


def normalize_bbox(bbox, frame_w, frame_h):
    """Convert (x, y, w, h) pixel bbox to normalized (cx, cy, w_frac, h_frac)."""
    x, y, bw, bh = bbox
    cx = (x + bw / 2) / frame_w
    cy = (y + bh / 2) / frame_h
    return {
        "center_x_frac": round(cx, 3),
        "center_y_frac": round(cy, 3),
        "width_frac": round(bw / frame_w, 3),
        "height_frac": round(bh / frame_h, 3),
        "bbox_px": [int(x), int(y), int(bw), int(bh)],
    }


def match_and_compare(src_faces_norm, tgt_faces_norm):
    """Pair src<->tgt faces by nearest-center. Return per-pair shift stats."""
    if not src_faces_norm or not tgt_faces_norm:
        return []
    # Sort by center_x (left-to-right) — assumes stable ordering of subjects
    src_sorted = sorted(src_faces_norm, key=lambda f: f["center_x_frac"])
    tgt_sorted = sorted(tgt_faces_norm, key=lambda f: f["center_x_frac"])
    pairs = []
    for i, (s, t) in enumerate(zip(src_sorted, tgt_sorted)):
        pairs.append({
            "index": i,
            "src": s,
            "tgt": t,
            "shift_x_frac": round(t["center_x_frac"] - s["center_x_frac"], 3),
            "shift_y_frac": round(t["center_y_frac"] - s["center_y_frac"], 3),
            "width_scale": round(t["width_frac"] / s["width_frac"], 3) if s["width_frac"] else None,
            "height_scale": round(t["height_frac"] / s["height_frac"], 3) if s["height_frac"] else None,
        })
    return pairs


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--uid", required=True)
    p.add_argument("--src", type=Path, required=True)
    p.add_argument("--tgt", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)

    src_img, sw, sh, sa = load_img(a.src)
    tgt_img, tw, th, ta = load_img(a.tgt)

    if sw is None:
        print(f"ERROR: cannot load {a.src}", file=sys.stderr)
        return 1
    if tw is None:
        print(f"ERROR: cannot load {a.tgt}", file=sys.stderr)
        return 1

    src_faces = detect_faces_haar(src_img) or []
    tgt_faces = detect_faces_haar(tgt_img) or []

    src_faces_norm = [normalize_bbox(b, sw, sh) for b in src_faces]
    tgt_faces_norm = [normalize_bbox(b, tw, th) for b in tgt_faces]

    face_pairs = match_and_compare(src_faces_norm, tgt_faces_norm)

    result = {
        "uid": a.uid,
        "src_path": str(a.src),
        "tgt_path": str(a.tgt),
        "geometry": {
            "src": {"width": sw, "height": sh, "aspect": round(sa, 4)},
            "tgt": {"width": tw, "height": th, "aspect": round(ta, 4)},
            "aspect_diff_pct": round(abs(ta - sa) / sa * 100, 2) if sa else None,
        },
        "faces": {
            "src_count": len(src_faces_norm),
            "tgt_count": len(tgt_faces_norm),
            "src_faces": src_faces_norm,
            "tgt_faces": tgt_faces_norm,
            "pairs": face_pairs,
        },
        "notes": [
            "Face detection uses OpenCV Haar cascade (frontal only, may miss profile/occluded).",
            "Face pairs are matched by left-to-right ordering; verify pairing is sensible.",
            "shift_x_frac / shift_y_frac are DIFFERENCES (tgt - src) as fraction of frame.",
            "width_scale / height_scale are RATIOS (tgt / src); 1.0 = unchanged.",
        ],
    }

    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
