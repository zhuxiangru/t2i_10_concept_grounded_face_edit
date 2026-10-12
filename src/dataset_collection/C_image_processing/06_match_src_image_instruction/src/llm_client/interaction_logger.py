"""
交互记录器 (Interaction Logger)

记录所有 LLM/MLLM 的交互过程，包括：
- 输入 prompt
- 输出 response（原始文本 + 解析后结构化结果）
- 调用类型（LLM/MLLM）
- 轮次信息（round, mini_round, retry）

这是一个纯记录类，不影响原有逻辑。

=== 输出格式说明 ===

每条 InteractionRecord 序列化后的 dict 结构：
{
    "call_type":    "mllm" | "llm",           # 调用类型：多模态 or 纯文本
    "stage":        "oneshot_generation",      # 调用阶段（pipeline 中的哪一步）
    "round_info":   {"mini_round": 0, "retry": 0},  # 轮次信息
    "prompt":       "以下是 VQA 伪代码...",     # 发给 LLM 的完整 prompt（通常 50KB+）
    "image_paths":  ["/path/to/image.jpg"],    # MLLM 调用时的图片路径
    "raw_response": "```json\\n{...}\\n```",    # LLM 原始输出（含思考文字 + JSON 代码块）
    "parsed_result": {"steps": [...], ...},    # 从 raw_response 解析出的结构化结果
    "engine":       "gpt-5.4",                 # 模型名称
    "success":      true,                      # 是否成功
    "error_msg":    ""                         # 失败时的错误信息
}

=== 读取方式 ===

输出文件是 JSONL 格式，一次 json.loads(line) 即可获得完整嵌套结构：

    import json
    with open("output.jsonl") as f:
        record = json.loads(f.readline())
    interactions = record["question_results"][0]["interactions"]
    for inter in interactions:
        print(inter["stage"])           # "oneshot_generation"
        print(inter["prompt"][:100])    # 完整 prompt 前100字符
        print(inter["raw_response"])    # LLM 原始输出（字符串，不需要二次 json.loads）
        print(inter["parsed_result"])   # 已解析的 dict，直接用

=== 注意事项 ===

1. raw_response 是纯字符串（LLM 原始输出文本），不需要也不应该再 json.loads。
   它的解析结果已经在旁边的 parsed_result 字段里。

2. ⚠️ InteractionLogger 定义了 __len__（返回 len(self.records)）。
   Python 规则：有 __len__ 的对象，bool(obj) 会调用 len(obj)，返回 0 时 bool 为 False。
   因此在判断 logger 是否存在时，必须用 `if logger is not None`，不能用 `if logger`。
   详见 llm_client.py 中的 BUG FIX 注释。

日期：2026-03-17
"""

from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field, asdict
import json


@dataclass
class InteractionRecord:
    """单次交互记录"""
    # 调用信息
    call_type: str  # "mllm" 或 "llm"
    stage: str  # "oneshot_generation", "gap_analysis", "decompose", etc.

    # 轮次信息
    round_info: Dict[str, int] = field(default_factory=dict)  # {"mini_round": 1, "retry": 0}

    # 输入
    prompt: str = ""
    image_paths: List[str] = field(default_factory=list)

    # 输出
    raw_response: str = ""  # LLM 原始输出文本（含思考过程）
    parsed_result: Any = None  # 解析后的结构化结果

    # 元信息
    engine: str = ""
    success: bool = True
    error_msg: str = ""

    def to_dict(self) -> Dict:
        """转为字典（用于序列化）"""
        return asdict(self)


class InteractionLogger:
    """
    交互记录器

    用法：
        logger = InteractionLogger()
        logger.log_mllm_call(
            stage="oneshot_generation",
            round_info={"mini_round": 0},
            prompt="...",
            image_paths=["..."],
            response={...},
            engine="gpt-4o"
        )

        # 获取所有记录
        records = logger.get_all_records()
    """

    def __init__(self):
        self.records: List[InteractionRecord] = []
        self._enabled = True

    def enable(self):
        """启用记录"""
        self._enabled = True

    def disable(self):
        """禁用记录"""
        self._enabled = False

    def is_enabled(self) -> bool:
        """是否启用"""
        return self._enabled

    def log_mllm_call(
        self,
        stage: str,
        prompt: str,
        image_paths: List[str],
        raw_response: str = "",
        parsed_result: Any = None,
        round_info: Optional[Dict[str, int]] = None,
        engine: str = "",
        success: bool = True,
        error_msg: str = "",
    ):
        """
        记录 MLLM 调用

        Args:
            stage: 调用阶段（如 "oneshot_generation", "gap_analysis"）
            prompt: 用户 prompt
            image_paths: 图片路径列表
            raw_response: LLM 原始输出文本（含思考过程）
            parsed_result: 解析后的结构化结果
            round_info: 轮次信息，如 {"mini_round": 1, "retry": 0}
            engine: 模型名称
            success: 是否成功
            error_msg: 错误信息（如果失败）
        """
        if not self._enabled:
            return

        record = InteractionRecord(
            call_type="mllm",
            stage=stage,
            round_info=round_info or {},
            prompt=prompt,
            image_paths=image_paths,
            raw_response=raw_response,
            parsed_result=parsed_result,
            engine=engine,
            success=success,
            error_msg=error_msg,
        )
        self.records.append(record)

    def log_llm_call(
        self,
        stage: str,
        prompt: str,
        raw_response: str = "",
        parsed_result: Any = None,
        round_info: Optional[Dict[str, int]] = None,
        engine: str = "",
        success: bool = True,
        error_msg: str = "",
    ):
        """
        记录 LLM 调用（无图片）

        Args:
            stage: 调用阶段（如 "gap_analysis", "decompose"）
            prompt: 用户 prompt
            raw_response: LLM 原始输出文本（含思考过程）
            parsed_result: 解析后的结构化结果
            round_info: 轮次信息
            engine: 模型名称
            success: 是否成功
            error_msg: 错误信息（如果失败）
        """
        if not self._enabled:
            return

        record = InteractionRecord(
            call_type="llm",
            stage=stage,
            round_info=round_info or {},
            prompt=prompt,
            image_paths=[],
            raw_response=raw_response,
            parsed_result=parsed_result,
            engine=engine,
            success=success,
            error_msg=error_msg,
        )
        self.records.append(record)

    def get_all_records(self) -> List[Dict]:
        """获取所有记录（转为字典列表）"""
        return [record.to_dict() for record in self.records]

    def get_records_by_stage(self, stage: str) -> List[Dict]:
        """按阶段筛选记录"""
        return [
            record.to_dict()
            for record in self.records
            if record.stage == stage
        ]

    def get_records_by_round(self, mini_round: int) -> List[Dict]:
        """按 mini_round 筛选记录"""
        results = []
        for record in self.records:
            if record.round_info.get("mini_round") == mini_round:
                results.append(record.to_dict())
        return results

    def clear(self):
        """清空所有记录"""
        self.records.clear()

    def to_json(self, indent: int = 2) -> str:
        """转为 JSON 字符串"""
        return json.dumps(self.get_all_records(), ensure_ascii=False, indent=indent)

    def save_to_file(self, filepath: str):
        """保存到文件"""
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(self.to_json())

    def __len__(self) -> int:
        """记录数量"""
        return len(self.records)

    def __repr__(self) -> str:
        return f"InteractionLogger(records={len(self.records)}, enabled={self._enabled})"
