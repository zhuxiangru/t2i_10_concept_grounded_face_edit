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
    bbox_1000: Optional[list] = None,
    src_image_wh: Optional[tuple] = None,
    max_parse_retries: int = 5,
    max_web_retries: int = 10,
    engine: Optional[str] = None,
    interaction_logger=None,
    similarity: Optional[Dict] = None,  # ⭐ NEW
    roi_tier: Optional[int] = None,  # ⭐ NEW
    relocation_strategy: Optional[str] = None,  # ⭐ NEW
    incidental_reason: Optional[str] = None,  # ⭐ NEW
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
        bbox_1000: ROI bbox in normalized [0,1000] coords (Detector output).
                   Used to give Judge crop-vs-original-image context.
        src_image_wh: (width, height) of the ORIGINAL source image (before
                      crop). Used with bbox_1000 to compute ROI's fraction
                      of original image for Judge's scale reasoning.
        max_parse_retries/max_web_retries/engine/interaction_logger: pass-through
        similarity: ⭐ NEW - dict with {ssim, lpips, suspicious} for DP4_preserve ROIs
        roi_tier: ⭐ NEW - 1 (strict preserve) or 2 (allow incidental) for DP4_preserve
        relocation_strategy: ⭐ NEW - "direct_mapping" or "semantic_relocation"
        incidental_reason: ⭐ NEW - explanation for Tier 2 ROIs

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

        # v5 P6.7: 提供 crop 在原图中的位置/尺寸信息，避免 Judge 幻觉
        # zoom-in / composition change (bbox_1000 归一化坐标 + src_image_wh)
        crop_context = ""
        if bbox_1000 is not None and len(bbox_1000) == 4:
            x0, y0, x1, y1 = bbox_1000
            roi_w = x1 - x0
            roi_h = y1 - y0
            # normalized (0-1) fraction of original image
            frac_w = roi_w / 1000.0
            frac_h = roi_h / 1000.0
            frac_area = frac_w * frac_h
            wh_str = ""
            if src_image_wh and len(src_image_wh) == 2:
                w, h = src_image_wh
                wh_str = f", source image {w}x{h} px, aspect {w/max(h,1):.2f}"
            crop_context = (
                f"\n**Crop context (IMPORTANT for scale/composition reasoning)**:\n"
                f"- ROI bbox in normalized [0-1000] coords of ORIGINAL image: "
                f"[x_min={x0}, y_min={y0}, x_max={x1}, y_max={y1}]\n"
                f"- ROI occupies ~{frac_w*100:.1f}% width, ~{frac_h*100:.1f}% height, "
                f"~{frac_area*100:.1f}% area of original image{wh_str}\n"
                f"- The crop you see has ~30% padding added around the ROI, so\n"
                f"  the visible patch is LARGER than the ROI itself.\n"
                f"- Do NOT estimate absolute scale changes ('subject zoomed in\n"
                f"  15-25%', 'composition tighter', 'subject occupies more/less\n"
                f"  of the frame') based on this local crop — you do NOT see the\n"
                f"  full image. Compare only what is WITHIN the ROI itself.\n"
                f"- If asked to judge scale/composition change and you cannot\n"
                f"  verify from these local crops, output `unverifiable` with\n"
                f"  certainty=speculative rather than `violation`.\n"
            )

        user_prompt = (
            f"{mini_sop}\n\n"
            f"---\n"
            f"**ROI context**:\n"
            f"- edit instruction: {instruction}\n"
            f"- ROI label: {label}\n"
            f"- Detector hypothesis: {hypothesis}\n"
            f"- cv2 stats: {cv2_summary}"
        )

        # ⭐ NEW: Add similarity metrics for DP4_preserve
        if similarity and dp_category == "DP4_preserve":
            ssim_val = similarity.get('ssim', -1.0)
            lpips_val = similarity.get('lpips', -1.0)
            suspicious = similarity.get('suspicious', False)

            user_prompt += "\n\n**⚠️ Texture Similarity Metrics**:\n"
            if ssim_val >= 0:
                user_prompt += f"- SSIM: {ssim_val:.3f} (0-1, higher=similar)\n"
            if lpips_val >= 0:
                user_prompt += f"- LPIPS: {lpips_val:.3f} (0+, lower=similar)\n"

            if suspicious:
                user_prompt += f"- ⚠️ **SUSPICIOUS**: Metrics suggest significant change\n"
                user_prompt += "  → Carefully verify: authorized change or unintended alteration?\n"

            if roi_tier == 1:
                user_prompt += "\n**Tier 1 (Strict Preserve)**: Background/far from targets, minimal tolerance\n"
            elif roi_tier == 2:
                user_prompt += "\n**Tier 2 (Allow Incidental)**: Near targets, reasonable side effects OK\n"
                if incidental_reason:
                    user_prompt += f"  → Expected: {incidental_reason}\n"
                if relocation_strategy == "semantic_relocation":
                    user_prompt += "  → Note: bbox may have slight position/scale variance\n"

        user_prompt += (
            f"{crop_context}\n\n"
            f"Image 1 = src crop, Image 2 = tgt crop (both with padding for context).\n"
            f"Judge whether the change in this ROI is a violation, authorized, "
            f"no_change, or unverifiable. Follow the mini-SOP schema.\n"
        )

        # v5 P6.8: 不再强制 json_object 模式。允许模型先用自然语言 CoT 推理，
        # 再在 ```json ... ``` 代码块里输出。llm_client 的 _safe_json_loads
        # 会自动提取 ```json ``` 里的内容做 validation。
        # Detector 一直是这个模式（先思考再 JSON），效果更稳。
        call_kwargs = {
            "prompt": user_prompt,
            "image_paths": [src_tmp, tgt_tmp],
            "post_verification_func": validate_crop_judge,
            "kwargs": {},
            "max_parse_retries": max_parse_retries,
            "max_web_retries": max_web_retries,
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


# `rejudge_reflection` (Loop 1) 已废弃 (2026-07-18)
# 原实现见 rubric_learning_v5/scripts/deprecated/_rejudge_reflection_deprecated.md
# 失败原因: reflection prompt 有偏 (sycophancy), 净负收益


if __name__ == "__main__":
    print("mllm_crop_judge module imports OK")
    print(f"DP mini-SOP dir: {SOP_DIR}")
    for dp, fname in DP_MINI_SOP.items():
        p = SOP_DIR / fname
        print(f"  {dp:<25} → {fname} (exists: {p.exists()})")
