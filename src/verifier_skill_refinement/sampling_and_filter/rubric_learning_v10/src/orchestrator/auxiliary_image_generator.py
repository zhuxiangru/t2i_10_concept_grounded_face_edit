"""生成或复用六张辅助图；原图和目标图由调用方单独传给 Judge。"""
import logging
from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "src.orchestrator"

import cv2

from ..utils import logging_config  # noqa: F401  导入即完成日志配置
from .image_inputs import normalize_auxiliary_tools
from .tools.blend import create_blend
from .tools.canny_black import create_canny_black
from .tools.canny_overlay import create_canny_overlay
from .tools.chroma_change import create_chroma_change
from .tools.difference_heatmap import create_difference_heatmap
from .tools.lightness_change import create_lightness_change
from .tools._visualization_common import smaller_pair_size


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
        if image_format not in ("jpeg", "png"):
            raise ValueError("image_format must be jpeg or png")
        self.src_path = src_path
        self.tgt_path = tgt_path
        self.auxiliary_image_dir = Path(auxiliary_image_dir)
        self.extension = ".jpg" if image_format == "jpeg" else ".png"
        self.jpeg_quality = jpeg_quality

    def generate_six_auxiliary_images(self) -> dict[str, str]:
        """生成缺失的辅助图，返回“工具名 → 本地图片路径”字典。

        返回顺序：chroma_change、overlay_brightness、canny_overlay、
        overlay_color、diff_heatmap、canny_black，对应 Judge 的第 3–8 张输入图。
        """
        return self.generate_auxiliary_images()

    def generate_auxiliary_images(self, auxiliary_tools=None) -> dict[str, str]:
        """Generate only selected tools; None means all and [] means none."""
        selected_tools = normalize_auxiliary_tools(auxiliary_tools)
        if not selected_tools:
            return {}
        logging.info("[generate_six_auxiliary_images] start. 源图=%s；目标图=%s；输出目录=%s",
                     self.src_path, self.tgt_path, self.auxiliary_image_dir)

        # 【1. 准备目录】
        self.auxiliary_image_dir.mkdir(parents=True, exist_ok=True)
        auxiliary_image_paths = {}
        expected_size = smaller_pair_size(self.src_path, self.tgt_path)

        # 【2. 生成辅助图】
        # 尺寸符合当前较小输入图时复用；旧版按 source 网格生成的大图会自动重建。
        # 同尺寸但更换输入或其他配置时，仍需使用新的输出目录。
        for tool_name in selected_tools:
            create_auxiliary_image = self._TOOLS[tool_name]
            auxiliary_image_path = self.auxiliary_image_dir / (tool_name + self.extension)
            existing = cv2.imread(str(auxiliary_image_path), cv2.IMREAD_COLOR) if auxiliary_image_path.is_file() else None
            if existing is not None and (existing.shape[1], existing.shape[0]) == expected_size:
                logging.debug("[generate_six_auxiliary_images] 复用 %s：%s", tool_name, auxiliary_image_path)
            else:
                if auxiliary_image_path.is_file():
                    logging.info("[generate_six_auxiliary_images] 旧辅助图尺寸不符，重新生成 %s：实际=%s，期望=%s",
                                 tool_name,
                                 None if existing is None else (existing.shape[1], existing.shape[0]),
                                 expected_size)
                auxiliary_image = create_auxiliary_image(self.src_path, self.tgt_path)
                image_write_params = [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality] if self.extension == ".jpg" else []
                if not cv2.imwrite(str(auxiliary_image_path), auxiliary_image, image_write_params):
                    raise RuntimeError(f"could not save auxiliary image: {auxiliary_image_path}")
                logging.debug("[generate_six_auxiliary_images] 生成 %s：%s", tool_name, auxiliary_image_path)
            auxiliary_image_paths[tool_name] = str(auxiliary_image_path)

        # 【3. 返回路径】
        # 包括复用的文件，始终返回包含六个工具名及其路径的字典。
        logging.debug("[generate_six_auxiliary_images] finished. 辅助图共 %d 张", len(auxiliary_image_paths))
        return auxiliary_image_paths


def test() -> None:
    import json
    source_image_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg"
    target_image_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen1.png"
    output_auxiliary_image_dir = "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator"
    
    auxiliary_toolname2image_paths_dict = AuxiliaryImageGenerator(source_image_path, target_image_path, output_auxiliary_image_dir).generate_six_auxiliary_images()
    print (json.dumps(auxiliary_toolname2image_paths_dict, indent=4, ensure_ascii=False))
    
    # {
    #     "chroma_change": "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator/chroma_change.jpg",
    #     "overlay_brightness": "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator/overlay_brightness.jpg",
    #     "canny_overlay": "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator/canny_overlay.jpg",
    #     "overlay_color": "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator/overlay_color.jpg",
    #     "diff_heatmap": "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator/diff_heatmap.jpg",
    #     "canny_black": "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator/canny_black.jpg"
    # }


if __name__ == "__main__":
    test()
