# encoding=utf-8
"""Schema v3 读取层：所有对统一记录字段的访问都走这里。

**为什么单独一层**：本模块上一轮出过一个 bug —— `get_edit_type()` 去读
`source_info["raw"]["edit_type"]`，而 Schema v3 把数据源自带的标签定义在**顶层
`source_edit_type`**（见 `02_unified_parser/src/schema.py` 的 FIELD_ORDER）。
结果 PICO_KEEP/DROP/NEUTRAL 那张 35 类映射表全程未命中，31.4 万条 pico 记录
退化成纯关键词判断，hc_keep.jsonl 产出 0 条。

字段读取散在 CLI 脚本里就会重演这种错。集中到这一个文件，并配套测试锁住。
"""

import re

# `source_info.raw` 只有 sequential 记录才有（parsers/base.py 的
# build_sequence_records 把原始数据包进 raw）。single/parallel 记录没有这一层。
_CJK_RGX = re.compile(r"[一-鿿]")


def get_source_edit_type(rec):
    """数据源自带的编辑类型标签。

    优先读顶层 `source_edit_type`（Schema v3 的正规位置，pico_parser 在这里写入）；
    sequential 记录额外有 `source_info.raw`，作兜底再查一次。

    注意 interedit/imgedit 也有这个字段，但值是 'Add'/'Remove'/'Local'/'action'
    这类粗操作标签，不是 human-centric 标签 —— 调用方要自己限定数据源。
    """
    edit_type = rec.get("source_edit_type")
    if edit_type:
        return edit_type

    source_info = rec.get("source_info") or {}
    if not isinstance(source_info, dict):
        return None
    raw = source_info.get("raw")
    if isinstance(raw, dict):
        return raw.get("edit_type")
    return None


def get_instructions(rec):
    """该记录需要参与判定的**全部**指令。

    relation 决定条数（见 schema.py 的说明）：
      - single / sequential 的 turn 级 : 1 条
      - parallel / sequential 的序列级 : N 条

    上一轮只看 instructions[0]，parallel 和序列级记录的其余指令被忽略了。
    """
    instructions = rec.get("instructions") or []
    if not isinstance(instructions, list):
        return []
    return [s.strip() for s in instructions if isinstance(s, str) and s.strip()]


def get_primary_instruction(rec):
    """第一条非空指令，用于日志和抽样留档展示。"""
    instructions = get_instructions(rec)
    return instructions[0] if instructions else ""


def is_source_pool(rec):
    """图像池记录：有原图但没有真实指令，instructions 是空槽。

    三个数据集属于这一类（FFHQ-Makeup / SFHQ-T2I / FFE-Bench，共 141,196 条）。
    它们是 08_instruction_synthesis 的原料，不能因为「命不中关键词」被丢掉。
    """
    return rec.get("role") == "source_pool"


def has_input_image(rec):
    """是否有输入图。

    Phase 2 对 multi-turn 的既定策略是 Turn 1+ 的 src_image_ref 留空
    （见 02_unified_parser/docs/DESIGN_DECISIONS.md），这类记录约 56 万条。
    它们缺的是图不是指令，同样不该按指令规则判死。
    """
    return bool(rec.get("src_image_ref"))


def has_cjk(text):
    """是否含中日韩汉字。

    HUMAN_RGX 是纯英文正则，拿它判中文指令等于全判死（实测 58 万条中文里只有
    183 条偶然命中英文词）。中文记录走旁路，不参与筛选。
    """
    return bool(_CJK_RGX.search(text or ""))
