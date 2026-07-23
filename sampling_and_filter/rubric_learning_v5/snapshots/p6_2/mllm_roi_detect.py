"""Phase A: ROI Detector — MLLM finds regions that possibly changed.

Wraps call_mllm_refine from llm_client vendored module. Input: src + tgt +
instruction; output: list of ROIs with bbox_1000, hypothesis, dp_category.

The Detector SOP itself lives in `sop/roi_detector.md` and is loaded here as
the base prompt. This function only handles orchestration + validation.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Optional

from .llm_client.llm_client import call_mllm_refine
from ..validators.roi_validator import validate_rois

SOP_PATH = Path(__file__).parent.parent / "sop" / "roi_detector.md"


def _load_sop() -> str:
    if not SOP_PATH.exists():
        raise FileNotFoundError(
            f"ROI Detector SOP not found at {SOP_PATH}. "
            f"Piece 3 should have written it."
        )
    return SOP_PATH.read_text()


def detect_rois(
    src_path: str | Path,
    tgt_path: str | Path,
    instruction: str,
    op: str,
    stylize_hint: Optional[Dict] = None,
    max_parse_retries: int = 5,
    max_web_retries: int = 10,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> List[Dict]:
    """Detect ROIs between src and tgt.

    Args:
        src_path: original image path
        tgt_path: edited image path
        instruction: edit instruction (natural language)
        op: op label (e.g. 'accessory_edit', 'stylize_symbolic')
        stylize_hint: optional dict from stylize_detect.is_stylized(src_path);
                      if present and is_stylized=True, prompt will acknowledge
        max_parse_retries: format retry budget within one web attempt
        max_web_retries: total retry budget (network + format)
        engine: optional model override
        interaction_logger: optional logging hook

    Returns:
        List[{label, hypothesis, dp_category, bbox: [x_min,y_min,x_max,y_max]}]
        bbox is in [0, 1000] integer normalized coords.
    """
    sop = _load_sop()

    hint_block = ""
    if stylize_hint and stylize_hint.get("is_stylized"):
        hint_block = (
            f"\n\n[STYLIZE HINT] Source is stylized/illustration "
            f"(reason: {stylize_hint.get('reason', 'unknown')}). "
            f"Do not expect realistic face landmarks; use cartoon-friendly ROI naming.\n"
        )

    user_prompt = (
        f"{sop}"
        f"{hint_block}\n\n"
        f"---\n"
        f"**Task input**:\n"
        f"- op: {op}\n"
        f"- instruction: {instruction}\n\n"
        f"Compare the two images (image 1 = src, image 2 = tgt) and output a JSON object\n"
        f"following the schema in the SOP above.\n"
    )

    kwargs = {}
    call_kwargs = {
        "prompt": user_prompt,
        "image_paths": [str(src_path), str(tgt_path)],
        "post_verification_func": validate_rois,
        "kwargs": kwargs,
        "max_parse_retries": max_parse_retries,
        "max_web_retries": max_web_retries,
        # v5 P6.2: 不用 json_object mode, 允许 MLLM 先输出 CoT prose 再 ```json``` 包裹
        # llm_client._safe_json_loads 会自动提取 ```json``` 里的内容
        "interaction_logger": interaction_logger,
        "logger_stage": "v5_roi_detect",
    }
    if engine:
        call_kwargs["engine"] = engine

    rois = call_mllm_refine(**call_kwargs)
    return rois


if __name__ == "__main__":
    # Piece 2 does not run this — Piece 3 will after SOP is written.
    # Just verify the module imports cleanly.
    print("mllm_roi_detect module imports OK")
    print(f"SOP path: {SOP_PATH}")
    print(f"SOP exists: {SOP_PATH.exists()} (expected False until Piece 3)")
