# encoding=utf-8
"""统一 Schema v3：所有数据源解析后的标准输出格式。

一条记录 = 一个可编辑/可生成单元。目标：解析后这份文件保存每条记录的完整信息，
后续步骤（过滤、分类、检测）不需要再回头打开原始数据集。能结构化的字段都提升为
顶层字段，其余原样保留在 `source_info`。

三条数据流通过 `role` 区分：
  - train_dev      : 正常的指令编辑数据，可自由过滤/训练
  - held_out_eval  : 有真实指令但属于公开 benchmark，禁止进入训练/开发（污染）
  - source_pool    : 图像池，没有真实指令（下游用模板填充）

relation 决定 `instructions` 的读法：
  - single     : 0 或 1 个元素
  - sequential : turn 0, turn 1, ...（每一步基于前一步的结果）
  - parallel   : 同一张源图的多个独立编辑

v3 相对 v2 的新增字段（多轮编辑支持）：
  turn_index / previous_turns / parent_sequence_uid /
  intermediate_images / final_image_ref / chain_position

Sequential 输出两种记录，下游按需选择：
  - 序列级（turn_index=None）：保留完整链条
  - Turn 级（turn_index=0,1,...）：展开成单步样本，用于训练
"""

import json

# ---- role / task_type / relation 允许值（既是文档也用于校验） ----
ROLES = ("train_dev", "source_pool")
TASK_TYPES = ("edit", "generation")
RELATIONS = ("single", "sequential", "parallel")

# 顶层字段顺序（写出 JSONL 时保持稳定，方便 diff 和人工查看）
FIELD_ORDER = (
    "uid",
    "source_original_id",  # 新增：原始数据集的 ID（可追溯）
    "source_name",
    "source_subset",
    "task_type",
    "role",
    "relation",
    "instructions",
    "src_image_ref",
    "tgt_image_ref",
    "turn_index",
    "previous_turns",
    "parent_sequence_uid",
    "intermediate_images",
    "final_image_ref",
    "chain_position",
    "source_edit_type",
    "edit_type",
    "generation_prompt",
    "summarized_text",
    "face_bboxes",
    "edit_regions",
    "source_info",
    "extra",
)


def make_uid(prefix, original_id, version=0, turn=None, turn_end=None, suffix=None):
    """
    生成可追溯的 UID（无哈希）

    格式：
      - 单步/序列级: {prefix}_{original_id}_v{version}
      - Turn 级: {prefix}_{original_id}_v{version}_turn{i}-{j}
      - 带后缀: {prefix}_{original_id}_v{version}_{suffix}

    Args:
        prefix: 数据源前缀（如 'pico', 'gie', 'ie'）
        original_id: 原始数据集的 ID（如 '56504_attemptB', 'sample_123'）
        version: 版本号（同一 original_id 的第几个变体，默认 0）
        turn: turn 起始索引（sequential 用）
        turn_end: turn 结束索引（用于多步合成样本，如 turn0-2 表示从 turn0 到 turn2）
        suffix: 额外后缀（不推荐，保留兼容性）

    Returns:
        'pico_56504_attemptB_v0_turn0-1'  # 单步 (turn0→turn1)
        'pico_56504_attemptB_v0_turn0-3'  # 多步 (turn0→turn3)
        'pico_56504_attemptB_v0'          # 序列级（无 turn）
        'gie_edit_12345_v0'               # 单步编辑（无 turn）
    """
    parts = [prefix, str(original_id), f"v{version}"]

    if turn is not None:
        if turn_end is not None:
            # 多步格式: turn{i}-{j}
            parts.append(f"turn{turn}-{turn_end}")
        else:
            # 单步格式: turn{i}-{i+1}（默认跨度为 1）
            parts.append(f"turn{turn}-{turn + 1}")

    if suffix:
        parts.append(suffix)

    return "_".join(parts)


def make_record(
    uid,
    source_original_id,  # 新增：必填，原始数据集的 ID
    source_name,
    source_subset,
    task_type,
    role,
    relation="single",
    instructions=None,
    src_image_ref=None,
    tgt_image_ref=None,
    turn_index=None,
    previous_turns=None,
    parent_sequence_uid=None,
    intermediate_images=None,
    final_image_ref=None,
    chain_position=None,
    source_edit_type=None,
    edit_type=None,
    generation_prompt=None,
    summarized_text=None,
    face_bboxes=None,
    edit_regions=None,
    source_info=None,
    extra=None,
):
    """构造一条 v3 记录，校验枚举值并填充安全的默认值。

    只需传数据源实际拥有的字段，其余按约定默认：
      - instructions / tgt_image_ref / face_bboxes / edit_regions -> []
      - edit_type -> {}，source_info -> {}
      - 多轮相关字段 -> None（single/parallel 记录不使用）

    Args:
        uid: 唯一标识符（新格式：prefix_originalID_v0_turn0）
        source_original_id: 原始数据集的 ID（可追溯，如 '56504_attemptB'）
        source_name: 数据源名称
        source_subset: 数据子集
        task_type: 任务类型（'edit' 或 'generation'）
        role: 数据流角色（'train_dev', 'source_pool'）
        ...

    Note:
        `edit_type`（我们的分类体系）和 `edit_regions`（concept-grounded 区域）在这里
        故意留空，由后续步骤（s05_taxonomy / Detector）填充；数据源自带的标签放在
        `source_edit_type`。
    """
    if role not in ROLES:
        raise ValueError("role must be one of {0}, got {1!r}".format(ROLES, role))
    if task_type not in TASK_TYPES:
        raise ValueError(
            "task_type must be one of {0}, got {1!r}".format(TASK_TYPES, task_type)
        )
    if relation not in RELATIONS:
        raise ValueError(
            "relation must be one of {0}, got {1!r}".format(RELATIONS, relation)
        )

    return {
        "uid": uid,
        "source_original_id": source_original_id,
        "source_name": source_name,
        "source_subset": source_subset,
        "task_type": task_type,
        "role": role,
        "relation": relation,
        "instructions": list(instructions) if instructions else [],
        "src_image_ref": src_image_ref,
        "tgt_image_ref": list(tgt_image_ref) if tgt_image_ref else [],
        "turn_index": turn_index,
        "previous_turns": list(previous_turns) if previous_turns is not None else None,
        "parent_sequence_uid": parent_sequence_uid,
        "intermediate_images": (
            list(intermediate_images) if intermediate_images is not None else None
        ),
        "final_image_ref": final_image_ref,
        "chain_position": dict(chain_position) if chain_position else None,
        "source_edit_type": source_edit_type,
        "edit_type": dict(edit_type) if edit_type else {},
        "generation_prompt": generation_prompt,
        "summarized_text": summarized_text,
        "face_bboxes": list(face_bboxes) if face_bboxes else [],
        "edit_regions": list(edit_regions) if edit_regions else [],
        "source_info": source_info if source_info else {},
        "extra": extra,
    }


def make_chain_position(index, total):
    """Turn 级记录的链中位置信息。"""
    return {
        "index": index,
        "total": total,
        "is_first": index == 0,
        "is_last": index == total - 1,
    }


def validate_record(record):
    """按 UNIFIED_SCHEMA_V3.md 的验证规则检查一条记录。

    返回错误信息列表；空列表表示通过。只做结构校验，不检查图片是否真实存在
    （那需要访问文件系统，属于 Phase 3 的事）。
    """
    errors = []

    # ---- 通用字段 ----
    missing = [f for f in FIELD_ORDER if f not in record]
    if missing:
        errors.append("missing fields: {0}".format(missing))

    if not record.get("uid"):
        errors.append("uid is empty")
    if not record.get("source_name"):
        errors.append("source_name is empty")

    relation = record.get("relation")
    if relation not in RELATIONS:
        errors.append("relation={0!r} not in {1}".format(relation, RELATIONS))
    if record.get("task_type") not in TASK_TYPES:
        errors.append(
            "task_type={0!r} not in {1}".format(record.get("task_type"), TASK_TYPES)
        )
    if record.get("role") not in ROLES:
        errors.append("role={0!r} not in {1}".format(record.get("role"), ROLES))

    instructions = record.get("instructions") or []
    tgt = record.get("tgt_image_ref") or []
    turn_index = record.get("turn_index")

    if not isinstance(instructions, list):
        errors.append("instructions must be a list")
        return errors
    if not isinstance(tgt, list):
        errors.append("tgt_image_ref must be a list")
        return errors

    # ---- 分 relation 的规则 ----
    if relation == "single":
        if len(instructions) > 1:
            errors.append("single: len(instructions)={0} > 1".format(len(instructions)))
        if len(tgt) > 1:
            errors.append("single: len(tgt_image_ref)={0} > 1".format(len(tgt)))
        if turn_index is not None:
            errors.append("single: turn_index must be None")

    elif relation == "sequential":
        if turn_index is None:
            # 序列级记录
            if len(instructions) < 2:
                errors.append(
                    "sequential(seq): len(instructions)={0} < 2".format(len(instructions))
                )
            inter = record.get("intermediate_images")
            if inter is None:
                errors.append("sequential(seq): intermediate_images is None")
            elif len(inter) != len(instructions):
                errors.append(
                    "sequential(seq): len(intermediate_images)={0} != "
                    "len(instructions)={1}".format(len(inter), len(instructions))
                )
        else:
            # Turn 级记录
            if len(instructions) != 1:
                errors.append(
                    "sequential(turn): len(instructions)={0} != 1".format(len(instructions))
                )
            # 放宽规则：tgt_image_ref 可以为空（待生成）或有 1 个元素
            if len(tgt) > 1:
                errors.append(
                    "sequential(turn): len(tgt_image_ref)={0} > 1".format(len(tgt))
                )
                errors.append(
                    "sequential(turn): len(tgt_image_ref)={0} != 1".format(len(tgt))
                )
            if not isinstance(turn_index, int) or turn_index < 0:
                errors.append("sequential(turn): turn_index must be int >= 0")
            if not record.get("parent_sequence_uid"):
                errors.append("sequential(turn): parent_sequence_uid is empty")
            prev = record.get("previous_turns")
            if prev is None:
                errors.append("sequential(turn): previous_turns is None")
            elif isinstance(turn_index, int) and len(prev) != turn_index:
                errors.append(
                    "sequential(turn): len(previous_turns)={0} != turn_index={1}".format(
                        len(prev), turn_index
                    )
                )
            cp = record.get("chain_position")
            if not cp:
                errors.append("sequential(turn): chain_position is empty")

    elif relation == "parallel":
        # source_pool 允许 tgt_image_ref 为空（下游重新生成）
        role = record.get("role")
        if role != "source_pool" and len(instructions) != len(tgt):
            errors.append(
                "parallel: len(instructions)={0} != len(tgt_image_ref)={1}".format(
                    len(instructions), len(tgt)
                )
            )
        if turn_index is not None:
            errors.append("parallel: turn_index must be None")

    # ---- generation 任务应带 generation_prompt ----
    if record.get("task_type") == "generation" and not record.get("generation_prompt"):
        errors.append("task_type=generation but generation_prompt is empty")

    return errors


def order_record(record):
    """按 FIELD_ORDER 重排字段；不在 FIELD_ORDER 中的字段追加在后面。"""
    out = {k: record[k] for k in FIELD_ORDER if k in record}
    for k in record:
        if k not in out:
            out[k] = record[k]
    return out


def write_record(fout, record):
    """把一条记录写成 JSONL 行（UTF-8，保留非 ASCII 字符）。"""
    fout.write(json.dumps(order_record(record), ensure_ascii=False, default=str) + "\n")
