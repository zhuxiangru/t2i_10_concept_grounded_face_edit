#!/usr/bin/env python3
"""
Rubric Learning V10 - Q-C-E-P Layered Selection Framework

This package provides a comprehensive judgment system for image editing quality
assessment based on the Q-C-E-P (Quality gate-Correctness-Edit quality-Preservation)
layered selection framework.

Core API:
    from src import FullJudgeOnePair

    judge = FullJudgeOnePair()
    question_infos, passed, reason = judge.generate_questions(
        instruction="Make the person smile",
        src_path="/path/to/source.jpg",
    )
    if not passed:
        raise RuntimeError(reason)
    result, success, reason = judge.judge_one_pair(
        instruction="Make the person smile",
        src_path="/path/to/source.jpg",
        tgt_path="/path/to/target.jpg",
        auxiliary_image_dir="/path/to/auxiliary_images",
        question_infos=question_infos,
    )

Modules:
    - orchestrator: Sample execution, atomic questions, judging and candidate selection
    - orchestrator.tools: Six auxiliary image tools and shared image primitives
    - data: Data loading utilities
    - utils: Model clients, interaction logging, image and coordinate utilities
    - reporting: HTML report generation

For detailed documentation, see docs/INDEX.md
"""

from .orchestrator.judge_one_pair import FullJudgeOnePair, SimpleJudgeOnePair, JudgeOnePair

__version__ = "10.0.0"
__all__ = ['FullJudgeOnePair', 'SimpleJudgeOnePair', 'JudgeOnePair']
