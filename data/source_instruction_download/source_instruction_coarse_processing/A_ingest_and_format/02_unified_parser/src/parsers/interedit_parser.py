# encoding=utf-8
"""Inter-Edit 解析器。

数据源：https://huggingface.co/datasets/shuhongz/inter-edit
格式：JSONL.gz 分片（train-00000-of-00275.jsonl.gz...）

记录结构：
  {
    "sample_id": int,
    "source_id": int,  # 注意：当前数据集每个 source_id 只出现 1 次，因此是 single
    "edit_type": "Add" | "Remove" | "Alter",
    "instruction": str (中文),
    "bounding_box": [x, y, w, h],
    "source_file": "sources/source_0000000.png",
    "target_file": "targets/target_0000000.png",
    "mask_file": "masks/mask_0000000.png",
    "source_archive": "source_shards/source-00000-of-00245.tar",
    "asset_archive": "asset_shards/asset-00000-of-00275.tar"
  }

关键发现：Phase 2 文档说 Inter-Edit 是 "链式多步"，但实际检查数据发现
source_id 和 sample_id 一一对应（3000 个样本，3000 个唯一 source_id），
legacy unifier 也按 single 处理。因此这里按 single 解析。
"""

from .base import BaseParser
from .registry import register


@register
class InterEditParser(BaseParser):
    """Inter-Edit Train 数据集（单步编辑）。"""

    key = "interedit"
    source_name = "inter-edit-train"
    uid_prefix = "ie"
    subset = None  # 按 edit_type 分：interedit/add, interedit/remove, interedit/alter
    relation = "single"
    fmt = "jsonl_dir"

    def parse(self, record, index=None):
        instruction = record.get("instruction", "").strip()
        if not instruction:
            return []

        edit_type = record.get("edit_type") or "unknown"
        # 动态 subset（按编辑类型分）
        subset = "interedit/{0}".format(edit_type.lower())
        sample_id = record.get("sample_id")

        uid = self.make_uid(sample_id)  # 原始 ID
        tgt = record.get("target_file")
        return [
            self.record(
                uid=uid,
                source_original_id=sample_id,
                source_subset=subset,
                instructions=[instruction],
                source_edit_type=edit_type,
                src_image_ref=record.get("source_file"),
                tgt_image_ref=[tgt] if tgt else [],
                source_info=record,
            )
        ]
