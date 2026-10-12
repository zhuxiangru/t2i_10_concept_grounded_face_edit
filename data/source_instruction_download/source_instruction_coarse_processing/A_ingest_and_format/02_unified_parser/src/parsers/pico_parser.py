# encoding=utf-8
"""Pico-Banana-400K 解析器（Apple 出品）。

数据源：https://huggingface.co/datasets/apple/pico-banana-text
格式：JSONL，三个子集

1. pico/sft (sft.jsonl)
   - 单步编辑，relation="single"
   - 字段：text, output_image, edit_type, summarized_text, open_image_input_url

2. pico/preference (preference.jsonl)
   - 单步编辑，带多个 rejected_images
   - 字段：同 SFT + rejected_images (list)

3. pico/multi-turn (multi-turn.jsonl)
   - 多轮序列，relation="sequential"
   - 字段：metadata_edit_turn_prompts (list), files (list[{id, url}])
   - files 含 edit_turn1..N, final_image, original_input_image
"""

from .base import BaseParser
from .registry import register


@register
class PicoSFTParser(BaseParser):
    """Pico-Banana / SFT（单步编辑）。"""

    key = "pico_sft"
    source_name = "pico-banana-400k"
    uid_prefix = "pico"
    subset = "pico/sft"
    relation = "single"
    fmt = "jsonl"

    def parse(self, record, index=None):
        instruction = record.get("text", "").strip()
        if not instruction:
            return []

        original_id = "sft_{0}".format(index)
        uid = self.make_uid(original_id)
        tgt = record.get("output_image")
        return [
            self.record(
                uid=uid,
                source_original_id=original_id,
                instructions=[instruction],
                source_edit_type=record.get("edit_type"),
                summarized_text=record.get("summarized_text"),
                src_image_ref=record.get("open_image_input_url"),
                tgt_image_ref=[tgt] if tgt else [],
                source_info=record,
            )
        ]


@register
class PicoPreferenceParser(BaseParser):
    """Pico-Banana / Preference（单步编辑 + rejected）。"""

    key = "pico_preference"
    source_name = "pico-banana-400k"
    uid_prefix = "pico"
    subset = "pico/preference"
    relation = "single"
    fmt = "jsonl"

    def parse(self, record, index=None):
        instruction = record.get("text", "").strip()
        if not instruction:
            return []

        original_id = "pref_{0}".format(index)
        uid = self.make_uid(original_id)
        tgt = record.get("output_image")
        rejected = record.get("rejected_images", [])
        return [
            self.record(
                uid=uid,
                source_original_id=original_id,
                instructions=[instruction],
                source_edit_type=record.get("edit_type"),
                summarized_text=record.get("summarized_text"),
                src_image_ref=record.get("open_image_input_url"),
                tgt_image_ref=[tgt] if tgt else [],
                extra={"rejected_images": rejected} if rejected else None,
                source_info=record,
            )
        ]


@register
class PicoMultiTurnParser(BaseParser):
    """Pico-Banana / Multi-Turn（多轮序列）。"""

    key = "pico_multiturn"
    source_name = "pico-banana-400k"
    uid_prefix = "pico"
    subset = "pico/multi-turn"
    relation = "sequential"
    fmt = "jsonl"

    def parse(self, record, index=None):
        instructions = [
            t.strip() for t in record.get("metadata_edit_turn_prompts", []) if t
        ]
        if not instructions:
            return []

        # files 里找原始图和各轮输出图
        files = record.get("files", [])
        files_by_id = {f.get("id"): f.get("url") for f in files if f.get("id")}

        src_url = files_by_id.get("original_input_image")
        # 提取 edit_turn1..N 和 final_image（按顺序）
        step_urls = []
        for i in range(1, len(instructions) + 1):
            url = files_by_id.get("edit_turn{0}".format(i))
            if url:
                step_urls.append(url)
        # final_image 补上（通常是最后一步输出）
        if "final_image" in files_by_id and len(step_urls) < len(instructions):
            step_urls.append(files_by_id["final_image"])

        # 从文件名提取原始 ID（如 'images/multi-turn/56504_attemptB_turn1.png' -> '56504_attemptB'）
        original_id = None
        if files:
            first_url = files[0].get("url", "")
            filename = first_url.split('/')[-1]
            if '_turn' in filename:
                original_id = filename.split('_turn')[0]

        # 降级到 index
        if not original_id:
            original_id = "idx_{0}".format(index)

        # 源数据里同一个 original_id 会出现多次（实测 pico/multi-turn 有 115 条这种，
        # 两条不同序列共用 '27751_attemptA' 但指令不同）。用 version 区分 ——
        # schema.make_uid 的 version 参数本来就是「同一 original_id 的第几个变体」。
        seen = getattr(self, "_seen_ids", None)
        if seen is None:
            seen = self._seen_ids = {}
        version = seen.get(original_id, 0)
        seen[original_id] = version + 1

        # 序列级 UID（不再使用 suffix='seq'）
        uid = self.make_uid(original_id, version=version)
        return self.build_sequence_records(
            seq_uid=uid,
            original_id=original_id,
            instructions=instructions,
            src_image_ref=src_url,
            step_images=step_urls,
            source_info=record,
            version=version,
        )
