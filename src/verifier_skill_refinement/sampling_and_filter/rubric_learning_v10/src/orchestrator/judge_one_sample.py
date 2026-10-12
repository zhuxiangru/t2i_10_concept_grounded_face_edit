"""Coordinate atomic-question generation and image judging."""
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from src.orchestrator.atomic_questions_generator import AtomicQuestionGenerator
from src.orchestrator.atomic_questions_judge import AtomicQuestionsJudge
from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator
from src.orchestrator.rubric_aggregator import RubricAggregator


class JudgeOne:
    """Run one image judgment or coordinate all targets in one sample."""

    def __init__(
        self,
        question_engine: Optional[str] = None,
        judge_engine: Optional[str] = None,
        interaction_logger=None,
        *,
        question_review_engine: Optional[str] = None,
        max_question_revisions: int = 3,
    ) -> None:
        self.question_engine = question_engine or judge_engine
        self.judge_engine = judge_engine or question_engine
        self.question_review_engine = question_review_engine
        self.max_question_revisions = max_question_revisions
        self.interaction_logger = interaction_logger

    def judge_one_image(
        self,
        instruction: str,
        question_infos: Sequence[Dict],
        image_paths: Sequence[str],
        Q_threshold: float = 6.0,
        H_threshold: float = 7.0,
    ) -> Tuple[List[Dict], Dict[str, bool | float | None]]:
        """Return per-question results and the Q/H/E/P score."""
        results = AtomicQuestionsJudge(
            engine=self.judge_engine,
            interaction_logger=self.interaction_logger,
        ).judge_questions(instruction, image_paths, question_infos)
        aggregator = RubricAggregator(Q_threshold, H_threshold)
        score = aggregator.score(aggregator.hep_aggregate(results))
        return results, score

    def judge_one_sample(
        self,
        instruction: str,
        src_path: str,
        tgt_paths: Sequence[str],
        auxiliary_image_dirs: Sequence[str],
        Q_threshold: float = 6.0,
        H_threshold: float = 7.0,
        photo_format: str = "jpeg",
        jpeg_quality: int = 90,
    ) -> Tuple[List[Dict], Optional[str], Dict]:
        """Return all candidate results, the selected path and the question review."""
        question_infos, question_review = AtomicQuestionGenerator(
            engine=self.question_engine,
            interaction_logger=self.interaction_logger,
            review_engine=self.question_review_engine,
            max_revisions=self.max_question_revisions,
        ).determine_atomic_questions(instruction, src_path)

        judged = []
        for tgt_path, auxiliary_image_dir in zip(tgt_paths, auxiliary_image_dirs, strict=True):
            generator = AuxiliaryImageGenerator(
                src_path,
                tgt_path,
                auxiliary_image_dir,
                photo_format,
                jpeg_quality,
            )
            (
                chroma_change_path,
                overlay_brightness_path,
                canny_overlay_path,
                overlay_color_path,
                diff_heatmap_path,
                canny_black_path,
            ) = generator.generate_six_auxiliary_images()
            image_paths = [
                src_path,
                tgt_path,
                chroma_change_path,       # 色度变化
                overlay_brightness_path,  # 明度变化
                canny_overlay_path,       # 边缘叠加
                overlay_color_path,       # source/target 等权混合
                diff_heatmap_path,        # 像素差异热图
                canny_black_path,         # 黑底边缘对比
            ]
            results, score = self.judge_one_image(
                instruction,
                question_infos,
                image_paths,
                Q_threshold,
                H_threshold,
            )
            judged.append({"results": results, "score": score, "image_paths": image_paths})

        candidates = [entry for entry in judged if entry["score"]["Q"] and entry["score"]["H"]]
        E_scores = [entry["score"]["E"] for entry in candidates if entry["score"]["E"] is not None]
        if E_scores:
            E_threshold = max(E_scores) - self.compute_epsilon_E(E_scores)
            candidates = [
                entry for entry in candidates
                if entry["score"]["E"] is not None and entry["score"]["E"] >= E_threshold
            ]
        winner = max(candidates, key=lambda entry: entry["score"]["P"] or 0, default=None)
        best_tgt_path = winner["image_paths"][1] if winner is not None else None
        return judged, best_tgt_path, question_review

    @staticmethod
    def compute_epsilon_E(E_scores: Sequence[float]) -> float:
        """Compute the IQR tolerance for a non-empty E-score list, bounded to [0.02, 0.1]."""
        Q1, Q3 = np.percentile(E_scores, [25, 75])
        return max(0.02, min(Q3 - Q1, 0.1))
