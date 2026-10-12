"""Phase C judges for ROI pairs and the full-image DP15 check.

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

import numpy as np
from PIL import Image

from .llm_client.llm_client import call_mllm_refine
from src.validators.crop_judge_validator import validate_crop_judge, validate_dp15_judge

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
    "DP2_position": "dp2_position_mini.md",
    "DP10_perspective": "dp10_perspective_mini.md",
    "DP13_aspect": "dp13_aspect_mini.md",
    "DP15_minimal_edit": "dp15_minimal_edit_mini.md",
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


def get_relevant_signals(dp_category: str, signal_results: Dict) -> Dict:
    """Select relevant objective signals based on dp_category.

    Args:
        dp_category: DP category string (e.g., 'DP5_person')
        signal_results: Dict of signal name -> signal data from batch_signals.py

    Returns:
        Filtered dict containing only relevant signals for this DP category
    """
    mapping = {
        'DP5_body_skin': [
            'similarity_color_rgb',
            'similarity_color_lab',
            'similarity_brightness',
            'face_distance_cosine',
            'face_distance_euclidean',
        ],
        'DP4_preserve': [
            'similarity_ssim',
            'similarity_lpips',
        ],
        'DP6_spatial': [
            'similarity_ssim',
        ],
        'DP9_local_texture': [
            'similarity_lpips',
            'similarity_ssim',
        ],
        'DP13_aspect': [
            'similarity_color_rgb',
            'similarity_brightness',
            'similarity_ssim',
        ],
        'DP15_minimal_edit': [
            'similarity_color_rgb',
            'similarity_brightness',
            'similarity_ssim',
        ],
    }

    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in signal_results.items() if k in relevant_names}


def get_relevant_visualizations(dp_category: str, visualization_results: Dict) -> Dict:
    """Select relevant visualization images based on dp_category.

    Args:
        dp_category: DP category string (e.g., 'DP5_person')
        visualization_results: Dict of viz name -> viz data from batch_visualization.py

    Returns:
        Filtered dict containing only relevant visualizations for this DP category
    """
    mapping = {
        'DP5_body_skin': [
            'overlay_color',
            'overlay_brightness',
        ],
        'DP4_preserve': [
            'diff_heatmap',
        ],
        'DP6_spatial': [
            'canny_overlay',
            'sift_keypoints_overlay',
        ],
        'DP9_local_texture': [
            'diff_heatmap',
            'canny_overlay',
        ],
        'DP13_aspect': [
            'diff_heatmap',
        ],
        'DP15_minimal_edit': [
            'diff_heatmap',
        ],
    }

    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in visualization_results.items() if k in relevant_names}


def get_relevant_rois(dp_category: str, roi_results: Dict) -> Dict:
    """Select relevant ROI detection results based on dp_category.

    Args:
        dp_category: DP category string (e.g., 'DP5_person')
        roi_results: Dict of ROI name -> ROI data from batch_rois.py

    Returns:
        Filtered dict containing only relevant ROIs for this DP category
    """
    mapping = {
        'DP5_body_skin': [
            'roi_target_face_src',
            'roi_target_face_tgt',
        ],
        'DP4_preserve': [
            'roi_hat_src',
            'roi_hat_tgt',
            'roi_changed_region',
        ],
        'DP6_spatial': [
            'roi_target_face_src',
            'roi_target_face_tgt',
            'roi_secondary_persons_src',
            'roi_secondary_persons_tgt',
        ],
        'DP9_local_texture': [
            'roi_changed_region',
        ],
        'DP13_aspect': [
            'roi_changed_region',
        ],
        'DP15_minimal_edit': [
            'roi_changed_region',
        ],
    }

    relevant_names = mapping.get(dp_category, [])
    return {k: v for k, v in roi_results.items() if k in relevant_names}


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
    # ===== Window 2: Phase C Tool Evidence Enhancement =====
    alignment_results: Optional[Dict] = None,
    visualization_results: Optional[Dict] = None,
    signal_results: Optional[Dict] = None,
    roi_results: Optional[Dict] = None,
    # ===== End Window 2 =====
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
        bbox_1000: ROI bbox in normalized [0,1000] coords (Detector output).
                   Used to give Judge crop-vs-original-image context.
        src_image_wh: (width, height) of the ORIGINAL source image (before
                      crop). Used with bbox_1000 to compute ROI's fraction
                      of original image for Judge's scale reasoning.
        alignment_results: Optional dict of alignment tool results from batch_alignment.py
        visualization_results: Optional dict of visualization images from batch_visualization.py
        signal_results: Optional dict of objective signal measurements from batch_signals.py
        roi_results: Optional dict of ROI detection results from batch_rois.py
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

        # ===== Window 2: Add tool evidence to prompt =====
        # Prepare image list (src_crop, tgt_crop first)
        image_paths_list = [src_tmp, tgt_tmp]
        image_descriptions = ["Image 1 = src crop", "Image 2 = tgt crop"]

        # Add objective signals
        if signal_results:
            relevant_signals = get_relevant_signals(dp_category, signal_results)
            if relevant_signals:
                user_prompt += "\n\n**Objective signals**:"
                for signal_name, signal_data in relevant_signals.items():
                    if signal_data.get('status') == 'success':
                        interpretation = signal_data.get('interpretation',
                                                        f"{signal_name}: {signal_data.get('value')}")
                        user_prompt += f"\n- {interpretation}"

        # Add visualization images
        if visualization_results:
            relevant_viz = get_relevant_visualizations(dp_category, visualization_results)
            for viz_name, viz_data in relevant_viz.items():
                if viz_data.get('status') == 'success' and viz_data.get('image') is not None:
                    # Save visualization image to temp file
                    viz_img = viz_data['image']
                    # Handle both PIL Image and numpy array
                    if not isinstance(viz_img, Image.Image):
                        import numpy as np
                        if isinstance(viz_img, np.ndarray):
                            viz_img = Image.fromarray(viz_img)
                    viz_tmp = _save_pil_temp(viz_img, f"v7_viz_{viz_name}_")
                    image_paths_list.append(viz_tmp)
                    summary = viz_data.get('summary', viz_name)
                    image_descriptions.append(f"Image {len(image_paths_list)} = {summary}")

        # Add ROI detection info
        if roi_results:
            relevant_rois = get_relevant_rois(dp_category, roi_results)
            if relevant_rois:
                user_prompt += "\n\n**ROI detection**:"
                for roi_name, roi_data in relevant_rois.items():
                    if roi_data.get('status') == 'success':
                        bbox = roi_data.get('bbox', 'N/A')
                        conf = roi_data.get('confidence')
                        roi_class = roi_data.get('class', '')
                        conf_str = f", confidence={conf:.2f}" if conf is not None else ""
                        class_str = f", class={roi_class}" if roi_class else ""
                        user_prompt += f"\n- {roi_name}: bbox={bbox}{conf_str}{class_str}"

        # Add image descriptions
        if len(image_descriptions) > 2:
            user_prompt += "\n\n**Images provided**:\n" + "\n".join(image_descriptions)
        # ===== End Window 2 =====

        # v5 P6.26: authorized_here 已删 — 与Router M-skip重叠, 授权判断归口授权仲裁器。

        user_prompt += (
            f"{crop_context}\n\n"
            f"{'Image 1 = src crop, Image 2 = tgt crop' if len(image_descriptions) == 2 else ''}"
            f"(both with padding for context).\n"
            f"Judge whether the change in this ROI is a violation, authorized, "
            f"no_change, or unverifiable. Follow the mini-SOP schema.\n"
        )

        # v5 P6.8: 不再强制 json_object 模式。允许模型先用自然语言 CoT 推理，
        # 再在 ```json ... ``` 代码块里输出。llm_client 的 _safe_json_loads
        # 会自动提取 ```json ``` 里的内容做 validation。
        # Detector 一直是这个模式（先思考再 JSON），效果更稳。
        call_kwargs = {
            "prompt": user_prompt,
            "image_paths": image_paths_list,  # Window 2: now includes visualization images
            "post_verification_func": validate_crop_judge,
            "kwargs": {},
            "max_parse_retries": max_parse_retries,
            "max_web_retries": max_web_retries,
            "interaction_logger": interaction_logger,
            "logger_stage": f"v7_judge_{dp_category}",  # v7 for Window 2
        }
        if engine:
            call_kwargs["engine"] = engine

        verdict = call_mllm_refine(**call_kwargs)
        return verdict
    finally:
        # Clean up all temporary files (including visualization images)
        for f in image_paths_list:
            try:
                os.remove(f)
            except OSError:
                pass


def judge_full_image_minimal_edit(
    src_path: str,
    tgt_path: str,
    instruction: str,
    engine: Optional[str] = None,
    max_parse_retries: int = 5,
    max_web_retries: int = 10,
    interaction_logger=None,
) -> Dict:
    """Run DP15 once over the complete source/target image pair.

    DP15 measures spatial and visual edit magnitude, so it deliberately does
    not use an ROI crop.  The source, target, Canny overlays, and heatmap are
    generated once and sent in a fixed five-image order.  The CV import is
    intentionally lazy: ``spatial_geometry_verifier`` imports ``_save_pil_temp``
    from this module, so importing it at module load time would create a cycle.
    """
    mini_sop = _load_mini_sop("DP15_minimal_edit")

    # Import here to avoid the mllm_crop_judge <-> spatial_geometry_verifier
    # module import cycle.
    from .spatial_geometry_verifier import _bgr_to_pil, _build_visualisations

    with Image.open(src_path) as src_file:
        src_pil = src_file.convert("RGB")
    tgt_pil = None
    try:
        with Image.open(tgt_path) as tgt_file:
            tgt_base = tgt_file.convert("RGB")
        # Keep the visual inputs aligned with the CV overlays.  The helper also
        # resizes the target before computing Canny and heatmap images.
        try:
            tgt_pil = tgt_base.resize(src_pil.size, Image.BILINEAR)
        finally:
            tgt_base.close()
        canny_black, canny_on_src, heatmap = _build_visualisations(src_path, tgt_path)

        tmp_files = []
        try:
            for image, prefix in (
                (src_pil, "dp15_src_"),
                (tgt_pil, "dp15_tgt_"),
                (_bgr_to_pil(canny_black), "dp15_canny_"),
                (_bgr_to_pil(canny_on_src), "dp15_canny_bg_"),
                (_bgr_to_pil(heatmap), "dp15_heatmap_"),
            ):
                tmp_files.append(_save_pil_temp(image, prefix))

            prompt = (
                f"{mini_sop}\n\n---\n"
                f"**Full-image context**:\n"
                f"- edit instruction: {instruction}\n"
                f"- This is a single full-image DP15 check, not an ROI check.\n"
                f"- Inspect at least two fixed background structures in the Canny images.\n\n"
                f"Images are provided in this exact order: Image 1 = source, "
                f"Image 2 = target, Image 3 = Canny black overlay, Image 4 = "
                f"Canny overlay on dimmed source, Image 5 = difference heatmap.\n"
                f"Follow the SOP and return the JSON fields it specifies.\n"
                f"`minimal_edit_score` (integer 1-10) is REQUIRED, not optional. "
                f"It ranks this target against other candidate edits of the same "
                f"source, so use the full range and follow the SOP's anchor table: "
                f"reserve 9-10 for edits that leave everything outside the "
                f"instruction's scope untouched, and score down an edit that is "
                f"technically correct but over-intervenes (global saturation or "
                f"lighting boosts, whole-image sharpening, 'beautifying' the "
                f"subject away from the original).\n"
            )
            call_kwargs = {
                "prompt": prompt,
                "image_paths": tmp_files,
                "post_verification_func": validate_dp15_judge,
                "kwargs": {},
                "max_parse_retries": max_parse_retries,
                "max_web_retries": max_web_retries,
                "interaction_logger": interaction_logger,
                "logger_stage": "v7_judge_DP15_minimal_edit",
            }
            if engine:
                call_kwargs["engine"] = engine
            return call_mllm_refine(**call_kwargs)
        finally:
            for path in tmp_files:
                try:
                    os.remove(path)
                except OSError:
                    pass
    finally:
        src_pil.close()
        if tgt_pil is not None:
            tgt_pil.close()


# `rejudge_reflection` (Loop 1) 已废弃 (2026-07-18)
# 原实现见 rubric_learning_v6/scripts/deprecated/_rejudge_reflection_deprecated.md
# 失败原因: reflection prompt 有偏 (sycophancy), 净负收益


if __name__ == "__main__":
    print("mllm_crop_judge module imports OK")
    print(f"DP mini-SOP dir: {SOP_DIR}")
    for dp, fname in DP_MINI_SOP.items():
        p = SOP_DIR / fname
        print(f"  {dp:<25} → {fname} (exists: {p.exists()})")
