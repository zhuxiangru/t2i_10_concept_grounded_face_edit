"""图片生成模型元数据；不匹配、包装或保存编辑提示词。"""
import json
import logging
import os
from pathlib import Path


def write_generation_metadata(image_path, metadata: dict) -> None:
    """Persist provenance beside a newly generated PNG, including across restarts.

    Call before publishing the PNG so a newly visible image has its metadata.
    Cached images must never be passed here with a newly built prompt.
    """
    path = Path(image_path).with_suffix(".prompt.json")
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp_path, path)


def read_generation_metadata(image_path) -> dict:
    """Old images without provenance remain unlabelled, even after a rerun."""
    path = Path(image_path).with_suffix(".prompt.json")
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid generation metadata")
        metadata = {}
        if isinstance(data.get("generation_model"), str) and data["generation_model"]:
            metadata["generation_model"] = data["generation_model"]
        return metadata
    except (OSError, ValueError) as exc:
        logging.getLogger(__name__).warning("Cannot read prompt metadata %s: %s", path, exc)
        return {}
