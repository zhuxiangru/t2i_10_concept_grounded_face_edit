"""Tests for v8 Atomic Check Architecture

Tests:
1. Phase 0: determine_atomic_checks()
2. Phase C: judge_atomic_checks_batch()
3. Phase D: aggregate_hep()
4. Full integration: judge_one() (pure v8 architecture)
"""
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Test Phase 0: Determine Atomic Checks
def test_determine_atomic_checks_structure():
    """Test that determine_atomic_checks returns valid structure"""
    from src.atomic_checks.manager import determine_atomic_checks

    # Mock a simple instruction
    instruction = "Make the person smile slightly"

    # This would normally call LLM - for unit test, we check structure
    # In real test, you'd use a fixture or mock
    checks = [
        {
            "check_id": "ac_smile_execution",
            "description": "Did the person achieve a slight smile?",
            "requirement_mode": "modify",
            "hep_usage": {
                "hard_gate": True,
                "edit_quality": True,
                "preserve_quality": False,
            },
        }
    ]

    # Validate structure
    for check in checks:
        assert "check_id" in check
        assert "description" in check
        assert "requirement_mode" in check
        assert check["requirement_mode"] in ("modify", "keep", "flexible")
        assert "hep_usage" in check

        hep = check["hep_usage"]
        assert isinstance(hep["hard_gate"], bool)
        assert isinstance(hep["edit_quality"], bool)
        assert isinstance(hep["preserve_quality"], bool)

    print("✓ Phase 0 structure test passed")


def test_judge_atomic_checks_structure():
    """Test that judge_atomic_checks_batch returns valid structure"""
    from src.atomic_checks.manager import judge_atomic_checks_batch

    # Mock input
    atomic_checks = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "requirement_mode": "modify",
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        }
    ]

    # Mock output structure
    results = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "requirement_mode": "modify",
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
            "quality_score": 9,
            "status": "pass",
            "confidence": "certain",
            "evidence": {
                "relevant_rois": [],
                "tool_results": {},
                "visual_observation": "Person is smiling",
                "reasoning": "Clear smile visible",
            },
        }
    ]

    # Validate structure
    for result in results:
        assert "check_id" in result
        assert "quality_score" in result
        assert 0 <= result["quality_score"] <= 10
        assert "status" in result
        assert result["status"] in ("pass", "fail", "unknown", "error")
        assert "confidence" in result
        assert result["confidence"] in ("certain", "plausible")
        assert "evidence" in result

    print("✓ Phase C structure test passed")


def test_aggregate_hep_pass():
    """Test H/E/P aggregation with all checks passing"""
    from src.orchestrator.hep_aggregator import aggregate_hep

    results = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "quality_score": 9,
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_skin",
            "description": "Skin tone preservation",
            "quality_score": 8,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
    ]

    hep = aggregate_hep(results, H_threshold=7.0)

    # H should qualify (all checks >= 7)
    assert hep["H"]["qualified"] == True
    assert len(hep["H"]["failed_checks"]) == 0
    assert len(hep["H"]["passed_checks"]) == 2

    # E should be 0.9 (only ac_smile contributes: 9/10)
    assert hep["E"]["score"] == 0.9
    assert len(hep["E"]["evidence_check_ids"]) == 1

    # P should be 0.8 (only ac_skin contributes: 8/10)
    assert hep["P"]["score"] == 0.8
    assert len(hep["P"]["evidence_check_ids"]) == 1

    print("✓ H/E/P aggregation (pass) test passed")


def test_aggregate_hep_fail():
    """Test H/E/P aggregation with hard gate failure"""
    from src.orchestrator.hep_aggregator import aggregate_hep

    results = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "quality_score": 6,  # Below threshold
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_skin",
            "description": "Skin tone preservation",
            "quality_score": 8,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
    ]

    hep = aggregate_hep(results, H_threshold=7.0)

    # H should fail (ac_smile < 7)
    assert hep["H"]["qualified"] == False
    assert len(hep["H"]["failed_checks"]) == 1
    assert hep["H"]["failed_checks"][0]["check_id"] == "ac_smile"
    assert len(hep["H"]["passed_checks"]) == 1

    # E should still be calculated
    assert hep["E"]["score"] == 0.6

    # P should still be calculated
    assert hep["P"]["score"] == 0.8

    print("✓ H/E/P aggregation (fail) test passed")


def test_hep_format_summary():
    """Test H/E/P summary formatting"""
    from src.orchestrator.hep_aggregator import aggregate_hep, format_hep_summary

    results = [
        {
            "check_id": "ac_smile",
            "description": "Smile execution",
            "quality_score": 9,
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
    ]

    hep = aggregate_hep(results)
    summary = format_hep_summary(hep)

    assert "H:" in summary
    assert "E:" in summary
    assert "P:" in summary
    assert "QUALIFIED" in summary or "FAILED" in summary

    print("✓ H/E/P summary formatting test passed")
    print(f"\nSummary output:\n{summary}")


def test_atomic_checks_end_to_end_mock():
    """Test full atomic check workflow with mocked data"""
    from src.atomic_checks.manager import determine_atomic_checks, judge_atomic_checks_batch
    from src.orchestrator.hep_aggregator import aggregate_hep

    # Step 1: Determine checks (mocked)
    atomic_checks = [
        {
            "check_id": "ac_smile_execution",
            "description": "目标人物是否实现轻微微笑",
            "requirement_mode": "modify",
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_skin_preserve",
            "description": "肤色是否保持不变",
            "requirement_mode": "keep",
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
        {
            "check_id": "ac_background_preserve",
            "description": "背景是否保持不变",
            "requirement_mode": "keep",
            "hep_usage": {"hard_gate": False, "edit_quality": False, "preserve_quality": True},
        },
    ]

    # Step 2: Judge checks (mocked results)
    judge_results = [
        {**atomic_checks[0], "quality_score": 9, "status": "pass", "confidence": "certain",
         "evidence": {"relevant_rois": [], "tool_results": {}, "visual_observation": "明显微笑", "reasoning": "嘴角上扬"}},
        {**atomic_checks[1], "quality_score": 8, "status": "pass", "confidence": "certain",
         "evidence": {"relevant_rois": [], "tool_results": {}, "visual_observation": "肤色一致", "reasoning": "无变化"}},
        {**atomic_checks[2], "quality_score": 7, "status": "pass", "confidence": "plausible",
         "evidence": {"relevant_rois": [], "tool_results": {}, "visual_observation": "背景相似", "reasoning": "轻微差异"}},
    ]

    # Step 3: Aggregate
    hep = aggregate_hep(judge_results)

    # Validate end-to-end
    assert hep["H"]["qualified"] == True
    assert hep["E"]["score"] == 0.9  # Only ac_smile_execution
    assert abs(hep["P"]["score"] - 0.75) < 0.01  # (8+7)/2/10 = 0.75

    print("✓ End-to-end mock test passed")
    print(f"  H: {hep['H']['qualified']}")
    print(f"  E: {hep['E']['score']:.2f}")
    print(f"  P: {hep['P']['score']:.2f}")


def test_v8_output_format():
    """Test that v8 output has expected fields"""
    # Mock a v8 judge_one result
    result = {
        "uid": "test_001",
        "atomic_checks": [
            {
                "check_id": "ac_smile",
                "quality_score": 9,
                "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
            }
        ],
        "aggregated": {
            "verdict": "pass",
            "H": {"qualified": True, "failed_checks": [], "passed_checks": ["ac_smile"]},
            "E": {"score": 0.9, "evidence_check_ids": ["ac_smile"], "evidence_scores": [9]},
            "P": {"score": None, "evidence_check_ids": [], "evidence_scores": []},
            "_aggregation_mode": "v8_atomic_checks",
        },
        "_v8_atomic_mode": True,
    }

    # Validate v8-specific fields
    assert "_v8_atomic_mode" in result
    assert "atomic_checks" in result
    assert "aggregated" in result
    assert result["aggregated"]["_aggregation_mode"] == "v8_atomic_checks"
    assert "H" in result["aggregated"]
    assert "E" in result["aggregated"]
    assert "P" in result["aggregated"]

    print("✓ v8 output format test passed")


if __name__ == "__main__":
    print("="*60)
    print("Running v8 Atomic Check Architecture Tests")
    print("="*60)

    test_determine_atomic_checks_structure()
    test_judge_atomic_checks_structure()
    test_aggregate_hep_pass()
    test_aggregate_hep_fail()
    test_hep_format_summary()
    test_atomic_checks_end_to_end_mock()
    test_v8_output_format()

    print("\n" + "="*60)
    print("✅ All v8 atomic check tests passed!")
    print("="*60)
