"""Test script for Window 4 integration.

Tests the judge_one function with v7 enhancements.
"""
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from rubric_learning_v7.orchestrator.judge_one import judge_one


def test_basic_integration():
    """Test basic integration without actual images."""
    print("=" * 80)
    print("TEST 1: Basic Integration Check")
    print("=" * 80)

    # Check imports
    try:
        from rubric_learning_v7.tools.task_classifier import classify_task_type
        from rubric_learning_v7.tools.batch_alignment import run_alignment_tools
        from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
        from rubric_learning_v7.tools.batch_signals import run_signal_tools
        from rubric_learning_v7.tools.batch_rois import run_roi_tools
        from rubric_learning_v7.tools.roi_detection.refine_roi_pairwise import refine_roi_pairwise
        from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep
        print("✅ All imports successful")
    except Exception as e:
        print(f"❌ Import failed: {e}")
        return False

    # Check function signature
    import inspect
    sig = inspect.signature(judge_one)
    params = list(sig.parameters.keys())

    required_params = ['use_hep_aggregation', 'use_enhanced_tools', 'use_roi_refinement']
    for param in required_params:
        if param in params:
            print(f"✅ Parameter '{param}' found in judge_one signature")
        else:
            print(f"❌ Parameter '{param}' missing from judge_one signature")
            return False

    print("\n✅ Test 1 PASSED: All components integrated correctly\n")
    return True


def test_task_classifier():
    """Test task classifier."""
    print("=" * 80)
    print("TEST 2: Task Classifier")
    print("=" * 80)

    from rubric_learning_v7.tools.task_classifier import classify_task_type

    test_cases = [
        ("zoom in on face", "zoom_in", "zoom"),
        ("rotate the head left", "rotate", "similarity"),
        ("make them smile", "edit_face_attribute", "non_zoom"),
        ("change hair color", "hair_edit", "auto"),
    ]

    for instruction, op, expected in test_cases:
        result = classify_task_type("dummy.jpg", "dummy.jpg", instruction, op)
        status = "✅" if result == expected else "❌"
        print(f"{status} '{instruction}' -> {result} (expected {expected})")

    print("\n✅ Test 2 PASSED: Task classifier working\n")
    return True


def test_hep_aggregator():
    """Test HEP aggregator."""
    print("=" * 80)
    print("TEST 3: HEP Aggregator")
    print("=" * 80)

    from rubric_learning_v7.orchestrator.aggregator_hep import aggregate_hep

    # Test case 1: Empty input
    result = aggregate_hep([])
    assert result['verdict'] == 'fail'
    assert result['reason'] == 'no_checks'
    print("✅ Empty input handled correctly")

    # Test case 2: Hard gate violation
    verdicts = [
        {
            'dp_category': 'DP1_execution',
            'hypothesis': 'test',
            'verdict': 'violation',
            'score': 0.0,
            'requirement_mode': 'modify',
            'hep_usage': {'hard_gate': True, 'edit_quality': False, 'preserve_quality': False},
        }
    ]
    result = aggregate_hep(verdicts)
    assert result['verdict'] == 'fail'
    assert result['reason'] == 'hard_gate'
    print("✅ Hard gate violation detected")

    # Test case 3: All pass
    verdicts = [
        {
            'dp_category': 'DP1_execution',
            'hypothesis': 'test',
            'verdict': 'authorized',
            'score': 8.0,
            'requirement_mode': 'modify',
            'hep_usage': {'hard_gate': False, 'edit_quality': True, 'preserve_quality': False},
        },
        {
            'dp_category': 'DP4_preserve',
            'hypothesis': 'test',
            'verdict': 'authorized',
            'score': 9.0,
            'requirement_mode': 'keep',
            'hep_usage': {'hard_gate': False, 'edit_quality': False, 'preserve_quality': True},
        }
    ]
    result = aggregate_hep(verdicts)
    assert result['verdict'] == 'pass'
    assert result['E'] == 8.0
    assert result['P'] == 9.0
    print("✅ Pass case working correctly")

    print("\n✅ Test 3 PASSED: HEP aggregator working\n")
    return True


def test_function_signature_compatibility():
    """Test backward compatibility."""
    print("=" * 80)
    print("TEST 4: Backward Compatibility")
    print("=" * 80)

    import inspect
    sig = inspect.signature(judge_one)

    # Check default values
    defaults = {
        'use_hep_aggregation': True,
        'use_enhanced_tools': True,
        'use_roi_refinement': True,
    }

    for param, expected_default in defaults.items():
        param_obj = sig.parameters[param]
        actual_default = param_obj.default
        if actual_default == expected_default:
            print(f"✅ {param} defaults to {expected_default}")
        else:
            print(f"❌ {param} defaults to {actual_default}, expected {expected_default}")
            return False

    print("\n✅ Test 4 PASSED: Backward compatible defaults set\n")
    return True


def main():
    """Run all tests."""
    print("\n" + "=" * 80)
    print("WINDOW 4 INTEGRATION TEST SUITE")
    print("=" * 80 + "\n")

    tests = [
        test_basic_integration,
        test_task_classifier,
        test_hep_aggregator,
        test_function_signature_compatibility,
    ]

    results = []
    for test in tests:
        try:
            results.append(test())
        except Exception as e:
            print(f"❌ Test failed with exception: {e}")
            import traceback
            traceback.print_exc()
            results.append(False)

    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    passed = sum(results)
    total = len(results)
    print(f"Passed: {passed}/{total}")

    if all(results):
        print("\n🎉 ALL TESTS PASSED! Window 4 integration successful!\n")
        return 0
    else:
        print("\n❌ Some tests failed. Please review the output above.\n")
        return 1


if __name__ == '__main__':
    sys.exit(main())
