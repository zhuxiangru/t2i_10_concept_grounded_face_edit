# encoding=utf-8
"""SFHQ-T2I 解析器。

数据源：内部数据集（122K 合成人脸 + 生成 prompt）
格式：CSV

记录结构：
  {
    "image_filename": "DALLE3_image_0000001.jpg",
    "model_used": "DALLE3",
    "text_prompt": "Close up image of ...",
    "configs": "{\"size\": \"1024x1024\", ...}"  # JSON 字符串
  }

特点：
  - task_type="generation"（文生图，不是编辑）
  - role="source_pool"（图像池，没有配对的编辑指令）
  - text_prompt 是 **生成 prompt**（放在 generation_prompt），不是编辑指令
  - instructions=[]（没有编辑指令）
"""

import json
from .base import BaseParser
from .registry import register


@register
class SFHQParser(BaseParser):
    """SFHQ-T2I 数据集（文生图池）。"""

    key = "sfhq"
    source_name = "sfhq-t2i"
    uid_prefix = "sfhq"
    subset = None  # 动态按 model_used：sfhq/DALLE3, sfhq/Midjourney, ...
    task_type = "generation"
    role = "source_pool"
    relation = "single"
    fmt = "csv"

    def parse(self, record, index=None):
        fname = record.get("image_filename", "").strip()
        if not fname:
            return []

        prompt = record.get("text_prompt", "").strip() or None
        model = record.get("model_used") or "unknown"
        subset = "sfhq/{0}".format(model)

        # configs 是 JSON 字符串，尝试解析
        configs_str = record.get("configs")
        configs = configs_str
        if configs_str:
            try:
                configs = json.loads(configs_str)
            except (ValueError, TypeError):
                pass

        # 使用文件名作为原始 ID
        original_id = fname.rsplit('.', 1)[0] if '.' in fname else fname
        uid = self.make_uid(original_id)
        return [
            self.record(
                uid=uid,
                source_original_id=original_id,
                source_subset=subset,
                instructions=[],  # 无编辑指令
                generation_prompt=prompt,
                src_image_ref=fname,
                tgt_image_ref=[],
                source_info={"model_used": model, "configs": configs},
            )
        ]
