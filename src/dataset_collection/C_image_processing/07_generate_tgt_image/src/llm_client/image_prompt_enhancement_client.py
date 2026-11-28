# encoding=utf-8
"""MiniMax H3 Context IR image-edit prompt enhancement."""

import base64
from pathlib import Path

import requests


MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}


def enhance_image_edit_prompt(
    instruction: str,
    src_image_bytes: bytes,
    image_name: str,
    pre_process: dict,
) -> str:
    """Call the official enhancement endpoint with the source image."""
    prompt = instruction.strip()
    if not prompt or len(prompt) > 32000:
        raise ValueError("Enhancement prompt must contain 1 to 32000 characters")
    mime = MIME.get(Path(image_name).suffix.lower())
    if mime is None:
        raise ValueError(f"Unsupported enhancement image format: {image_name}")

    image_data = base64.b64encode(src_image_bytes).decode("ascii")
    response = requests.post(
        pre_process["base_url"].rstrip("/") + "/" + pre_process["endpoint"].strip("/"),
        headers={"Authorization": f"Bearer {pre_process['api_key']}"},
        json={
            "model": pre_process["model"],
            "prompt": prompt,
            "images": [{"image_url": f"data:{mime};base64,{image_data}"}],
        },
        timeout=600,
    )
    response.raise_for_status()
    revised_prompt = response.json().get("revised_prompt")
    if not isinstance(revised_prompt, str) or not revised_prompt.strip():
        raise ValueError("MiniMax enhancement response has no revised_prompt")
    return revised_prompt.strip()
