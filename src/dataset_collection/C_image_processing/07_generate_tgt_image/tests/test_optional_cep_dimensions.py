"""Missing dimensions must not fabricate scores or exclude valid candidates."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'verifier_skill_refinement/sampling_and_filter'))
from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates
from rubric_learning_v10.src.orchestrator.rubric_aggregator import RubricAggregator

def entry(scores, labels):
    return {'results': [{'quality_score': score, 'cep_usage': {
        'correctness': 'C' in label, 'edit_visual_quality': 'E' in label,
        'preserve_quality': 'P' in label}} for score, label in zip(scores, labels)]}

class OptionalDimensionsTest(unittest.TestCase):
    def test_all_nonempty_dimension_combinations(self):
        for labels in ['C', 'E', 'P', 'CE', 'CP', 'EP', 'CEP']:
            with self.subTest(labels=labels):
                rows = entry([8]*len(labels), labels)
                self.assertEqual(select_candidates({0: rows}), {'best':[0], 'best_qualified':[0]})
                rating = RubricAggregator().rating(rows['results'])
                self.assertEqual(rating[2], .8 if 'E' in labels else None)
                self.assertEqual(rating[3], .8 if 'P' in labels else None)
    def test_missing_e_uses_p(self):
        self.assertEqual(select_candidates({0:entry([8],'P'),1:entry([9],'P')})['best'], [1])
    def test_missing_p_uses_e_band(self):
        self.assertEqual(select_candidates({0:entry([8],'E'),1:entry([10],'E')})['best'], [1])
    def test_all_c_saturated_tie(self):
        self.assertEqual(select_candidates({0:entry([8],'C'),1:entry([10],'C')})['best'], [0,1])
    def test_gaps_q_floor_and_single_defect_still_apply(self):
        for labels in ['C','E','P']:
            self.assertEqual(select_candidates({0:entry([5],labels)})['best_qualified'], [0])
            self.assertEqual(select_candidates({0:entry([4],labels)})['best_qualified'], [])
            self.assertEqual(select_candidates({0:entry([5,5],labels*2)})['best_qualified'], [])

if __name__ == '__main__': unittest.main()
