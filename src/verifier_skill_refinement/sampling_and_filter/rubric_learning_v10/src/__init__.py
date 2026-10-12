#!/usr/bin/env python3
"""
Rubric Learning V10 - Q-H-E-P Layered Selection Framework

This package provides a comprehensive judgment system for image editing quality
assessment based on the Q-H-E-P (Quality-High-priority-Elimination-Precision)
layered selection framework.

Core API:
    from src import JudgeOne

    results, best_tgt_path, question_review = JudgeOne().judge_one_sample(
        instruction="Make the person smile",
        src_path="/path/to/source.jpg",
        tgt_paths=["/path/to/target.jpg"],
        auxiliary_image_dirs=["/path/to/auxiliary_images"],
    )

Modules:
    - orchestrator: Sample execution, atomic questions, judging and candidate selection
    - orchestrator.tools: Six auxiliary image tools and shared image primitives
    - data: Data loading utilities
    - utils: Model clients, interaction logging, image and coordinate utilities
    - reporting: HTML report generation

For detailed documentation, see docs/INDEX.md
"""

from .orchestrator.judge_one_sample import JudgeOne

__version__ = "10.0.0"
__all__ = ['JudgeOne']
