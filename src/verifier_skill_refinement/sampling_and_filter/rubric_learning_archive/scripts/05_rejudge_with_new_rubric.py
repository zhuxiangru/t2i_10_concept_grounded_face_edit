"""05_rejudge_with_new_rubric.py — Re-judge an image set under a new rubric.

Reads:
  rubrics/round<N>.md            the rubric to inject into the judge prompt
  rounds/round<X>/sample.jsonl   (or annotations.json) — the uids + src_path
                                  + tgt_path to score
Writes:
  rounds/round<X>/judge_round<N>.jsonl  one line per uid

This calls a vision-LLM via vectorengine. The rubric Markdown is inlined
into the prompt as-is. The judge is expected to output JSON including
compliance/realism/preservation/technical/weighted/verdict/reason.

Usage:
  python 05_rejudge_with_new_rubric.py \\
      --rubric rubrics/round1.md \\
      --input rounds/round0/judge_input.jsonl \\
      --output rounds/round0/judge_round1.jsonl \\
      --model claude-sonnet-4-6 --concurrency 3

Note: --input expects records with uid, src_path (absolute), tgt_path
(absolute), instruction.  Build one from annotations.json + sample.jsonl
externally if needed.
"""

import argparse
import base64
import json
import logging
import os
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from PIL import Image
import numpy as np
from tqdm import tqdm

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.vectorengine.cn/v1"
DEFAULT_MODEL    = "claude-sonnet-4-6"
DEFAULT_TIMEOUT  = 180
RETRY_STATUSES   = {408, 425, 500, 502, 503, 504}
RATE_LIMIT_STATUSES = {429}

_lock = threading.Lock()


def append_jsonl(path, obj):
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def b64_image(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def aspect_signal(src_path, tgt_path, instruction="", threshold_pct=3.0):
    """Pre-compute geometric mismatch between src and tgt.

    Returns (signal_string_or_None, diff_pct_float). The signal is None when:
      - the diff is below threshold, OR
      - the instruction explicitly allows reframing (zoom / wide / etc.).

    Otherwise the LLM is told the exact mismatch so it can decide
    instruction-conditionally instead of eyeballing canvases. Raised for
    round 1 because Claude proved unable to detect aspect changes by sight
    on the round 0 audit; gated by instruction keyword check after the round
    2 randomness audit showed zoom instructions always falsely H1-fired.
    """
    try:
        with Image.open(src_path) as im:
            sw, sh = im.size
        with Image.open(tgt_path) as im:
            tw, th = im.size
    except Exception:
        return None, 0.0
    if sh == 0 or th == 0:
        return None, 0.0
    sr = sw / sh
    tr = tw / th
    diff_pct = abs(sr - tr) / sr * 100
    if diff_pct < threshold_pct:
        return None, diff_pct
    # Instruction-aware skip: zoom / wide / reframe phrases explicitly allow
    # aspect change. Keep keywords concrete to avoid false negatives.
    instr_low = (instruction or "").lower()
    aspect_change_keywords = (
        "zoom in", "zoom out", "close-up", "close up", "closeup",
        "wide shot", "wide angle", "full body", "full-body",
        "reframe", "re-frame", "change framing", "different framing",
        "from above", "from below", "bird's eye", "birds eye",
        "low angle", "high angle",
    )
    if any(kw in instr_low for kw in aspect_change_keywords):
        return None, diff_pct
    msg = (
        f"\n\n[ASPECT SIGNAL] Source size = {sw}x{sh} (ratio {sr:.3f}), "
        f"Target size = {tw}x{th} (ratio {tr:.3f}), diff = {diff_pct:.1f}%. "
        "The target's aspect ratio differs from the source. Treat this as a "
        "potential H1 (canvas / aspect mismatch) trigger. Fire H1 unless the "
        "instruction explicitly allows reframing — typical allowed phrases: "
        "'zoom in / zoom out', 'close-up', 'wide shot', 'add many ...' (so "
        "many objects that the original frame cannot fit), or an explicit "
        "camera-angle / viewpoint change. If the instruction is a plain "
        "color / texture / object swap, single-object replacement, or text "
        "overlay, H1 fires."
    )
    return msg, diff_pct


# stylize ops have legitimate global-color rewrites; tone-check would
# false-fire on them.
TONE_SKIP_OPS = {"stylize_preserve_id", "stylize_symbolic"}


def tone_signal(src_path, tgt_path, op, lum_thresh=0.10, sat_thresh=0.10):
    """Detect global tone/saturation drift via absolute HSV-mean diff.

    Returns (signal_string_or_None, lum_diff, sat_diff). The signal is None
    when the diff is below threshold or when the op is in TONE_SKIP_OPS
    (style transforms are expected to rewrite global colors).

    Thresholds (0.10, 0.10) chosen empirically: 0.08 over-fired on round 2
    OOD (precision 58%); 0.10 trades a few catches for cleaner precision
    while still catching the clear cases.
    Uses absolute V/S diffs (not relative) so it doesn't blow up on black-
    and-white sources.
    """
    if op in TONE_SKIP_OPS:
        return None, 0.0, 0.0
    try:
        with Image.open(src_path) as im:
            src = im.convert("HSV").resize((128, 128))
            src_arr = np.asarray(src, dtype=np.float32) / 255.0
        with Image.open(tgt_path) as im:
            tgt = im.convert("HSV").resize((128, 128))
            tgt_arr = np.asarray(tgt, dtype=np.float32) / 255.0
    except Exception:
        return None, 0.0, 0.0
    src_s, src_v = float(src_arr[..., 1].mean()), float(src_arr[..., 2].mean())
    tgt_s, tgt_v = float(tgt_arr[..., 1].mean()), float(tgt_arr[..., 2].mean())
    lum_diff = tgt_v - src_v
    sat_diff = tgt_s - src_s
    if abs(lum_diff) < lum_thresh and abs(sat_diff) < sat_thresh:
        return None, lum_diff, sat_diff
    direction = lambda d: ("+" if d >= 0 else "") + f"{d:+.3f}"
    msg = (
        f"\n\n[TONE SIGNAL] Mean luminance shifted {direction(lum_diff)} "
        f"(src {src_v:.3f} → tgt {tgt_v:.3f}), mean saturation shifted "
        f"{direction(sat_diff)} (src {src_s:.3f} → tgt {tgt_s:.3f}). The "
        "target shows a global tone/saturation shift large enough to be "
        "visible across the whole frame. Treat this as a potential H3 "
        "(out-of-scope global tone / contrast / sharpness drift) trigger. "
        "Fire H3 unless the instruction explicitly allows it — typical "
        "allowed phrases: 'warm lighting', 'sunset', 'vibrant', 'cinematic', "
        "'moody', or an explicit color-grading / mood / atmosphere change. "
        "Plain color swaps, object additions, or attribute edits do NOT "
        "permit a global tone shift; H3 fires in those cases."
    )
    return msg, lum_diff, sat_diff


# stylize ops legitimately rewrite the entire scene; object diff would
# false-fire on every patch.
OBJECT_SKIP_OPS = {"stylize_preserve_id", "stylize_symbolic"}


def object_signal(src_path, tgt_path, op, grid=8, top_k=3,
                  min_score=0.05, max_score_for_signal=None):
    """ORB-align tgt to src, find patches where src has content that
    tgt lost (likely object disappeared).

    Returns (signal_string_or_None, top_patches list-of-dicts).

    Pipeline:
    1. Resize both to longer-side 768.
    2. ORB+RANSAC affine fit (tgt -> src frame).
    3. If alignment confidence too low, return (None, []).
    4. For each grid patch (default 8x8), score = max(
         edge_drop = max(0, src_edge - tgt_edge),
         sat_drop  = max(0, src_sat  - tgt_sat),
         lum_drop_rel = max(0, src_lum - tgt_lum) / src_lum * 0.5,
       )
    5. Return top-k patches above min_score, with positions (row,col).

    Signal is None when:
      - op is in OBJECT_SKIP_OPS (style rewrite expected)
      - alignment failed (tgt too different from src to compare)
      - no patches reach min_score
    """
    if op in OBJECT_SKIP_OPS or not HAS_CV2:
        return None, []
    try:
        src = cv2.imread(src_path)
        tgt = cv2.imread(tgt_path)
        if src is None or tgt is None:
            return None, []
        def fit(im):
            h, w = im.shape[:2]
            s = 768.0 / max(h, w)
            return cv2.resize(im, (int(w*s), int(h*s)))
        src_r = fit(src)
        tgt_r = fit(tgt)
        sg = cv2.cvtColor(src_r, cv2.COLOR_BGR2GRAY)
        tg = cv2.cvtColor(tgt_r, cv2.COLOR_BGR2GRAY)
        orb = cv2.ORB_create(nfeatures=2000)
        kp1, des1 = orb.detectAndCompute(sg, None)
        kp2, des2 = orb.detectAndCompute(tg, None)
        if des1 is None or des2 is None or len(kp1) < 10 or len(kp2) < 10:
            return None, []
        bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        knn = bf.knnMatch(des1, des2, k=2)
        good = []
        for m in knn:
            if len(m) < 2: continue
            a, b = m
            if a.distance < 0.75 * b.distance:
                good.append(a)
        if len(good) < 8:
            return None, []
        pts1 = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1,1,2)
        pts2 = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1,1,2)
        # warp tgt back to src frame
        M, mask = cv2.estimateAffinePartial2D(pts2, pts1, method=cv2.RANSAC,
                                              ransacReprojThreshold=5.0)
        inliers = int(mask.sum()) if mask is not None else 0
        ratio = inliers / max(1, len(good))
        if inliers < 30 or ratio < 0.4 or M is None:
            return None, []
        h, w = src_r.shape[:2]
        warped = cv2.warpAffine(tgt_r, M, (w, h), borderValue=(0, 0, 0))

        def patch_feat(bgr):
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32) / 255.0
            sat = hsv[..., 1]; lum = hsv[..., 2]
            edges = cv2.Canny(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY),
                              80, 180).astype(np.float32) / 255.0
            ph, pw = h // grid, w // grid
            out = np.zeros((grid, grid, 3))
            for i in range(grid):
                for j in range(grid):
                    y0, y1, x0, x1 = i*ph, (i+1)*ph, j*pw, (j+1)*pw
                    out[i, j, 0] = lum[y0:y1, x0:x1].mean()
                    out[i, j, 1] = edges[y0:y1, x0:x1].mean()
                    out[i, j, 2] = sat[y0:y1, x0:x1].mean()
            return out
        sf = patch_feat(src_r)
        tf = patch_feat(warped)
        edge_drop = np.maximum(0, sf[..., 1] - tf[..., 1])
        sat_drop  = np.maximum(0, sf[..., 2] - tf[..., 2])
        lum_drop_rel = np.where(sf[..., 0] > 0.1,
                                np.maximum(0, sf[..., 0] - tf[..., 0]) / sf[..., 0],
                                0.0) * 0.5
        combined = np.maximum(edge_drop, np.maximum(sat_drop, lum_drop_rel))
        # exclude border ring (warp artifacts)
        combined[0, :] = combined[-1, :] = combined[:, 0] = combined[:, -1] = 0
        idx = np.dstack(np.unravel_index(np.argsort(combined.ravel())[::-1],
                                         combined.shape))[0][:top_k]
        top = []
        for (r, c) in idx:
            s = float(combined[r, c])
            if s < min_score:
                continue
            top.append({
                "row": int(r), "col": int(c), "score": round(s, 3),
                "edge_drop": round(float(edge_drop[r, c]), 3),
                "sat_drop":  round(float(sat_drop[r, c]),  3),
                "lum_drop_rel": round(float(lum_drop_rel[r, c]), 3),
            })
        if not top:
            return None, []
        lines = []
        for p in top:
            lines.append(
                f"  patch (row={p['row']}, col={p['col']}) of {grid}x{grid}: "
                f"combined={p['score']:.2f} "
                f"(edge_drop={p['edge_drop']:.2f}, "
                f"sat_drop={p['sat_drop']:.2f}, "
                f"lum_drop_rel={p['lum_drop_rel']:.2f})"
            )
        body = "\n".join(lines)
        msg = (
            "\n\n[OBJECT SIGNAL] ORB alignment OK. Patches where the SOURCE "
            f"has content that the TARGET appears to have lost (top {len(top)} "
            f"of {grid*grid} patches, scored by edge/saturation/luminance "
            f"drop from src → warped tgt):\n" + body + "\n"
            "Higher score = stronger candidate for H7 (object lost / "
            "altered). For each top patch, check whether the original "
            "SOURCE image has a prominent object at that grid location. "
            "If yes AND the instruction did NOT ask to remove/replace it, "
            "fire H7. If the instruction explicitly removed/replaced the "
            "object at that location (e.g. 'remove the hat', 'replace the "
            "necklace with X'), do NOT fire H7."
        )
        return msg, top
    except Exception:
        return None, []


def parse_scores(text):
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s).strip()
    obj = json.loads(s)
    out = {}
    for k in ("compliance", "realism", "preservation", "technical"):
        if k in obj:
            out[k] = float(obj[k])
    if "weighted" in obj:
        out["_weighted_explicit"] = float(obj["weighted"])
    if "verdict" in obj:
        out["_verdict_explicit"] = str(obj["verdict"]).strip().lower()
    hr = obj.get("hard_rule_fired", None)
    if hr not in (None, "", "null"):
        out["_hard_rule_fired"] = str(hr).strip()
    cl = obj.get("hard_rule_checklist", None)
    if cl:
        out["_hard_rule_checklist"] = str(cl)[:2000]
    sub = obj.get("instruction_subclauses", None)
    if sub:
        out["_instruction_subclauses"] = str(sub)[:1500]
    sc = obj.get("subclause_checklist", None)
    if sc:
        out["_subclause_checklist"] = str(sc)[:1500]
    out["reason"] = str(obj.get("reason", ""))[:500]
    # accept extra dims (numerical only)
    for k, v in obj.items():
        if k in out or k in ("reason", "weighted", "verdict",
                             "hard_rule_fired", "hard_rule_checklist",
                             "instruction_subclauses", "subclause_checklist"):
            continue
        if isinstance(v, (int, float)) and 0.0 <= float(v) <= 1.0:
            out[k] = float(v)
    return out


def build_prompt(rubric_md):
    return (
        "You are a strict image-editing quality judge. Below is the rubric "
        "you MUST follow when scoring. Read it carefully before looking at "
        "the images.\n\n"
        "================ RUBRIC START ================\n\n"
        + rubric_md + "\n\n"
        "================  RUBRIC END  ================\n\n"
        "You will see two images:\n"
        "  - SOURCE: the original image\n"
        "  - TARGET: the edited image\n"
        "and an instruction describing the desired edit.\n\n"
        "Follow the rubric exactly. Use the anchors, dimensions, decision "
        "rule, and JSON output schema specified in the rubric's 'Output "
        "format' section. Output ONLY valid JSON, no prose. Always include "
        "a short `reason` field. If the rubric does not specify `verdict` "
        "or `weighted` fields, the calling code will derive them from the "
        "scores you return."
    )


# round3 sub-dim keys: C1..C8, P1..P6, R1..R4, T1..T4 = 22 total
_R3_SUB_PREFIXES = (
    "C1_", "C2_", "C3_", "C4_", "C5_", "C6_", "C7_", "C8_",
    "P1_", "P2_", "P3_", "P4_", "P5_", "P6_",
    "R1_", "R2_", "R3_", "R4_",
    "T1_", "T2_", "T3_", "T4_",
)


def call_judge(rec, base_url, api_key, model, prompt_text, timeout, max_retries,
               weights, threshold, verdict_mode="legacy",
               r3_max_pc=2, r3_min_worst=0.4):
    uid = rec["uid"]
    src_path = rec["src_path"]
    tgt_path = rec["tgt_path"]
    instruction = rec["instruction"]
    if not os.path.exists(src_path):
        return {"uid": uid, "status": "error", "error": "src missing"}
    if not os.path.exists(tgt_path):
        return {"uid": uid, "status": "error", "error": "tgt missing"}

    aspect_msg, aspect_diff_pct = aspect_signal(src_path, tgt_path, instruction)
    tone_msg, lum_diff, sat_diff = tone_signal(src_path, tgt_path,
                                               rec.get("op", ""))
    # object_signal experiment (v5) regressed agreement; kept disabled by
    # default. Set --enable_object_signal to re-enable.
    object_msg, object_top = (None, [])
    final_prompt = (prompt_text + (aspect_msg or "") + (tone_msg or "")
                    + (object_msg or ""))

    src_b64 = b64_image(src_path)
    tgt_b64 = b64_image(tgt_path)
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": final_prompt},
                {"type": "text", "text": "Instruction: " + instruction},
                {"type": "text", "text": "SOURCE image:"},
                {"type": "image_url",
                 "image_url": {"url": "data:image/jpeg;base64," + src_b64}},
                {"type": "text", "text": "TARGET image:"},
                {"type": "image_url",
                 "image_url": {"url": "data:image/png;base64," + tgt_b64}},
            ],
        }],
        "temperature": 0.0,
        "max_tokens": 2000,
    }
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": "Bearer " + api_key,
               "Content-Type": "application/json"}

    for attempt in range(max_retries + 1):
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=timeout)
            if resp.status_code in RATE_LIMIT_STATUSES:
                if attempt < max_retries:
                    time.sleep(20 + 10 * attempt + random.random())
                    continue
                return {"uid": uid, "status": "rate_limit", "error": "HTTP 429"}
            if resp.status_code in RETRY_STATUSES:
                if attempt < max_retries:
                    time.sleep(2 ** attempt + random.random())
                    continue
                return {"uid": uid, "status": "http_error",
                        "http_code": resp.status_code,
                        "error": "HTTP " + str(resp.status_code) + ": " + resp.text[:300]}
            if resp.status_code != 200:
                return {"uid": uid, "status": "http_error",
                        "http_code": resp.status_code,
                        "error": "HTTP " + str(resp.status_code) + ": " + resp.text[:500]}
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            scores = parse_scores(text)
            hard_rule = scores.pop("_hard_rule_fired", None)
            checklist = scores.pop("_hard_rule_checklist", None)
            subclauses = scores.pop("_instruction_subclauses", None)
            sub_checklist = scores.pop("_subclause_checklist", None)
            # Use rubric-provided weighted if available, else compute from
            # the configured per-dimension weights (defaults match round0
            # PICO 40/25/20/15; override per-rubric via CLI).
            if "_weighted_explicit" in scores:
                weighted = scores.pop("_weighted_explicit")
            else:
                weighted = sum(
                    scores.get(dim, 0.0) * w for dim, w in weights.items()
                )
            scores.pop("_verdict_explicit", None)
            if verdict_mode == "round3":
                # Ignore LLM verdict + threshold + H10. Use 22 sub-scores:
                # pass iff problem_count <= r3_max_pc AND worst >= r3_min_worst
                sub_vals = [v for k, v in scores.items()
                            if any(k.startswith(p) for p in _R3_SUB_PREFIXES)]
                if sub_vals:
                    pc = sum(1 for v in sub_vals if v < 1.0)
                    worst = min(sub_vals)
                    verdict = ("pass"
                               if (pc <= r3_max_pc and worst >= r3_min_worst)
                               else "fail")
                    # Override weighted with raw mean of 22 sub-scores
                    weighted = sum(sub_vals) / len(sub_vals)
                    # Track aux fields the script will store
                    r3_problem_count = pc
                    r3_worst = worst
                else:
                    verdict = "fail"
                    r3_problem_count = -1
                    r3_worst = 0.0
            elif hard_rule:
                # Hard rule firing always means fail, regardless of weighted.
                verdict = "fail"
                r3_problem_count = None
                r3_worst = None
            elif "_verdict_explicit" in scores:
                v = scores.pop("_verdict_explicit")
                verdict = "pass" if v.startswith("p") else "fail"
                r3_problem_count = None
                r3_worst = None
            else:
                verdict = "pass" if weighted >= threshold else "fail"
                r3_problem_count = None
                r3_worst = None
            reason = scores.pop("reason", "")
            result = {
                "uid": uid,
                "status": "ok",
                "scores": {k: v for k, v in scores.items() if not k.startswith("_")},
                "weighted": round(weighted, 4),
                "verdict": verdict,
                "reason": reason,
            }
            if verdict_mode == "round3" and r3_problem_count is not None:
                result["problem_count"] = r3_problem_count
                result["worst_subscore"] = round(r3_worst, 2)
            if hard_rule and verdict_mode != "round3":
                result["hard_rule_fired"] = hard_rule
            if checklist:
                result["hard_rule_checklist"] = checklist
            if subclauses:
                result["instruction_subclauses"] = subclauses
            if sub_checklist:
                result["subclause_checklist"] = sub_checklist
            result["aspect_diff_pct"] = round(aspect_diff_pct, 2)
            result["tone_lum_diff"] = round(lum_diff, 4)
            result["tone_sat_diff"] = round(sat_diff, 4)
            if tone_msg:
                result["tone_signal_fired"] = True
            if object_top:
                result["object_top_patches"] = object_top
                result["object_signal_fired"] = True
            return result
        except (requests.Timeout, requests.RequestException) as e:
            if attempt < max_retries:
                time.sleep(2 ** attempt + random.random())
                continue
            return {"uid": uid, "status": "error",
                    "error": str(type(e).__name__) + ": " + str(e)[:200]}
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            return {"uid": uid, "status": "parse_error",
                    "error": str(e)[:200],
                    "raw": (text if "text" in dir() else "")[:300]}
    return {"uid": uid, "status": "error", "error": "exhausted"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rubric", required=True,
                    help="path to rubric markdown file")
    ap.add_argument("--input", required=True,
                    help="jsonl with uid, src_path, tgt_path, instruction")
    ap.add_argument("--output", required=True,
                    help="judge results jsonl")
    ap.add_argument("--base_url", default=DEFAULT_BASE_URL)
    ap.add_argument("--api_key", default=os.environ.get("OPENAI_API_KEY"))
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--max_retries", type=int, default=3)
    ap.add_argument("--weights",
                    default="compliance:0.40,realism:0.25,preservation:0.20,technical:0.15",
                    help="comma-separated dim:weight pairs used as fallback "
                         "when the LLM does not return an explicit weighted. "
                         "Set per the rubric's own weights — round0 uses "
                         "40/25/20/15, round1 uses 35/30/20/15.")
    ap.add_argument("--threshold", type=float, default=0.70,
                    help="weighted threshold above which verdict=PASS, when "
                         "the LLM does not return an explicit verdict. "
                         "Round0=0.70, round1=0.75. Ignored when "
                         "--verdict_mode=round3.")
    ap.add_argument("--verdict_mode", default="legacy",
                    choices=["legacy", "round3"],
                    help="legacy: use rubric/threshold/LLM verdict "
                         "(round0/1/2 behaviour). round3: ignore the LLM's "
                         "verdict and the weighted threshold; compute "
                         "verdict from the 22 sub-scores using "
                         "problem_count <= --r3_max_pc AND worst >= "
                         "--r3_min_worst.")
    ap.add_argument("--r3_max_pc", type=int, default=2,
                    help="round3: max problem_count (#sub-scores<1.0) for "
                         "pass. Default 2.")
    ap.add_argument("--r3_min_worst", type=float, default=0.4,
                    help="round3: min worst sub-score for pass. Default 0.4.")
    args = ap.parse_args()

    weights = {}
    for kv in args.weights.split(","):
        kv = kv.strip()
        if not kv:
            continue
        k, v = kv.split(":")
        weights[k.strip()] = float(v)
    log.info("weights: %s  threshold: %.2f", weights, args.threshold)

    if not args.api_key:
        log.error("API key not provided")
        return 2

    rubric_md = Path(args.rubric).read_text(encoding="utf-8")
    prompt_text = build_prompt(rubric_md)
    log.info("rubric: %s (%d chars)", args.rubric, len(rubric_md))
    log.info("prompt size: %d chars", len(prompt_text))

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done_uids = set()
    if out_path.exists():
        with open(out_path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    if r.get("status") == "ok":
                        done_uids.add(r["uid"])
                except json.JSONDecodeError:
                    pass
    log.info("already judged: %d", len(done_uids))

    pending = []
    with open(args.input, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r["uid"] in done_uids:
                continue
            pending.append(r)
    log.info("to judge: %d", len(pending))
    if not pending:
        return 0

    pass_count = fail_count = err_count = 0

    def task(rec):
        return call_judge(rec, args.base_url, args.api_key, args.model,
                          prompt_text, args.timeout, args.max_retries,
                          weights, args.threshold,
                          verdict_mode=args.verdict_mode,
                          r3_max_pc=args.r3_max_pc,
                          r3_min_worst=args.r3_min_worst)

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futs = [pool.submit(task, r) for r in pending]
        with tqdm(total=len(pending), desc="judge") as bar:
            for fut in as_completed(futs):
                res = fut.result()
                append_jsonl(str(out_path), res)
                if res.get("status") == "ok":
                    if res["verdict"] == "pass":
                        pass_count += 1
                    else:
                        fail_count += 1
                else:
                    err_count += 1
                bar.update(1)
                bar.set_postfix(pass_=pass_count, fail=fail_count, err=err_count)

    log.info("DONE pass=%d fail=%d error=%d", pass_count, fail_count, err_count)


if __name__ == "__main__":
    raise SystemExit(main())
