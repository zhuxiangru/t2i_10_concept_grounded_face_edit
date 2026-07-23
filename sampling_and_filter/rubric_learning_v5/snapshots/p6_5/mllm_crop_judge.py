"""Phase C: Per-ROI Judge — MLLM judges a single ROI crop pair.

Given (src_crop, tgt_crop, hypothesis, dp_category, cv2 stats), decide whether
the change is violation / authorized / no_change / unverifiable.

Each DP category loads its own mini-SOP from sop/dp{N}_*.md (~30 lines) so
the Judge only sees the relevant rubric slice, not all v4 rules.
"""
from __future__ import annotations

from pathlib import Path
import tempfile
import os
from typing import Dict, Optional

from PIL import Image

from .llm_client.llm_client import call_mllm_refine
from ..validators.crop_judge_validator import validate_crop_judge

SOP_DIR = Path(__file__).parent.parent / "sop"


# Map dp_category → mini-SOP filename
DP_MINI_SOP = {
    "DP1_execution": "dp1_execution_mini.md",
    "DP3_scope": "dp3_scope_mini.md",
    "DP4_preserve": "dp4_preserve_mini.md",
    "DP5_body_skin": "dp5_body_skin_mini.md",
    "DP6_spatial": "dp6_spatial_mini.md",
    "DP7_world_knowledge": "dp7_world_knowledge_mini.md",
    "DP8_stylize": "dp8_stylize_mini.md",
    "DP9_local_texture": "dp9_local_texture_mini.md",
    # 待补: DP2_position, DP10_perspective, DP13_aspect
}


def _load_mini_sop(dp_category: str) -> str:
    if dp_category == "no_change":
        return "This ROI was flagged as 'no_change' at detection. Verify visually."
    fname = DP_MINI_SOP.get(dp_category)
    if not fname:
        raise ValueError(f"no mini-SOP registered for dp_category '{dp_category}'")
    path = SOP_DIR / fname
    if not path.exists():
        raise FileNotFoundError(f"mini-SOP not found: {path}")
    return path.read_text()


def _save_pil_temp(img: Image.Image, prefix: str = "v5_crop_") -> str:
    fd, tmp = tempfile.mkstemp(suffix=".png", prefix=prefix)
    os.close(fd)
    img.save(tmp, format="PNG")
    return tmp


def judge_crop(
    src_crop: Image.Image,
    tgt_crop: Image.Image,
    dp_category: str,
    hypothesis: str,
    label: str,
    instruction: str,
    cv2_stats: Dict[str, float],
    max_parse_retries: int = 5,
    max_web_retries: int = 10,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> Dict:
    """Judge a single ROI. Returns validated verdict dict.

    Args:
        src_crop: PIL Image of the source crop (with padding)
        tgt_crop: PIL Image of the target crop (with padding)
        dp_category: which DP mini-SOP to load
        hypothesis: Detector's guess about what changed
        label: Detector's semantic name for this ROI
        instruction: original edit instruction
        cv2_stats: dict with ssim, color_dist, excess_ssim, excess_color, etc.
        max_parse_retries/max_web_retries/engine/interaction_logger: pass-through

    Returns:
        Validated dict {verdict, certainty, visual_observation, reasoning,
        severity_hint (optional)}
    """
    mini_sop = _load_mini_sop(dp_category)

    src_tmp = _save_pil_temp(src_crop, "v5_src_")
    tgt_tmp = _save_pil_temp(tgt_crop, "v5_tgt_")
    try:
        cv2_summary = ", ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}"
                                for k, v in cv2_stats.items())
        user_prompt = (
            f"{mini_sop}\n\n"
            f"---\n"
            f"**ROI context**:\n"
            f"- edit instruction: {instruction}\n"
            f"- ROI label: {label}\n"
            f"- Detector hypothesis: {hypothesis}\n"
            f"- cv2 stats: {cv2_summary}\n\n"
            f"Image 1 = src crop, Image 2 = tgt crop (both with padding for context).\n"
            f"Judge whether the change in this ROI is a violation, authorized, "
            f"no_change, or unverifiable. Follow the mini-SOP schema.\n"
        )

        call_kwargs = {
            "prompt": user_prompt,
            "image_paths": [src_tmp, tgt_tmp],
            "post_verification_func": validate_crop_judge,
            "kwargs": {},
            "max_parse_retries": max_parse_retries,
            "max_web_retries": max_web_retries,
            "response_format": {"type": "json_object"},
            "interaction_logger": interaction_logger,
            "logger_stage": f"v5_judge_{dp_category}",
        }
        if engine:
            call_kwargs["engine"] = engine

        verdict = call_mllm_refine(**call_kwargs)
        return verdict
    finally:
        for f in (src_tmp, tgt_tmp):
            try:
                os.remove(f)
            except OSError:
                pass


def rejudge_reflection(
    src_crop: Image.Image,
    tgt_crop: Image.Image,
    dp_category: str,
    hypothesis: str,
    label: str,
    instruction: str,
    cv2_stats: Dict[str, float],
    prior_verdict: Dict,
    tension_note: str,
    max_parse_retries: int = 5,
    max_web_retries: int = 10,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> Dict:
    """Loop 1: re-invoke Judge with reflection prompt on a possibly-inconsistent verdict.

    Given the prior Judge output, replay the same crops + mini-SOP but include
    the prior verdict and a brief tension note. Judge decides — it may keep
    its original judgment or revise it. Returns a fresh validated verdict dict
    (same schema as `judge_crop`).

    tension_note: short description of the observed tension, e.g.
      "Your observation contains language typically indicating a real change
       (e.g. '被改', 'shifted') while your verdict is 'no_change'."
    """
    mini_sop = _load_mini_sop(dp_category)
    src_tmp = _save_pil_temp(src_crop, "v5_src_")
    tgt_tmp = _save_pil_temp(tgt_crop, "v5_tgt_")
    try:
        cv2_summary = ", ".join(
            f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}"
            for k, v in (cv2_stats or {}).items()
        )
        prior_obs = prior_verdict.get("visual_observation", "")
        prior_reason = prior_verdict.get("reasoning", "")
        prior_v = prior_verdict.get("verdict", "")
        prior_c = prior_verdict.get("certainty", "")

        user_prompt = (
            f"{mini_sop}\n\n"
            f"---\n"
            f"**ROI context**:\n"
            f"- edit instruction: {instruction}\n"
            f"- ROI label: {label}\n"
            f"- Detector hypothesis: {hypothesis}\n"
            f"- cv2 stats: {cv2_summary}\n\n"
            f"**Prior judgment (yours, may or may not be correct)**:\n"
            f"- verdict: {prior_v}\n"
            f"- certainty: {prior_c}\n"
            f"- visual_observation: {prior_obs}\n"
            f"- reasoning: {prior_reason}\n\n"
            f"**Reason for re-examination**: {tension_note}\n\n"
            f"Image 1 = src crop, Image 2 = tgt crop. Re-examine the crops "
            f"carefully. If your prior judgment holds up, restate it (and briefly "
            f"explain why the wording is not actually contradictory). If it does "
            f"not hold, issue a corrected verdict. Do NOT flip merely because "
            f"of the tension note — decide from the images. Follow the mini-SOP "
            f"output schema exactly.\n"
        )

        call_kwargs = {
            "prompt": user_prompt,
            "image_paths": [src_tmp, tgt_tmp],
            "post_verification_func": validate_crop_judge,
            "kwargs": {},
            "max_parse_retries": max_parse_retries,
            "max_web_retries": max_web_retries,
            "response_format": {"type": "json_object"},
            "interaction_logger": interaction_logger,
            "logger_stage": f"v5_judge_{dp_category}_loop1",
        }
        if engine:
            call_kwargs["engine"] = engine

        verdict = call_mllm_refine(**call_kwargs)
        return verdict
    finally:
        for f in (src_tmp, tgt_tmp):
            try:
                os.remove(f)
            except OSError:
                pass


if __name__ == "__main__":
    print("mllm_crop_judge module imports OK")
    print(f"DP mini-SOP dir: {SOP_DIR}")
    for dp, fname in DP_MINI_SOP.items():
        p = SOP_DIR / fname
        print(f"  {dp:<25} → {fname} (exists: {p.exists()})")
