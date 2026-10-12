# encoding=utf-8
"""GPT-Image-Edit-1.5M 解析器（UCSC-VLAA 出品）。

数据源：https://huggingface.co/datasets/UCSC-VLAA/GPT-Image-Edit-1.5M
格式：JSON 数组（每个文件 100K+ 条），对话格式记录

共 6 个子集：
  - hqedit/edit, hqedit/generate
  - omniedit/original, omniedit/rewrite, omniedit/complex
  - ultraedit

hqedit/generate 是文生图（task_type="generation"），其余都是 edit。

记录结构：
  {
    "conversations": [
      {"from": "human", "value": "<image>\n<指令>"},
      {"from": "gpt", "value": "<gen_image>"}
    ],
    "image": ["input/<id>.png", "output/<id>.png"]
  }
"""

from .base import BaseParser, clean_instruction
from .registry import register


@register
class GIEParser(BaseParser):
    """GPT-Image-Edit-1.5M 统一解析器（6 个子集共用）。"""

    key = "gie"
    source_name = "gpt-image-edit-1.5m"
    uid_prefix = "gie"
    subset = None  # 必须由外部指定（6 个子集的 subset 不同）
    role = "train_dev"
    relation = "single"
    fmt = "json"

    def parse(self, record, index=None):
        conversations = record.get("conversations", [])
        instruction = None
        for conv in conversations:
            if conv.get("from") == "human":
                instruction = clean_instruction(conv.get("value", ""))
                break
        if not instruction:
            return []

        images = record.get("image", [])
        src_ref = images[0] if len(images) > 0 else None
        tgt_ref = [images[1]] if len(images) > 1 else []

        # hqedit/generate 是文生图
        task_type = (
            "generation" if self.subset and "generate" in self.subset else "edit"
        )
        generation_prompt = instruction if task_type == "generation" else None

        # 使用 subset + index 构造原始 ID
        subset_short = self.subset.replace('/', '_') if self.subset else 'gie'
        original_id = "{0}_{1}".format(subset_short, index)
        uid = self.make_uid(original_id)
        return [
            self.record(
                uid=uid,
                source_original_id=original_id,
                task_type=task_type,
                instructions=[instruction],
                generation_prompt=generation_prompt,
                src_image_ref=src_ref,
                tgt_image_ref=tgt_ref,
                source_info=record,
            )
        ]
