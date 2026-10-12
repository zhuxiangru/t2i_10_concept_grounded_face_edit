"""Phases module - Each phase of the judge_one orchestrator"""

from .phase_1_detect import run_phase_1_detect
from .phase_2_classify import run_phase_2_classify
from .phase_3_tools import run_phase_3_tools
from .phase_4_refine import run_phase_4_refine
from .phase_5_judge import run_phase_5_judge
from .phase_6_minimal_edit import run_phase_6_minimal_edit
from .phase_7_aggregate import run_phase_7_aggregate

__all__ = [
    'run_phase_1_detect',
    'run_phase_2_classify',
    'run_phase_3_tools',
    'run_phase_4_refine',
    'run_phase_5_judge',
    'run_phase_6_minimal_edit',
    'run_phase_7_aggregate',
]
