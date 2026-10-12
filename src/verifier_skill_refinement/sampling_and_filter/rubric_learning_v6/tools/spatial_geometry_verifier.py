"""Spatial Geometry Verifier — Phase C.7 post-judge pixel-level verification.

Triggered when any spatial DP (DP2_position, DP6_spatial, DP10_perspective)
produces a `violation` verdict in Phase C. Generates three CV visualisations
from the full src/tgt images and asks a second MLLM call to verify whether
fixed background structures also shifted — the necessary condition for a real
spatial violation.

Motivation (v6, 2026-08-18):
  Phase C Judge sometimes hallucinates spatial shift by anchoring on the
  replaced/modified subject. The classic pattern: a new subject occupies
  a different pixel region than the original → Judge perceives the whole scene
  as "shifted right". Canny overlay makes this testable: if fixed background
  lines (building edges, pedestal, ornaments) are white (= coincident), the
  scene did not shift and the violation should be downgraded.

Design:
  - CV work (Canny, heatmap, resize) is pure numpy/cv2, no MLLM.
  - One additional MLLM call per triggered ROI. Runs after Phase C, before
    Phase D, so its revised verdict overwrites the ROI record in place.
  - Failure → keep original verdict, log warning, do NOT error-gate the case.
    (Verifier is best-effort; its absence must not block scoring.)
  - Env flag ENABLE_SPATIAL_VERIFIER=1 (default off) to gate deployment.
"""
from __future__ import annotations

import os
import tempfile
import json
import re
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np
from PIL import Image

from .mllm_crop_judge import _save_pil_temp
from .llm_client.llm_client import call_mllm_refine
from .llm_client import config as _cfg

# DPs whose violation verdicts warrant pixel-level spatial verification.
SPATIAL_DPS = {"DP2_position", "DP6_spatial", "DP10_perspective"}

# Default engine: same as arbiter (strong model for post-hoc decisions).
_VERIFIER_ENGINE = getattr(_cfg, "SPATIAL_VERIFIER_ENGINE", None) or \
                   getattr(_cfg, "ARBITER_ENGINE", "gpt-5.6-sol")

_PROMPT_TEMPLATE = """\
You are a SPATIAL GEOMETRY VERIFIER in an image-edit evaluation pipeline.

A Phase C Judge flagged a region as a spatial VIOLATION under {dp_category}:
  Judge observation: {judge_observation}
  Judge reasoning:   {judge_reasoning}

Edit instruction: "{instruction}"

You receive 5 images in this exact order:
  Image 1 — src: the ORIGINAL unedited image.
  Image 2 — tgt: the EDITED image, resized to exactly the same pixel dimensions
             as src using bilinear interpolation before all CV processing.
  Image 3 — Canny colour overlay (black background):
             Both images were edge-detected with Canny (low=40, high=120).
             RED pixels  = edge present in src only.
             CYAN pixels = edge present in tgt only.
             WHITE pixels = edge present in both at the same location.
             Dense white lines → that structure is geometrically stable across
             the edit. Red/cyan separation → that structure genuinely shifted.
  Image 4 — Canny overlay on dimmed src (src alpha 0.28):
             Same colour coding as Image 3, but src is composited at 28 %
             opacity as spatial context so you can identify WHICH scene
             structure a white/red/cyan line belongs to.
  Image 5 — Pixel-difference heatmap (OpenCV COLORMAP_HOT):
             Per-pixel mean absolute RGB difference, mapped black→red→yellow→
             white. Brighter = larger difference. Dark regions barely changed.

Your task:
  The Judge claims the SCENE has a spatial shift or geometric distortion.
  Inspect Images 3-5. Find at least TWO fixed background structures that are
  NOT the subject being replaced or modified (e.g. building edges, pedestal,
  decorative moulding, floor lines, distant architecture). For each, report
  whether its Canny lines are WHITE (stable) or RED/CYAN-separated (shifted).
  Also check Image 5: is bright-region concentration contained to the edited
  subject, or does it spread across background structures?

Decision rule:
  - If fixed background structures are predominantly WHITE and heatmap is
    subject-concentrated → the scene geometry is stable; the Judge likely
    anchored on the replaced subject's changed outline. Downgrade verdict.
  - If fixed background structures show clear RED/CYAN separation → real
    geometric shift; maintain violation.
  - When uncertain, set certainty to plausible or speculative rather than certain.

Output ONLY a JSON object (no markdown fence, no extra text):
{{
  "reference_structures_checked": [
    "Structure 1 name/location — Canny observation (white/separated/partial)",
    "Structure 2 name/location — Canny observation"
  ],
  "structures_show_shift": true,
  "heatmap_concentration": "subject_only | background_spread | mixed",
  "revised_verdict": "violation | plausible | no_change",
  "revised_certainty": "certain | plausible | speculative",
  "reasoning": "One sentence: why maintaining or downgrading the verdict."
}}
"""


def _build_visualisations(
    src_path: str,
    tgt_path: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (canny_black, canny_on_src, heatmap) as BGR uint8 arrays.

    tgt is resized to src dimensions before processing.
    """
    src_bgr = cv2.imread(src_path)
    tgt_bgr = cv2.imread(tgt_path)
    if src_bgr is None:
        raise FileNotFoundError(f"Cannot read src: {src_path}")
    if tgt_bgr is None:
        raise FileNotFoundError(f"Cannot read tgt: {tgt_path}")

    h, w = src_bgr.shape[:2]
    tgt_bgr = cv2.resize(tgt_bgr, (w, h), interpolation=cv2.INTER_LINEAR)

    src_gray = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2GRAY)
    tgt_gray = cv2.cvtColor(tgt_bgr, cv2.COLOR_BGR2GRAY)
    src_edge = cv2.Canny(src_gray, 40, 120)
    tgt_edge = cv2.Canny(tgt_gray, 40, 120)

    # Image 3: colour overlay, black background
    canny_black = np.zeros((h, w, 3), dtype=np.uint8)
    canny_black[src_edge > 0] = [0, 0, 220]        # red (BGR)
    canny_black[tgt_edge > 0] = [200, 220, 0]       # cyan (BGR)
    both = (src_edge > 0) & (tgt_edge > 0)
    canny_black[both] = [255, 255, 255]             # white

    # Image 4: colour overlay on dimmed src
    canny_on_src = (src_bgr * 0.28).astype(np.uint8)
    canny_on_src[src_edge > 0] = [0, 0, 220]
    canny_on_src[tgt_edge > 0] = [200, 220, 0]
    canny_on_src[both] = [255, 255, 255]

    # Image 5: heatmap
    diff = cv2.absdiff(src_bgr, tgt_bgr).astype(np.float32)
    diff_gray = diff.mean(axis=2)
    if diff_gray.max() > 0:
        diff_norm = (diff_gray / diff_gray.max() * 255).astype(np.uint8)
    else:
        diff_norm = np.zeros((h, w), dtype=np.uint8)
    heatmap = cv2.applyColorMap(diff_norm, cv2.COLORMAP_HOT)

    return canny_black, canny_on_src, heatmap


def _bgr_to_pil(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB))


def _parse_verifier_response(raw: str) -> Dict:
    """Extract the JSON object from the verifier response."""
    # Strip markdown fences if present
    text = re.sub(r"```(?:json)?", "", raw).strip().rstrip("`").strip()
    # Find first { ... }
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError(f"No JSON object found in verifier response: {raw[:200]}")
    return json.loads(m.group(0))


def verify_spatial_roi(
    roi_record: Dict,
    src_path: str,
    tgt_path: str,
    instruction: str,
    engine: Optional[str] = None,
    interaction_logger=None,
    log=None,
) -> None:
    """Attempt pixel-level verification of a spatial violation ROI.

    Modifies roi_record in-place. On any failure, logs a warning and leaves
    the record unchanged — never raises, never blocks scoring.

    Args:
        roi_record: the per-ROI verdict dict (from per_roi_verdicts list).
        src_path: full path to the source image.
        tgt_path: full path to the target image.
        instruction: original edit instruction string.
        engine: MLLM engine override (falls back to _VERIFIER_ENGINE).
        interaction_logger: passed through to call_mllm_refine.
        log: callable(str) for progress logging.
    """
    if log is None:
        log = lambda s: None

    v = roi_record.get("verdict") or {}
    dp = roi_record.get("dp_category", "")
    label = roi_record.get("label", "")

    # Only run on spatial DPs with a violation verdict
    if dp not in SPATIAL_DPS or v.get("verdict") != "violation":
        return

    log(f"    [C.7 spatial-verifier] {dp} / {label!r} — generating CV visualisations")

    tmp_files = []
    try:
        canny_black, canny_on_src, heatmap = _build_visualisations(src_path, tgt_path)

        src_pil = Image.open(src_path).convert("RGB")
        tgt_pil = Image.open(tgt_path).convert("RGB")
        # Resize tgt to src for consistent display
        tgt_pil = tgt_pil.resize(src_pil.size, Image.BILINEAR)

        # Save all 5 images to temp files
        paths = []
        for img, prefix in [
            (src_pil, "sv_src_"),
            (tgt_pil, "sv_tgt_"),
            (_bgr_to_pil(canny_black), "sv_canny_"),
            (_bgr_to_pil(canny_on_src), "sv_canny_bg_"),
            (_bgr_to_pil(heatmap), "sv_heat_"),
        ]:
            p = _save_pil_temp(img, prefix)
            paths.append(p)
            tmp_files.append(p)

        prompt = _PROMPT_TEMPLATE.format(
            dp_category=dp,
            judge_observation=v.get("visual_observation", ""),
            judge_reasoning=v.get("reasoning", ""),
            instruction=instruction,
        )

        call_kwargs = dict(
            prompt=prompt,
            image_paths=paths,
            post_verification_func=None,   # raw parse below
            kwargs={},
            max_parse_retries=3,
            max_web_retries=5,
            interaction_logger=interaction_logger,
            logger_stage=f"spatial_verifier_{dp}",
        )
        if engine or _VERIFIER_ENGINE:
            call_kwargs["engine"] = engine or _VERIFIER_ENGINE

        raw_result = call_mllm_refine(**call_kwargs)

        # call_mllm_refine returns a dict if post_verification_func is None and
        # the client already parsed JSON, or a raw string — handle both.
        if isinstance(raw_result, dict):
            result = raw_result
        else:
            result = _parse_verifier_response(str(raw_result))

        revised_verdict = result.get("revised_verdict", "")
        revised_certainty = result.get("revised_certainty", "")
        structures = result.get("reference_structures_checked", [])
        structures_shifted = result.get("structures_show_shift", True)
        heatmap_conc = result.get("heatmap_concentration", "")
        reasoning = result.get("reasoning", "")

        log(f"    [C.7] structures_show_shift={structures_shifted} "
            f"heatmap={heatmap_conc} → revised_verdict={revised_verdict}")

        # Only downgrade, never upgrade: if verifier says violation stays, keep original.
        _downgrade_map = {"violation": 3, "plausible": 2, "no_change": 1}
        orig_level = _downgrade_map.get(v.get("verdict", "violation"), 3)
        new_level = _downgrade_map.get(revised_verdict, 3)

        if new_level < orig_level:
            # Downgrade the verdict
            new_v = dict(v,
                verdict=revised_verdict,
                certainty=revised_certainty,
                reasoning=(
                    f"[spatial_verifier: downgraded from violation] "
                    f"Pixel-level check: structures_show_shift={structures_shifted}, "
                    f"heatmap={heatmap_conc}. "
                    f"Checked: {'; '.join(structures[:2])}. "
                    f"{reasoning} "
                    f"|| Original reasoning: {v.get('reasoning', '')}"
                ),
            )
            new_v["_spatial_verifier"] = {
                "original_verdict": v.get("verdict"),
                "revised_verdict": revised_verdict,
                "structures_checked": structures,
                "structures_show_shift": structures_shifted,
                "heatmap_concentration": heatmap_conc,
            }
            roi_record["verdict"] = new_v
            roi_record["_routed_outcome"] = "pass" if revised_verdict == "no_change" else None
            log(f"    [C.7] downgraded {dp} / {label!r}: "
                f"violation → {revised_verdict}")
        else:
            # Verdict maintained — annotate but don't change
            v["_spatial_verifier"] = {
                "original_verdict": v.get("verdict"),
                "revised_verdict": revised_verdict,
                "structures_checked": structures,
                "structures_show_shift": structures_shifted,
                "heatmap_concentration": heatmap_conc,
                "action": "maintained",
            }
            roi_record["verdict"] = v
            log(f"    [C.7] maintained violation for {dp} / {label!r}")

    except Exception as exc:
        log(f"    ⚠️ [C.7 spatial-verifier] FAILED for {dp}/{label!r}: "
            f"{type(exc).__name__}: {exc} — keeping original verdict")
    finally:
        for f in tmp_files:
            try:
                os.remove(f)
            except OSError:
                pass


def run_spatial_verification(
    per_roi_verdicts: List[Dict],
    src_path: str,
    tgt_path: str,
    instruction: str,
    engine: Optional[str] = None,
    interaction_logger=None,
    log=None,
) -> int:
    """Run spatial verifier over all eligible ROIs. Returns count of ROIs processed."""
    if log is None:
        log = lambda s: None

    candidates = [
        r for r in per_roi_verdicts
        if r.get("dp_category") in SPATIAL_DPS
        and isinstance(r.get("verdict"), dict)
        and r["verdict"].get("verdict") == "violation"
    ]
    if not candidates:
        return 0

    log(f"  Phase C.7: Spatial Verifier — {len(candidates)} candidate(s) "
        f"({', '.join(r['dp_category'] for r in candidates)})")

    for r in candidates:
        verify_spatial_roi(
            roi_record=r,
            src_path=src_path,
            tgt_path=tgt_path,
            instruction=instruction,
            engine=engine,
            interaction_logger=interaction_logger,
            log=log,
        )

    return len(candidates)
