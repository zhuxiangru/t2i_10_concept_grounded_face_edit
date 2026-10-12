"""Probe gpt-image-2 mask semantics, then run bbox-mask local repair.

Two modes:

  --probe
      Synthetic diagnostic: a src split red|blue with a white circle, plus a mask
      whose transparent region is ONLY the bottom-right quadrant. Ask the model to
      fill "the editable region" with green and see which quadrant changes. This
      settles the mask convention EMPIRICALLY instead of trusting docs — OpenAI's
      rule is "transparent = repaint", but this is a relay endpoint and may differ.
      Getting it backwards would repaint exactly the regions we meant to protect.

  --repair
      Real work: for each failing case, build a mask from the DP1_execution ROI
      (the region the instruction AUTHORISES changing), regenerate only that
      region, and re-verify.

Why the mask comes from DP1, not from the violated ROI
------------------------------------------------------
An earlier plan in this project was "take the bbox of the failing ROI and use it
as the mask". That is backwards and would make things worse: a DP4_preserve
violation marks a region that was wrongly CHANGED and must be preserved. Masking
it in tells the model to keep editing the very area it should have left alone.

The mask must be the authorised-edit region (DP1_execution): editable inside,
mechanically untouched outside. Only then do preserve-class failures disappear by
construction — and preserve-class is 73% of all violations on train96 (56 of them
DP4_preserve alone), with 91% of failing cases containing at least one.

Routing: a mask that covers most of the frame is not a mask
-----------------------------------------------------------
DP1 coverage on train96 failures is 32% median / 42% mean, and 18 of 55 cases
cover >=50% (8 are literally [0,0,1000,1000]) — identity_swap, stylize_preserve_id,
pose_action are globally scoped by nature. For those, masking buys nothing, so
they are routed to full-image regeneration and TALLIED SEPARATELY. Mixing them
into the mask arm would launder full-regen results into the mask's score and hide
whether masking actually worked.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.run_mask_repair --probe
    python3 -m rubric_learning_v6.scripts.run_mask_repair --repair --limit 30
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
REPO = ROOT.parent
sys.path.insert(0, str(REPO / "target_image_generation" / "src"))

import requests
from PIL import Image, ImageDraw, ImageFilter

from rubric_learning_v6.orchestrator.judge_uid import judge_uid
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import resolve_paths
import config as _gencfg

V5_ROOT = Path(__file__).parent.parent
RESULT = (V5_ROOT / "snapshots/p6_26_before_del_resize_auth_20260803"
          / "results/v5_train96_a2base.jsonl")
GT_REGISTRY = V5_ROOT / "gt_registry/gt_authoritative.json"
BLINDED_INPUT = ROOT / "rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl"

OUTPUT = V5_ROOT / "rounds/round3/mask_repair.jsonl"
IMG_DIR = REPO / "target_image_generation/outputs/mask_repair"

PRESERVE = {"DP3_scope", "DP4_preserve", "DP5_body_skin"}
COVERAGE_CUTOFF = 0.50   # >= this -> full regen instead of mask

_lock = threading.Lock()


# ---------------------------------------------------------------- api

# Two generation backends, because they differ in the one property that matters.
#
# gpt-image-2 via /images/edits: the `mask` parameter is DROPPED by the relay.
# Proven, not assumed — a deliberately size-mismatched mask (512 vs 1024 image)
# returns HTTP 200 instead of the 400 the documented API requires, so the mask
# never reaches the backend for validation. A 4-quadrant probe confirms the
# behaviour: all four squares were edited when only one was inside the mask.
# So gpt-image-2 here CANNOT do local editing. This is a relay limitation; it
# says nothing about whether the underlying model supports masks.
#
# gemini-*-image-preview via /chat/completions: honours the mask. Same probe gave
# BR=100%, TL/TR/BL=0%, with 0.2% of pixels changed outside the mask (JPEG noise).
# Quirks: not served on /images/edits (404), and the image comes back as a
# markdown data-URI inside `content`, not in an `images` field.
GEMINI_MASK_PROMPT = (
    "You are given TWO images:\n"
    "  IMAGE 1 = the photo to edit\n"
    "  IMAGE 2 = a mask. Its WHITE area marks the ONLY region you may change.\n\n"
    "Apply this edit instruction, but ONLY inside the white mask region:\n"
    "  {instruction}\n\n"
    "Everything outside the white mask region must remain EXACTLY as in IMAGE 1 — "
    "identical pixels, same colours, same lighting, same background, same identity. "
    "Blend the edited region naturally into its surroundings so there is no visible "
    "seam or boundary. Return the edited image."
)

GEMINI_FULL_PROMPT = (
    "Apply this edit instruction to the image:\n  {instruction}\n\n"
    "Change only what the instruction requires. Everything the instruction does not "
    "mention must remain exactly as in the original. Return the edited image."
)


def _extract_data_uri_image(content):
    """Gemini returns the image as a markdown data-URI inside message content."""
    import re
    if not isinstance(content, str):
        content = str(content)
    m = re.search(r"data:image/[a-zA-Z]+;base64,([A-Za-z0-9+/=]+)", content)
    return base64.b64decode(m.group(1)) if m else None


def _post_gemini(src_bytes, mask_bytes, instruction, args):
    """Edit via a Gemini image model on /chat/completions. Returns (ok, bytes|err)."""
    tmpl = GEMINI_MASK_PROMPT if mask_bytes is not None else GEMINI_FULL_PROMPT
    content = [{"type": "text", "text": tmpl.format(instruction=instruction)},
               {"type": "image_url", "image_url": {
                   "url": "data:image/png;base64," + base64.b64encode(src_bytes).decode()}}]
    if mask_bytes is not None:
        content.append({"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + base64.b64encode(mask_bytes).decode()}})
    payload = {"model": args.model, "messages": [{"role": "user", "content": content}]}
    last = ""
    for attempt in range(args.retries + 1):
        try:
            r = requests.post(f"{args.base_url.rstrip('/')}/chat/completions",
                              headers={"Authorization": f"Bearer {args.api_key}",
                                       "Content-Type": "application/json"},
                              json=payload, timeout=args.timeout)
        except requests.RequestException as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 200:
            msg = r.json()["choices"][0]["message"]
            imgs = msg.get("images") or []
            if imgs:
                u = imgs[0].get("image_url", {}).get("url", "")
                if u.startswith("data:"):
                    return True, base64.b64decode(u.split(",", 1)[1])
            b = _extract_data_uri_image(msg.get("content"))
            if b:
                return True, b
            return False, f"no image in response: {str(msg.get('content'))[:200]}"
        last = f"HTTP {r.status_code}: {r.text[:200]}"
        if r.status_code in (408, 425, 429, 500, 502, 503, 504):
            time.sleep(min(5 * (attempt + 1), 30))
            continue
        return False, last
    return False, last


def _post_edit(src_bytes, mask_bytes, prompt, args, src_name="src.png"):
    """POST /images/edits, optionally with a mask. Returns (ok, bytes_or_error).

    NOTE: on the relays tested, `mask` is dropped here — use a Gemini model
    (routed via _post_gemini) when local editing is actually required.
    """
    files = {"image": (src_name, src_bytes, "image/png")}
    if mask_bytes is not None:
        files["mask"] = ("mask.png", mask_bytes, "image/png")
    data = {"model": args.model, "prompt": prompt, "n": "1", "size": args.size}
    last = ""
    for attempt in range(args.retries + 1):
        try:
            r = requests.post(f"{args.base_url.rstrip('/')}/images/edits",
                              headers={"Authorization": f"Bearer {args.api_key}"},
                              files=files, data=data, timeout=args.timeout)
        except requests.RequestException as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 200:
            e = r.json()["data"][0]
            if "b64_json" in e:
                return True, base64.b64decode(e["b64_json"])
            img = requests.get(e["url"], timeout=args.timeout)
            return (True, img.content) if img.status_code == 200 else \
                   (False, f"url fetch HTTP {img.status_code}")
        last = f"HTTP {r.status_code}: {r.text[:200]}"
        # 500 "系统繁忙" on this relay has been a whole-channel outage, not a
        # per-request fluke; retry but do not paper over it.
        if r.status_code in (408, 425, 429, 500, 502, 503, 504):
            time.sleep(min(5 * (attempt + 1), 30))
            continue
        return False, last
    return False, last


def generate(src_bytes, mask_bytes, instruction, args, src_name="src.png"):
    """Dispatch to whichever backend can honour a mask."""
    if "gemini" in args.model.lower():
        return _post_gemini(src_bytes, mask_bytes, instruction, args)
    return _post_edit(src_bytes, mask_bytes, instruction, args, src_name=src_name)


# ---------------------------------------------------------------- probe

def probe(args):
    """Settle the mask convention empirically."""
    d = Path("/tmp/mask_probe")
    d.mkdir(parents=True, exist_ok=True)
    W = H = 1024
    im = Image.new("RGB", (W, H))
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, W // 2, H], fill=(200, 40, 40))
    dr.rectangle([W // 2, 0, W, H], fill=(40, 60, 200))
    dr.ellipse([W // 2 - 140, H // 2 - 140, W // 2 + 140, H // 2 + 140],
               fill=(250, 250, 250))
    src_p = d / "src.png"
    im.save(src_p)

    # Transparent ONLY in the bottom-right quadrant.
    m = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    px = m.load()
    for y in range(H // 2, H):
        for x in range(W // 2, W):
            px[x, y] = (0, 0, 0, 0)
    mask_p = d / "mask_transparent_BR.png"
    m.save(mask_p)

    print("probe: mask transparent region = BOTTOM-RIGHT quadrant")
    print("asking the model to fill the EDITABLE region with green ...")
    ok, res = _post_edit(src_p.read_bytes(), mask_p.read_bytes(),
                         "Fill the editable region with solid bright green. "
                         "Leave everything else exactly unchanged.", args)
    if not ok:
        print(f"\n❌ probe FAILED: {res}")
        print("   (if this is HTTP 500 系统繁忙, the relay's image channel is down —")
        print("    verified by /images/generations failing too while gpt-5.4 chat works)")
        return 1
    out_p = d / "out.png"
    out_p.write_bytes(res)

    # Measure greenness per quadrant to read off the convention.
    out = Image.open(out_p).convert("RGB").resize((W, H))
    def greenness(box):
        reg = out.crop(box)
        px = list(reg.getdata())
        n = len(px)
        return sum(1 for r, g, b in px if g > 120 and g > r + 40 and g > b + 40) / n
    quads = {
        "top-left":     (0, 0, W // 2, H // 2),
        "top-right":    (W // 2, 0, W, H // 2),
        "bottom-left":  (0, H // 2, W // 2, H),
        "bottom-right": (W // 2, H // 2, W, H),
    }
    print(f"\n{'quadrant':>14} {'green fraction':>15}")
    scores = {}
    for k, box in quads.items():
        g = greenness(box)
        scores[k] = g
        mark = "  <- mask was TRANSPARENT here" if k == "bottom-right" else ""
        print(f"{k:>14} {g:>14.1%}{mark}")
    top = max(scores, key=lambda k: scores[k])
    print(f"\nmost-changed quadrant: {top}")
    if top == "bottom-right" and scores[top] > 0.3:
        print("✅ CONVENTION: transparent = REPAINT (standard OpenAI semantics)")
        print("   -> build masks with the authorised-edit region TRANSPARENT")
    elif scores[top] > 0.3:
        print("⚠️  CONVENTION IS INVERTED or ignored — transparent region was NOT")
        print("   the one repainted. Do NOT run --repair until this is resolved;")
        print("   a wrong convention repaints exactly what we meant to protect.")
    else:
        print("⚠️  No region clearly turned green — the endpoint may ignore `mask`")
        print("   entirely. Inspect /tmp/mask_probe/out.png by eye before trusting it.")
    print(f"\nartifacts: {d}/src.png  {d}/mask_transparent_BR.png  {out_p}")
    return 0


# ---------------------------------------------------------------- repair

def bbox_1000_to_px(bbox, w, h, pad_frac):
    """bbox in 0-1000 space -> pixel box, padded, clamped."""
    x0, y0, x1, y1 = [v / 1000.0 for v in bbox]
    pw, ph = (x1 - x0) * pad_frac, (y1 - y0) * pad_frac
    x0, x1 = max(0.0, x0 - pw), min(1.0, x1 + pw)
    y0, y1 = max(0.0, y0 - ph), min(1.0, y1 + ph)
    return (int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))


def build_mask(size, boxes_px):
    """RGBA mask: transparent inside the authorised boxes, opaque elsewhere."""
    w, h = size
    m = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    d = ImageDraw.Draw(m)
    for b in boxes_px:
        d.rectangle(b, fill=(0, 0, 0, 0))
    return m


def paste_back(src_img, gen_img, boxes_px, feather):
    """Composite: keep gen_img ONLY inside boxes_px, take everything else from src.

    This is what actually makes preserve-class failures impossible. Asking a model
    to "leave the rest unchanged" does not work -- measured leakage outside the
    authorised region was 9.5-39.8% on real photos with Gemini (which does honour
    masks on synthetic images), and gpt-image-2 ignores the mask parameter outright.
    Compositing makes the protected pixels bit-identical to the source by
    construction, so it does not matter whether the generator respected anything.

    The generator returns a different resolution than the source (measured:
    1024x682 in -> 1537x1023 out with size=auto). Aspect ratio is preserved, so a
    plain resize back to the source size is geometrically safe. size=1024x1024
    would NOT be -- it forces 1:1 and distorts the image, which silently
    invalidates every bbox.

    feather softens the boundary so the seam is a gradient rather than a step.
    """
    if gen_img.size != src_img.size:
        gen_img = gen_img.resize(src_img.size, Image.LANCZOS)

    # Alpha: 255 inside authorised boxes (take generated), 0 outside (keep source).
    # Built with numpy, not ImageDraw.rectangle: that draws xy INCLUSIVE of x1/y1
    # while every other box computation here (and the leakage check) uses half-open
    # numpy slicing. The one-pixel disagreement made the composite write a row and
    # column outside the region we claim is protected -- caught by the self-test.
    import numpy as np
    w, h = src_img.size
    am = np.zeros((h, w), dtype=np.uint8)
    for (x0, y0, x1, y1) in boxes_px:
        am[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = 255
    alpha = Image.fromarray(am, mode="L")
    if feather > 0:
        alpha = alpha.filter(ImageFilter.GaussianBlur(radius=feather))

    out = Image.composite(gen_img, src_img, alpha)
    return out, alpha


def seam_metrics(src_img, out_img, boxes_px, band=6):
    """Quantify the seam the verifier cannot see.

    The verifier scores edit compliance (M/P/F, DP taxonomy). It has no notion of
    blending, boundary continuity or lighting consistency, so a composited image
    with a visible seam can PASS. These numbers are the substitute check:

      boundary_delta  mean abs pixel difference in a thin band just inside vs just
                      outside each box edge. High = visible step.
      interior_delta  same measure well away from any boundary, as a baseline for
                      how different the two images are in general.
      ratio           boundary_delta / interior_delta. Near 1 means the boundary is
                      no more discontinuous than the image already is; >>1 means a
                      real seam.
    """
    import numpy as np
    a = np.asarray(src_img.convert("RGB")).astype(float)
    b = np.asarray(out_img.convert("RGB")).astype(float)
    w, h = src_img.size
    diff = np.abs(a - b).mean(axis=2)

    edge = np.zeros((h, w), dtype=bool)
    for (x0, y0, x1, y1) in boxes_px:
        for yy in (y0, y1):
            y_lo, y_hi = max(0, yy - band), min(h, yy + band)
            edge[y_lo:y_hi, max(0, x0 - band):min(w, x1 + band)] = True
        for xx in (x0, x1):
            x_lo, x_hi = max(0, xx - band), min(w, xx + band)
            edge[max(0, y0 - band):min(h, y1 + band), x_lo:x_hi] = True

    interior = np.zeros((h, w), dtype=bool)
    for (x0, y0, x1, y1) in boxes_px:
        interior[min(h, y0 + band * 3):max(0, y1 - band * 3),
                 min(w, x0 + band * 3):max(0, x1 - band * 3)] = True
    interior &= ~edge

    bd = float(diff[edge].mean()) if edge.any() else 0.0
    idl = float(diff[interior].mean()) if interior.any() else 0.0
    return {
        "boundary_delta": round(bd, 2),
        "interior_delta": round(idl, 2),
        "ratio": round(bd / idl, 2) if idl > 0.01 else None,
    }


def dp1_boxes_and_coverage(rec):
    """DP1_execution ROIs = the authorised edit region. Returns (bboxes, coverage)."""
    boxes = [r["bbox"] for r in (rec.get("rois") or [])
             if r.get("dp_category") == "DP1_execution" and r.get("bbox")]
    if not boxes:
        return [], 0.0
    # Coverage of the single largest box, in 0-1 units. Deliberately not a true
    # union area (boxes overlap); the max is enough to route, and overstating
    # coverage only pushes borderline cases to the safer full-regen arm.
    cov = max(((b[2] - b[0]) * (b[3] - b[1])) / 1e6 for b in boxes)
    return boxes, cov


def write(rec):
    with _lock:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        with OUTPUT.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def repair_one(case, rec, args, idx, total):
    uid = case["uid"]
    boxes, cov = dp1_boxes_and_coverage(rec)
    arm = "full_regen" if (cov >= args.cutoff or not boxes) else "mask"

    try:
        src_path, _ = resolve_paths(uid, case["op"], case.get("source_subset", ""))
    except FileNotFoundError as e:
        print(f"[{idx}/{total}] SKIP {uid}: {e}", flush=True)
        return None

    src_img = Image.open(src_path).convert("RGB")
    w, h = src_img.size
    buf = IMG_DIR / f".{uid}_src.png"
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    src_img.save(buf)
    src_bytes = buf.read_bytes()

    mask_bytes = None
    boxes_px = []
    if arm == "mask":
        boxes_px = [bbox_1000_to_px(b, w, h, args.pad) for b in boxes]
        mp = IMG_DIR / f".{uid}_mask.png"
        build_mask((w, h), boxes_px).save(mp)
        mask_bytes = mp.read_bytes()

    print(f"[{idx}/{total}] {uid} arm={arm} cov={cov:.0%} boxes={len(boxes)} "
          f"generating...", flush=True)
    t0 = time.time()
    ok, res = generate(src_bytes, mask_bytes, case["instruction"], args,
                       src_name=f"{uid}.png")
    gen_s = round(time.time() - t0, 1)
    if not ok:
        print(f"[{idx}/{total}] {uid} GEN FAILED: {str(res)[:180]}", flush=True)
        write({"uid": uid, "op": case["op"], "arm": arm, "coverage": cov,
               "stage": "generate", "status": "error", "error": str(res),
               "gen_elapsed_s": gen_s})
        return None

    tgt_p = IMG_DIR / f"{uid}_{arm}.png"
    raw_p = IMG_DIR / f"{uid}_{arm}_rawgen.png"
    raw_p.write_bytes(res)

    # ---- composite: force everything outside the authorised region back ----
    # This is the step that makes preserve-class failure impossible. Both
    # generators leak: gpt-image-2 ignores `mask` entirely, and Gemini (which does
    # honour it on synthetic images) leaked 9.5-39.8% on real photos. Compositing
    # sidesteps the question -- protected pixels come from the source, bit for bit.
    leak = None
    seam = None
    if arm == "mask" and boxes_px:
        gen_img = Image.open(raw_p).convert("RGB")
        composited, _alpha = paste_back(src_img, gen_img, boxes_px, args.feather)
        composited.save(tgt_p)

        import numpy as np
        a = np.asarray(src_img).astype(int)
        b = np.asarray(composited).astype(int)
        diff = np.abs(a - b).sum(axis=2) > 40
        prot = np.ones((h, w), dtype=bool)
        for (x0, y0, x1, y1) in boxes_px:
            prot[y0:y1, x0:x1] = False
        # With feathering, a thin ring just outside each box blends, so a small
        # nonzero value here is expected and intended -- not a leak.
        leak = {
            "outside_changed_frac": round(float(diff[prot].mean()), 4),
            "inside_changed_frac": round(float(diff[~prot].mean()), 4)
            if (~prot).any() else None,
            "protected_area_frac": round(float(prot.mean()), 4),
            "feather": args.feather,
        }
        seam = seam_metrics(src_img, composited, boxes_px)
    else:
        # full_regen arm: nothing to composite, the whole frame is authorised.
        Image.open(raw_p).convert("RGB").save(tgt_p)

    print(f"[{idx}/{total}] {uid} verifying (gen {gen_s}s)...", flush=True)
    t1 = time.time()
    try:
        vres = judge_uid(uid=uid, op=case["op"], instruction=case["instruction"],
                         src_path=str(src_path), tgt_path=str(tgt_p),
                         task_context=case.get("task_context", "precision_edit"),
                         verbose=False)
    except Exception as e:
        print(f"[{idx}/{total}] {uid} VERIFY CRASHED: {type(e).__name__}: {e}",
              flush=True)
        write({"uid": uid, "op": case["op"], "arm": arm, "coverage": cov,
               "stage": "verify", "status": "verifier_crash",
               "error": f"{type(e).__name__}: {e}", "tgt_path": str(tgt_p)})
        return None
    ver_s = round(time.time() - t1, 1)

    if vres.get("error"):
        write({"uid": uid, "op": case["op"], "arm": arm, "coverage": cov,
               "stage": "verify", "status": "verifier_error",
               "error": vres["error"], "tgt_path": str(tgt_p)})
        print(f"[{idx}/{total}] {uid} VERIFY ERROR: {vres['error'][:150]}", flush=True)
        return None

    agg = vres.get("aggregated") or {}
    dps = agg.get("dp_scores") or {}
    pres_v = sum(e.get("num_violations", 0) for dp, e in dps.items()
                 if isinstance(e, dict) and dp in PRESERVE)
    other_v = sum(e.get("num_violations", 0) for dp, e in dps.items()
                  if isinstance(e, dict) and dp not in PRESERVE)

    # Same measurement on the ORIGINAL full-regen target, so each case is its own
    # control -- absolute pass rate says little on cases pre-selected as failures.
    o_dps = (rec.get("aggregated") or {}).get("dp_scores") or {}
    o_pres = sum(e.get("num_violations", 0) for dp, e in o_dps.items()
                 if isinstance(e, dict) and dp in PRESERVE)
    o_other = sum(e.get("num_violations", 0) for dp, e in o_dps.items()
                  if isinstance(e, dict) and dp not in PRESERVE)

    out = {
        "uid": uid, "op": case["op"], "arm": arm, "coverage": cov,
        "stage": "verify", "status": "ok",
        "verdict": agg.get("verdict"), "severity": agg.get("severity"),
        "min_score": agg.get("min_score"), "min_score_dp": agg.get("min_score_dp"),
        "preserve_violations": pres_v, "other_violations": other_v,
        "orig_verdict": (rec.get("aggregated") or {}).get("verdict"),
        "orig_preserve_violations": o_pres, "orig_other_violations": o_other,
        "dp1_boxes_1000": boxes, "dp1_boxes_px": boxes_px, "pad": args.pad,
        "mask_leakage": leak,
        "seam": seam,
        "model": args.model,
        "raw_gen_path": str(raw_p),
        "src_path": str(src_path), "tgt_path": str(tgt_p),
        "instruction": case["instruction"],
        "gen_elapsed_s": gen_s, "verify_elapsed_s": ver_s,
        "verifier_result": vres,
    }
    write(out)
    leak_s = ""
    if leak and "outside_changed_frac" in leak:
        leak_s = f" leak={leak['outside_changed_frac']:.1%}"
    seam_s = ""
    if seam and seam.get("ratio") is not None:
        seam_s = f" seam_ratio={seam['ratio']}"
    print(f"[{idx}/{total}] {uid} -> {agg.get('verdict')} "
          f"preserve {o_pres}->{pres_v}  other {o_other}->{other_v}"
          f"{leak_s}{seam_s} [gen {gen_s}s ver {ver_s}s]", flush=True)
    return out


def report():
    if not OUTPUT.exists():
        print("no results yet")
        return
    rows = [json.loads(l) for l in OUTPUT.open() if l.strip()]
    ok = [r for r in rows if r.get("status") == "ok"]
    err = [r for r in rows if r.get("status") != "ok"]
    print("\n" + "=" * 72)
    print("MASK REPAIR RESULT")
    print("=" * 72)
    if err:
        print(f"⚠️  {len(err)} case(s) errored, EXCLUDED from all rates below")
    for arm in ("mask", "full_regen"):
        a = [r for r in ok if r["arm"] == arm]
        if not a:
            continue
        n = len(a)
        passed = sum(1 for r in a if r["verdict"] in ("pass", "border-pass"))
        pres_before = sum(r["orig_preserve_violations"] for r in a)
        pres_after = sum(r["preserve_violations"] for r in a)
        oth_before = sum(r["orig_other_violations"] for r in a)
        oth_after = sum(r["other_violations"] for r in a)
        print(f"\n--- arm = {arm}  (n={n}) ---")
        print(f"  now passing:          {passed}/{n} ({100.0*passed/n:.0f}%)")
        print(f"  preserve violations:  {pres_before} -> {pres_after}"
              f"  ({pres_after-pres_before:+d})")
        print(f"  other violations:     {oth_before} -> {oth_after}"
              f"  ({oth_after-oth_before:+d})")
        if arm == "mask":
            leaks = [r["mask_leakage"]["outside_changed_frac"] for r in a
                     if isinstance(r.get("mask_leakage"), dict)
                     and "outside_changed_frac" in r["mask_leakage"]]
            if leaks:
                leaks.sort()
                print(f"  leakage outside authorised region (composited):")
                print(f"    median {leaks[len(leaks)//2]:.2%}  max {leaks[-1]:.2%}")
                print(f"    ^ should be ~0 apart from the feathered ring; the")
                print(f"      composite takes protected pixels from the source.")
            ratios = [r["seam"]["ratio"] for r in a
                      if isinstance(r.get("seam"), dict) and r["seam"].get("ratio")]
            if ratios:
                ratios.sort()
                print(f"  seam ratio (boundary discontinuity / interior baseline):")
                print(f"    median {ratios[len(ratios)//2]}  max {ratios[-1]}")
                print(f"    ^ near 1 = no worse than the image's own variation;")
                print(f"      >>1 = a real seam. The verifier CANNOT see this.")
            print("  preserve should drop sharply if this works; 'other' is the")
            print("  honest check that we did not trade one failure class for another.")
    print("\n" + "=" * 72)
    print("REMINDER: the verifier does NOT check for seams, blending or lighting")
    print("discontinuity. A composited image with visible seams can PASS. Inspect")
    print("the accepted images by eye before using any of them as SFT targets.")
    print("=" * 72)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--repair", action="store_true")
    ap.add_argument("--report_only", action="store_true")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--uids", nargs="*")
    ap.add_argument("--pad", type=float, default=0.05,
                    help="bbox padding as a fraction of box size (blend margin)")
    ap.add_argument("--feather", type=float, default=8.0,
                    help="Gaussian blur radius on the composite boundary, px")
    ap.add_argument("--cutoff", type=float, default=COVERAGE_CUTOFF)
    ap.add_argument("--case_workers", type=int, default=2)
    ap.add_argument("--base_url", default=getattr(_gencfg, "BASE_URL", None))
    ap.add_argument("--api_key", default=os.environ.get("OPENAI_API_KEY")
                    or getattr(_gencfg, "API_KEY", None))
    ap.add_argument("--model", default=getattr(_gencfg, "MODEL", "gpt-image-2"))
    ap.add_argument("--size", default="auto")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--retries", type=int, default=3)
    args = ap.parse_args()

    if args.report_only:
        report()
        return 0
    if args.probe:
        return probe(args)
    if not args.repair:
        ap.print_help()
        return 1

    with GT_REGISTRY.open() as f:
        gt = json.load(f)["gt"]
    recs = {}
    for line in RESULT.open():
        line = line.strip()
        if line:
            d = json.loads(line)
            if not d.get("error"):
                recs[d["uid"]] = d
    cases = {json.loads(l)["uid"]: json.loads(l)
             for l in BLINDED_INPUT.open() if l.strip()}

    # Only real failures are worth repairing.
    todo = [u for u in recs if gt.get(u) == "fail" and u in cases]
    if args.uids:
        todo = [u for u in todo if u in set(args.uids)]
    # Resume: skip uids already scored ok.
    if OUTPUT.exists():
        done = {json.loads(l)["uid"] for l in OUTPUT.open()
                if l.strip() and json.loads(l).get("status") == "ok"}
        todo = [u for u in todo if u not in done]
    todo = todo[: args.limit] if args.limit else todo

    n_mask = sum(1 for u in todo if dp1_boxes_and_coverage(recs[u])[1] < args.cutoff
                 and dp1_boxes_and_coverage(recs[u])[0])
    print("=" * 72)
    print(f"cases:        {len(todo)}  (mask arm ~{n_mask}, full_regen ~{len(todo)-n_mask})")
    print(f"mask from:    DP1_execution ROIs, pad={args.pad}, cutoff={args.cutoff}")
    print(f"out:          {OUTPUT}")
    print("=" * 72)

    total = len(todo)
    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(max_workers=args.case_workers) as ex:
        futs = [ex.submit(repair_one, cases[u], recs[u], args, i, total)
                for i, u in enumerate(todo, 1)]
        for f in as_completed(futs):
            try:
                f.result()
            except Exception as e:
                print(f"case crashed: {type(e).__name__}: {e}", flush=True)
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
