"""Resolve tests against this v10 checkout from either working directory."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def question_infos():
    """Two independent requirements shared by Judge, sample and report tests."""
    return [
        {"question_id": question_id, "description": description, "requirement_mode": mode,
         "hep_usage": {"correctness_hard_gate": True, "edit_visual_quality": mode == "modify",
                       "preserve_quality": mode == "keep"}}
        for question_id, description, mode in (
            ("aq_one", "Is the requested edit correct?", "modify"),
            ("aq_two", "Is the background preserved?", "keep"),
        )
    ]
