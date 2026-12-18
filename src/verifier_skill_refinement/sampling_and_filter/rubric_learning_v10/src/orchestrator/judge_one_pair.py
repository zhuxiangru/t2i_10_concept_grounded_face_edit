"""回答一对 source/target 的题目、生成辅助图并聚合分数。"""
import logging
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, '/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10')
    __package__ = "src.orchestrator"

from ..utils import logging_config  # noqa: F401  导入即完成日志配置，级别由 LOG_LEVEL 控制
from .atomic_answers_generator import FullAtomicAnswersGenerator, SimpleAtomicAnswersGenerator
from .atomic_questions_determiner import AtomicQuestionsDeterminer
from .auxiliary_image_generator import AuxiliaryImageGenerator
from .rubric_aggregator import DataSelectionDNEPRatingAggregator


class FullJudgeOnePair:
    """负责流程调度；题目、答案及聚合规则由各自模块处理。"""

    def __init__(
        self,
        judge_engine: Optional[str] = None,
        interaction_logger=None,
        *,
        question_engine: Optional[str] = None,
        question_review_engine: Optional[str] = None,
        max_question_revisions: int = 3,
        answer_review_engine: Optional[str] = None,
        max_answer_revisions: int = 3,
    ) -> None:
        """配置答案生成和审查；省略或传 None 时使用各自默认值。

        judge_engine 保留原参数名，实际指答案生成及修改模型。
        max_answer_revisions 不包含首次生成。
        """
        self.question_engine = question_engine or "gpt-6-luna"
        self.question_review_engine = question_review_engine or "gpt-6-sol"
        self.max_question_revisions = max_question_revisions
        self.judge_engine = judge_engine or "gpt-6-luna"
        self.answer_review_engine = answer_review_engine or "gpt-6-sol"
        self.max_answer_revisions = max_answer_revisions
        self.interaction_logger = interaction_logger

    def generate_questions(
        self,
        instruction: str,
        src_path: str,
    ) -> Tuple[Optional[List[Dict]], bool, str]:
        """为 source 生成并审查共用题目，供后续候选评分复用。"""
        return AtomicQuestionsDeterminer(
            generator_engine=self.question_engine,
            reviewer_engine=self.question_review_engine,
            max_revision_count=self.max_question_revisions,
            interaction_logger=self.interaction_logger,
        ).determine_atomic_questions(instruction, src_path)

    def judge_one_pair(
        self,
        instruction: str,
        src_path: str,
        tgt_path: str,
        auxiliary_image_dir: str,
        Q_threshold: float = 5.0,
        C_threshold: float = 6.0,
        E_threshold: float = 6.0,
        P_threshold: float = 6.0,
        photo_format: str = "jpeg",
        jpeg_quality: int = 90,
        *,
        question_infos: Sequence[Dict],
        auxiliary_tools: Sequence[str] | None = None,
    ) -> Tuple[Optional[Dict], bool, str]:
        """使用调用方提供的共用题目 → 生成辅助图 → 生成并审查答案 → 生成数据筛选 rating。

        题目必须在调用本方法前生成并通过审查；同一 source 的全部候选共用一套题目。
        返回 (result, success, reason)，success 表示评估是否完成，不代表 Q/C 通过。
        result 为 {"results": 完整逐题答案列表,
              "rating": {"Q": True, "C": True, "E": 0.8, "P": 0.9},
              "image_paths": {"source": "/data/source.jpg", "target": "/data/target.png", ...}}。
        题目流程未通过时返回失败原因；答案审查达到上限时使用最后答案继续聚合。
        本方法只评估一对图片，不比较或选择候选。
        """
        try:
            # 【1. 为当前 source/target 生成六张辅助图】
            auxiliary_generator = AuxiliaryImageGenerator(
                src_path, tgt_path, auxiliary_image_dir, photo_format, jpeg_quality,
            )
            auxiliary_image_paths = (
                auxiliary_generator.generate_six_auxiliary_images() if auxiliary_tools is None
                else auxiliary_generator.generate_auxiliary_images(auxiliary_tools)
            )
            image_paths = {"source": src_path, "target": tgt_path, **auxiliary_image_paths}

            # 【2. 生成、审查并修改答案；审查状态不等于 Q/C 分数判定】
            results, passed, reason = FullAtomicAnswersGenerator(
                generator_engine=self.judge_engine,
                reviewer_engine=self.answer_review_engine,
                max_revision_count=self.max_answer_revisions,
                interaction_logger=self.interaction_logger,
            ).generate_answers(instruction, image_paths, question_infos)
            if not passed:
                logging.warning("答案审查未通过，使用当前答案继续聚合：%s", reason)

            # 【3. 生成数据筛选专用 rating；reward rating 在 reward selector 中独立计算】
            aggregator = DataSelectionDNEPRatingAggregator(Q_threshold, C_threshold,
                                                            E_threshold, P_threshold)
            result = {"results": results,
                      "rating_type": "data_selection_dnep",
                      "rating": aggregator.rating(results), "image_paths": image_paths,
                      "answer_review": {"passed": passed, "reason": reason}}
            return result, True, "评估完成"
        except Exception as error:
            return None, False, "{0}: {1}".format(type(error).__name__, error)


class SimpleJudgeOnePair:
    """Generate auxiliary images and score once, without answer review."""

    def __init__(self, judge_engine: Optional[str] = None, interaction_logger=None, *,
                 question_engine: Optional[str] = None,
                 question_review_engine: Optional[str] = None,
                 max_question_revisions: int = 3,
                 answer_review_engine: Optional[str] = None,
                 max_answer_revisions: int = 3) -> None:
        # Answer review options are accepted for call compatibility but unused.
        self.question_engine = question_engine or "gpt-6-luna"
        self.question_review_engine = question_review_engine or "gpt-6-sol"
        self.max_question_revisions = max_question_revisions
        self.judge_engine = judge_engine or "gpt-6-luna"
        self.interaction_logger = interaction_logger

    def generate_questions(self, instruction: str, src_path: str
                           ) -> Tuple[Optional[List[Dict]], bool, str]:
        return AtomicQuestionsDeterminer(
            generator_engine=self.question_engine,
            reviewer_engine=self.question_review_engine,
            max_revision_count=self.max_question_revisions,
            interaction_logger=self.interaction_logger,
        ).determine_atomic_questions(instruction, src_path)

    def judge_one_pair(self, instruction: str, src_path: str, tgt_path: str,
                       auxiliary_image_dir: str, Q_threshold: float = 5.0,
                       C_threshold: float = 6.0, E_threshold: float = 6.0,
                       P_threshold: float = 6.0, photo_format: str = "jpeg",
                       jpeg_quality: int = 90, *, question_infos: Sequence[Dict],
                       auxiliary_tools: Sequence[str] | None = None,
                       ) -> Tuple[Optional[Dict], bool, str]:
        try:
            auxiliary_generator = AuxiliaryImageGenerator(
                src_path, tgt_path, auxiliary_image_dir, photo_format, jpeg_quality,
            )
            auxiliary_image_paths = (
                auxiliary_generator.generate_six_auxiliary_images() if auxiliary_tools is None
                else auxiliary_generator.generate_auxiliary_images(auxiliary_tools)
            )
            image_paths = {"source": src_path, "target": tgt_path, **auxiliary_image_paths}
            results, success, reason = SimpleAtomicAnswersGenerator(
                generator_engine=self.judge_engine, interaction_logger=self.interaction_logger,
            ).generate_answers(instruction, image_paths, question_infos)
            if not success:
                return None, False, reason
            result = {"results": results,
                      "rating_type": "data_selection_dnep",
                      "rating": DataSelectionDNEPRatingAggregator(
                          Q_threshold, C_threshold, E_threshold, P_threshold
                      ).rating(results), "image_paths": image_paths,
                      "answer_review": {"passed": None, "reason": "Skipped in simple mode"}}
            return result, True, "评估完成"
        except Exception as error:
            return None, False, "{0}: {1}".format(type(error).__name__, error)


# Compatibility for existing external imports.
JudgeOnePair = FullJudgeOnePair


# 固定输入的手动示例：会实际调用模型，保存完整业务输入、配置、输出及交互日志。
def test() -> None:
    import json
    from ..utils.llm_clients.interaction_logger import InteractionLogger

    question_engine = "gpt-5.6-luna"
    question_review_engine = "gpt-6-sol"
    judge_engine = "gpt-5.6-luna"
    answer_review_engine = "gpt-6-sol"
    max_question_revisions = 3
    max_answer_revisions = 3
    Q_threshold = 5.0
    C_threshold = 6.0
    photo_format = "jpeg"
    jpeg_quality = 90

    uid = "pico_sft_229964_v0"
    instruction = "Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration."
    src_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg"
    tgt_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen1.png"
    output_dir = "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/judge_one_pair"
    auxiliary_image_dir = "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/judge_one_pair/auxiliary_images"
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    output_interactions_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/judge_one_pair/interactions.json"
    output_result_path = Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/judge_one_pair/result.json")
    
    logger = InteractionLogger()
    judge = FullJudgeOnePair(
        judge_engine=judge_engine,
        interaction_logger=logger,
        question_engine=question_engine,
        question_review_engine=question_review_engine,
        max_question_revisions=max_question_revisions,
        answer_review_engine=answer_review_engine,
        max_answer_revisions=max_answer_revisions,
    )
    try:
        question_infos, question_passed, question_reason = judge.generate_questions(instruction, src_path)
        if question_passed:
            result, success, reason = judge.judge_one_pair(
                instruction=instruction,
                src_path=src_path,
                tgt_path=tgt_path,
                auxiliary_image_dir=auxiliary_image_dir,
                Q_threshold=Q_threshold,
                C_threshold=C_threshold,
                photo_format=photo_format,
                jpeg_quality=jpeg_quality,
                question_infos=question_infos,
            )
        else:
            result, success, reason = None, False, question_reason
        # 与 reporting 的完整样本格式一致，逐题答案中保留题目正文和 C/E/P 标记。
        report_data = {
            "uid": uid,
            "instruction": instruction,
            "src_path": src_path,
            "tgt_paths": [tgt_path],
            "auxiliary_image_dirs": [auxiliary_image_dir],
            "question_engine": question_engine,
            "question_review_engine": question_review_engine,
            "judge_engine": judge_engine,
            "answer_review_engine": answer_review_engine,
            "max_question_revisions": max_question_revisions,
            "max_answer_revisions": max_answer_revisions,
            "Q_threshold": Q_threshold,
            "C_threshold": C_threshold,
            "photo_format": photo_format,
            "jpeg_quality": jpeg_quality,
            "results": [result] if result is not None else [],
            "success": success,
            "reason": reason,
            "interactions_path": str(output_interactions_path),
        }
        output = Path(output_result_path)
        output.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"单对图片评估：success={success}，reason={reason}，结果：{output}")
    finally:
        logger.save_to_file(str(output_interactions_path))


if __name__ == "__main__":
    test()
