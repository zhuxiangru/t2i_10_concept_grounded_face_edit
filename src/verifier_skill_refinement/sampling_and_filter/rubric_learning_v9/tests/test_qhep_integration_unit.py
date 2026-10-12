"""Unit test for Q/H/E/P integration without requiring real images"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.orchestrator.hep_aggregator import aggregate_hep
from src.data_selection.selector import select_for_training_data_v2


def test_qhep_aggregation():
    """Test Q/H/E/P aggregation with mock atomic check results"""

    # Mock atomic check results (simulating judge_one output)
    atomic_check_results = [
        {
            "check_id": "ac_smile_execution",
            "description": "Smile is properly executed",
            "quality_score": 9.0,
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_identity_preservation",
            "description": "Identity is preserved",
            "quality_score": 8.0,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
        {
            "check_id": "ac_background_preservation",
            "description": "Background is unchanged",
            "quality_score": 7.5,
            "hep_usage": {"hard_gate": False, "edit_quality": False, "preserve_quality": True},
        },
    ]

    # Test with default thresholds
    qhep = aggregate_hep(atomic_check_results, Q_threshold=6.0, H_threshold=7.0)

    print("\n" + "="*60)
    print("Test 1: All checks pass (Q=6.0, H=7.0)")
    print("="*60)

    # Verify structure
    assert "Q" in qhep, "Missing Q layer"
    assert "H" in qhep, "Missing H layer"
    assert "E" in qhep, "Missing E layer"
    assert "P" in qhep, "Missing P layer"

    # Verify Q layer
    assert qhep["Q"]["qualified"] == True, "Q should qualify (all >= 6.0)"
    assert qhep["Q"]["threshold"] == 6.0
    assert len(qhep["Q"]["failed_checks"]) == 0

    # Verify H layer
    assert qhep["H"]["qualified"] == True, "H should qualify (all H checks >= 7.0)"

    # Verify E and P scores
    assert qhep["E"]["score"] == 0.9, f"E score should be 0.9, got {qhep['E']['score']}"
    assert 0.7 <= qhep["P"]["score"] <= 0.8, f"P score should be ~0.775, got {qhep['P']['score']}"

    print(f"✓ Q: qualified={qhep['Q']['qualified']}, threshold={qhep['Q']['threshold']}")
    print(f"✓ H: qualified={qhep['H']['qualified']}")
    print(f"✓ E: score={qhep['E']['score']:.2f}")
    print(f"✓ P: score={qhep['P']['score']:.2f}")

    # Test with catastrophic failure
    atomic_check_results_bad = [
        {
            "check_id": "ac_smile_execution",
            "description": "Smile is properly executed",
            "quality_score": 9.0,
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_identity_preservation",
            "description": "Identity is preserved",
            "quality_score": 8.0,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
        {
            "check_id": "ac_background_preservation",
            "description": "Background is unchanged",
            "quality_score": 3.0,  # Catastrophic failure
            "hep_usage": {"hard_gate": False, "edit_quality": False, "preserve_quality": True},
        },
    ]

    qhep_bad = aggregate_hep(atomic_check_results_bad, Q_threshold=6.0, H_threshold=7.0)

    print("\n" + "="*60)
    print("Test 2: Q layer catches catastrophic failure (background=3.0)")
    print("="*60)

    assert qhep_bad["Q"]["qualified"] == False, "Q should fail (background < 6.0)"
    assert len(qhep_bad["Q"]["failed_checks"]) == 1
    assert qhep_bad["Q"]["failed_checks"][0]["check_id"] == "ac_background_preservation"
    assert qhep_bad["Q"]["failed_checks"][0]["quality_score"] == 3.0

    print(f"✓ Q: qualified={qhep_bad['Q']['qualified']}")
    print(f"✓ Q failed checks: {len(qhep_bad['Q']['failed_checks'])}")
    print(f"  - {qhep_bad['Q']['failed_checks'][0]['check_id']}: {qhep_bad['Q']['failed_checks'][0]['quality_score']}")

    print("\n✅ Q/H/E/P aggregation test passed!")


def test_selection_with_qhep():
    """Test data selection using Q/H/E/P results"""

    # Mock candidates with Q/H/E/P aggregated results
    def make_candidate(cid, atomic_scores, Q_qual, H_qual, E_score, P_score):
        return {
            "candidate_id": cid,
            "atomic_check_results": [
                {"check_id": f"check_{i}", "quality_score": s}
                for i, s in enumerate(atomic_scores)
            ],
            "aggregated": {
                "Q": {"qualified": Q_qual, "failed_checks": [], "threshold": 6.0},
                "H": {"qualified": H_qual},
                "E": {"score": E_score},
                "P": {"score": P_score},
            },
        }

    candidates = [
        make_candidate("gen1", [3, 8, 9], False, True, 0.85, 0.60),  # Q fails
        make_candidate("gen2", [7, 8, 9], True, True, 0.88, 0.85),   # Best P
        make_candidate("gen3", [7, 8, 9], True, True, 0.86, 0.80),
        make_candidate("gen4", [7, 8, 9], True, True, 0.90, 0.75),   # Best E
    ]

    print("\n" + "="*60)
    print("Test 3: Data selection with Q-H-E-P")
    print("="*60)

    winner = select_for_training_data_v2(candidates, verbose=True)

    assert winner is not None, "Should have a winner"
    assert winner["candidate_id"] == "gen2", f"Expected gen2 (best P), got {winner['candidate_id']}"

    print(f"\n✓ Winner: {winner['candidate_id']}")
    print(f"✓ Winner Q✓ H✓ E={winner['aggregated']['E']['score']:.2f} P={winner['aggregated']['P']['score']:.2f}")

    print("\n✅ Selection with Q/H/E/P test passed!")


if __name__ == "__main__":
    test_qhep_aggregation()
    test_selection_with_qhep()
    print("\n" + "="*60)
    print("All Q/H/E/P integration tests passed!")
    print("="*60)
