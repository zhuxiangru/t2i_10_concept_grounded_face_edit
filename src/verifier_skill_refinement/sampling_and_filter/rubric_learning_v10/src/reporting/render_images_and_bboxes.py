"""Render saved Judge images and returned bounding boxes in HTML reports."""
from __future__ import annotations

import base64
import io
import json
from html import escape
from pathlib import Path

from PIL import Image

from src.utils.roi_coordinates import NORMALIZED_COORD_MAX


def _read_image_path(path: str) -> tuple[bytes, str, tuple[int, int]]:
    data = Path(path).read_bytes()
    with Image.open(io.BytesIO(data)) as image:
        # Decode stored bytes, including truncated images; reports never repair them.
        image.load()
        return data, image.format.lower(), image.size


def render_judge_evidence(image_paths: dict[str, str]) -> str:
    """Embed the eight saved images, reporting missing or corrupt files."""
    roles = ("source", "target", "chroma_change", "overlay_brightness", "canny_overlay",
             "overlay_color", "diff_heatmap", "canny_black")
    html = ['<div class="section"><h2 class="section-title">Judge 输入图片</h2><div class="images-grid">']
    for role in roles:
        if role not in image_paths:
            html.append(f'<div class="image-card"><p>{role}</p><p>Artifact unavailable</p></div>')
            continue
        path = image_paths[role]
        html.append(f'<div class="image-card"><p>{role}</p>')
        try:
            data, image_format, _ = _read_image_path(path)
            encoded = base64.b64encode(data).decode("ascii")
            html.append(f'<img src="data:image/{image_format};base64,{encoded}" alt="{role}">')
        except (OSError, ValueError) as exc:
            html.append(f'<p>Missing or invalid artifact: {escape(str(exc))}</p>')
        html.append('</div>')
    return "".join(html) + '</div></div>'


def render_question_locations(question: dict, image_paths: dict[str, str]) -> str:
    """Overlay Judge-returned boxes for human review, without altering input artifacts."""
    html = ['<div class="question-locations"><p>Judge 返回的位置（供人工核验；框未作为输入发送给 Judge）</p>']
    html.append('<div class="images-grid">')
    for index, (side, field, color) in enumerate((("source", "src_bbox", "#e040fb"), ("target", "tgt_bbox", "#00e676"))):
        boxes = question[field]
        html.append(f'<div class="image-card"><p>{field}: {escape(json.dumps(boxes))}</p>')
        try:
            data, image_format, (width, height) = _read_image_path(image_paths[side])
        except (OSError, ValueError) as exc:
            html.append(f'<p>定位视图不可用 / Missing or invalid artifact: {escape(str(exc))}</p></div>')
            continue
        encoded = base64.b64encode(data).decode("ascii")
        html.append(f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{side} localization" style="width:100%;height:auto">'
                    f'<image href="data:image/{image_format};base64,{encoded}" width="{width}" height="{height}"/>')
        for x1, y1, x2, y2 in boxes:
            x, y = x1 * width / NORMALIZED_COORD_MAX, y1 * height / NORMALIZED_COORD_MAX
            w, h = (x2 - x1) * width / NORMALIZED_COORD_MAX, (y2 - y1) * height / NORMALIZED_COORD_MAX
            html.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{color}" stroke-width="2" vector-effect="non-scaling-stroke"/>')
        html.append('</svg>')
        if not boxes:
            html.append('<p>该侧未提供定位框；请结合观察说明核验。</p>')
        html.append('</div>')
    return "".join(html) + '</div></div>'
