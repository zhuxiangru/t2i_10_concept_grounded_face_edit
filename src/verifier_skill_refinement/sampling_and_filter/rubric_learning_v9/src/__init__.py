#!/usr/bin/env python3
"""
Rubric Learning V9 - Q-H-E-P Layered Selection Framework

This package provides a comprehensive judgment system for image editing quality
assessment based on the Q-H-E-P (Quality-High-priority-Elimination-Precision)
layered selection framework.

Core API:
    from rubric_learning_v9 import judge_one

    result = judge_one(
        uid="case_001",
        op="edit",
        instruction="Make the person smile",
        src_path="/path/to/source.jpg",
        tgt_path="/path/to/target.jpg"
    )

Modules:
    - orchestrator: Core judgment orchestration (judge_one entry point)
    - atomic_checks: Individual quality check implementations
    - tools: Visualization and detection tools
    - data: Data loading utilities
    - utils: Common utilities (image processing, etc.)
    - reporting: HTML report generation

For detailed documentation, see docs/INDEX.md
"""

from .orchestrator.judge_one import judge_one

__version__ = "9.0.0"
__all__ = ['judge_one']
