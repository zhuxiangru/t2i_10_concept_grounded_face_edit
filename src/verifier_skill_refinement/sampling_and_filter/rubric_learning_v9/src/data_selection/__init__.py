"""Data Selection Module for Training Data

This module implements the Q-H-E-P layered selection method for choosing
training data from multiple candidate images.

Based on QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md
"""

from .selector import select_for_training_data_v2, compute_epsilon_E

__all__ = [
    "select_for_training_data_v2",
    "compute_epsilon_E",
]
