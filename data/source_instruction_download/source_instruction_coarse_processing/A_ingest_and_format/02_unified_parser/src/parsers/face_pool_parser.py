# encoding=utf-8
"""人脸源图池解析器（FFHQ / CelebAMask-HQ）。

2026-08-11 新增，替代被剔除的 SEED / FFHQ-Makeup / FFE-Bench。

这两个源**只有图**：没有指令、没有编辑对、没有目标图。指令由
08_instruction_synthesis 合成，目标图由 06_target_image_generation 生成。
所以：
  task_type = "edit"          （最终用途是编辑，不是文生图）
  role      = "source_pool"   （instructions 是空的，下游填充）
  relation  = "single"
  instructions  = []
  tgt_image_ref = []

CelebAMask-HQ 自带的语义 mask 本 pipeline 用不上，不记录。
"""

from .base import BaseParser
from .registry import register


class FaceImagePoolParser(BaseParser):
    """纯人脸图片池的通用解析器。

    输入记录来自 readers.iter_image_dir：{id, file}
    """

    task_type = "edit"
    role = "source_pool"
    relation = "single"
    fmt = "image_dir"

    def parse(self, record, index=None):
        file = (record.get("file") or "").strip()
        if not file:
            return []

        original_id = record.get("id") or file.rsplit(".", 1)[0]

        return [
            self.record(
                uid=self.make_uid(original_id),
                source_original_id=original_id,
                instructions=[],      # 空槽，08 合成
                src_image_ref=file,   # 相对源目录的路径
                tgt_image_ref=[],     # 无目标图，06 生成
                source_info={"file": file},
            )
        ]


@register
class FFHQParser(FaceImagePoolParser):
    """FFHQ 原图（marcosv/ffhq-dataset）。

    7 个 Part 各 10,000 张 1024×1024 PNG，file 形如 'Part1/00000.png'。
    """

    key = "ffhq"
    source_name = "ffhq"
    uid_prefix = "ffhq"
    subset = "ffhq/source-pool"


@register
class CelebAMaskHQParser(FaceImagePoolParser):
    """CelebAMask-HQ（v-xchen-v/celebamask_hq 解包后的 images/）。

    30,000 张 1024×1024 JPEG，file 形如 '00000.jpg'。
    自带的 512×512 语义 mask 不记录（本 pipeline 用不上）。
    """

    key = "celebamaskhq"
    source_name = "celebamask-hq"
    uid_prefix = "cmhq"
    subset = "celebamask-hq/source-pool"
