# encoding=utf-8
"""ImgEdit 解析器。

数据源：https://huggingface.co/datasets/sysuyy/ImgEdit
格式：Parquet 文件，按编辑类型分（action_part1.parquet, add_part0.parquet, ...）

记录结构：
  {
    "input_images": ["frame_0.jpg"],
    "output_images": ["frame_55.jpg"],
    "prompt": "The person lowers the record closer to their chest."
  }

edit_type 编码在文件名里（action_part1.parquet -> "action"），由 readers 注入
为 `_parquet_file` 字段。
"""

import re
from .base import BaseParser
from .registry import register


@register
class ImgEditParser(BaseParser):
    """ImgEdit 单步编辑及多轮序列；复用 Pico 的序列构造器。"""

    key = "imgedit"
    source_name = "imgedit"
    uid_prefix = "img"
    subset = None  # 动态按 edit_type：imgedit/action, imgedit/add, ...
    relation = "single"
    fmt = "parquet_dir"

    # 2026-08-12：两个子集被确认不是我们的任务形态，在 parser 层跳过。
    # - reference_replace: 双图输入任务（input_images 有 2 张，第 2 张是参考图。
    #   指令 "Replace people with the reference image" 离开参考图无意义）。
    #   我们的任务是单图输入。22,852 条。
    # - reference_extract: 抠图任务（输入完整图 -> 输出白底单品图），不是编辑对。
    #   与 reference_replace 共用同一批目录，方向相反。11,702 条。
    SKIP_EDIT_TYPES = frozenset(("reference_replace", "reference_extract"))
    MULTITURN_EDIT_TYPES = frozenset((
        "content_memory", "content_understanding", "version_backtracking",
    ))

    def parse(self, record, index=None):
        # 从注入的文件名提取 edit_type（action_part1.parquet -> "action"）
        fname = record.get("_parquet_file", "")
        etype = re.sub(r"\.parquet$", "", fname)
        etype = re.sub(r"_part\d+$", "", etype) or "unknown"

        # 跳过不适用的子集（见 SKIP_EDIT_TYPES 注释）
        if etype in self.SKIP_EDIT_TYPES:
            return []

        if "data" in record:
            if etype not in self.MULTITURN_EDIT_TYPES:
                raise ValueError("Unknown ImgEdit multi-turn edit type: " + etype)
            return self._parse_multiturn(record, etype, index)

        instruction = record.get("prompt", "").strip()
        if not instruction:
            return []

        subset = "imgedit/{0}".format(etype)

        in_list = record.get("input_images") or []
        out_list = record.get("output_images") or []
        src_ref = in_list[0] if in_list else None
        tgt_ref = [out_list[-1]] if out_list else []

        # ID 用**完整相对路径**，不能只取文件名。
        #
        # 2026-08-12 修：原来是 src_ref.split('/')[-1] 取文件名主干，而 ImgEdit 的
        # LAION 那批源图统一叫 original.png，唯一信息全在目录名里
        # （results_add_laion_part0/00016_00002_000027234/original.png）。
        # 结果整个子集塌成同一个 uid —— 实测 imgedit 的 9 个子集里 8 个的唯一 uid
        # 数是 1（imgedit/add 175,467 条共用一个 uid），全局 24.8% 的记录 uid 重复。
        #
        # 后果：06_target_image_generation 按 outputs/<uid>.png 命名，会互相覆盖到
        # 只剩一张；任何按 uid 做 join/去重/追溯的下游都会静默出错。
        if src_ref:
            src_short = re.sub(r"\.[^./]+$", "", src_ref).replace("/", "_")
        else:
            src_short = "nosrc_{0}".format(index if index is not None else "x")
        original_id = "{0}_{1}".format(etype, src_short)

        # 把源图编进 original_id 解决了「不同图撞 uid」，但同一张图可以配**多条不同
        # 指令**（imgedit/action 里同一帧既有 "lowers their left hand" 又有
        # "raises their left hand"，是两个独立样本）。那时 original_id 相同，
        # 不传 version 就都落成 _v0 —— 实测 77 组这样的 uid 冲突。
        # 与 pico_parser 用同一套办法：version = 这个 original_id 见过第几次。
        seen = getattr(self, "_seen_ids", None)
        if seen is None:
            seen = self._seen_ids = {}
        version = seen.get(original_id, 0)
        seen[original_id] = version + 1

        uid = self.make_uid(original_id, version=version)

        # reference_replace 是**双图输入**任务：in_list[0] 是源图，in_list[1] 是参考图，
        # 指令 "Replace people with the reference image." 离开参考图没有意义。
        # Schema v3 只有一个 src_image_ref，参考图原本只躺在 source_info 里，
        # 下游看不见。提升到 extra 里，让「这是不是我们的任务形态」可判。
        extra = None
        if len(in_list) > 1:
            extra = {"reference_images": in_list[1:], "n_input_images": len(in_list)}

        return [
            self.record(
                uid=uid,
                source_original_id=original_id,
                source_subset=subset,
                instructions=[instruction],
                source_edit_type=etype,
                src_image_ref=src_ref,
                tgt_image_ref=tgt_ref,
                source_info={"input_images": in_list, "output_images": out_list},
                extra=extra,
            )
        ]

    def _parse_multiturn(self, record, etype, index):
        """保留整段对话，使用与 PicoMultiTurnParser 相同的字段和 UID 机制。

        content_memory 的第一项是无图的上下文要求：不能因为它没图就丢弃，
        也不能将后续输出图错位到这一项。instructions 完整保留原有顺序，
        step_images 对齐到每条指令，无输出图的位置为 None。
        """
        steps = record.get("data")
        if not isinstance(steps, list) or not steps:
            raise ValueError("ImgEdit multi-turn data must be a nonempty list")

        instructions, step_images = [], []
        src_ref = None
        for turn, step in enumerate(steps):
            if not isinstance(step, dict):
                raise ValueError("Invalid ImgEdit step at turn {0}".format(turn))
            prompt = step.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("Missing ImgEdit prompt at turn {0}".format(turn))
            instructions.append(prompt.strip())
            inputs = step.get("input_images") or []
            outputs = step.get("output_images") or []
            if src_ref is None and inputs:
                src_ref = inputs[0]
            step_images.append(outputs[-1] if outputs else None)
        if not src_ref:
            raise ValueError("ImgEdit multi-turn sequence has no source image")

        # 同 Pico：同一原图的不同序列用 version 区分，避免 UID 碰撞。
        src_short = re.sub(r"\.[^./]+$", "", src_ref).replace("/", "_")
        original_id = "{0}_{1}".format(etype, src_short)
        seen = getattr(self, "_seen_ids", None)
        if seen is None:
            seen = self._seen_ids = {}
        version = seen.get(original_id, 0)
        seen[original_id] = version + 1
        records = self.build_sequence_records(
            seq_uid=self.make_uid(original_id, version=version),
            original_id=original_id,
            instructions=instructions,
            src_image_ref=src_ref,
            step_images=step_images,
            source_info=record,
            source_edit_type=etype,
            version=version,
            # 用户要求各轮指令放一个数组；默认只产出序列级，不额外展开 Turn。
            emit=self.options.get("emit", "sequence"),
        )
        for rec in records:
            rec["source_subset"] = "imgedit/{0}".format(etype)
        return records
