"""Render mask-repair results as a single self-contained HTML for eyeball review.

The verifier is blind to seams / blending / lighting discontinuity, so a
composited image can pass its checks while looking obviously pasted. This page is
the human check the verifier cannot do. Per case it shows four panels side by side:

  SOURCE       the original
  RAW GEN      what the generator returned (before compositing) -- shows how much
               it drifted; the whole point of pasteback is that this drift outside
               the box gets discarded
  COMPOSITE    the actual output = generated pixels inside the DP1 box, source
               pixels outside, feathered at the boundary. THIS is what would become
               an SFT target -- inspect its seams.
  DIFF         |source - composite|, brightened. Anything lit up outside the green
               box is either the feather ring or a real leak.

The green rectangle is the DP1 authorised-edit region (the mask). Look along its
edge in COMPOSITE for a visible step in colour/texture/lighting.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v5.scripts.gen_mask_repair_html \
        [--in rounds/round3/mask_repair.jsonl] [--out mask_repair_review.html]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

V5_ROOT = Path(__file__).parent.parent


def _b64(img, max_w=520):
    """Downscale for the page and return an inline data-URI."""
    if img.width > max_w:
        img = img.resize((max_w, round(img.height * max_w / img.width)), Image.LANCZOS)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _with_boxes(path, boxes_px, ref_size=None):
    """Open an image (resized to ref_size if given) and draw the DP1 boxes."""
    im = Image.open(path).convert("RGB")
    if ref_size and im.size != ref_size:
        im = im.resize(ref_size, Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for b in (boxes_px or []):
        d.rectangle(b, outline=(0, 230, 0), width=max(3, im.width // 300))
    return im


def _diff_img(src, comp):
    a = np.asarray(src.convert("RGB")).astype(int)
    b = np.asarray(comp.convert("RGB").resize(src.size)).astype(int)
    d = np.abs(a - b).sum(axis=2)
    d = np.clip(d * 2, 0, 255).astype("uint8")     # brighten
    return Image.fromarray(d, mode="L").convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp",
                    default=str(V5_ROOT / "rounds/round3/mask_repair.jsonl"))
    ap.add_argument("--out",
                    default=str(V5_ROOT / "rounds/round3/mask_repair_review.html"))
    args = ap.parse_args()

    rows = [json.loads(l) for l in open(args.inp) if l.strip()]
    ok = [r for r in rows if r.get("status") == "ok"]
    if not ok:
        print("no ok rows")
        return 1

    cards = []
    for r in ok:
        src = Image.open(r["src_path"]).convert("RGB")
        ref = src.size
        boxes = r.get("dp1_boxes_px") or []
        src_b = _with_boxes(r["src_path"], boxes)
        raw_b = _with_boxes(r["raw_gen_path"], boxes, ref_size=ref) \
            if r.get("raw_gen_path") else src_b
        comp_b = _with_boxes(r["tgt_path"], boxes, ref_size=ref)
        diff_b = _diff_img(src, Image.open(r["tgt_path"]))

        leak = r.get("mask_leakage") or {}
        seam = r.get("seam") or {}
        verdict = r.get("verdict")
        vcolor = "#1a7f37" if verdict in ("pass", "border-pass") else "#cf222e"
        badge = (f"<b style='color:{vcolor}'>{verdict}</b> "
                 f"preserve {r.get('orig_preserve_violations')}→{r.get('preserve_violations')} "
                 f"· other {r.get('orig_other_violations')}→{r.get('other_violations')} "
                 f"· leak {leak.get('outside_changed_frac', 0):.1%} "
                 f"· seam×{seam.get('ratio')}")
        panels = "".join(
            f"<figure><figcaption>{cap}</figcaption>"
            f"<img src='{_b64(im)}'></figure>"
            for cap, im in [("SOURCE", src_b), ("RAW GEN", raw_b),
                            ("COMPOSITE (SFT target)", comp_b), ("DIFF ×2", diff_b)])
        cards.append(
            f"<section><h2>{r['uid']} &nbsp;<span class=op>{r.get('op')}</span></h2>"
            f"<div class=meta>{badge}</div>"
            f"<div class=instr>{r.get('instruction','')}</div>"
            f"<div class=row>{panels}</div></section>")

    n_pass = sum(1 for r in ok if r["verdict"] in ("pass", "border-pass"))
    html = f"""<!doctype html><meta charset=utf-8>
<title>mask repair review</title>
<style>
 body{{font:14px/1.5 -apple-system,Segoe UI,sans-serif;margin:24px;background:#f6f8fa;color:#1f2328}}
 h1{{font-size:20px}}
 section{{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:16px;margin:16px 0}}
 h2{{font-size:15px;margin:0 0 6px}}
 .op{{font-weight:400;color:#656d76;font-size:13px}}
 .meta{{font-size:13px;margin-bottom:4px}}
 .instr{{color:#656d76;font-size:12px;margin-bottom:10px;max-width:1100px}}
 .row{{display:flex;gap:12px;flex-wrap:wrap}}
 figure{{margin:0}}
 figcaption{{font-size:11px;color:#656d76;margin-bottom:3px;text-transform:uppercase;letter-spacing:.03em}}
 img{{border:1px solid #d0d7de;border-radius:4px;display:block;max-width:100%}}
 .legend{{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:12px 16px;font-size:13px}}
</style>
<h1>Mask-repair review &mdash; {n_pass}/{len(ok)} pass</h1>
<div class=legend>
 Green box = DP1 authorised-edit region (the mask). <b>COMPOSITE</b> is the actual
 SFT target: generated pixels inside the box, source pixels outside, feathered.
 Look along the green edge for a visible seam &mdash; the verifier cannot.
 <b>RAW GEN</b> shows how far the model drifted before compositing discarded the
 outside. <b>DIFF</b> lit up outside the box = feather ring or leak.
</div>
{''.join(cards)}
"""
    Path(args.out).write_text(html, encoding="utf-8")
    print(f"wrote {args.out}  ({len(ok)} cases, {n_pass} pass)")
    print(f"open: file://{Path(args.out).resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
