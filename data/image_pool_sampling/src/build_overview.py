"""Build per-op overview images: 20 sample rows of (src, tgt, instruction).

Output: review/overview_<op>.png (12 files).

Each row:
  | src thumbnail | tgt thumbnail | wrapped instruction text |

Uses PIL. Picks the first 20 entries that have both src and tgt on disk,
prefers entries whose tgt is NOT in tgt_bak_1024 (i.e. the new aspect-correct
ones). Falls back to including bak entries if not enough fresh ones.

Usage:
  python -m src.build_overview --root outputs --out_dir review --per_op 20
"""

import argparse
import json
import logging
import os
import random
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

ROW_H = 220
THUMB_W = ROW_H
TEXT_W = 600
PAD = 8
HEADER_H = 36


def load_font(size):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def fit_thumb(path, target_w, target_h):
    """Return RGB thumbnail with letterbox to target_w x target_h."""
    try:
        img = Image.open(path).convert("RGB")
    except Exception:
        img = Image.new("RGB", (target_w, target_h), (240, 240, 240))
    img.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (target_w, target_h), (245, 245, 245))
    canvas.paste(img, ((target_w - img.width) // 2, (target_h - img.height) // 2))
    return canvas


def wrap_text(draw, text, font, max_w):
    """Word-wrap text to fit max_w pixels. Returns list of lines."""
    if not text:
        return []
    words = text.split()
    lines, cur = [], []
    for w in words:
        cand = " ".join(cur + [w])
        bbox = draw.textbbox((0, 0), cand, font=font)
        if bbox[2] - bbox[0] <= max_w:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def build_overview_for_op(op_dir, out_path, per_op, project_root):
    op = op_dir.name
    tgt_dir = op_dir / "tgt_v2"
    if not tgt_dir.exists():
        log.warning("[%s] no tgt_v2 dir, skip", op)
        return False

    # uid -> record from all.jsonl
    rec_by_uid = {}
    with open(op_dir / "all.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                if r.get("uid"):
                    rec_by_uid[r["uid"]] = r
            except json.JSONDecodeError:
                continue

    # collect generated tgts
    candidates = []
    for png in sorted(tgt_dir.glob("*.png")):
        uid = png.stem
        rec = rec_by_uid.get(uid)
        if not rec:
            continue
        sp = rec.get("src_path")
        if not sp:
            continue
        if not sp.startswith("/"):
            sp = os.path.join(project_root, sp)
        if not os.path.exists(sp):
            continue
        candidates.append((uid, sp, str(png), rec.get("instruction", "")))

    if not candidates:
        log.warning("[%s] no usable candidates", op)
        return False

    rng = random.Random(hash(op) & 0xFFFFFFFF)
    rng.shuffle(candidates)
    chosen = candidates[:per_op]
    n = len(chosen)
    log.info("[%s] %d rows", op, n)

    width = THUMB_W * 2 + TEXT_W + PAD * 4
    height = HEADER_H + n * (ROW_H + PAD) + PAD
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    title_font = load_font(20)
    text_font  = load_font(14)
    small_font = load_font(11)

    draw.text((PAD, 8), "%s  -  %d samples" % (op, n), fill=(20, 20, 20), font=title_font)

    y = HEADER_H
    for uid, src_path, tgt_path, instruction in chosen:
        src_thumb = fit_thumb(src_path, THUMB_W, ROW_H)
        tgt_thumb = fit_thumb(tgt_path, THUMB_W, ROW_H)
        canvas.paste(src_thumb, (PAD, y))
        canvas.paste(tgt_thumb, (PAD * 2 + THUMB_W, y))

        text_x = PAD * 3 + THUMB_W * 2
        # uid line
        draw.text((text_x, y), uid, fill=(120, 120, 120), font=small_font)
        # wrapped instruction
        lines = wrap_text(draw, instruction or "(no instruction)", text_font, TEXT_W - 4)
        ty = y + 16
        max_lines = (ROW_H - 16) // 18
        for ln in lines[:max_lines]:
            draw.text((text_x, ty), ln, fill=(20, 20, 20), font=text_font)
            ty += 18
        if len(lines) > max_lines:
            draw.text((text_x, ty - 18), "...", fill=(120, 120, 120), font=text_font)

        # row separator
        draw.line([(0, y + ROW_H + PAD - 1), (width, y + ROW_H + PAD - 1)],
                  fill=(220, 220, 220), width=1)
        y += ROW_H + PAD

    canvas.save(out_path, "JPEG", quality=88, optimize=True)
    log.info("[%s] -> %s (%dx%d)", op, out_path, width, height)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="outputs")
    ap.add_argument("--out_dir", default="review")
    ap.add_argument("--per_op", type=int, default=20)
    ap.add_argument("--project_root",
                    default="/home/featurize/work/t2i_10_concept_grounded_face_edit")
    ap.add_argument("--ops", default="",
                    help="optional comma-separated ops; default = all")
    args = ap.parse_args()

    root = Path(args.root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.ops:
        op_dirs = [root / op for op in args.ops.split(",") if op]
    else:
        op_dirs = sorted([d for d in root.iterdir() if d.is_dir()])

    ok = 0
    for d in op_dirs:
        if not (d / "all.jsonl").exists():
            continue
        out_path = out_dir / ("overview_" + d.name + ".jpg")
        if build_overview_for_op(d, out_path, args.per_op, args.project_root):
            ok += 1
    log.info("DONE: %d overview images in %s", ok, out_dir)


if __name__ == "__main__":
    main()
