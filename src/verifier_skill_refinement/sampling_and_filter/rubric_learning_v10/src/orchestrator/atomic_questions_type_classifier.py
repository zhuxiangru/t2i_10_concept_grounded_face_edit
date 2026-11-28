"""为固定题目标注类型与评分用途，并审查、修正标注。"""
import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Dict, List, Optional, Tuple

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "src.orchestrator"

from ..utils import logging_config  # noqa: F401  导入即完成日志配置，级别由 LOG_LEVEL 控制
from ..utils.llm_clients.llm_client import call_mllm_refine


class AtomicQuestionTypeClassifier:
    """只处理 cep_usage，不修改题目内容或成员。"""

    _QUESTION_ANNOTATION_RULES = """- cep_usage: an object containing three independent booleans for Correctness (C),
  Edit visual quality (E), and Preservation quality (P). These determine how
  this question's Judge score is used later in the Q/C/E/P selection process:
  - correctness (C): true for objective edit-correctness checks. Cover required
    modify and keep outcomes, whether optional accompanying changes are allowed
    if they occur, and physical plausibility in the instruction's context.
    An optional change need not occur. A physically unusual result is allowed
    when explicitly requested. Include clear defects that make the edit wrong,
    but do not label subjective visual appeal as correctness.
    The aggregator applies the separately configured C threshold to these questions.
  - edit_visual_quality (E): true whenever the question assesses post-edit visual
    quality: natural shape, structure, texture, clarity, aesthetics, harmony,
    visible artifacts, smudging, unusual blur, or a dirty appearance. This includes
    visual integration with surrounding content: boundary continuity, relative
    lighting, cast shadows, perspective and occlusion, when the question assesses
    the visual quality of these relationships.
    Do not set it merely because the question concerns a requested change.
  - preserve_quality (P): true whenever the question assesses how well source content
    that should stay the same was preserved, allowing the changes described in
    the question. This includes properties within the edited region, such as
    skin tone during a smile edit, not just content outside that region.
    Examples include preserving identity, clothing, accessories, text, color and
    texture, as well as object positions, proportions, composition, background
    structure, color tone and brightness.

correctness identifies what the question checks, not whether it is a hard gate.
Neither modify nor keep automatically makes a question a correctness check.
Q is the hard gate for ALL questions (default score >= 6).
Q is applied by the aggregator, not assigned by the classifier. Do not add a Q flag
or return qcep_usage; the per-question field is cep_usage with exactly three flags.
C requires every correctness question to meet its own threshold (default >= 7).
Among candidates passing Q and C, keep those within the allowed tolerance of the
best E, then select the highest P. C/E/P flags are independent;
the classifier assigns flags, not numeric thresholds.
These flags describe score usage, not whether the question itself is applicable.
Evaluate all three flags independently for every question. Setting
correctness=true must not replace or suppress either quality flag.
A question may have more than one flag set to true; this does not make it non-atomic
as long as the flags refer to the same single requirement.
Every question must have at least one flag set to true.
Choose flags by what the question actually scores.

Check dimensions are not fixed C/E/P assignments. For color questions:
- Whether a shirt became the requested red is a correctness check (C).
- Whether its unedited source color was preserved is a preservation check (P).
- Whether recoloring introduced unnatural color patches is a visual-quality check (E).
For text and product questions:
- Whether replacement text matches the requested wording is a correctness check (C).
- Whether untouched packaging text was preserved is a preservation check (P).
- Whether edited lettering has doubled edges is a visual-quality check (E).
These examples identify the relevant usage, not exclusive labels; still evaluate
all three flags independently using the rules above. Do not label every color
question P or every text/product question E merely because of its topic.
Explicit instructions and context-supported intent both belong to correctness
when the question checks whether a requirement is met. Needing reasoning does
not create a separate flag or justify a duplicate question.
Naturalness means coherence within the requested style, not mandatory photographic
realism. Cartoon or other stylized edits can have valid, fluent shapes and transitions.

"""

    _CEP_USAGE_FIELDS = ("correctness", "edit_visual_quality", "preserve_quality")

    def __init__(
        self, generator_engine: Optional[str] = "gpt-6-luna",
        reviewer_engine: Optional[str] = "gpt-6-luna",
        max_revision_count: int = 3, interaction_logger=None
    ) -> None:
        """标注阶段最多修改 max_revision_count 次，不含首次标注。"""
        if max_revision_count < 0:
            raise ValueError("max_revision_count must be non-negative")
        # 模型配置：生成模型负责标注和修改；审查模型负责检查标注并给出反馈。
        self.generator_engine = generator_engine
        self.reviewer_engine = reviewer_engine
        self.max_revision_count = max_revision_count
        self.interaction_logger = interaction_logger

    def classify_questions(self, instruction, src_path, questions) -> Tuple[List[Dict], bool, str]:
        """首次标注 → 审查并冻结通过题目 → 修改未通过标注 → 再审查。

        revision_count_index 是已完成的修改次数，0 表示首次审查。
        返回（带标注的题目列表、是否通过审查、未通过原因）；通过时原因为空。
        """
        if not questions:
            raise ValueError("questions must not be empty")

        # 【1. 首次标注】
        # passed/failed 保存带标注的题目；通过的标注冻结，后续只修改未通过的标注。
        passed_index2question_info_dict = {}
        failed_question_review_history_list = []
        failed_index2question_info_dict = self._annotate_questions(
            instruction, src_path, questions, passed_index2question_info_dict, [],
        )

        for revision_count_index in range(self.max_revision_count + 1):
            # 【2. 审查标注】
            logging.info("[_review_question_annotations] 第 %d 次标注检查 (最多%d次)",
                         revision_count_index + 1, self.max_revision_count + 1)
            failed_question_review_result = self._review_question_annotations(
                instruction, src_path, failed_index2question_info_dict,
                passed_index2question_info_dict, failed_question_review_history_list,
            )
            failed_index2question_info_dict, passed_index2question_info_dict, failed_question_review_history_list = self._confirm_passed_questions(
                failed_index2question_info_dict, passed_index2question_info_dict,
                failed_question_review_result, failed_question_review_history_list,
            )

            # 全部通过或达到修改上限时结束；未通过题目的最后标注也保留。
            if not failed_index2question_info_dict or revision_count_index == self.max_revision_count:
                if failed_index2question_info_dict:
                    logging.warning("[annotation] 达到修改上限，保留最后标注和未解决反馈")
                break

            # 【3. 修改标注】
            logging.info("[annotation] 第 %d 次修改 (最多%d次)",
                         revision_count_index + 1, self.max_revision_count)
            failed_index2question_info_dict = self._annotate_questions(
                instruction, src_path, failed_index2question_info_dict,
                passed_index2question_info_dict, failed_question_review_result["issues"],
            )

        # 【4. 合并返回】
        # 合并通过和未通过的题目，保留整数编号和主题，供评分与展示使用。
        annotated_index2question_info_dict = {
            **passed_index2question_info_dict,
            **failed_index2question_info_dict,
        }
        questions_with_type_info = [
            {
                "question_index": question_info["question_index"],
                "question_subject": question_info["question_subject"],
                "description": question_info["description"],
                "cep_usage": question_info["cep_usage"],
            }
            for _, question_info in sorted(annotated_index2question_info_dict.items())
        ]
        logging.info("[classify_questions] finished. 题目标注：总题目 %d 条，passed %d 条，failed %d 条",
                     len(annotated_index2question_info_dict), len(passed_index2question_info_dict),
                     len(failed_index2question_info_dict))
        reason = "标注审查未通过：\n" + "\n".join(failed_question_review_result["issues"]) if failed_index2question_info_dict else ""
        return questions_with_type_info, not failed_index2question_info_dict, reason

    def _annotate_questions(self, instruction, src_path, failed_question_infos, passed_question_infos, annotation_issues):
        """只标注未通过题目，返回带标注的题目字典副本，不修改输入。

        返回值示例：
        {
            1: {
                "question_index": 1,
                "question_subject": "smile",
                "description": "Does the person have a subtle smile?",
                "cep_usage": {
                    "correctness": True,
                    "edit_visual_quality": False,
                    "preserve_quality": False
                }
            }
        }
        """
        logging.debug("[_annotate_questions] start. 源图=%s\n编辑指令全文：\n%s\n待标注=%s；已冻结=%s",
                      src_path, instruction, sorted(failed_question_infos), sorted(passed_question_infos))

        # 【1. 构造提示】
        # 已通过标注只作参考；annotation_issues 是上一轮审查的修改要求，首次为空。
        prompt = self._QUESTION_ANNOTATION_RULES + f"""
Instruction: {instruction}
Use SOURCE only; TARGET is not provided. Classify the fixed question definitions,
not the quality of a target image. Return annotations for exactly these pending
indices in the given order. Never rewrite, add, remove, merge or split questions.
Pending questions:
{json.dumps([failed_question_infos[i] for i in sorted(failed_question_infos)], ensure_ascii=False)}
Confirmed annotations (read-only):
{json.dumps([passed_question_infos[i] for i in sorted(passed_question_infos)], ensure_ascii=False)}
Corrections from the last annotation review:
{json.dumps(annotation_issues, ensure_ascii=False)}
Return JSON only: {{"annotations": [{{"question_index": 1,
"cep_usage": {{"correctness": true, "edit_visual_quality": false, "preserve_quality": false}}}}]}}.
Return ONLY question_index, cep_usage; do not return question text.
"""
        # 【2. 调用模型】
        annotated_result = call_mllm_refine(
            prompt=prompt, image_paths=[str(src_path)],
            engine=self.generator_engine,
            post_verification_func=self._validate_question_annotations_response,
            kwargs={"question_indices_to_annotate": sorted(failed_question_infos)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger,
            logger_stage="classify_questions",
        )
        # 【3. 写入标注】
        # 只复制并更新待标注题目；题目正文和编号不接受模型覆盖。
        annotated_failed_question_infos = {
            index: dict(question_info) for index, question_info in failed_question_infos.items()
        }
        for annotation in annotated_result["annotations"]:
            question_info = annotated_failed_question_infos[annotation["question_index"]]
            question_info["cep_usage"] = {
                key: annotation["cep_usage"][key] for key in self._CEP_USAGE_FIELDS
            }
        logging.debug("[_annotate_questions] finished. 标注后的题目：\n%s",
                      json.dumps(annotated_failed_question_infos, ensure_ascii=False, indent=4))
        return annotated_failed_question_infos

    def _review_question_annotations(self, instruction, src_path, failed_question_infos, passed_question_infos, failed_question_review_history):
        """审查未通过题目的标注，返回逐题判断和修改反馈。

        返回值示例：
        {
            "question_reviews": [
                {"question_index": 1, "status": "fail", "reasoning": "该题检查是否满足微笑要求，应标注 correctness。"}
            ],
            "issues": ["题目 1：将 cep_usage.correctness 改为 true。"]
        }
        全部通过时 issues 为空列表；是否冻结或继续修改由主流程决定。
        """
        logging.debug("[_review_question_annotations] start. 源图=%s\n编辑指令全文：\n%s\n待审查=%s；已冻结=%s",
                      src_path, instruction, sorted(failed_question_infos), sorted(passed_question_infos))

        # 【1. 构造提示】
        # 历史仅供核对判断；本轮只审查未通过标注，不能改写题目内容。
        criteria = self._QUESTION_ANNOTATION_RULES + f"""
Instruction: {instruction}
Review ONLY the three cep_usage flags for each pending
question. Explain each C/E/P classification independently.
Do not decide which questions are subject to the Q hard gate; it applies to all.
Question text and membership are fixed even if content review reached its limit.
Do not propose edits to text, additions, deletions, merges or splits. Classify
what the existing question actually checks; do not reinterpret its requirement.
Return only question_reviews and issues, with concrete flag corrections for
failed pending questions. Do not return operations.
"""
        prompt = criteria + f"""
Use SOURCE only. Do not answer questions or judge unseen TARGET quality.
Review EVERY pending question in one response, in the given index order.
Confirmed questions are read-only context, not subjects of this review. Never
return a review or propose changes for a confirmed index. If a pending question
conflicts with confirmed content, correct only the pending question.
Verify claims against actual wording/flags; do not claim an explicit property
is missing. Do not request stylistic changes. Compare against ALL earlier reviews,
not only the most recent one. Check that earlier valid annotation corrections remain
satisfied. Historical annotations are read-only context; review only the current
pending indices. Previous feedback may be mistaken; explain any reversal instead
of silently changing criteria.
Pending questions:
{json.dumps([failed_question_infos[i] for i in sorted(failed_question_infos)], ensure_ascii=False)}
Confirmed questions (read-only):
{json.dumps([passed_question_infos[i] for i in sorted(passed_question_infos)], ensure_ascii=False)}
Full review history, oldest to newest (empty on the first review):
{json.dumps(failed_question_review_history, ensure_ascii=False)}
Return JSON only. question_reviews must include exactly every pending index,
with status "pass" or "fail" and non-empty reasoning. Never infer pass from
absence in a previous response. issues must be an array of non-empty STRINGS,
each naming affected pending indices, the actual problem and a concrete fix.
Do not put objects or arrays inside issues. Include feedback for all failed
questions; if all pass, issues must be []. Example response fields:
"question_reviews": [{{"question_index": 1, "status": "pass", "reasoning": "Specific judgment"}}],
"issues": []
Use the ACTUAL pending indices, which may have gaps. Return no other fields.
"""
        # 【2. 调用模型】
        reviewed_result = call_mllm_refine(
            prompt=prompt, image_paths=[str(src_path)],
            engine=self.reviewer_engine,
            post_verification_func=self._validate_question_review_response,
            kwargs={"question_indices_to_review": sorted(failed_question_infos)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger,
            logger_stage="review_question_annotation",
        )
        logging.debug("[_review_question_annotations] finished. 审查结果：\n%s",
                      json.dumps(reviewed_result, ensure_ascii=False, indent=4))
        return reviewed_result

    @staticmethod
    def _confirm_passed_questions(failed_question_infos, passed_question_infos, failed_question_review_result, review_history_list):
        """保存本轮审查历史，将通过标注的题目移入已通过字典。

        直接更新并返回（未通过题目字典，已通过题目字典，审查历史列表）。
        审查结果已经过校验，覆盖本轮全部待审查编号。
        """
        # 【1. 保存历史】
        # 独立副本保留本轮题目与标注；后续修改不会覆盖历史内容。
        review_history_list.append(deepcopy({
            "question_infos": [failed_question_infos[i] for i in sorted(failed_question_infos)],
            "review_result": failed_question_review_result,
        }))

        # 【2. 移入通过】
        # 审查理由已保存在历史中；通过字典只保存题目及其标注。
        for question_review in failed_question_review_result["question_reviews"]:
            if question_review["status"] == "pass":
                question_index = question_review["question_index"]
                passed_question_infos[question_index] = failed_question_infos.pop(question_index)
        return failed_question_infos, passed_question_infos, review_history_list

    # 模型返回值校验，不参与流程调度。
    # _validate_* 返回（是否通过，解析结果，错误说明），供 call_mllm_refine 修复或重试。

    @staticmethod
    def _validate_question_review_response(json_obj, question_indices_to_review):
        """只检查审查编号、通过状态和反馈是否一致。"""
        if not isinstance(json_obj, dict) or not isinstance(json_obj.get("question_reviews"), list):
            return False, None, "Return a JSON object with a question_reviews list; empty content or null is invalid"
        reviews = json_obj["question_reviews"]
        if any(not isinstance(row, dict) for row in reviews):
            return False, None, "each question review must be an object"
        if [row.get("question_index") for row in reviews] != question_indices_to_review:
            return False, None, "review must cover pending indices in order"
        if any(row.get("status") not in ("pass", "fail") for row in reviews):
            return False, None, "review status must be pass or fail"
        if not isinstance(json_obj.get("issues"), list) or any(
            not isinstance(issue, str) or not issue.strip() for issue in json_obj["issues"]
        ):
            return False, None, "issues must be a list of non-empty strings"
        failed = [row["question_index"] for row in reviews if row["status"] == "fail"]
        if bool(failed) != bool(json_obj["issues"]):
            return False, None, "issues must be present exactly when questions fail"
        return True, json_obj, ""

    @classmethod
    def _validate_question_annotations_response(cls, json_obj, question_indices_to_annotate):
        """只检查题目对应关系和后续评分需要的分类值。"""
        if not isinstance(json_obj, dict) or not isinstance(json_obj.get("annotations"), list):
            return False, None, "Return a JSON object with an annotations list; empty content or null is invalid"
        rows = json_obj["annotations"]
        if any(not isinstance(row, dict) for row in rows):
            return False, None, "each annotation must be an object"
        if [row.get("question_index") for row in rows] != question_indices_to_annotate:
            return False, None, "annotations must cover pending indices in order"
        for row in rows:
            if not isinstance(row.get("cep_usage"), dict):
                return False, None, "cep_usage must be an object with three boolean flags"
            flags = [row["cep_usage"].get(key) for key in cls._CEP_USAGE_FIELDS]
            if any(type(flag) is not bool for flag in flags) or not any(flags):
                return False, None, "cep_usage requires booleans with at least one true"
        return True, json_obj, ""


# 手动运行示例：只调用分类器，会实际请求模型并保存交互日志。
def test() -> None:
    from ..utils.llm_clients.interaction_logger import InteractionLogger

    generator_engine = "gpt-6-luna"
    reviewer_engine = "gpt-6-sol"

    # 来自 /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/pico_29/pico_sft_229964_v0/result.json
    instruction = "Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration."
    src_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg"
    # 【固定题目】
    # 使用已人工提供的生成结果；字典键用整数，与 question_index 一致。
    # 这个结果可以通过python atomic_questions_geneator.py运行得到
    questions_info = {
        1: {
            "question_index": 1,
            "question_subject": "subtle_appreciative_smile",
            "description": "Does the man show a subtle, appreciative smile, with the corners of his mouth gently lifted rather than forming an exaggerated grin?",
        },
        2: {
            "question_index": 2,
            "question_subject": "subtle_eye_crinkle",
            "description": "Are the corners of the man's eyes subtly crinkled as requested, without making the expression look exaggerated?",
        },
        5: {
            "question_index": 5,
            "question_subject": "facial_skin_texture",
            "description": "Does the edited facial skin retain realistic texture and detail rather than appearing newly plastic or over-smoothed?",
        },
        6: {
            "question_index": 6,
            "question_subject": "facial_edit_blending",
            "description": "Do the expression changes blend continuously into the surrounding face, without visible seams or abrupt transitions?",
        },
        7: {
            "question_index": 7,
            "question_subject": "facial_lighting",
            "description": "Does the edited expression follow the source lighting, keeping the man's face naturally shaded under the cap despite the bright overhead sky?",
        },
        8: {
            "question_index": 8,
            "question_subject": "man_identity",
            "description": "Does the man remain recognizably the same person, allowing the requested smile and natural accompanying changes around his cheeks and eyes?",
        },
        9: {
            "question_index": 9,
            "question_subject": "skin_tone",
            "description": "Is the man's source skin tone preserved through the facial edit?",
        },
        15: {
            "question_index": 15,
            "question_subject": "plausible_mouth_shape",
            "description": "Does the edited mouth have an anatomically plausible shape for the man's subtle smile?",
        },
        16: {
            "question_index": 16,
            "question_subject": "mouth_doubled_features",
            "description": "Has the mouth edit avoided introducing doubled lip edges or features?",
        },
        17: {
            "question_index": 17,
            "question_subject": "natural_eye_corner_creases",
            "description": "Do the subtly crinkled eye corners and resulting creases have naturally formed shapes?",
        },
        18: {
            "question_index": 18,
            "question_subject": "eye_corner_clarity",
            "description": "Has the edit avoided introducing visible smudging or blur around the eye corners relative to the source?",
        },
        19: {
            "question_index": 19,
            "question_subject": "gaze_direction",
            "description": "Is the man's source gaze direction preserved while allowing subtle crinkling at the eye corners?",
        },
        20: {
            "question_index": 20,
            "question_subject": "head_position",
            "description": "Is the man's source head position preserved while allowing the requested facial expression change?",
        },
        21: {
            "question_index": 21,
            "question_subject": "cap_color",
            "description": "Is the man's cap still dark as in the source?",
        },
        22: {
            "question_index": 22,
            "question_subject": "cap_position",
            "description": "Is the cap's source position on the man's head preserved?",
        },
        23: {
            "question_index": 23,
            "question_subject": "tshirt_color",
            "description": "Does the man's T-shirt retain its source navy color?",
        },
        24: {
            "question_index": 24,
            "question_subject": "tshirt_graphic_and_lettering",
            "description": "Do the T-shirt's visible graphic and lettering retain their source appearance, without requiring a guess about any unreadable text?",
        },
        25: {
            "question_index": 25,
            "question_subject": "shorts_appearance",
            "description": "Do the man's shorts retain their source denim appearance?",
        },
        26: {
            "question_index": 26,
            "question_subject": "shoes_appearance",
            "description": "Do the man's shoes retain their source appearance?",
        },
        27: {
            "question_index": 27,
            "question_subject": "body_pose",
            "description": "Is the man's source body pose preserved?",
        },
        28: {
            "question_index": 28,
            "question_subject": "frame_position",
            "description": "Is the man's source position within the image frame preserved?",
        },
        29: {
            "question_index": 29,
            "question_subject": "rocky_landscape",
            "description": "Is the surrounding rocky landscape preserved in its source arrangement and appearance?",
        },
        30: {
            "question_index": 30,
            "question_subject": "cloudy_sky",
            "description": "Is the cloudy sky preserved in its source arrangement and appearance?",
        },
    }

    logger = InteractionLogger()
    try:
        questions_with_type_info, passed, reason = AtomicQuestionTypeClassifier(
            generator_engine=generator_engine,
            reviewer_engine=reviewer_engine,
            interaction_logger=logger,
        ).classify_questions(instruction, src_path, questions_info)
        print (json.dumps(questions_with_type_info, indent=4, ensure_ascii=False))
        print(passed, reason)
    finally:
        logger.save_to_file("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/pico_29/pico_sft_229964_v0/classifier_interactions.json")

# questions_with_type_info = [
#     {
#         "question_index": 1,
#         "question_subject": "subtle_appreciative_smile",
#         "description": "Does the man show a subtle, appreciative smile, with the corners of his mouth gently lifted rather than forming an exaggerated grin?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 2,
#         "question_subject": "subtle_eye_crinkle",
#         "description": "Are the corners of the man's eyes subtly crinkled as requested, without making the expression look exaggerated?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 5,
#         "question_subject": "facial_skin_texture",
#         "description": "Does the edited facial skin retain realistic texture and detail rather than appearing newly plastic or over-smoothed?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 6,
#         "question_subject": "facial_edit_blending",
#         "description": "Do the expression changes blend continuously into the surrounding face, without visible seams or abrupt transitions?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 7,
#         "question_subject": "facial_lighting",
#         "description": "Does the edited expression follow the source lighting, keeping the man's face naturally shaded under the cap despite the bright overhead sky?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 8,
#         "question_subject": "man_identity",
#         "description": "Does the man remain recognizably the same person, allowing the requested smile and natural accompanying changes around his cheeks and eyes?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 9,
#         "question_subject": "skin_tone",
#         "description": "Is the man's source skin tone preserved through the facial edit?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 15,
#         "question_subject": "plausible_mouth_shape",
#         "description": "Does the edited mouth have an anatomically plausible shape for the man's subtle smile?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 16,
#         "question_subject": "mouth_doubled_features",
#         "description": "Has the mouth edit avoided introducing doubled lip edges or features?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 17,
#         "question_subject": "natural_eye_corner_creases",
#         "description": "Do the subtly crinkled eye corners and resulting creases have naturally formed shapes?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 18,
#         "question_subject": "eye_corner_clarity",
#         "description": "Has the edit avoided introducing visible smudging or blur around the eye corners relative to the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 19,
#         "question_subject": "gaze_direction",
#         "description": "Is the man's source gaze direction preserved while allowing subtle crinkling at the eye corners?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 20,
#         "question_subject": "head_position",
#         "description": "Is the man's source head position preserved while allowing the requested facial expression change?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 21,
#         "question_subject": "cap_color",
#         "description": "Is the man's cap still dark as in the source?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 22,
#         "question_subject": "cap_position",
#         "description": "Is the cap's source position on the man's head preserved?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 23,
#         "question_subject": "tshirt_color",
#         "description": "Does the man's T-shirt retain its source navy color?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 24,
#         "question_subject": "tshirt_graphic_and_lettering",
#         "description": "Do the T-shirt's visible graphic and lettering retain their source appearance, without requiring a guess about any unreadable text?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 25,
#         "question_subject": "shorts_appearance",
#         "description": "Do the man's shorts retain their source denim appearance?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 26,
#         "question_subject": "shoes_appearance",
#         "description": "Do the man's shoes retain their source appearance?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 27,
#         "question_subject": "body_pose",
#         "description": "Is the man's source body pose preserved?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 28,
#         "question_subject": "frame_position",
#         "description": "Is the man's source position within the image frame preserved?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 29,
#         "question_subject": "rocky_landscape",
#         "description": "Is the surrounding rocky landscape preserved in its source arrangement and appearance?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 30,
#         "question_subject": "cloudy_sky",
#         "description": "Is the cloudy sky preserved in its source arrangement and appearance?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     }
# ]
# True, ""


if __name__ == "__main__":
    test()
