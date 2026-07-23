"""Judge generated tgt images vs src + instruction using a vision-LLM.

Implements PICO-Banana-400K self-evaluation rubric:
  - Instruction Compliance (40%)
  - Editing Realism (25%)
  - Preservation Balance (20%)
  - Technical Quality (15%)

Reads <op>/random_<a>_<b>.jsonl or any input jsonl with uid/src_path/instruction.
For each record where outputs/<op>/tgt/<uid>.png exists, calls vision LLM and
appends a line to outputs/<op>/judge.jsonl with:
  {uid, scores: {compliance, realism, preservation, technical},
   weighted: float, verdict: "pass"|"fail", reason: str, attempt_n: int}

Resumes by skipping uids already in judge.jsonl.

Usage:
  python -m src.judge_targets \
    --input outputs/face_edit/random_0_10.jsonl \
    --tgt_dir outputs/face_edit/tgt \
    --output outputs/face_edit/judge.jsonl \
    --base_url https://api.vectorengine.cn/v1 \
    --api_key sk-... \
    --model gpt-5.4 --concurrency 3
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
from tqdm import tqdm


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

WEIGHTS = {
    "compliance":   0.40,
    "realism":      0.25,
    "preservation": 0.20,
    "technical":    0.15,
}
PASS_THRESHOLD = 0.70
DEFAULT_TIMEOUT = 120
RETRY_STATUSES   = {408, 425, 500, 502, 503, 504}
RATE_LIMIT_STATUSES = {429}

JUDGE_PROMPT = """\
You are a strict image-editing quality judge. You will see two images:
  - SOURCE: the original image
  - TARGET: the edited image
and an instruction describing the desired edit.

Score the edit on FOUR dimensions, each from 0.0 to 1.0:
  1. compliance   - Did the TARGET actually carry out what the instruction asked?
                    (most important)
  2. realism      - Does the edit look natural and plausible?
  3. preservation - Are unrelated parts of the SOURCE preserved (people's identity,
                    background, composition, things the instruction did NOT mention)?
  4. technical    - Is the TARGET free of artifacts, blur, distortion, weird borders?

Output ONLY valid JSON with this exact shape, no prose:
{"compliance": <0..1>, "realism": <0..1>, "preservation": <0..1>, "technical": <0..1>, "reason": "<one short sentence>"}
"""

_lock = threading.Lock()


def append_jsonl(path, obj):
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def b64_image(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def parse_scores(text):
    """Strip code fences, return dict or raise."""
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s).strip()
    obj = json.loads(s)
    out = {}
    for k in ("compliance", "realism", "preservation", "technical"):
        if k not in obj:
            raise ValueError("missing key " + k)
        out[k] = float(obj[k])
        if not (0.0 <= out[k] <= 1.0):
            raise ValueError("out-of-range " + k)
    out["reason"] = str(obj.get("reason", ""))[:500]
    return out


# --- aspect-ratio prefilter ---------------------------------------------

# Tolerances:
#   ratio mismatch beyond 5% -> fail (e.g. src 1.5, tgt 1.0)
#   a row is "border" if its pixel stddev < BORDER_STD_THRESHOLD AND its
#   absolute deviation from the canvas-corner color is small.
#   a side is "letterboxed" if >= MIN_BORDER_FRAC of the image extent on that
#   side is consecutively border. Capped at MAX_BORDER_FRAC to avoid declaring
#   a fully blank image letterboxed.
RATIO_TOL = 0.05
BORDER_STD_THRESHOLD = 3.0
MIN_BORDER_FRAC = 0.02       # >= 2% of the image side -> meaningful border
MAX_BORDER_FRAC = 0.45       # never call > 45% letterbox (likely all-blank)


def _scan_border_thickness(strip, axis):
    """Walk inward from one edge of strip, count consecutive monochrome rows
    (axis=0) or cols (axis=1). Returns the count.
    """
    n = strip.shape[axis]
    for i in range(n):
        line = strip[i] if axis == 0 else strip[:, i]
        if line.std() >= BORDER_STD_THRESHOLD:
            return i
    return n


def detect_letterbox_borders(img):
    """Return dict per edge: {'thickness': px, 'frac': px/total} for the
    outermost contiguous monochrome strip, plus 'letterboxed' bool.
    Uses grayscale image.
    """
    import numpy as np
    arr = np.asarray(img.convert("L"), dtype=np.uint8)
    h, w = arr.shape
    out = {}
    # top: walk from row 0 inward
    out["top"]    = {"thickness": _scan_border_thickness(arr, 0)}
    out["bottom"] = {"thickness": _scan_border_thickness(arr[::-1], 0)}
    out["left"]   = {"thickness": _scan_border_thickness(arr, 1)}
    out["right"]  = {"thickness": _scan_border_thickness(arr[:, ::-1], 1)}

    for k in ("top", "bottom"):
        out[k]["frac"] = round(out[k]["thickness"] / max(h, 1), 3)
    for k in ("left", "right"):
        out[k]["frac"] = round(out[k]["thickness"] / max(w, 1), 3)

    def _is_pad(side):
        f = out[side]["frac"]
        return MIN_BORDER_FRAC <= f <= MAX_BORDER_FRAC
    out["pad_top_bottom"] = _is_pad("top") and _is_pad("bottom")
    out["pad_left_right"] = _is_pad("left") and _is_pad("right")
    return out


def check_aspect(src_path, tgt_path):
    """Return (ok: bool, info: dict). info always includes src/tgt sizes,
    ratios, ratio_diff, border findings. ok=False means tgt should be marked
    aspect_fail without calling LLM.
    """
    from PIL import Image
    info = {}
    try:
        src = Image.open(src_path)
        tgt = Image.open(tgt_path)
    except Exception as e:
        return True, {"aspect_check_error": str(e)[:120]}
    sw, sh = src.size
    tw, th = tgt.size
    src_ratio = sw / sh if sh else 1.0
    tgt_ratio = tw / th if th else 1.0
    ratio_diff = abs(src_ratio - tgt_ratio) / max(src_ratio, 1e-6)
    info.update({
        "src_size": [sw, sh], "tgt_size": [tw, th],
        "src_ratio": round(src_ratio, 3),
        "tgt_ratio": round(tgt_ratio, 3),
        "ratio_diff": round(ratio_diff, 3),
    })
    borders = detect_letterbox_borders(tgt)
    info["borders"] = borders

    if ratio_diff > RATIO_TOL:
        info["aspect_verdict"] = "fail_ratio"
        return False, info
    if borders["pad_top_bottom"] or borders["pad_left_right"]:
        info["aspect_verdict"] = "fail_letterbox"
        return False, info
    info["aspect_verdict"] = "ok"
    return True, info


def call_judge(rec, tgt_path, base_url, api_key, model, timeout, max_retries):
    """Call vision LLM. Returns dict with scores or error."""
    uid = rec["uid"]
    src_path = rec["src_path"]
    instruction = rec["instruction"]

    if not os.path.exists(src_path):
        return {"uid": uid, "status": "error", "error": "src missing"}
    if not os.path.exists(tgt_path):
        return {"uid": uid, "status": "error", "error": "tgt missing"}

    # Local aspect-ratio prefilter: skip LLM call if tgt is wrong shape /
    # has letterbox borders.
    aspect_ok, aspect_info = check_aspect(src_path, tgt_path)
    if not aspect_ok:
        return {
            "uid":      uid,
            "status":   "ok",
            "scores":   {"compliance": 0.0, "realism": 0.5,
                         "preservation": 0.0, "technical": 0.3},
            "weighted": 0.10,
            "verdict":  "fail",
            "reason":   "aspect prefilter: " + aspect_info["aspect_verdict"],
            "aspect":   aspect_info,
        }

    src_b64 = b64_image(src_path)
    tgt_b64 = b64_image(tgt_path)

    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": JUDGE_PROMPT},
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
        "max_tokens": 200,
    }
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
    }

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
            weighted = (
                scores["compliance"]   * WEIGHTS["compliance"] +
                scores["realism"]      * WEIGHTS["realism"] +
                scores["preservation"] * WEIGHTS["preservation"] +
                scores["technical"]    * WEIGHTS["technical"]
            )
            return {
                "uid":       uid,
                "status":    "ok",
                "scores":    {k: scores[k] for k in
                              ("compliance", "realism", "preservation", "technical")},
                "weighted":  round(weighted, 4),
                "verdict":   "pass" if weighted >= PASS_THRESHOLD else "fail",
                "reason":    scores["reason"],
                "aspect":    aspect_info,
            }
        except (requests.Timeout, requests.RequestException) as e:
            if attempt < max_retries:
                time.sleep(2 ** attempt + random.random())
                continue
            return {"uid": uid, "status": "error", "error": str(type(e).__name__) + ": " + str(e)[:200]}
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            return {"uid": uid, "status": "parse_error",
                    "error": str(e)[:200],
                    "raw": (text if "text" in dir() else "")[:300]}

    return {"uid": uid, "status": "error", "error": "exhausted"}


def load_records(input_path):
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def find_judged(output_path):
    done = set()
    if not os.path.exists(output_path):
        return done
    with open(output_path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
                if r.get("status") == "ok":
                    done.add(r["uid"])
            except json.JSONDecodeError:
                continue
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input",      required=True)
    ap.add_argument("--tgt_dir",    required=True)
    ap.add_argument("--output",     required=True)
    ap.add_argument("--base_url",   default="https://api.vectorengine.cn/v1")
    ap.add_argument("--api_key",
                    default=os.environ.get("OPENAI_API_KEY"))
    ap.add_argument("--model",      default="gpt-5.4")
    ap.add_argument("--timeout",    type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--max_retries", type=int, default=3)
    ap.add_argument("--concurrency", type=int, default=3)
    args = ap.parse_args()

    if not args.api_key:
        log.error("API key not provided")
        return 2

    tgt_dir    = Path(args.tgt_dir)
    output     = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    judged = find_judged(output)
    log.info("already judged (ok): %d", len(judged))

    pending = []
    for r in load_records(args.input):
        uid = r.get("uid")
        if not uid or uid in judged:
            continue
        if not (tgt_dir / (uid + ".png")).exists():
            continue
        pending.append(r)

    log.info("to judge: %d", len(pending))
    if not pending:
        return 0

    counts = {"ok": 0, "fail_verdict": 0, "error": 0}
    pass_count = 0

    def task(rec):
        return call_judge(rec, str(tgt_dir / (rec["uid"] + ".png")),
                          args.base_url, args.api_key, args.model,
                          args.timeout, args.max_retries)

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futs = [pool.submit(task, r) for r in pending]
        with tqdm(total=len(pending), desc="judge") as bar:
            for fut in as_completed(futs):
                res = fut.result()
                append_jsonl(str(output), res)
                if res.get("status") == "ok":
                    counts["ok"] += 1
                    if res["verdict"] == "pass":
                        pass_count += 1
                    else:
                        counts["fail_verdict"] += 1
                else:
                    counts["error"] += 1
                bar.update(1)
                bar.set_postfix(pass_=pass_count, fail=counts["fail_verdict"],
                                err=counts["error"])

    log.info("=" * 60)
    log.info("DONE judged=%d (pass=%d fail=%d error=%d)",
             counts["ok"] + counts["error"],
             pass_count, counts["fail_verdict"], counts["error"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
