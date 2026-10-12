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
    """ImgEdit 数据集（单步编辑）。"""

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

    def parse(self, record, index=None):
        instruction = record.get("prompt", "").strip()
        if not instruction:
            return []

        # 从注入的文件名提取 edit_type（action_part1.parquet -> "action"）
        fname = record.get("_parquet_file", "")
        etype = re.sub(r"\.parquet$", "", fname)
        etype = re.sub(r"_part\d+$", "", etype) or "unknown"

        # 跳过不适用的子集（见 SKIP_EDIT_TYPES 注释）
        if etype in self.SKIP_EDIT_TYPES:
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
