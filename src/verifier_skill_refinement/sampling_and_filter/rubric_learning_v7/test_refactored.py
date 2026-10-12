"""Test the refactored judge_one_refactored.py"""

import sys
sys.path.insert(0, '.')

from src.orchestrator.judge_one_refactored import judge_one

# Test with a simple case
src_path = "data/006236fa3fea76e3.jpg"
tgt_path = "data/pico_sft_229964_v0/gen1.png"

print("=" * 80)
print("Testing Refactored judge_one")
print("=" * 80)

try:
    result = judge_one(
        uid="test::gen1",
        op="face_edit",
        instruction="Modify the man's facial expression to a smile",
        src_path=src_path,
        tgt_path=tgt_path,
        detector_engine='gemini-3.8-flash',
        classifier_engine='gemini-3.8-flash',
        judge_engine='gemini-3.8-flash',
        arbiter_engine='gemini-3.8-flash',
        verifier_engine='gemini-3.8-flash',
        use_hep_aggregation=True,
        use_enhanced_tools=True,
        use_roi_refinement=True,
    )

    print("\n" + "=" * 80)
    print("✅ Test completed successfully!")
    print("=" * 80)
    print(f"Verdict: {result['aggregated'].get('verdict', '?')}")
    print(f"Min Score: {result['aggregated'].get('min_score', '?')}")
    print(f"Driver: {result['aggregated'].get('driver_dimension', '?')}")
    print(f"Total Time: {result['elapsed']['total']:.1f}s")
    print("=" * 80)

except Exception as e:
    print(f"\n❌ Test failed: {e}")
    import traceback
    traceback.print_exc()
