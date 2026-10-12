"""一次请求定位并回答当前 case 的全部原子问题。

输入含两张完整原图和六张辅助图；模型给出的框仅用于结果记录和人工核验。
"""
import json
from typing import Any, Dict, List, Mapping, Optional, Sequence

from src.utils.llm_clients.llm_client import call_mllm_refine
from src.utils.roi_coordinates import normalize_boxes


class AtomicQuestionsJudge:
    """按已有问题定位、观察、回答，再将答案合并回问题定义。

    实例只保存模型及日志配置，当前 case 的问题、图片和结果都是局部变量。
    本地校验只保证结构、坐标和 question_id 覆盖，不能证明框位置或判断正确。
    """

    # 提示词假设 image_paths 的前两项是完整 source/target，后六项按工具顺序排列。
    # 这里的图像说明属于 Judge 的判断规则，修改工具顺序时必须同步核对。
    _JUDGE_PROMPT = """Compare the complete source and target images. Answer only the assigned
questions. Use each question description to locate the relevant content in
the complete source and target images. Do not create new questions.

For each question, locate first, then observe and answer in the same response:
- First return src_bbox and tgt_bbox for the image content needed to answer
  this question. Use integer [x1,y1,x2,y2] coordinates normalized to [0,1000]
  relative to each corresponding complete image. Return a list of boxes for
  each side. Use multiple boxes when the question needs several regions, and
  [[0,0,1000,1000]] for a whole-image question.
- If the relevant content is absent or cannot be located on one side, use []
  on that side. Do not invent a location. Both sides may be empty if neither
  can be located; explain the uncertainty and use confidence: plausible.
- Then describe what you observe and answer the question with your score,
  status and confidence. Coordinates document the location for human review;
  they do not establish that the edit succeeded or failed.
- Check whether the requested edit was done correctly, or whether something
  that should stay the same was changed unnecessarily.
- Follow the allowed changes written in that question. Some extra changes may
  help carry out the instruction but are optional. Do not deduct points if they
  do not happen. Do not automatically add points if they do happen. Score how
  well the result meets the question, not how many changes were made.
- Use relevant world knowledge and basic physical rules. A hat should sit on
  the head, unless the instruction asks for a floating hat. Do not blame the
  edit for a problem already present in the source.

Every request includes six auxiliary views: chroma change, lightness change,
edge overlay, source/target blend, difference heatmap, and edges on black.
Input image order and roles (file names and paths are not relevant):
1. source: the complete original source image.
2. target: the complete edited target image.
3. chroma_change: Lab a/b chroma-change magnitude; INFERNO colors show magnitude, not hue direction.
4. overlay_brightness: target minus source Lab lightness; warm means lighter and cool means darker.
5. canny_overlay: source edges are red, target edges cyan, and coincident edges white.
6. overlay_color: equal-weight source/target blend on the source image grid.
7. diff_heatmap: mean absolute pixel difference, with colors normalized separately for this image pair.
8. canny_black: edges on black; source-only edges are red, target-only edges cyan, and shared edges white.
Use this order and these interpretations when consulting a view. Tool colors and
signal strength are not defect scores or original image colors.
Use the views that help answer the assigned questions. SIFT matching is disabled
and is not included. Use auxiliary images to help find differences, then check
the original images.
The six auxiliary views are generated or reused before judging starts.
A black chroma-change image is a valid result, including for grayscale inputs.
It means no chroma change is shown at this tool's scale, not that the image is
missing. It says nothing by itself about brightness, shape, or edit success.
Never fail or deduct points based only on an auxiliary image. Chroma and
lightness views can exaggerate small changes. Each heatmap scales its colors
to that image pair, so even a tiny difference can look bright. A brighter spot
does not mean a worse defect. Tool colors are not the original image colors.

Keeping content does not mean matching every pixel. Do not penalize a small
color or brightness change that is barely visible in the originals, has no
meaningful effect on their appearance, and breaks no explicit key requirement.
But a small change can still be wrong: changing eye color fails if the instruction
explicitly requires keeping it, even though the eyes occupy a small area.
These are examples of the rule, not results from human-labelled images.
A requested recoloring is allowed even if it produces a strong tool signal.
A target that looks unchanged can fail because the requested edit was not done.

For every fail or deduction, explain what you see in the original images,
where the problem is, how noticeable it is, and why it breaks this question's
requirement. A bright tool spot alone is not an explanation. If you cannot tell,
explain the uncertainty in visual_observation/reasoning and use confidence:
plausible. Do not pretend to be certain.

Image guide: JPEG may slightly change colors or soften thin lines; do not treat
compression artifacts as editing defects. Auxiliary images use the source image
size. The target may be resized for these views, but has not been aligned to
correct movement. All input images are complete frames without ROI outlines;
localize using the original images.

Return JSON only, with one result for every assigned question_id, exactly once.
Use a numeric quality_score from 0 to 10. A score of 0 is a real visual failure.
Choose each question's score, status and confidence from its observed evidence.
Instruction: {instruction}
Assigned questions: {assigned_questions}
Output template (replace the placeholders for each question; return valid JSON):
{{
    "results":[
        {{
            "question_id":"...",
            "src_bbox":[[0,0,1000,1000]],
            "tgt_bbox":[[0,0,1000,1000]],
            "visual_observation":"...",
            "reasoning":"...",
            "quality_score":<number from 0 to 10>,
            "status":<"pass" or "fail">,
            "confidence":<"certain" or "plausible">
        }}
    ]
}}
"""

    # 两侧定位独立校验：其中一侧的相关内容不存在时允许空框列表。
    _RESULT_LOCATION_FIELDS = ("src_bbox", "tgt_bbox")
    _RESULT_STATUSES = {"pass", "fail"}
    _RESULT_CONFIDENCES = {"certain", "plausible"}

    def __init__(self, engine: Optional[str] = None, interaction_logger=None) -> None:
        """保存多次请求可共用的模型名称和交互日志器。"""
        self.engine = engine
        self.interaction_logger = interaction_logger

    def build_prompt(
        self,
        instruction: str,
        question_infos: Sequence[Mapping[str, Any]],
    ) -> str:
        """把指令和原始问题定义写入 Judge 提示词。"""
        # ID 只关联问题和答案；具体检查内容及允许变化都来自 description。
        return self._JUDGE_PROMPT.format(
            instruction=instruction,
            assigned_questions=json.dumps(list(question_infos), ensure_ascii=False),
        )

    @classmethod
    def _validate_results(
        cls,
        json_obj: Any,
        expected_ids: Sequence[str],
    ):
        """校验结果容器及逐题内容，并要求每个预期 ID 恰好出现一次。

        返回 (有效, 规范化 JSON 或 None, 错误原因)，供 LLM client 处理格式修复。
        """
        if not isinstance(json_obj, dict) or not isinstance(json_obj.get("results"), list):
            return False, None, "results must be a list"

        # 用集合检验覆盖，用 seen 拒绝重复；返回时仍按模型原顺序存放。
        expected_ids = set(expected_ids)
        seen = set()
        normalized = []
        for index, row in enumerate(json_obj["results"]):
            error, question_id, result = cls._validate_result_row(
                row, index, expected_ids, seen
            )
            if error:
                return False, None, error
            seen.add(question_id)
            normalized.append(result)

        # 未回答的问题必须报错，不能用默认分数或空答案补齐。
        if seen != expected_ids:
            missing = sorted(expected_ids - seen)
            return False, None, f"incomplete result coverage; missing={missing}"
        return True, {"results": normalized}, ""

    @classmethod
    def _validate_result_row(
        cls,
        row: object,
        index: int,
        expected_ids: set,
        seen: set,
    ):
        """校验单题的 ID、两侧坐标、文字和评分，并规范化坐标容器。"""
        if not isinstance(row, dict):
            return f"results[{index}] must be an object", None, None
        question_id = row.get("question_id")
        if not isinstance(question_id, str) or question_id not in expected_ids:
            return f"unknown or missing question_id {question_id!r}", None, None
        if question_id in seen:
            return f"duplicate question_id {question_id!r}", None, None

        # normalize_boxes 接受空侧、单框和多框，并统一成框列表。
        locations = {}
        for field in cls._RESULT_LOCATION_FIELDS:
            if field not in row:
                return f"results[{index}].{field} is required", None, None
            ok, boxes, error = normalize_boxes(row[field])
            if not ok:
                return f"results[{index}].{field}: {error}", None, None
            locations[field] = boxes

        for field in ("visual_observation", "reasoning"):
            if field not in row:
                return f"results[{index}].{field} is required", None, None
            if not isinstance(row[field], str) or not row[field].strip():
                return f"results[{index}].{field} must be a non-empty string", None, None

        # 0 是合法的质量评分；布尔值虽然属于 int 子类，但不是评分。
        score = row.get("quality_score")
        if not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 10:
            return f"results[{index}].quality_score must be numeric 0..10", None, None
        if row.get("status") not in cls._RESULT_STATUSES:
            return f"results[{index}].status must be pass or fail", None, None
        if row.get("confidence") not in cls._RESULT_CONFIDENCES:
            return f"results[{index}].confidence invalid", None, None
        # 原行的其他字段暂不参与校验；规范化后的坐标覆盖其原始表示。
        return None, question_id, {**row, **locations}

    @staticmethod
    def _question_map(
        question_infos: Sequence[Mapping[str, Any]],
    ) -> Dict[str, Mapping[str, Any]]:
        """按传入顺序索引题目，提前拒绝空 ID 和重复 ID。"""
        by_id: Dict[str, Mapping[str, Any]] = {}
        for question in question_infos:
            question_id = question.get("question_id")
            if not isinstance(question_id, str) or not question_id:
                raise RuntimeError("atomic questions require non-empty question_id")
            if question_id in by_id:
                raise RuntimeError(f"duplicate question_id: {question_id}")
            by_id[question_id] = question
        return by_id

    def judge_questions(
        self,
        instruction: str,
        image_paths: Sequence[str],
        question_infos: Sequence[Mapping[str, Any]],
    ) -> List[Dict[str, Any]]:
        """一次请求回答全部题目，返回可供 Q/H/E/P 聚合的完整结果。"""
        question_by_id = self._question_map(question_infos)
        if not question_by_id:
            raise RuntimeError("no atomic questions")
        # expected_ids 传给校验回调，阻止模型漏答、重复回答或添加新问题。
        question_ids = list(question_by_id)
        call_kwargs: Dict[str, Any] = {
            "prompt": self.build_prompt(instruction, question_infos),
            "image_paths": list(image_paths),
            "post_verification_func": self._validate_results,
            "kwargs": {"expected_ids": question_ids},
            "response_format": {"type": "json_object"},
            "interaction_logger": self.interaction_logger,
            "logger_stage": "v10_atomic_questions_judge",
        }
        if self.engine:
            call_kwargs["engine"] = self.engine

        # 模型调用及格式修复属于 LLM client；此处只处理校验后的回复。
        result = call_mllm_refine(**call_kwargs)
        by_question = {row["question_id"]: row for row in result["results"]}
        merged = []
        # 恢复原问题顺序，保留修改/保持类型、硬门槛设置和 E/P 用途。
        for question_id, definition in question_by_id.items():
            row = by_question[question_id]
            merged.append(
                {
                    **definition,
                    "src_bbox": row["src_bbox"],
                    "tgt_bbox": row["tgt_bbox"],
                    "visual_observation": row["visual_observation"],
                    "reasoning": row["reasoning"],
                    "quality_score": row["quality_score"],
                    # 旧消费方仍读取 score；它和 quality_score 表示同一个数值。
                    "score": row["quality_score"],
                    "status": row["status"],
                    "confidence": row["confidence"],
                    # 观察和推理也放入 evidence，供聚合摘要及现有报告读取。
                    "evidence": {
                        "visual_observation": row["visual_observation"],
                        "reasoning": row["reasoning"],
                    },
                }
            )
        return merged
