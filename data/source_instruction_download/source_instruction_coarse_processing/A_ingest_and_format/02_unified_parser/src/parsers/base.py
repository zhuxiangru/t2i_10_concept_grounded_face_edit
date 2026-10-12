# encoding=utf-8
"""BaseParser：所有数据源解析器的抽象基类。

契约：`parse(record, index)` 接收一条原始记录，返回 **记录列表**（list[dict]）。
返回列表而不是单条记录，因为：
  - 一条原始记录可能被跳过（缺指令、缺图）-> 返回 []
  - 一个多轮序列会同时产出「序列级」+「Turn 级」多条记录 -> 返回 N 条

子类只需实现 `parse()`；uid 生成、统计计数、schema 校验都由基类处理。
"""

from .. import schema


class BaseParser(object):
    """解析器基类。

    子类通过类属性声明数据源的固定信息，通过 `parse()` 实现字段映射。

    类属性：
      key          : 注册名，CLI 用 --source <key> 指定
      source_name  : 统一 schema 的 source_name（数据集名）
      uid_prefix   : uid 前缀，例如 "gie" -> "gie_a1b2c3..."
      subset       : 默认子集名；可被构造参数覆盖（GIE 用同一个类处理 6 个子集）
      task_type    : "edit" | "generation"
      role         : "train_dev" | "source_pool"
      relation     : "single" | "sequential" | "parallel"
      fmt          : 默认读取格式（readers.READERS 的键）
    """

    key = None
    source_name = None
    uid_prefix = None
    subset = None
    task_type = "edit"
    role = "train_dev"
    relation = "single"
    fmt = "jsonl"

    def __init__(self, subset=None, options=None):
        """options 是配置文件里该数据源的自定义参数（每个 Parser 自行解释）。"""
        if subset:
            self.subset = subset
        self.options = dict(options) if options else {}
        # emit 控制多轮数据的输出粒度："both" | "sequence" | "turn"
        self.emit = self.options.get("emit", "both")
        self.stats = {"read": 0, "emitted": 0, "skipped": 0, "invalid": 0}

    # ------------------------------------------------------------------ 子类实现

    def parse(self, record, index=None):
        """把一条原始记录转成统一 schema 记录列表。

        Args:
            record: 原始记录 dict
            index:  该记录在源文件中的序号（用于生成稳定 uid）

        Returns:
            list[dict]：0 条（跳过）或多条统一记录
        """
        raise NotImplementedError

    # -------------------------------------------------------------------- 工具

    def make_uid(self, original_id, version=0, turn=None, turn_end=None, suffix=None):
        """
        生成可追溯的 UID

        Args:
            original_id: 原始数据集的 ID（必填）
            version: 版本号（默认 0）
            turn: turn 起始索引（sequential 用）
            turn_end: turn 结束索引（多步合成用）
            suffix: 额外后缀

        Returns:
            'pico_56504_attemptB_v0_turn0-1'  # 单步
            'pico_56504_attemptB_v0_turn0-3'  # 多步
            'pico_56504_attemptB_v0'          # 序列级
        """
        return schema.make_uid(
            self.uid_prefix or self.key,
            original_id,
            version=version,
            turn=turn,
            turn_end=turn_end,
            suffix=suffix
        )

    def record(self, **kwargs):
        """构造统一记录，自动填入本 Parser 的固定字段（可被 kwargs 覆盖）。"""
        kwargs.setdefault("source_name", self.source_name)
        kwargs.setdefault("source_subset", self.subset)
        kwargs.setdefault("task_type", self.task_type)
        kwargs.setdefault("role", self.role)
        kwargs.setdefault("relation", self.relation)
        # source_original_id 必须由 parser 显式传入，这里不设默认值
        return schema.make_record(**kwargs)

    def build_sequence_records(
        self,
        seq_uid,
        original_id,  # 新增：原始 ID（必填）
        instructions,
        src_image_ref,
        step_images,
        source_info=None,
        source_edit_type=None,
        extra=None,
        emit=None,
        version=0,
    ):
        """把一个多轮序列展开成「序列级 + Turn 级」记录。

        Args:
            seq_uid:       序列级记录的 uid（Turn 级记录用它做 parent_sequence_uid）
            original_id:   原始数据集的 ID（用于生成 turn 级 UID）
            instructions:  各轮指令，按顺序
            src_image_ref: 序列的初始图
            step_images:   各轮的输出图，与 instructions 对齐；未知的位置放 None
            source_info:   原始数据（将被包装到 source_info.raw）
            emit:          覆盖实例的 emit 设置
            version:       同一 original_id 的第几个变体。源数据里 ID 会重复
                           （实测 pico/multi-turn 有 115 条），turn 级 uid 必须跟着
                           带上 version，否则序列级去重了、turn 级还是撞。

        Returns:
            list[dict]

        单轮序列（len==1）退化为 relation="single"，符合 schema 校验规则
        （sequential 序列级要求 len(instructions) >= 2）。
        """
        emit = emit or self.emit
        instructions = list(instructions)
        total = len(instructions)
        if total == 0:
            return []

        step_images = list(step_images) if step_images else []
        # 对齐长度，缺失的步骤图补 None
        step_images += [None] * (total - len(step_images))
        step_images = step_images[:total]

        # 构造增强的 source_info（包含完整序列信息）
        enhanced_source_info = {
            "raw": source_info if source_info else {},
            "sequence": {
                "original_image": src_image_ref,
                "length": total,
                "all_instructions": list(instructions),
                "all_intermediate_images": list(step_images),
                "final_image": step_images[-1] if step_images and step_images[-1] else None,
            }
        }

        # 单轮：退化成 single
        if total == 1:
            tgt = [step_images[0]] if step_images[0] else []
            return [
                self.record(
                    uid=seq_uid,
                    source_original_id=original_id,
                    relation="single",
                    instructions=instructions,
                    src_image_ref=src_image_ref,
                    tgt_image_ref=tgt,
                    source_edit_type=source_edit_type,
                    source_info=enhanced_source_info,
                    extra=extra,
                )
            ]

        out = []
        known_steps = [p for p in step_images if p]

        if emit in ("sequence", "both"):
            out.append(
                self.record(
                    uid=seq_uid,
                    source_original_id=original_id,
                    relation="sequential",
                    instructions=instructions,
                    src_image_ref=src_image_ref,
                    tgt_image_ref=[],  # 序列级不使用，见 schema 字段矩阵
                    intermediate_images=step_images,
                    final_image_ref=known_steps[-1] if known_steps else None,
                    source_edit_type=source_edit_type,
                    source_info=enhanced_source_info,
                    extra=extra,
                )
            )

        if emit in ("turn", "both"):
            for i, instruction in enumerate(instructions):
                # 使用新格式: turn{i}-{i+1} 表示从 turn i 到 turn i+1
                turn_uid = self.make_uid(original_id, version=version, turn=i, turn_end=i+1)

                # 策略：Turn 0 保留 original source，tgt 留空；Turn 1+ 全部留空
                # 注意：所有记录都输出，不在这里做 skip，Phase 3+ 按需处理
                if i == 0:
                    # Turn 0: src = original_image, tgt = 空（待重新生成）
                    turn_src = src_image_ref
                    turn_tgt = []  # 留空，Phase 3+ 重新生成
                else:
                    # Turn 1+: src 和 tgt 都留空（保留记录，待后续决策）
                    turn_src = None
                    turn_tgt = []

                out.append(
                    self.record(
                        uid=turn_uid,
                        source_original_id=original_id,
                        relation="sequential",
                        instructions=[instruction],
                        src_image_ref=turn_src,
                        tgt_image_ref=turn_tgt,
                        turn_index=i,
                        previous_turns=instructions[:i],
                        parent_sequence_uid=seq_uid,
                        chain_position=schema.make_chain_position(i, total),
                        source_edit_type=source_edit_type,
                        source_info=enhanced_source_info,  # 所有 Turn 共享增强的 source_info
                        extra=extra,
                    )
                )

        return out

    # ---------------------------------------------------------------- 流式解析

    def parse_stream(self, records, validate=True, strict=False):
        """遍历原始记录流，产出统一记录，并累计统计信息。

        Args:
            validate: 是否对每条输出做 schema 校验
            strict:   校验失败时抛异常（默认只告警并跳过该条）
        """
        for index, raw in enumerate(records):
            self.stats["read"] += 1
            try:
                out = self.parse(raw, index=index) or []
            except Exception as e:  # 单条记录出错不该中断整个数据源
                self.stats["skipped"] += 1
                msg = "[WARN] {0}: parse failed at index {1}: {2}".format(
                    self.key, index, e
                )
                if strict:
                    raise RuntimeError(msg)
                print(msg)
                continue

            if not out:
                self.stats["skipped"] += 1
                continue

            for rec in out:
                if validate:
                    errors = schema.validate_record(rec)
                    if errors:
                        self.stats["invalid"] += 1
                        msg = "[WARN] {0}: invalid record {1}: {2}".format(
                            self.key, rec.get("uid"), "; ".join(errors)
                        )
                        if strict:
                            raise ValueError(msg)
                        print(msg)
                        continue
                self.stats["emitted"] += 1
                yield rec

    def summary(self):
        """一行统计摘要。"""
        return "{0}: read={read} emitted={emitted} skipped={skipped} invalid={invalid}".format(
            self.key, **self.stats
        )


def clean_instruction(text):
    """清理指令文本：去掉图像占位符和多余空白。"""
    if not text:
        return ""
    for token in ("<image>", "<gen_image>", "<img>"):
        text = text.replace(token, " ")
    return " ".join(text.split()).strip()
