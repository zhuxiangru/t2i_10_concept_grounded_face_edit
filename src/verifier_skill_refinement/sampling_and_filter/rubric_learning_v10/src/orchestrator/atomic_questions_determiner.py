"""串联题目内容生成与类型标注，返回最终题目。"""
from pathlib import Path
from typing import Dict, List, Optional, Tuple

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "src.orchestrator"

from .atomic_questions_generator import AtomicQuestionGenerator
from .atomic_questions_type_classifier import AtomicQuestionTypeClassifier


class AtomicQuestionsDeterminer:
    """负责完整出题流程，内容生成与类型标注分别由各自的类完成。"""

    def __init__(
        self, generator_engine: Optional[str] = "gpt-6-luna",
        reviewer_engine: Optional[str] = "gpt-6-luna",
        max_revision_count: int = 3, interaction_logger=None,
    ) -> None:
        self.question_generator = AtomicQuestionGenerator(
            generator_engine=generator_engine,
            reviewer_engine=reviewer_engine,
            max_revision_count=max_revision_count,
            interaction_logger=interaction_logger,
        )
        self.question_type_classifier = AtomicQuestionTypeClassifier(
            generator_engine=generator_engine,
            reviewer_engine=reviewer_engine,
            max_revision_count=max_revision_count,
            interaction_logger=interaction_logger,
        )

    # 完整流程：先生成题目内容，再标注题目类型。

    def determine_atomic_questions(self, instruction: str, src_path: str) -> Tuple[List[Dict], bool, str]:
        """返回（带类型标注的题目、是否通过审查、未通过原因或调用错误）；通过时原因为空。"""
        # 1. 题目内容的生成。
        questions_info, content_passed, content_reason = self.question_generator.generate_questions(instruction, src_path)
        # 2. 题目标注类型与评分用途。
        questions_with_type_info, annotation_passed, annotation_reason = self.question_type_classifier.classify_questions(
            instruction, src_path, questions_info,
        )

        passed = content_passed and annotation_passed

        reasons = []
        if content_reason:
            reasons.append(content_reason)
        if annotation_reason:
            reasons.append(annotation_reason)
        reason = "\n".join(reasons)

        return questions_with_type_info, passed, reason


# 手动运行示例：会实际请求模型并保存交互日志，不是离线单元测试。
def test() -> None:
    import json
    from ..utils.llm_clients.interaction_logger import InteractionLogger

    generator_engine = "gpt-6-luna"
    reviewer_engine = "gpt-6-sol"

    # 来自 /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/pico_29/pico_sft_229964_v0/result.json
    instruction = "Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration."
    src_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg"
    logger = InteractionLogger()
    try:
        questions_info, passed, reason = AtomicQuestionsDeterminer(
            generator_engine=generator_engine,
            reviewer_engine=reviewer_engine,
            interaction_logger=logger,
        ).determine_atomic_questions(instruction, src_path)
        print (json.dumps(questions_info, indent=4, ensure_ascii=False))
        print(passed, reason)
    finally:
        logger.save_to_file("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/pico_29/pico_sft_229964_v0/interactions.json")

# questions_info = [
#     {
#         "question_index": 1,
#         "question_subject": "subtle_appreciative_smile",
#         "description": "Does the man's neutral expression change into a subtle, appreciative smile without becoming an exaggerated grin?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 2,
#         "question_subject": "eye_corner_crinkling",
#         "description": "Do the corners of the man's eyes show a subtle, natural crinkling consistent with the requested appreciative smile?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 3,
#         "question_subject": "mouth_corner_lift",
#         "description": "Are the corners of the man's mouth gently lifted to form the requested restrained smile?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 4,
#         "question_subject": "facial_anatomy",
#         "description": "Do the man's mouth, cheeks, and eye areas retain anatomically plausible shapes and proportions for the subtle smile, allowing natural expression-related changes?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 7,
#         "question_subject": "facial_lighting",
#         "description": "Does the edited expression remain consistent with the existing overhead lighting, including the source highlights and shadows across the man's face?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 8,
#         "question_subject": "facial_boundary_continuity",
#         "description": "Do the edited mouth, cheeks, and eye corners transition continuously into the surrounding facial contours without abrupt boundaries?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 9,
#         "question_subject": "expression_naturalness",
#         "description": "Does the subtle smile read as a naturally integrated facial expression for the man's existing pose and gaze, allowing proportionate changes around the cheeks and eye corners?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 11,
#         "question_subject": "skin_coloration",
#         "description": "Is the man's source skin tone and coloration preserved without unrelated hue or complexion changes?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 13,
#         "question_subject": "body_pose",
#         "description": "Is the man's body pose and stance preserved while making the facial expression edit?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 16,
#         "question_subject": "facial_skin_texture",
#         "description": "Does the edited facial skin retain realistic, source-consistent texture without newly introduced smudging or plastic-like smoothing?",
#         "cep_usage": {
#             "correctness": true,
#             "edit_visual_quality": true,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 17,
#         "question_subject": "facial_detail_sharpness",
#         "description": "Has the expression edit avoided introducing unintended oversharpening in the facial details relative to the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 18,
#         "question_subject": "person_identity",
#         "description": "Does the man remain recognizably the same person, allowing the requested smile and associated cheek and eye-corner changes?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 19,
#         "question_subject": "head_shape",
#         "description": "Does the man's overall head shape remain as in the source, allowing local changes caused by the requested facial expression?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 25,
#         "question_subject": "rocky_desert_terrain",
#         "description": "Is the rocky desert terrain preserved without unrelated alterations, apart from effects strictly needed for the facial edit?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 26,
#         "question_subject": "distant_horizon",
#         "description": "Does the distant horizon remain as in the source, apart from effects strictly needed for the facial edit?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 28,
#         "question_subject": "source_framing",
#         "description": "Is the source framing preserved?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 29,
#         "question_subject": "man_placement",
#         "description": "Is the man's placement within the frame preserved?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 30,
#         "question_subject": "scene_perspective",
#         "description": "Is the scene's perspective preserved?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 31,
#         "question_subject": "overall_scene_brightness",
#         "description": "Is the overall scene brightness preserved, without unrelated changes beyond the facial edit?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 32,
#         "question_subject": "facial_edit_halos",
#         "description": "Has the expression edit avoided introducing visible halos around the man's mouth or eyes relative to the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 33,
#         "question_subject": "facial_edit_ghosting",
#         "description": "Has the expression edit avoided introducing ghosted or doubled facial details around the man's mouth or eyes relative to the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": true,
#             "preserve_quality": false
#         }
#     },
#     {
#         "question_index": 34,
#         "question_subject": "t_shirt_color",
#         "description": "Is the man's T-shirt preserved in its source dark color?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 35,
#         "question_subject": "t_shirt_shape",
#         "description": "Is the shape of the man's T-shirt preserved from the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 36,
#         "question_subject": "t_shirt_placement",
#         "description": "Is the man's T-shirt preserved in its source placement on his torso?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 37,
#         "question_subject": "shirt_letterforms",
#         "description": "Does the lettering on the man's T-shirt retain its source letterforms?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 38,
#         "question_subject": "shirt_lettering_placement",
#         "description": "Does the lettering on the man's T-shirt remain in its source placement on the shirt?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 39,
#         "question_subject": "denim_shorts_color",
#         "description": "Are the man's denim shorts preserved in their source color?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 40,
#         "question_subject": "denim_shorts_texture",
#         "description": "Are the man's denim shorts preserved with their source denim texture?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 41,
#         "question_subject": "denim_shorts_shape",
#         "description": "Is the shape of the man's denim shorts preserved from the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 42,
#         "question_subject": "denim_shorts_placement",
#         "description": "Are the man's denim shorts preserved in their source placement on his body?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 43,
#         "question_subject": "cap_color",
#         "description": "Is the man's cap preserved in its source color?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 44,
#         "question_subject": "cap_shape",
#         "description": "Is the shape of the man's cap preserved from the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 45,
#         "question_subject": "cap_placement",
#         "description": "Is the man's cap preserved in its source placement on his head?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 46,
#         "question_subject": "shoes_color",
#         "description": "Do the man's shoes retain their source gray-and-white coloring with red-orange accents?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 47,
#         "question_subject": "shoes_shape",
#         "description": "Is the shape of the man's shoes preserved from the source?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 48,
#         "question_subject": "shoes_placement",
#         "description": "Are the man's shoes preserved in their source placement on his feet?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 49,
#         "question_subject": "sky_coloration",
#         "description": "Does the sky retain its source coloration?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     },
#     {
#         "question_index": 50,
#         "question_subject": "cloud_formations",
#         "description": "Do the cloud formations retain their source shapes and arrangement?",
#         "cep_usage": {
#             "correctness": false,
#             "edit_visual_quality": false,
#             "preserve_quality": true
#         }
#     }
# ]
# passed = True , reason = ""

if __name__ == "__main__":
    test()
