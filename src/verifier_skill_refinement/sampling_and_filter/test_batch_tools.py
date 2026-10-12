#!/usr/bin/env python
"""Test script for the 4 batch tool functions.

This verifies the output format and basic functionality.
"""
import sys
from pathlib import Path
import numpy as np

# Test images
TEST_SRC = "/tmp/arb_src_0kp9qv7y.png"
TEST_TGT = "/tmp/arb_tgt_087v7jhw.png"


def test_alignment_tools():
    """Test run_alignment_tools() output format."""
    print("=" * 60)
    print("TEST 1: run_alignment_tools()")
    print("=" * 60)

    from rubric_learning_v7.tools.batch_alignment import run_alignment_tools

    results = run_alignment_tools(TEST_SRC, TEST_TGT, 'auto')

    # Verify output format
    assert isinstance(results, dict), "Results should be a dict"
    assert 'best_method' in results, "Results should have 'best_method' key"

    print(f"✓ Keys in results: {list(results.keys())}")
    print(f"✓ Best method: {results.get('best_method')}")

    # Check each tool result
    for name, result in results.items():
        if name == 'best_method':
            continue

        assert isinstance(result, dict), f"{name} result should be a dict"
        assert 'status' in result, f"{name} should have 'status'"
        assert result['status'] in ['success', 'estimated', 'unavailable', 'error'], \
            f"{name} status should be valid"

        if result['status'] == 'success':
            assert 'aligned_src' in result, f"{name} success should have aligned_src"
            assert 'aligned_tgt' in result, f"{name} success should have aligned_tgt"
            assert 'confidence' in result, f"{name} success should have confidence"
            assert isinstance(result['aligned_src'], np.ndarray), "aligned_src should be ndarray"
            assert isinstance(result['aligned_tgt'], np.ndarray), "aligned_tgt should be ndarray"
        else:
            assert 'reason' in result, f"{name} non-success should have reason"

        print(f"✓ {name}: status={result['status']}, format valid")

    print("\n✅ run_alignment_tools() format validation PASSED\n")
    return results


def test_visualization_tools():
    """Test run_visualization_tools() output format."""
    print("=" * 60)
    print("TEST 2: run_visualization_tools()")
    print("=" * 60)

    from rubric_learning_v7.tools.batch_visualization import run_visualization_tools
    import cv2

    # Create dummy aligned images
    src = cv2.imread(TEST_SRC)
    tgt = cv2.imread(TEST_TGT)

    if src is None or tgt is None:
        print("⚠️  Test images not available, skipping")
        return None

    # Resize to same size
    h, w = min(src.shape[0], tgt.shape[0]), min(src.shape[1], tgt.shape[1])
    src = cv2.resize(src, (w, h))
    tgt = cv2.resize(tgt, (w, h))

    results = run_visualization_tools(src, tgt)

    # Verify output format
    assert isinstance(results, dict), "Results should be a dict"

    print(f"✓ Keys in results: {list(results.keys())}")

    # Check each tool result
    for name, result in results.items():
        assert isinstance(result, dict), f"{name} result should be a dict"
        assert 'status' in result, f"{name} should have 'status'"

        if result['status'] == 'success':
            assert 'image' in result, f"{name} success should have image"
            assert 'summary' in result, f"{name} success should have summary"
            assert isinstance(result['image'], np.ndarray), "image should be ndarray"
            assert result['image'].dtype == np.uint8, "image should be uint8"
        else:
            assert 'reason' in result, f"{name} non-success should have reason"

        print(f"✓ {name}: status={result['status']}, format valid")

    print("\n✅ run_visualization_tools() format validation PASSED\n")
    return results


def test_signal_tools():
    """Test run_signal_tools() output format."""
    print("=" * 60)
    print("TEST 3: run_signal_tools()")
    print("=" * 60)

    from rubric_learning_v7.tools.batch_signals import run_signal_tools
    import cv2

    # Create dummy aligned images
    src = cv2.imread(TEST_SRC)
    tgt = cv2.imread(TEST_TGT)

    if src is None or tgt is None:
        print("⚠️  Test images not available, skipping")
        return None

    # Resize to same size
    h, w = min(src.shape[0], tgt.shape[0]), min(src.shape[1], tgt.shape[1])
    src = cv2.resize(src, (w, h))
    tgt = cv2.resize(tgt, (w, h))

    results = run_signal_tools(src, tgt)

    # Verify output format
    assert isinstance(results, dict), "Results should be a dict"

    print(f"✓ Keys in results: {list(results.keys())}")

    # Check each tool result
    for name, result in results.items():
        assert isinstance(result, dict), f"{name} result should be a dict"
        assert 'status' in result, f"{name} should have 'status'"

        if result['status'] == 'success':
            assert 'value' in result, f"{name} success should have value"
            assert 'interpretation' in result, f"{name} success should have interpretation"
            assert isinstance(result['value'], (int, float)), "value should be numeric"
        else:
            assert 'reason' in result, f"{name} non-success should have reason"

        status = result['status']
        value = result.get('value', 'N/A')
        print(f"✓ {name}: status={status}, value={value}")

    print("\n✅ run_signal_tools() format validation PASSED\n")
    return results


def test_roi_tools():
    """Test run_roi_tools() output format."""
    print("=" * 60)
    print("TEST 4: run_roi_tools()")
    print("=" * 60)

    from rubric_learning_v7.tools.batch_rois import run_roi_tools

    results = run_roi_tools(TEST_SRC, TEST_TGT)

    # Verify output format
    assert isinstance(results, dict), "Results should be a dict"

    print(f"✓ Keys in results: {list(results.keys())}")

    # Check each tool result
    for name, result in results.items():
        assert isinstance(result, dict), f"{name} result should be a dict"
        assert 'status' in result, f"{name} should have 'status'"

        if result['status'] == 'success':
            # Different ROI tools have different output formats
            if 'bbox' in result and result['bbox'] is not None:
                assert len(result['bbox']) == 4, "bbox should have 4 coordinates"
        else:
            assert 'reason' in result, f"{name} non-success should have reason"

        status = result['status']
        has_bbox = 'bbox' in result and result['bbox'] is not None
        print(f"✓ {name}: status={status}, has_bbox={has_bbox}")

    print("\n✅ run_roi_tools() format validation PASSED\n")
    return results


def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("BATCH TOOLS OUTPUT FORMAT VALIDATION")
    print("=" * 60 + "\n")

    try:
        # Test 1: Alignment tools
        alignment_results = test_alignment_tools()

        # Test 2: Visualization tools
        visualization_results = test_visualization_tools()

        # Test 3: Signal tools
        signal_results = test_signal_tools()

        # Test 4: ROI tools
        roi_results = test_roi_tools()

        print("=" * 60)
        print("✅ ALL TESTS PASSED")
        print("=" * 60)
        print("\n📋 Summary of output formats:")
        print(f"  - run_alignment_tools(): {len([k for k in alignment_results.keys() if k != 'best_method'])} tools tested")
        if visualization_results:
            print(f"  - run_visualization_tools(): {len(visualization_results)} tools tested")
        if signal_results:
            print(f"  - run_signal_tools(): {len(signal_results)} tools tested")
        print(f"  - run_roi_tools(): {len(roi_results)} tools tested")

        return 0

    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
