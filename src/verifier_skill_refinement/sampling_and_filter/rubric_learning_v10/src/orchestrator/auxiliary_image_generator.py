"""生成或复用六张辅助图；原图和目标图由调用方单独传给 Judge。"""
from pathlib import Path

import cv2
import numpy as np

from src.orchestrator.tools.blend import create_blend
from src.orchestrator.tools.canny_black import create_canny_black
from src.orchestrator.tools.canny_overlay import create_canny_overlay
from src.orchestrator.tools.chroma_change import create_chroma_change
from src.orchestrator.tools.difference_heatmap import create_difference_heatmap
from src.orchestrator.tools.lightness_change import create_lightness_change


class AuxiliaryImageGenerator:
    """只管理六张辅助图，按 Judge 提示词约定的顺序返回文件路径。"""

    # 字典插入顺序就是 Judge 请求中第 3-8 张图的顺序，不能任意排序。
    # 名称同时作为磁盘文件名和提示词里的图像角色标识。
    _TOOLS = {
        "chroma_change": create_chroma_change,
        "overlay_brightness": create_lightness_change,
        "canny_overlay": create_canny_overlay,
        "overlay_color": create_blend,
        "diff_heatmap": create_difference_heatmap,
        "canny_black": create_canny_black,
    }

    def __init__(self, src_path: str, tgt_path: str, auxiliary_image_dir: Path,
                 image_format: str = "jpeg", jpeg_quality: int = 90):
        """保存输入路径和辅助图目录；本类不复制 source/target。"""
        self.src_path = src_path
        self.tgt_path = tgt_path
        self.auxiliary_image_dir = Path(auxiliary_image_dir)
        self.extension = ".jpg" if image_format == "jpeg" else ".png"
        self.jpeg_quality = jpeg_quality

    def generate_six_auxiliary_images(self) -> list[str]:
        """仅生成缺失的视图，并返回六张本地图片路径。"""
        self.auxiliary_image_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        for name in self._TOOLS:
            path = self.auxiliary_image_dir / (name + self.extension)
            # 已存在的文件直接复用；图片生成函数只为缺失文件运行。
            if not path.is_file():
                image = self._generate_auxiliary_image(name, self.src_path, self.tgt_path)
                params = [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality] if self.extension == ".jpg" else []
                if not cv2.imwrite(str(path), image, params):
                    raise RuntimeError(f"could not save auxiliary image: {name}")
            # 包括复用的文件，始终返回完整且顺序稳定的六条路径。
            paths.append(str(path))
        return paths

    @classmethod
    def _generate_auxiliary_image(cls, name: str, src_path: str, tgt_path: str) -> np.ndarray:
        """按图像角色分派到对应的可视化工具。"""
        return cls._TOOLS[name](src_path, tgt_path)
